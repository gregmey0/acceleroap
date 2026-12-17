package fr.lapec.actipochelab

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Shapes
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.NavigationBarItemDefaults
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.unit.sp
import androidx.compose.foundation.Image
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.draw.drawBehind
import androidx.compose.foundation.layout.width
import android.Manifest
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.hardware.Sensor
import android.hardware.SensorManager
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.Checkbox
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import androidx.core.content.FileProvider
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale
import kotlin.math.roundToInt

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent {
            MaterialTheme(
                colorScheme = lightColorScheme(
                    primary = Color(0xFF006B63),
                    onPrimary = Color.White,
                    primaryContainer = Color(0xFFBDF5E7),
                    secondary = Color(0xFF325483),
                    secondaryContainer = Color(0xFFC9F4E9),
                    background = Color(0xFFF4F5FB),
                    surface = Color.White,
                    surfaceVariant = Color(0xFFE2ECEF),
                    onSurface = Ink, onBackground = Ink,
                    onSurfaceVariant = Color(0xFF415967),
                ),
                shapes = Shapes(small = RoundedCornerShape(12.dp),
                    medium = RoundedCornerShape(18.dp), large = RoundedCornerShape(24.dp))
            ) { App() }
        }
    }
}

// ----------------------------------------------------------------------------- utilitaires
private val HHMM: DateTimeFormatter = DateTimeFormatter.ofPattern("HH:mm")
private val DDMM_HHMM: DateTimeFormatter = DateTimeFormatter.ofPattern("dd/MM 'à' HH:mm", Locale.FRENCH)

private fun dayHour(ms: Long): String = Instant.ofEpochMilli(ms).atZone(ZoneId.systemDefault()).format(DDMM_HHMM)

/** Recompose régulièrement l'écran pour suivre l'état des envois. */
@Composable
private fun ticker(periodMs: Long): Int {
    var tick by remember { mutableIntStateOf(0) }
    LaunchedEffect(periodMs) {
        while (true) {
            delay(periodMs)
            tick++
        }
    }
    return tick
}
private val DAY_FMT: DateTimeFormatter = DateTimeFormatter.ofPattern("EEEE d MMMM", Locale.FRENCH)

private fun hhmm(ms: Long): String =
    if (ms <= 0) "–" else Instant.ofEpochMilli(ms).atZone(ZoneId.systemDefault()).format(HHMM)

private fun formatDate(date: String): String = try {
    LocalDate.parse(date).format(DAY_FMT).replaceFirstChar { it.titlecase(Locale.FRENCH) }
} catch (e: Exception) {
    date
}

private fun mb(bytes: Long?): String =
    String.format(Locale.FRENCH, "%.1f Mo", (bytes ?: 0L) / 1_000_000.0)

private fun hoursMinutes(min: Int): String = if (min < 60) "$min min" else "${min / 60} h ${"%02d".format(min % 60)}"

private fun pct(v: Double): String = "${(v * 100).roundToInt()} %"

private fun minSec(s: Long): String = if (s < 60) "$s s" else "${s / 60} min ${"%02d".format(s % 60)} s"

private val Ink = Color(0xFF161B42)
private val Mint = Color(0xFF31F2C2)

private val Ember = Color(0xFFFF830F)

@Composable
private fun TabGlyph(index: Int, tint: Color) {
    Canvas(Modifier.size(24.dp)) {
        val u = size.width / 24
        val pen = Stroke(1.9f*u, cap = StrokeCap.Round)
        fun line(a:Int,b:Int,c:Int,d:Int) {
            drawLine(tint, Offset(a*u,b*u), Offset(c*u,d*u), pen.width, StrokeCap.Round)
        }
        when(index) {
            0 -> { line(3,10,12,3); line(12,3,21,10); line(5,9,5,20)
                line(19,9,19,20); line(5,20,19,20); line(12,15,12,19) }
            1 -> { drawRoundRect(tint, Offset(3*u,5*u),Size(18*u,16*u),CornerRadius(3*u),style=pen)
                line(8,3,8,7); line(16,3,16,7); line(4,10,20,10); line(8,15,11,15) }
            2 -> { line(12,4,12,15); line(7,9,12,4); line(12,4,17,9)
                line(4,15,4,20); line(4,20,20,20); line(20,20,20,15) }
            3 -> { line(2,13,6,13); line(6,13,10,4); line(10,4,14,20)
                line(14,20,18,11); line(18,11,22,11) }
            else -> { for (y in listOf(5,12,19)) {
                val x = if (y == 12) 15 else 9
                line(3,y,x-3,y); line(x+3,y,21,y)
                drawCircle(tint, 2.5f*u, Offset(x*u,y*u),style=pen)
            } }
        }
    }
}

