package fr.lapec.acceleroap.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import fr.lapec.acceleroap.DayStatus
import fr.lapec.acceleroap.DayStrip
import fr.lapec.acceleroap.DaySummary
import fr.lapec.acceleroap.DeviceCheck
import fr.lapec.acceleroap.LiveState
import fr.lapec.acceleroap.MinuteRecord
import fr.lapec.acceleroap.Prefs
import fr.lapec.acceleroap.RecordingService
import fr.lapec.acceleroap.Segment
import fr.lapec.acceleroap.Storage
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId

/** Tout ce que l'écran d'accueil affiche (sans dépendance au téléphone : testable en image). */
data class HomeState(
    val date: String,
    val recording: Boolean = false,
    val testRunning: Boolean = false,
    val sinceMs: Long = 0,
    val untilMs: Long = 0,
    /** Part de la dernière heure couverte par des mesures, négatif si inconnue. */
    val coverage: Double = -1.0,
    val segments: List<Segment> = emptyList(),
    val summary: DaySummary? = null,
    val status: DayStatus = DayStatus.LOCAL,
    val statusDetail: String? = null,
    val uploadError: String = "",
    val canUpload: Boolean = false,
    val showResults: Boolean = true,
    val stepGoal: Int = 7500,
    val maxHours: Int = 11,
    val phoneChecked: Boolean = true,
    val olderToSend: Int = 0,
    val error: String = "",
)

private fun minuteOfDay(ms: Long): Int = Instant.ofEpochMilli(ms).atZone(ZoneId.systemDefault()).let { it.hour * 60 + it.minute }

@Composable
fun HomeContent(s: HomeState, onStart: () -> Unit, onStop: () -> Unit, onOpenDays: () -> Unit, onOpenCheck: () -> Unit) {
    val hasData = s.segments.isNotEmpty()
    val sameDayEnd = s.untilMs > 0 && Instant.ofEpochMilli(s.untilMs).atZone(ZoneId.systemDefault()).toLocalDate().toString() == s.date
    val (from, to) = ribbonRange(s.segments, if (s.recording && s.sinceMs > 0) minuteOfDay(s.sinceMs) else null,
        if (s.recording && !s.testRunning && sameDayEnd) minuteOfDay(s.untilMs) else null)

    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(horizontal = 18.dp, vertical = 12.dp), verticalArrangement = Arrangement.spacedBy(14.dp)) {
        ScreenTitle(dayName(s.date))
        if (s.error.isNotBlank()) Notice(Tone.BAD, "La mesure n'a pas démarré", s.error)

        Panel {
            when {
                s.recording && s.testRunning -> {
                    Text("Test de fiabilité en cours", style = MaterialTheme.typography.headlineSmall)
                    Text("Laissez le téléphone en poche, écran éteint, jusqu'à ${hourOf(s.untilMs)}.")
                    SideButton("Voir le test", onOpenCheck)
                }
                s.recording -> {
                    Text("Votre journée est mesurée", style = MaterialTheme.typography.headlineSmall)
                    Text("Depuis ${hourOf(s.sinceMs)}. Arrêt automatique à ${hourOf(s.untilMs)}.")
                    DayRibbon(s.segments, from, to, blind = !s.showResults)
                    if (s.coverage in 0.0..0.949) Notice(Tone.WARN, "Des mesures manquent",
                        "Seulement ${percent(s.coverage)} de la dernière heure a été enregistrée. Le téléphone met sans doute l'appli en veille.",
                        "Vérifier le téléphone", onOpenCheck)
                    else Muted("Vous pouvez éteindre l'écran et utiliser votre téléphone normalement.")
                    SideButton("Terminer la mesure", onStop)
                }
                hasData -> {
                    Text("Mesure terminée", style = MaterialTheme.typography.headlineSmall)
                    DayRibbon(s.segments, from, to, blind = !s.showResults)
                    Text("${duration(s.summary?.minutesRecorded ?: s.segments.sumOf { it.minutes })} enregistrées aujourd'hui.")
                    if (s.canUpload || s.status.erasable) StatusLine(s.status, s.statusDetail)
                    if (s.status == DayStatus.REFUSED) Muted("Motif : ${s.uploadError}. Signalez-le à la personne qui suit l'étude ; vos données restent sur le téléphone.")
                    SideButton("Reprendre la mesure", onStart)
                }
                else -> {
                    Text("Prêt pour votre journée", style = MaterialTheme.typography.headlineSmall)
                    Text("Touchez le bouton en arrivant au travail, puis gardez le téléphone sur vous. La mesure s'arrête seule après ${s.maxHours} h.")
                    MainButton("Démarrer la mesure", onStart)
                }
            }
        }

        if (!s.recording && !s.phoneChecked) Notice(Tone.WARN, "Téléphone à vérifier",
            "Certains téléphones coupent les mesures écran éteint. Un test de 30 minutes suffit à s'en assurer, une seule fois.", "Vérifier maintenant", onOpenCheck)
        if (s.olderToSend > 0) Notice(Tone.INFO, plural(s.olderToSend, "journée précédente pas encore envoyée", "journées précédentes pas encore envoyées"), null, "Voir mes journées", onOpenDays)

        if (s.showResults && hasData && s.summary != null) {
            Panel {
                PanelTitle("Vos pas")
                Text(number(s.summary.steps), style = MaterialTheme.typography.displaySmall)
                LinearProgressIndicator(progress = { (s.summary.steps / s.stepGoal.coerceAtLeast(1).toFloat()).coerceIn(0f, 1f) }, modifier = Modifier.fillMaxWidth(),
                    trackColor = LocalDataColors.current.track, drawStopIndicator = {})
                Muted("Repère : ${number(s.stepGoal)} pas")
                HourlySteps(s.summary.stepsByHour)
            }
            Panel {
                PanelTitle("Vos mouvements")
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    Figure("Marche soutenue", duration(s.summary.activeMinutes), Modifier.weight(1f))
                    Figure("Pauses actives", number(s.summary.activeBreaks), Modifier.weight(1f))
                }
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    Figure("Sans bouger", duration(s.summary.stillMinutes), Modifier.weight(1f))
                    Figure("Plus longue immobilité", duration(s.summary.longestStill), Modifier.weight(1f))
                }
                RibbonLegend()
                Muted("Valeurs indicatives. Le téléphone posé sur un meuble compte ici comme « sans bouger » ; l'onglet Explorer le met à part.")
            }
        }
        if (!s.showResults) Muted("Vos résultats ne sont pas affichés pendant l'étude, pour ne pas influencer vos habitudes.", Modifier.padding(horizontal = 4.dp))
    }
}

