package fr.lapec.acceleroap.ui

import android.content.Intent
import android.os.Build
import android.provider.Settings
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Checkbox
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import fr.lapec.acceleroap.Brand
import fr.lapec.acceleroap.BrandStep
import fr.lapec.acceleroap.DeviceCheck
import fr.lapec.acceleroap.LiveState
import fr.lapec.acceleroap.Prefs
import fr.lapec.acceleroap.RecordingService

data class TestResult(val endMs: Long, val passed: Boolean, val coverage: Double, val minutes: Int, val lostS: Long, val maxGapS: Long, val restarts: Int)

data class CheckState(
    val battery: Boolean, val noSaver: Boolean, val notRestricted: Boolean, val notifications: Boolean,
    val brand: String, val steps: List<BrandStep>, val done: Set<String>,
    val recording: Boolean = false, val testRunning: Boolean = false, val untilMs: Long = 0, val coverage: Double = -1.0,
    val last: TestResult? = null, val phone: String = "", val message: String = "",
)

@Composable
fun CheckContent(
    s: CheckState, onBattery: () -> Unit, onSaver: () -> Unit, onRestricted: () -> Unit, onNotifications: () -> Unit,
    onStep: (BrandStep) -> Unit, onDone: (String, Boolean) -> Unit, onTest: (Int) -> Unit, onStopTest: () -> Unit,
) {
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(horizontal = 18.dp, vertical = 12.dp), verticalArrangement = Arrangement.spacedBy(14.dp)) {
        Text("Certains téléphones coupent les applis écran éteint pour économiser la batterie. Ces trois étapes, à faire une seule fois, l'évitent.")
        s.last?.takeIf { !(s.recording && s.testRunning) }?.let { r ->
            if (r.passed) Notice(Tone.OK, "Téléphone vérifié", "Test réussi le ${dayHourOf(r.endMs)} : ${percent(r.coverage)} du temps mesuré.")
            else Notice(Tone.BAD, "Dernier test échoué", "Le ${dayHourOf(r.endMs)}, ${percent(r.coverage)} du temps mesuré, ${minSec(r.lostS)} perdues" +
                (if (r.restarts > 0) ", appli fermée ${plural(r.restarts, "fois", "fois")} par le téléphone" else "") +
                ". Reprenez les étapes 1 et 2, redémarrez le téléphone, puis refaites le test. Après deux échecs, prévenez la personne qui suit l'étude.")
        }
        Panel {
            PanelTitle("1. Autorisations")
            CheckItem(s.battery, "Fonctionner écran éteint", null, "Autoriser", onBattery)
            CheckItem(s.notifications, "Afficher les notifications", "Montre que la mesure est en cours", "Ouvrir", onNotifications)
            CheckItem(s.noSaver, "Économie d'énergie désactivée", null, "Ouvrir", onSaver)
            CheckItem(s.notRestricted, "Activité en arrière-plan permise", null, "Ouvrir", onRestricted)
        }
        Panel {
            PanelTitle("2. Réglages ${s.brand}")
            Muted("L'appli ne peut pas les vérifier elle-même : faites-les, puis cochez-les.")
            s.steps.forEach { st ->
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.Top) {
                    Checkbox(st.id in s.done, onCheckedChange = { onDone(st.id, it) })
                    Column(Modifier.weight(1f).padding(top = 12.dp, start = 4.dp)) {
                        Text(st.title, style = MaterialTheme.typography.titleSmall)
                        Muted(st.detail)
                        TextButton(onClick = { onStep(st) }, contentPadding = androidx.compose.foundation.layout.PaddingValues(0.dp)) { Text("Ouvrir ce réglage") }
                    }
                }
            }
            if (s.message.isNotBlank()) Notice(Tone.INFO, s.message)
        }
        Panel {
            PanelTitle("3. Test de fiabilité")
            when {
                s.recording && s.testRunning -> {
                    Text("Test en cours jusqu'à ${hourOf(s.untilMs)}. Laissez le téléphone en poche, écran éteint. Le résultat s'affichera ici.")
                    if (s.coverage >= 0) Muted("Mesures reçues jusqu'ici : ${percent(s.coverage)}")
                    SideButton("Arrêter le test", onStopTest)
                }
                s.recording -> Text("Une mesure est en cours. Terminez-la avant de lancer un test.")
                else -> {
                    Text("Lancez le test, éteignez l'écran, mettez le téléphone en poche et restez assis sans y toucher. Rien n'est enregistré.")
                    MainButton("Lancer le test de 30 minutes", { onTest(30) })
                    TextButton(onClick = { onTest(10) }) { Text("Test rapide de 10 minutes") }
                }
            }
        }
        Muted("${s.phone}. Ces réglages et le résultat du test sont joints à chaque journée envoyée.")
    }
}

@Composable
fun CheckScreen(prefs: Prefs, tick: Int) {
    val ctx = LocalContext.current
    val recording by LiveState.recording.collectAsState()
    val test by LiveState.testMode.collectAsState()
    val until by LiveState.until.collectAsState()
    val coverage by LiveState.lastHourCoverage.collectAsState()
    val finished by LiveState.testFinished.collectAsState()
    var done by remember { mutableStateOf(prefs.setupDone) }
    var message by remember { mutableStateOf("") }
    val steps = remember { Brand.steps() }
    val state = remember(tick, recording, test, until, coverage, finished, done, message) {
        CheckState(
            battery = DeviceCheck.ignoringBatteryOptimizations(ctx), noSaver = !DeviceCheck.powerSaveMode(ctx),
            notRestricted = DeviceCheck.backgroundRestricted(ctx) != true, notifications = DeviceCheck.notificationsEnabled(ctx),
            brand = Brand.label(), steps = steps, done = done, recording = recording, testRunning = test, untilMs = until, coverage = coverage,
            last = if (prefs.lastTestEndMs > 0) TestResult(prefs.lastTestEndMs, prefs.lastTestPassed, prefs.lastTestCoverage.toDouble(), prefs.lastTestMinutes, prefs.lastTestLostS, prefs.lastTestMaxGapS, prefs.lastTestRestarts) else null,
            phone = "${Build.MANUFACTURER} ${Build.MODEL}, Android ${Build.VERSION.RELEASE}", message = message)
    }
    CheckContent(state,
        onBattery = { DeviceCheck.requestIgnoreBatteryOptimizations(ctx) },
        onSaver = { Brand.startFirst(ctx, listOf(Intent(Settings.ACTION_BATTERY_SAVER_SETTINGS), Intent(Intent.ACTION_POWER_USAGE_SUMMARY))) },
        onRestricted = { Brand.startFirst(ctx, listOf(DeviceCheck.appDetails(ctx))) },
        onNotifications = { Brand.startFirst(ctx, listOf(DeviceCheck.notificationSettings(ctx), DeviceCheck.appDetails(ctx))) },
        onStep = { st ->
            val screens = st.screens(ctx)
            message = if (screens.isNotEmpty() && Brand.startFirst(ctx, screens)) "" else "Pas de raccourci pour ce réglage : suivez le chemin indiqué."
        },
        onDone = { id, on -> done = if (on) done + id else done - id; prefs.setupDone = done },
        onTest = { RecordingService.startTest(ctx, it) }, onStopTest = { RecordingService.stop(ctx) })
}