@Composable
private fun SectionLabel(label: String) {
    Row(Modifier.fillMaxWidth().padding(top=8.dp, bottom=4.dp),
        verticalAlignment = Alignment.CenterVertically) {
        Box(Modifier.size(8.dp).background(Ember, RoundedCornerShape(4.dp)))
        Spacer(Modifier.width(10.dp))
        Text(label, color = Ink, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
    }
}

@Composable
private fun Banner(title: String, subtitle: String) {
    Column(Modifier.fillMaxWidth().background(
        Brush.horizontalGradient(listOf(Ink, Color(0xFF29316B))),
        RoundedCornerShape(24.dp)).drawBehind {
            for (i in 0..3) drawArc(Mint.copy(alpha=.10f),110f,120f,false,
                Offset(size.width-size.height*(.65f+i*.12f),size.height*(-.64f-i*.12f)),
                Size(size.height*(1.4f+i*.24f),size.height*(1.4f+i*.24f)),style=Stroke(1.5.dp.toPx()))
        }.padding(horizontal=20.dp, vertical=16.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Image(painterResource(R.drawable.lab_mark), null, Modifier.size(44.dp))
            Text("ActiPoche", color = Color.White, fontWeight = FontWeight.Bold, fontSize = 20.sp)
            Spacer(Modifier.width(6.dp))
            Text("LAB", color = Mint, letterSpacing = 1.sp, fontWeight = FontWeight.Bold, fontSize = 13.sp)
        }
        Spacer(Modifier.height(6.dp))
        Text(title, color = Color.White, fontWeight = FontWeight.Bold,
            style = MaterialTheme.typography.headlineSmall)
        Text(subtitle, color = Color(0xFFDCE0FF), style = MaterialTheme.typography.bodyMedium)
    }
}

@Composable
private fun StepRing(steps: Int, goal: Int) {
    val progress = (steps.toFloat() / goal).coerceIn(0f, 1f)
    Card(Modifier.fillMaxWidth(), colors = CardDefaults.cardColors(containerColor = Ink)) {
        Row(Modifier.fillMaxWidth().padding(20.dp), verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(20.dp)) {
            Box(Modifier.size(94.dp), contentAlignment = Alignment.Center) {
                Canvas(Modifier.size(80.dp)) {
                    val stroke = Stroke(width = 9.dp.toPx(), cap = StrokeCap.Round)
                    drawCircle(Color(0xFF434B82), style = stroke)
                    if (progress > 0) drawArc(Mint, -90f, 360f * progress, false, style = stroke)
                }
                Text("${(progress * 100).roundToInt()} %", color = Mint, fontWeight = FontWeight.Bold)
            }
            Column(Modifier.weight(1f)) {
                Text("PAS DU JOUR", color = Mint, letterSpacing = 1.sp,
                    style = MaterialTheme.typography.labelMedium)
                Text(String.format(Locale.FRANCE, "%,d", steps), color = Color.White,
                    fontWeight = FontWeight.Bold, style = MaterialTheme.typography.headlineMedium)
                Text(if (steps >= goal) "Objectif atteint · $goal pas" else "${goal-steps} pas avant l’objectif de $goal", color = Color.White, style = MaterialTheme.typography.bodySmall)
            }
        }
    }
}

private val OK_GREEN = Color(0xFF2E7D32)

// ----------------------------------------------------------------------------- application
@Composable
fun App() {
    val ctx = LocalContext.current
    val prefs = remember { Prefs(ctx) }
    val storage = remember { Storage(ctx) }
    val launcher = rememberLauncherForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) { }
    LaunchedEffect(Unit) {
        val wanted = buildList {
            if (Build.VERSION.SDK_INT >= 33) add(Manifest.permission.POST_NOTIFICATIONS)
            if (Build.VERSION.SDK_INT >= 29) add(Manifest.permission.ACTIVITY_RECOGNITION)
        }
        val missing = wanted.filter {
            ContextCompat.checkSelfPermission(ctx, it) != PackageManager.PERMISSION_GRANTED
        }
        if (missing.isNotEmpty()) launcher.launch(missing.toTypedArray())
    }
    var tab by remember { mutableIntStateOf(0) }
    val tabs = listOf("Accueil", "Jours", "Envoi", "Signal", "Réglages")
    Scaffold(
        bottomBar = {
            NavigationBar(containerColor = Color.White, tonalElevation = 0.dp) {
                tabs.forEachIndexed { i, label ->
                    NavigationBarItem(
                        selected = tab == i,
                        onClick = { tab = i },
                        colors = NavigationBarItemDefaults.colors(selectedIconColor = Ink, indicatorColor = Mint),
                        icon = { TabGlyph(i, if (tab == i) Ink else Color(0xFF596081)) },
                        label = { Text(label, fontWeight = if (tab == i) FontWeight.Bold else FontWeight.Normal, fontSize = 11.sp, maxLines = 1) },
                    )
                }
            }
        }
    ) { pad ->
        Box(Modifier.padding(pad).fillMaxSize()) {
            when (tab) {
                0 -> TodayScreen(prefs, storage) { tab = 3 }
                1 -> HistoryScreen(prefs, storage)
                2 -> ExportScreen(prefs, storage)
                3 -> ReliabilityScreen(prefs)
                else -> SettingsScreen(prefs, storage)
            }
        }
    }
}