@Composable
fun HomeScreen(prefs: Prefs, storage: Storage, tick: Int, onOpenDays: () -> Unit, onOpenCheck: () -> Unit) {
    val ctx = LocalContext.current
    val recording by LiveState.recording.collectAsState()
    val test by LiveState.testMode.collectAsState()
    val since by LiveState.since.collectAsState()
    val until by LiveState.until.collectAsState()
    val coverage by LiveState.lastHourCoverage.collectAsState()
    val live by LiveState.today.collectAsState()
    val liveDate by LiveState.todayDate.collectAsState()
    val error by LiveState.error.collectAsState()
    val today = remember(tick) { LocalDate.now().toString() }
    var stored by remember { mutableStateOf<List<MinuteRecord>>(emptyList()) }
    var older by remember { mutableStateOf(0) }
    var askStop by remember { mutableStateOf(false) }
    var askBattery by remember { mutableStateOf(false) }
    var blocker by remember { mutableStateOf<String?>(null) }
    LaunchedEffect(recording, today, tick) {
        withContext(Dispatchers.IO) {
            if (!recording || liveDate != today) stored = storage.readEpochs(today)
            older = storage.listDays().count { it != today && !dayStatus(prefs, storage, it, false).erasable && dayStatus(prefs, storage, it, false) != DayStatus.WAITING }
        }
    }
    val records = if (recording && !test && liveDate == today) live else stored
    val summary = remember(records) { DaySummary.from(today, records) }
    val segments = remember(records) { DayStrip.of(records) }
    val status = remember(tick, recording, records) { dayStatus(prefs, storage, today, recording && !test) }

    fun start() {
        blocker = RecordingService.blocker(prefs, storage)
        if (blocker == null) { if (!DeviceCheck.ignoringBatteryOptimizations(ctx)) askBattery = true else RecordingService.start(ctx) }
    }
    HomeContent(HomeState(today, recording, test, since, until, coverage, segments, summary, status,
        if (status == DayStatus.SENT) prefs.sentAt(today)?.let { "le ${dayHourOf(it)}" } else null,
        prefs.lastUploadError, prefs.dropUrl.isNotBlank(), prefs.showResults, prefs.stepGoal, prefs.maxHours,
        prefs.lastTestPassed, if (prefs.dropUrl.isBlank()) 0 else older, error),
        onStart = ::start, onStop = { askStop = true }, onOpenDays = onOpenDays, onOpenCheck = onOpenCheck)

    if (askStop) AlertDialog(onDismissRequest = { askStop = false },
        confirmButton = { TextButton(onClick = { askStop = false; RecordingService.stop(ctx) }) { Text("Terminer") } },
        dismissButton = { TextButton(onClick = { askStop = false }) { Text("Continuer la mesure") } },
        title = { Text("Terminer la mesure ?") },
        text = { Text(if (prefs.dropUrl.isNotBlank() && prefs.autoUpload) "Votre journée sera envoyée automatiquement. Vous pourrez reprendre la mesure plus tard dans la journée." else "Vous pourrez la reprendre plus tard dans la journée.") })
    if (askBattery) AlertDialog(onDismissRequest = { askBattery = false },
        confirmButton = { TextButton(onClick = { askBattery = false; DeviceCheck.requestIgnoreBatteryOptimizations(ctx) }) { Text("Autoriser") } },
        dismissButton = { TextButton(onClick = { askBattery = false; RecordingService.start(ctx) }) { Text("Démarrer quand même") } },
        title = { Text("Mesurer écran éteint") },
        text = { Text("Sans cette autorisation, le téléphone peut couper la mesure. Touchez « Autoriser », confirmez dans la fenêtre du téléphone, puis démarrez la mesure.") })
    blocker?.let { b -> AlertDialog(onDismissRequest = { blocker = null }, confirmButton = { TextButton(onClick = { blocker = null }) { Text("Compris") } }, title = { Text("Mesure impossible pour l'instant") }, text = { Text(b) }) }
}

/** État d'envoi d'une journée, d'après les réglages et les fichiers. */
fun dayStatus(prefs: Prefs, storage: Storage, date: String, recording: Boolean): DayStatus = DayStatus.of(
    recording = recording, pending = date in prefs.pendingDays, refused = prefs.uploadRefused,
    sentAt = prefs.sentAt(date), deliveredAt = prefs.deliveredAt(date), lastDataMs = storage.lastDataMs(date))
