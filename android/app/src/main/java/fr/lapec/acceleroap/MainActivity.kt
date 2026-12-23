package fr.lapec.acceleroap

import android.Manifest
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextOverflow
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.repeatOnLifecycle
import com.google.zxing.client.android.Intents
import com.journeyapps.barcodescanner.ScanContract
import com.journeyapps.barcodescanner.ScanOptions
import fr.lapec.acceleroap.ui.AcceleroTheme
import fr.lapec.acceleroap.ui.AppIcon
import fr.lapec.acceleroap.ui.CheckScreen
import fr.lapec.acceleroap.ui.DaysScreen
import fr.lapec.acceleroap.ui.ExploreScreen
import fr.lapec.acceleroap.ui.HomeScreen
import fr.lapec.acceleroap.ui.InvestigatorScreen
import fr.lapec.acceleroap.ui.OnboardingContent
import fr.lapec.acceleroap.ui.OnboardingState
import fr.lapec.acceleroap.ui.SettingsScreen
import fr.lapec.acceleroap.ui.Step
import kotlinx.coroutines.delay

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent { AcceleroTheme { App() } }
    }
}

/** Onglets. « Explorer » disparaît en mode étude, quand le participant ne voit pas ses résultats. */
enum class Tab(val label: String, val icon: Int) {
    TODAY("Aujourd'hui", R.drawable.ic_jour), DAYS("Journées", R.drawable.ic_journees),
    EXPLORE("Explorer", R.drawable.ic_explorer), SETTINGS("Réglages", R.drawable.ic_reglages);

    companion object {
        fun shown(showResults: Boolean): List<Tab> = entries.filter { it != EXPLORE || showResults }
    }
}

@Composable
fun TabBar(tabs: List<Tab>, selected: Tab, onSelect: (Tab) -> Unit) {
    NavigationBar(containerColor = MaterialTheme.colorScheme.surface) {
        tabs.forEach { t ->
            val on = t == selected
            NavigationBarItem(selected = on, onClick = { onSelect(t) }, label = { Text(t.label, style = MaterialTheme.typography.labelSmall, softWrap = false, overflow = TextOverflow.Visible) },
                icon = { AppIcon(t.icon, tint = if (on) MaterialTheme.colorScheme.onSecondaryContainer else MaterialTheme.colorScheme.onSurfaceVariant) })
        }
    }
}

/** Écrans ouverts par-dessus les onglets. */
private enum class Page { CHECK, INVESTIGATOR }