// ----------------------------------------------------------------------------- aujourd'hui
@Composable
fun TodayScreen(prefs: Prefs, storage: Storage, onOpenReliability: () -> Unit) {
    val ctx = LocalContext.current
    val recording by LiveState.recording.collectAsState()
    val testRunning by LiveState.testMode.collectAsState()
    val hourCoverage by LiveState.lastHourCoverage.collectAsState()
    val relaunches by LiveState.sensorRelaunches.collectAsState()
    var askBattery by rememberSaveable { mutableStateOf(false) }
    var duration by rememberSaveable(recording, prefs.maxHours) { mutableStateOf(prefs.maxHours.toString()) }
    val sessionHours = SessionDuration.parse(duration)
    val since by LiveState.since.collectAsState()
    val until by LiveState.until.collectAsState()
    val liveToday by LiveState.today.collectAsState()
    val liveDate by LiveState.todayDate.collectAsState()
    val lastSample by LiveState.lastSampleMs.collectAsState()
    val error by LiveState.error.collectAsState()
    val today = LocalDate.now().toString()
    var stored by remember { mutableStateOf<List<MinuteRecord>>(emptyList()) }
    LaunchedEffect(recording, today) {
        stored = withContext(Dispatchers.IO) { storage.readEpochs(today) }
    }
    val records = if (recording && liveDate == today) liveToday else stored
    val s = remember(records) { DaySummary.from(today, records) }
    var askId by remember { mutableStateOf(false) }

    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Banner(formatDate(today), if (recording) "Mesure en cours" else if (prefs.showResults) "Votre journée en mouvement" else "Mode étude · résultats masqués")
        Card(Modifier.fillMaxWidth(), colors = CardDefaults.cardColors(containerColor = Color.White)) {
            Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                if (recording && testRunning) {
                    Text("Test de fiabilité en cours", fontWeight = FontWeight.Medium)
                    Text("Fin du test à ${hhmm(until)} : voir l'onglet Signal.",
                        style = MaterialTheme.typography.bodySmall)
                    OutlinedButton(onClick = { RecordingService.stop(ctx) }, modifier = Modifier.fillMaxWidth()) {
                        Text("Arrêter le test")
                    }
                } else if (recording) {
                    SectionLabel("Mesure active depuis ${hhmm(since)}")
                    Text("Arrêt automatique le ${Instant.ofEpochMilli(until).atZone(ZoneId.systemDefault()).format(DDMM_HHMM)}", style = MaterialTheme.typography.bodySmall)
                    val refresh = ticker(5000)
                    val now = remember(refresh, lastSample) { System.currentTimeMillis() }
                    val received = lastSample >= since && lastSample > 0L
                    val delaySeconds = ((now - if (received) lastSample else since) / 1000L).coerceAtLeast(0L)
                    val stale = delaySeconds >= 60L
                    val lowCoverage = hourCoverage >= 0 && hourCoverage < 0.95
                    Text(
                        when {
                            stale -> "Aucune mesure récente · vérification conseillée"
                            !received -> "En attente du capteur"
                            lowCoverage -> "Signal reçu · couverture partielle"
                            else -> "Signal reçu"
                        },
                        color = if (stale || lowCoverage) MaterialTheme.colorScheme.error
                            else MaterialTheme.colorScheme.onSurface,
                        fontWeight = FontWeight.Medium,
                    )
                    if (stale || lowCoverage) {
                        Text("Les données peuvent arriver par lots. Si le message persiste, vérifiez les réglages de batterie.",
                            style = MaterialTheme.typography.bodySmall)
                        TextButton(onClick = onOpenReliability) { Text("Contrôler la fiabilité") }
                    }
                    if (received) {
                        Text("Dernière mesure reçue à ${hhmm(lastSample)} · il y a ${minSec(delaySeconds)}",
                            style = MaterialTheme.typography.bodySmall)
                    }
                    if (hourCoverage >= 0) {
                        LinearProgressIndicator(
                            progress = { hourCoverage.toFloat().coerceIn(0f, 1f) },
                            modifier = Modifier.fillMaxWidth(),
                            color = if (lowCoverage) MaterialTheme.colorScheme.error else OK_GREEN,
                        )
                        Text("Mesures reçues sur la dernière heure : ${pct(hourCoverage)}",
                            style = MaterialTheme.typography.bodySmall,
                            color = if (hourCoverage >= 0.95) OK_GREEN else MaterialTheme.colorScheme.error)
                    }
                    if (relaunches > 0) {
                        Text("Capteur relancé automatiquement $relaunches fois",
                            style = MaterialTheme.typography.bodySmall)
                    }
                    OutlinedButton(onClick = { RecordingService.stop(ctx) }, modifier = Modifier.fillMaxWidth()) {
                        Text("Arrêter l'enregistrement")
                    }
                } else {
                    SectionLabel("Prêt pour une mesure")
                    val tick = ticker(5000)
                    val sent = remember(tick) { prefs.sentAt(today) }
                    val pending = remember(tick) { today in prefs.pendingDays }
                    if (prefs.dropUrl.isNotBlank()) {
                        Text(
                            when {
                                sent != null -> "Journée envoyée au laboratoire le ${dayHour(sent)} ✓"
                                pending -> "Envoi de la journée en attente (réseau)…"
                                else -> "Journée pas encore envoyée au laboratoire"
                            },
                            style = MaterialTheme.typography.bodySmall,
                        )
                    }
                    OutlinedTextField(
                        value = duration,
                        onValueChange = { v -> if (v.length <= 2 && v.all { it in '0'..'9' }) duration = v },
                        label = { Text("Durée de cette séance (h)") },
                        singleLine = true,
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
                        isError = sessionHours == null,
                        modifier = Modifier.fillMaxWidth()
                    )
                    if (sessionHours == null) {
                        Text("Saisissez un nombre entier de 1 à 24.", color = MaterialTheme.colorScheme.error)
                    } else {
                        val tick = ticker(10000)
                        val preview = remember(tick, sessionHours) {
                            SessionDuration.deadline(System.currentTimeMillis(), sessionHours)
                        }
                        Text("Fin prévue le ${Instant.ofEpochMilli(preview).atZone(ZoneId.systemDefault()).format(DDMM_HHMM)}",
                            fontWeight = FontWeight.SemiBold)
                    }
                    Text("Vous pouvez arrêter plus tôt. La prochaine séance proposera à nouveau ${prefs.maxHours} h.",
                        style = MaterialTheme.typography.bodySmall)
                    Button(
                        enabled = sessionHours != null,
                        onClick = {
                            when {
                                prefs.participant.isBlank() -> askId = true
                                !DeviceCheck.ignoringBatteryOptimizations(ctx) -> askBattery = true
                                else -> sessionHours?.let { RecordingService.start(ctx, it) }
                            }
                        },
                        modifier = Modifier.fillMaxWidth(),
                    ) { Text("Démarrer l'enregistrement") }
                }
            }
        }
        if (error.isNotBlank()) Text(error, color = MaterialTheme.colorScheme.error)
        if (!recording && !prefs.lastTestPassed) {
            Card(Modifier.fillMaxWidth(), colors = CardDefaults.cardColors(containerColor = Color.White)) {
                Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Text("Vérification du téléphone à faire", fontWeight = FontWeight.Medium,
                        color = MaterialTheme.colorScheme.error)
                    Text("Avant la première journée de mesure, faites les réglages et le test de " +
                        "l'onglet Signal (une seule fois).", style = MaterialTheme.typography.bodySmall)
                    TextButton(onClick = onOpenReliability) { Text("Ouvrir l'onglet Signal") }
                }
            }
        }

        if (prefs.showResults) {
            val goal = prefs.stepGoal.coerceAtLeast(1)
            StepRing(s.steps, goal)
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                StatCard("Minutes actives", hoursMinutes(s.activeMinutes), "marche rapide ou plus", Modifier.weight(1f))
                StatCard("Pauses actives", "${s.activeBreaks}", "fins de périodes immobiles", Modifier.weight(1f))
            }
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                StatCard("Téléphone immobile", hoursMinutes(s.stillMinutes), "téléphone posé compris", Modifier.weight(1f))
                StatCard("Plus longue immobilité", hoursMinutes(s.longestStill), "d'affilée", Modifier.weight(1f))
            }
            Card(Modifier.fillMaxWidth(), colors = CardDefaults.cardColors(containerColor = Color.White)) {
                Column(Modifier.padding(16.dp)) {
                    SectionLabel("Pas par heure")
                    HourlyChart(s.stepsByHour)
                }
            }
        } else {
            Text("Mode étude : les résultats ne sont pas affichés pendant la mesure.",
                style = MaterialTheme.typography.bodyMedium)
        }
        Text("Gardez le téléphone sur vous toute la journée, de préférence dans la poche avant " +
            "du pantalon. Posé sur une table, il ne mesure plus votre activité.",
            style = MaterialTheme.typography.bodySmall)
    }
    if (askBattery) {
        AlertDialog(
            onDismissRequest = { askBattery = false },
            confirmButton = {
                TextButton(onClick = {
                    askBattery = false
                    DeviceCheck.requestIgnoreBatteryOptimizations(ctx)
                }) { Text("Autoriser") }
            },
            dismissButton = {
                TextButton(onClick = {
                    askBattery = false
                    sessionHours?.let { RecordingService.start(ctx, it) }
                }) { Text("Démarrer quand même") }
            },
            title = { Text("Enregistrement fiable") },
            text = {
                Text("ActiPoche Lab doit pouvoir fonctionner en arrière-plan toute la journée. Touchez " +
                    "« Autoriser », puis « Autoriser » dans la fenêtre du téléphone, et relancez " +
                    "l'enregistrement.")
            },
        )
    }
    if (askId) {
        AlertDialog(
            onDismissRequest = { askId = false },
            confirmButton = { TextButton(onClick = { askId = false }) { Text("OK") } },
            title = { Text("Identifiant manquant") },
            text = { Text("Saisissez votre code d'anonymat (3 lettres + 3 chiffres) dans l'onglet Réglages avant de démarrer.") },
        )
    }
}

@Composable
fun StatCard(label: String, value: String, sub: String, modifier: Modifier = Modifier) {
    Card(modifier, colors = CardDefaults.cardColors(containerColor = Color.White)) {
        Column(Modifier.padding(12.dp)) {
            Text(label, style = MaterialTheme.typography.labelMedium)
            Text(value, color = MaterialTheme.colorScheme.primary, fontWeight = FontWeight.Bold, style = MaterialTheme.typography.titleLarge)
            Text(sub, style = MaterialTheme.typography.bodySmall)
        }
    }
}

@Composable
fun HourlyChart(steps: IntArray) {
    val withData = steps.indices.filter { steps[it] > 0 }
    var first = withData.minOrNull() ?: 8
    var last = withData.maxOrNull() ?: 18
    if (last - first < 9) {
        last = minOf(23, first + 9)
        first = maxOf(0, last - 9)
    }
    val hours = (first..last).toList()
    val maxV = hours.maxOf { steps[it] }.coerceAtLeast(1)
    val color = MaterialTheme.colorScheme.primary
    Column {
        Canvas(Modifier.fillMaxWidth().height(110.dp)) {
            val w = size.width / hours.size
            hours.forEachIndexed { i, h ->
                val bh = size.height * steps[h] / maxV.toFloat()
                if (bh > 0f) drawRoundRect(if (steps[h] == maxV) Ember else color, topLeft = Offset(i * w + w * 0.15f, size.height - bh), size = Size(w * 0.7f, bh), cornerRadius = CornerRadius(w * 0.18f))
            }
        }
        Row(Modifier.fillMaxWidth()) {
            Text("${first} h", style = MaterialTheme.typography.labelSmall)
            Spacer(Modifier.weight(1f))
            Text("${last} h", style = MaterialTheme.typography.labelSmall)
        }
    }
}