/** S'incrémente toutes les 2 s tant que l'écran est visible (états d'envoi, autorisations). */
@Composable
private fun visibleTicker(): Int {
    var tick by remember { mutableIntStateOf(0) }
    val owner = LocalLifecycleOwner.current
    LaunchedEffect(owner) {
        owner.lifecycle.repeatOnLifecycle(Lifecycle.State.RESUMED) {
            while (true) {
                tick++
                delay(2000)
            }
        }
    }
    return tick
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun App() {
    val ctx = LocalContext.current
    val prefs = remember { Prefs(ctx) }
    val storage = remember { Storage(ctx) }
    val tick = visibleTicker()
    val recording by LiveState.recording.collectAsState()
    var onboarded by remember { mutableStateOf(prefs.onboarded) }
    var tab by rememberSaveable { mutableStateOf(Tab.TODAY) }
    var page by rememberSaveable { mutableStateOf<Page?>(null) }
    var step by rememberSaveable { mutableStateOf(Step.WELCOME) }
    var error by rememberSaveable { mutableStateOf("") }
    var rev by remember { mutableIntStateOf(0) }
    val version = remember { ctx.packageManager.getPackageInfo(ctx.packageName, 0).versionName ?: "" }

    LaunchedEffect(Unit) { UploadQueue.resume(ctx) }

    val scan = rememberLauncherForActivityResult(ScanContract()) { r ->
        val text = r.contents
        if (text == null) {
            if (r.originalIntent?.hasExtra(Intents.Scan.MISSING_CAMERA_PERMISSION) == true)
                error = "L'appareil photo n'est pas autorisé. Autorisez-le dans les paramètres du téléphone, ou saisissez votre code à la main."
        } else try {
            val code = StudyCode.parse(text)
            code.apply(prefs)
            Reminder.schedule(ctx)
            error = ""
            rev++
            if (!onboarded) step = Step.CODE
        } catch (e: IllegalArgumentException) {
            error = e.message ?: "Ce code n'a pas pu être lu."
        }
    }
    val startScan = {
        scan.launch(ScanOptions().setDesiredBarcodeFormats(ScanOptions.QR_CODE).setBeepEnabled(false).setOrientationLocked(false)
            .setPrompt("Placez le code dans le cadre"))
    }
    val permission = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { rev++ }

    if (!onboarded) {
        BackHandler(step != Step.WELCOME) { step = Step.entries[step.ordinal - 1] }
        val state = remember(step, error, rev, tick) {
            OnboardingState(step, prefs.participant, Uploader.parseShare(prefs.dropUrl)?.base?.removePrefix("https://"), prefs.placement,
                DeviceCheck.ignoringBatteryOptimizations(ctx), DeviceCheck.notificationsEnabled(ctx), DeviceCheck.activityRecognitionGranted(ctx), error)
        }
        Scaffold(containerColor = MaterialTheme.colorScheme.background) { pad ->
            Box(Modifier.padding(pad)) {
                OnboardingContent(state, onScan = startScan,
                    onManual = { prefs.participant = it; error = ""; step = Step.CODE; rev++ }, onStep = { step = it }, onPlacement = { prefs.placement = it; rev++ },
                    onBattery = { DeviceCheck.requestIgnoreBatteryOptimizations(ctx) },
                    onNotifications = { if (Build.VERSION.SDK_INT >= 33) permission.launch(Manifest.permission.POST_NOTIFICATIONS) else Brand.startFirst(ctx, listOf(DeviceCheck.notificationSettings(ctx))) },
                    onActivity = { if (Build.VERSION.SDK_INT >= 29) permission.launch(Manifest.permission.ACTIVITY_RECOGNITION) },
                    onFinish = { check -> prefs.onboarded = true; onboarded = true; tab = if (check) Tab.SETTINGS else Tab.TODAY; page = if (check) Page.CHECK else null })
            }
        }
        return
    }

    if (error.isNotBlank()) AlertDialog(onDismissRequest = { error = "" }, confirmButton = { TextButton(onClick = { error = "" }) { Text("Compris") } },
        title = { Text("Code non lu") }, text = { Text(error) })
    BackHandler(page != null || tab != Tab.TODAY) { if (page != null) page = null else tab = Tab.TODAY }
    val tabs = remember(tick, rev) { Tab.shown(prefs.showResults) }
    if (tab !in tabs) tab = Tab.TODAY
    Scaffold(
        containerColor = MaterialTheme.colorScheme.background,
        topBar = {
            page?.let { p ->
                TopAppBar(title = { Text(if (p == Page.CHECK) "Fiabilité du téléphone" else "Espace investigateur", style = MaterialTheme.typography.titleLarge) },
                    navigationIcon = { IconButton(onClick = { page = null }, modifier = Modifier.semantics { contentDescription = "Retour" }) { AppIcon(R.drawable.ic_retour) } },
                    colors = TopAppBarDefaults.topAppBarColors(containerColor = MaterialTheme.colorScheme.background))
            }
        },
        bottomBar = { TabBar(tabs, tab) { tab = it; page = null } },
    ) { pad ->
        Box(Modifier.padding(pad).fillMaxSize()) {
            when {
                page == Page.CHECK -> CheckScreen(prefs, tick)
                page == Page.INVESTIGATOR -> InvestigatorScreen(prefs, storage.root.absolutePath, onScan = { if (!recording) startScan() }, rev = rev)
                tab == Tab.TODAY -> HomeScreen(prefs, storage, tick, onOpenDays = { tab = Tab.DAYS }, onOpenCheck = { page = Page.CHECK })
                tab == Tab.DAYS -> DaysScreen(prefs, storage, tick)
                tab == Tab.EXPLORE -> ExploreScreen(prefs, storage, tick)
                else -> SettingsScreen(prefs, version, tick, onCheck = { page = Page.CHECK }, onInvestigator = { page = Page.INVESTIGATOR })
            }
        }
    }
}