// ----------------------------------------------------------------------------- historique
@Composable
fun HistoryScreen(prefs: Prefs, storage: Storage) {
    var days by remember { mutableStateOf<List<DaySummary>>(emptyList()) }
    LaunchedEffect(Unit) {
        days = withContext(Dispatchers.IO) {
            storage.listDays().map { DaySummary.from(it, storage.readEpochs(it)) }
        }
    }
    LazyColumn(
        Modifier.fillMaxSize().padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        item { Banner("Mes journées", "${days.size} journée(s) sur ce téléphone") }
        if (days.isEmpty()) item { Text("Aucun jour enregistré pour l'instant.") }
        items(days) { d ->
            Card(Modifier.fillMaxWidth(), colors = CardDefaults.cardColors(containerColor = Color.White)) {
                Column(Modifier.padding(12.dp)) {
                    SectionLabel(formatDate(d.date))
                    Text("${hoursMinutes(d.minutesRecorded)} enregistrées",
                        style = MaterialTheme.typography.bodySmall)
                    if (prefs.showResults) {
                        LinearProgressIndicator(progress = { (d.steps / prefs.stepGoal.coerceAtLeast(1).toFloat()).coerceIn(0f,1f) }, modifier = Modifier.fillMaxWidth().padding(vertical=8.dp))
                        Text("${d.steps} pas · ${hoursMinutes(d.activeMinutes)} actives · " +
                            "plus longue immobilité ${hoursMinutes(d.longestStill)}")
                    }
                }
            }
        }
    }
}

// ----------------------------------------------------------------------------- export
@Composable
fun ExportScreen(prefs: Prefs, storage: Storage) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    val recording by LiveState.recording.collectAsState()
    var days by remember { mutableStateOf(listOf<String>()) }
    var sizes by remember { mutableStateOf(mapOf<String, Long>()) }
    var exported by remember { mutableStateOf(prefs.exportedDays) }
    var selected by remember { mutableStateOf(setOf<String>()) }
    var busy by remember { mutableStateOf(false) }
    var message by remember { mutableStateOf("") }
    var confirmDelete by remember { mutableStateOf(false) }

    fun reload() {
        scope.launch {
            val d = withContext(Dispatchers.IO) { storage.listDays() }
            sizes = withContext(Dispatchers.IO) { d.associateWith { storage.daySizeBytes(it) } }
            days = d
            selected = d.filter { it !in exported }.toSet()
        }
    }
    LaunchedEffect(Unit) { reload() }

    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Banner("Envoi des journées", "Suivre les transferts vers le laboratoire")
        SectionLabel("Code · ${prefs.participant.ifBlank { "non renseigné" }}")
        Text("Cochez les jours à envoyer. L'archive (.zip) peut être envoyée par courriel, " +
            "déposée sur un espace de stockage ou copiée sur un ordinateur.",
            style = MaterialTheme.typography.bodySmall)
        if (days.isEmpty()) Text("Aucune donnée enregistrée.")
        val tick = ticker(2000)
        val pending = remember(tick) { prefs.pendingDays }
        val uploadError = remember(tick) { prefs.lastUploadError }
        LaunchedEffect(tick) { exported = prefs.exportedDays }
        Text("${selected.size} sur ${days.size} sélectionné(s)", color = MaterialTheme.colorScheme.primary, fontWeight = FontWeight.Bold)
        days.forEach { d ->
            val sent = remember(tick, d) { prefs.sentAt(d) }
            val status = when {
                sent != null -> " · envoyé le ${dayHour(sent)}"
                d in pending -> " · en attente d'envoi"
                d in exported -> " · exporté"
                else -> ""
            }
            Row(Modifier.fillMaxWidth().background(if (d in selected) Color(0xFFD3F9EF) else Color.White, RoundedCornerShape(16.dp)).padding(4.dp), verticalAlignment = Alignment.CenterVertically) {
                Checkbox(
                    checked = d in selected,
                    onCheckedChange = { c -> selected = if (c) selected + d else selected - d },
                )
                Column { Text(formatDate(d),fontWeight=FontWeight.Bold); Text(mb(sizes[d])+status,style=MaterialTheme.typography.bodySmall) }
            }
        }
        val dropOk = Uploader.parseShare(prefs.dropUrl) != null
        Button(
            enabled = selected.isNotEmpty() && dropOk,
            onClick = {
                UploadQueue.enqueue(ctx, selected)
                message = "Envoi programmé : il partira dès que le réseau le permet."
            },
            modifier = Modifier.fillMaxWidth(),
        ) { Text("Envoyer au laboratoire") }
        if (!dropOk) {
            Text("Envoi au laboratoire : renseignez le lien de dépôt dans Réglages.",
                style = MaterialTheme.typography.bodySmall)
        }
        if (uploadError.isNotBlank()) {
            Text("Dernier problème d'envoi : $uploadError", color = MaterialTheme.colorScheme.error,
                style = MaterialTheme.typography.bodySmall)
        }
        OutlinedButton(
            enabled = selected.isNotEmpty() && !busy,
            onClick = {
                busy = true
                message = "Préparation de l'archive…"
                scope.launch {
                    try {
                        val sm = ctx.getSystemService(Context.SENSOR_SERVICE) as SensorManager
                        val sensor = sm.getDefaultSensor(Sensor.TYPE_ACCELEROMETER)
                        val chosen = selected.toList()
                        val file = withContext(Dispatchers.IO) { storage.export(prefs, chosen, sensor) }
                        val uri = FileProvider.getUriForFile(ctx, ctx.packageName + ".fileprovider", file)
                        val send = Intent(Intent.ACTION_SEND).apply {
                            type = "application/zip"
                            putExtra(Intent.EXTRA_STREAM, uri)
                            putExtra(Intent.EXTRA_SUBJECT, file.name)
                            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                        }
                        ctx.startActivity(Intent.createChooser(send, "Envoyer les données"))
                        prefs.exportedDays = prefs.exportedDays + chosen
                        exported = prefs.exportedDays
                        message = "Archive prête : ${file.name} (${mb(file.length())})"
                    } catch (e: Exception) {
                        message = "Erreur pendant l'export : ${e.message}"
                    } finally {
                        busy = false
                    }
                }
            },
            modifier = Modifier.fillMaxWidth(),
        ) { Text("Partager une archive (courriel, Drive, ordinateur…)") }
        if (message.isNotBlank()) Text(message, style = MaterialTheme.typography.bodySmall)
        HorizontalDivider()
        OutlinedButton(
            enabled = !recording && days.any { it in exported },
            onClick = { confirmDelete = true },
            modifier = Modifier.fillMaxWidth(),
        ) { Text("Effacer du téléphone les jours déjà exportés") }
    }
    if (confirmDelete) {
        AlertDialog(
            onDismissRequest = { confirmDelete = false },
            confirmButton = {
                TextButton(onClick = {
                    val today = LocalDate.now().toString()
                    val toDelete = days.filter { it in exported && it != today }
                    confirmDelete = false
                    scope.launch {
                        withContext(Dispatchers.IO) { storage.deleteDays(toDelete) }
                        reload()
                    }
                }) { Text("Effacer") }
            },
            dismissButton = { TextButton(onClick = { confirmDelete = false }) { Text("Annuler") } },
            title = { Text("Effacer les données exportées ?") },
            text = {
                Text("Les fichiers des jours déjà exportés (sauf aujourd'hui) seront effacés du " +
                    "téléphone. Vérifiez d'abord que l'archive a bien été reçue : l'effacement est définitif.")
            },
        )
    }
}

// ----------------------------------------------------------------------------- réglages
@Composable
fun SettingsScreen(prefs: Prefs, storage: Storage) {
    val ctx = LocalContext.current
    val recording by LiveState.recording.collectAsState()
    val sensorInfo by LiveState.sensorInfo.collectAsState()
    var participant by remember { mutableStateOf(prefs.participant) }
    var placement by remember { mutableStateOf(prefs.placement) }
    var goal by remember { mutableStateOf(prefs.stepGoal.toString()) }
    var maxH by remember { mutableStateOf(prefs.maxHours.toString()) }
    var show by remember { mutableStateOf(prefs.showResults) }
    var reminder by remember { mutableStateOf(prefs.reminderEnabled) }
    var reminderTime by remember {
        mutableStateOf("%02d:%02d".format(prefs.reminderHour, prefs.reminderMinute))
    }
    var weekdays by remember { mutableStateOf(prefs.reminderWeekdaysOnly) }
    var dropUrl by remember { mutableStateOf(prefs.dropUrl) }
    var dropPassword by remember { mutableStateOf(prefs.dropPassword) }
    var autoUpload by remember { mutableStateOf(prefs.autoUpload) }
    var wifiOnly by remember { mutableStateOf(prefs.wifiOnly) }
    var testing by remember { mutableStateOf(false) }
    var testMessage by remember { mutableStateOf("") }
    val scope = rememberCoroutineScope()

    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Banner("Réglages", "Profil de mesure et dépôt du laboratoire")
        SectionLabel("Participant et appareil")
        OutlinedTextField(
            value = participant,
            onValueChange = {
                participant = it.uppercase().filter { c -> !c.isWhitespace() }
                prefs.participant = participant
            },
            label = { Text("Code d'anonymat (3 lettres + 3 chiffres)") },
            placeholder = { Text("ABC123") },
            isError = participant.isNotBlank() && !Regex("^[A-Z]{3}[0-9]{3}$").matches(participant),
            supportingText = {
                if (participant.isNotBlank() && !Regex("^[A-Z]{3}[0-9]{3}$").matches(participant)) {
                    Text("Format attendu : 3 lettres puis 3 chiffres, comme dans la fiche des participants.")
                }
            },
            singleLine = true,
            enabled = !recording,
            modifier = Modifier.fillMaxWidth(),
        )
        Text("Où portez-vous le téléphone la plupart du temps ?", fontWeight = FontWeight.Medium)
        Prefs.PLACEMENTS.forEach { (key, label) ->
            Row(
                Modifier.fillMaxWidth().clickable { placement = key; prefs.placement = key },
                verticalAlignment = Alignment.CenterVertically,
            ) {
                RadioButton(selected = placement == key, onClick = { placement = key; prefs.placement = key })
                Text(label)
            }
        }
        OutlinedTextField(
            value = goal,
            onValueChange = { v ->
                goal = v.filter { it.isDigit() }.take(6)
                goal.toIntOrNull()?.let { prefs.stepGoal = it }
            },
            label = { Text("Objectif de pas affiché") },
            singleLine = true,
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
            modifier = Modifier.fillMaxWidth(),
        )
        OutlinedTextField(
            value = maxH,
            onValueChange = { v ->
                maxH = v.filter { it.isDigit() }.take(2)
                SessionDuration.parse(maxH)?.let { prefs.maxHours = it }
            },
            label = { Text("Durée par défaut (1 à 24 h)") },
            isError = SessionDuration.parse(maxH) == null,
            singleLine = true,
            enabled = !recording,
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
            modifier = Modifier.fillMaxWidth(),
        )
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("Afficher les résultats au participant", Modifier.weight(1f))
            Switch(checked = show, onCheckedChange = { show = it; prefs.showResults = it })
        }
        Text("Désactivez pour une mesure « à l'aveugle » (mode étude).",
            style = MaterialTheme.typography.bodySmall)
        HorizontalDivider()
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("Rappel quotidien pour démarrer", Modifier.weight(1f))
            Switch(checked = reminder, onCheckedChange = {
                reminder = it; prefs.reminderEnabled = it; Reminder.schedule(ctx)
            })
        }
        OutlinedTextField(
            value = reminderTime,
            onValueChange = { v ->
                reminderTime = v.take(5)
                val parts = reminderTime.split(":")
                val h = parts.getOrNull(0)?.toIntOrNull()
                val m = parts.getOrNull(1)?.toIntOrNull()
                if (h != null && m != null && h in 0..23 && m in 0..59) {
                    prefs.reminderHour = h; prefs.reminderMinute = m; Reminder.schedule(ctx)
                }
            },
            label = { Text("Heure du rappel (HH:MM)") },
            singleLine = true,
            enabled = reminder,
            modifier = Modifier.fillMaxWidth(),
        )
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("Seulement du lundi au vendredi", Modifier.weight(1f))
            Switch(checked = weekdays, onCheckedChange = { weekdays = it; prefs.reminderWeekdaysOnly = it })
        }
        HorizontalDivider()
        SectionLabel("Envoi au laboratoire")
        OutlinedTextField(
            value = dropUrl,
            onValueChange = { dropUrl = it; prefs.dropUrl = it },
            label = { Text("Lien de dépôt Nextcloud (https://…/s/…)") },
            singleLine = true,
            isError = dropUrl.isNotBlank() && Uploader.parseShare(dropUrl) == null,
            modifier = Modifier.fillMaxWidth(),
        )
        OutlinedTextField(
            value = dropPassword,
            onValueChange = { dropPassword = it; prefs.dropPassword = it },
            label = { Text("Mot de passe du lien (si besoin)") },
            singleLine = true,
            visualTransformation = PasswordVisualTransformation(),
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password),
            modifier = Modifier.fillMaxWidth(),
        )
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("Envoyer chaque journée automatiquement à la fin de l'enregistrement", Modifier.weight(1f))
            Switch(checked = autoUpload, onCheckedChange = { autoUpload = it; prefs.autoUpload = it })
        }
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("Seulement en Wi-Fi", Modifier.weight(1f))
            Switch(checked = wifiOnly, onCheckedChange = { wifiOnly = it; prefs.wifiOnly = it })
        }
        OutlinedButton(
            enabled = !testing && dropUrl.isNotBlank(),
            onClick = {
                testing = true
                testMessage = "Test en cours…"
                scope.launch {
                    val r = withContext(Dispatchers.IO) { Uploader.test(ctx, prefs) }
                    testMessage = when (r) {
                        is UploadOutcome.Ok -> "Connexion réussie : un petit fichier de test a été déposé."
                        is UploadOutcome.Fatal -> "Échec : ${r.message}"
                        is UploadOutcome.Transient -> "Échec : ${r.message}"
                    }
                    testing = false
                }
            },
            modifier = Modifier.fillMaxWidth(),
        ) { Text("Tester l'envoi") }
        if (testMessage.isNotBlank()) Text(testMessage, style = MaterialTheme.typography.bodySmall)
        Text("Chaque journée est envoyée sous la forme d'une archive dans le dossier de dépôt du " +
            "laboratoire. Le participant ne voit pas le contenu de ce dossier.",
            style = MaterialTheme.typography.bodySmall)
        HorizontalDivider()
        OutlinedButton(
            onClick = {
                DeviceCheck.requestIgnoreBatteryOptimizations(ctx)
            },
            modifier = Modifier.fillMaxWidth(),
        ) { Text("Autoriser l'enregistrement en arrière-plan") }
        Text("Les autres réglages propres à la marque du téléphone, et le test de fiabilité, sont " +
            "dans l'onglet Signal.", style = MaterialTheme.typography.bodySmall)
        val info = sensorInfo.ifBlank {
            val sm = ctx.getSystemService(Context.SENSOR_SERVICE) as SensorManager
            val acc = sm.getDefaultSensor(Sensor.TYPE_ACCELEROMETER, true)
                ?: sm.getDefaultSensor(Sensor.TYPE_ACCELEROMETER)
            if (acc == null) "aucun accéléromètre" else
                "${acc.name} (${acc.vendor}) · réveil : ${if (acc.isWakeUpSensor) "oui" else "non"}"
        }
        Text("Capteur : $info", style = MaterialTheme.typography.bodySmall)
        Text("Dossier des données : ${storage.root.absolutePath}", style = MaterialTheme.typography.bodySmall)
    }
}

// ----------------------------------------------------------------------------- fiabilité
@Composable
private fun CheckRow(ok: Boolean, label: String, actionLabel: String? = null, action: () -> Unit = {}) {
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        Text(if (ok) "✓" else "✗", color = if (ok) OK_GREEN else MaterialTheme.colorScheme.error,
            fontWeight = FontWeight.Bold, modifier = Modifier.padding(end = 8.dp))
        Text(label, Modifier.weight(1f))
        if (!ok && actionLabel != null) TextButton(onClick = action) { Text(actionLabel) }
    }
}

@Composable
fun ReliabilityScreen(prefs: Prefs) {
    val ctx = LocalContext.current
    val recording by LiveState.recording.collectAsState()
    val testRunning by LiveState.testMode.collectAsState()
    val until by LiveState.until.collectAsState()
    val coverage by LiveState.lastHourCoverage.collectAsState()
    val testFinished by LiveState.testFinished.collectAsState()
    val tick = ticker(2000)
    val battery = remember(tick) { DeviceCheck.ignoringBatteryOptimizations(ctx) }
    val saver = remember(tick) { DeviceCheck.powerSaveMode(ctx) }
    val restricted = remember(tick) { DeviceCheck.backgroundRestricted(ctx) }
    val notif = remember(tick) { DeviceCheck.notificationsEnabled(ctx) }
    val steps = remember { Brand.steps() }
    var done by remember { mutableStateOf(prefs.setupDone) }
    var message by remember { mutableStateOf("") }
    val lastEnd = remember(tick, testFinished) { prefs.lastTestEndMs }

    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Banner("Qualité du signal", "Préparer le téléphone avant la mesure")
        Text("À faire une fois, à l'installation : les contrôles automatiques, les réglages de la " +
            "marque, puis un test de 30 minutes.", style = MaterialTheme.typography.bodySmall)

        Card(Modifier.fillMaxWidth(), colors = CardDefaults.cardColors(containerColor = Color.White)) {
            Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                SectionLabel("1. Contrôles automatiques")
                CheckRow(battery, "Optimisation de la batterie retirée", "Autoriser") {
                    DeviceCheck.requestIgnoreBatteryOptimizations(ctx)
                }
                CheckRow(!saver, "Mode économie d'énergie désactivé", "Ouvrir") {
                    Brand.startFirst(ctx, listOf(Intent(Settings.ACTION_BATTERY_SAVER_SETTINGS),
                        Intent(Intent.ACTION_POWER_USAGE_SUMMARY)))
                }
                if (restricted != null) {
                    CheckRow(!restricted, "Activité en arrière-plan non restreinte", "Ouvrir") {
                        Brand.startFirst(ctx, listOf(DeviceCheck.appDetails(ctx)))
                    }
                }
                CheckRow(notif, "Notifications autorisées", "Ouvrir") {
                    Brand.startFirst(ctx, listOf(DeviceCheck.notificationSettings(ctx), DeviceCheck.appDetails(ctx)))
                }
            }
        }

        Card(Modifier.fillMaxWidth(), colors = CardDefaults.cardColors(containerColor = Color.White)) {
            Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                SectionLabel("2. Réglages propres à ${Brand.label()}")
                Text("Le téléphone ne permet pas à l'appli de vérifier ces réglages : faites-les, puis " +
                    "cochez-les. Si un menu n'existe pas, cherchez le mot indiqué dans les Paramètres.",
                    style = MaterialTheme.typography.bodySmall)
                steps.forEach { s ->
                    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.Top) {
                        Checkbox(checked = s.id in done, onCheckedChange = { c ->
                            done = if (c) done + s.id else done - s.id
                            prefs.setupDone = done
                        })
                        Column(Modifier.weight(1f).padding(top = 12.dp)) {
                            Text(s.title, fontWeight = FontWeight.Medium)
                            Text(s.detail, style = MaterialTheme.typography.bodySmall)
                            val screens = s.screens(ctx)
                            if (screens.isNotEmpty()) {
                                TextButton(onClick = {
                                    if (!Brand.startFirst(ctx, screens)) {
                                        message = "Cet écran n'existe pas sur ce téléphone : cherchez le " +
                                            "réglage dans les Paramètres."
                                    }
                                }) { Text("Ouvrir ce réglage") }
                            }
                        }
                    }
                }
                if (message.isNotBlank()) Text(message, style = MaterialTheme.typography.bodySmall)
            }
        }

        Card(Modifier.fillMaxWidth(), colors = CardDefaults.cardColors(containerColor = Color.White)) {
            Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                SectionLabel("3. Test de fiabilité")
                when {
                    recording && testRunning -> {
                        Text("Test en cours jusqu'à ${hhmm(until)}. Laissez le téléphone en poche, écran " +
                            "éteint, sans y toucher ; le résultat s'affichera ici.")
                        if (coverage >= 0) {
                            Text("Mesures reçues jusqu'ici : ${pct(coverage)}",
                                style = MaterialTheme.typography.bodySmall)
                        }
                        OutlinedButton(onClick = { RecordingService.stop(ctx) }, modifier = Modifier.fillMaxWidth()) {
                            Text("Arrêter le test")
                        }
                    }
                    recording -> Text("Un enregistrement est en cours : arrêtez-le avant de lancer un test.")
                    else -> {
                        Text("Mettez le téléphone dans une poche, écran éteint, et restez assis sans y " +
                            "toucher : c'est la situation où les téléphones coupent le plus. Aucune donnée " +
                            "n'est enregistrée pendant le test.", style = MaterialTheme.typography.bodySmall)
                        Button(onClick = { RecordingService.startTest(ctx, 30) }, modifier = Modifier.fillMaxWidth()) {
                            Text("Lancer le test (30 min)")
                        }
                        OutlinedButton(onClick = { RecordingService.startTest(ctx, 10) }, modifier = Modifier.fillMaxWidth()) {
                            Text("Test rapide (10 min)")
                        }
                    }
                }
                if (lastEnd > 0) {
                    val ok = prefs.lastTestPassed
                    HorizontalDivider()
                    Text((if (ok) "✓ Test réussi" else "✗ Test échoué") + " le ${dayHour(lastEnd)}",
                        color = if (ok) OK_GREEN else MaterialTheme.colorScheme.error,
                        fontWeight = FontWeight.Bold)
                    Text("Mesures reçues pendant ${pct(prefs.lastTestCoverage.toDouble())} du temps " +
                        "(${prefs.lastTestMinutes} min) · temps sans mesure : ${minSec(prefs.lastTestLostS)} · " +
                        "plus longue interruption : ${minSec(prefs.lastTestMaxGapS)}" +
                        (if (prefs.lastTestRestarts > 0) " · appli fermée par le téléphone " +
                            "${prefs.lastTestRestarts} fois" else ""),
                        style = MaterialTheme.typography.bodySmall)
                    if (!ok) {
                        Text("Reprenez les réglages 1 et 2, redémarrez le téléphone, puis refaites le test. " +
                            "Après deux échecs, ce téléphone n'est pas fiable pour l'étude.",
                            style = MaterialTheme.typography.bodySmall)
                    }
                }
            }
        }
        Text("Téléphone : ${Build.MANUFACTURER} ${Build.MODEL} · Android ${Build.VERSION.RELEASE}. " +
            "Ces réglages et le résultat du test sont joints à chaque journée envoyée.",
            style = MaterialTheme.typography.bodySmall)
    }
}
