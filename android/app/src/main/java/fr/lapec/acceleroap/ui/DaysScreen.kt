package fr.lapec.acceleroap.ui

import android.content.Context
import android.content.Intent
import android.hardware.Sensor
import android.hardware.SensorManager
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.rotate
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.core.content.FileProvider
import fr.lapec.acceleroap.DayStatus
import fr.lapec.acceleroap.DayStrip
import fr.lapec.acceleroap.DaySummary
import fr.lapec.acceleroap.LiveState
import fr.lapec.acceleroap.Prefs
import fr.lapec.acceleroap.R
import fr.lapec.acceleroap.Segment
import fr.lapec.acceleroap.Storage
import fr.lapec.acceleroap.UploadQueue
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.time.LocalDate

data class DayItem(val date: String, val summary: DaySummary, val segments: List<Segment>, val status: DayStatus, val statusDetail: String?, val sizeBytes: Long)

@Composable
fun DaysContent(
    days: List<DayItem>?, showResults: Boolean, canUpload: Boolean, uploadError: String, message: String, expanded: String?,
    onExpand: (String) -> Unit, onSend: (List<String>) -> Unit, onShare: (List<String>) -> Unit, onErase: (String) -> Unit,
) {
    val list = days ?: emptyList()
    val toSend = list.filter { it.status == DayStatus.LOCAL || it.status == DayStatus.REFUSED }
    val ranges = list.map { ribbonRange(it.segments) }
    val from = ranges.minOfOrNull { it.first } ?: 480
    val to = ranges.maxOfOrNull { it.second } ?: 960
    LazyColumn(Modifier.fillMaxSize().padding(horizontal = 18.dp), verticalArrangement = Arrangement.spacedBy(12.dp),
        contentPadding = androidx.compose.foundation.layout.PaddingValues(vertical = 12.dp)) {
        item { ScreenTitle("Mes journées") }
        if (days != null && days.isEmpty()) item { Panel { Text("Vos journées apparaîtront ici après la première mesure.") } }
        if (message.isNotBlank()) item { Notice(Tone.INFO, message) }
        if (list.any { it.status == DayStatus.REFUSED }) item {
            Notice(Tone.BAD, "Envoi refusé", "Motif : $uploadError. Signalez-le à la personne qui suit l'étude. Vos données restent sur le téléphone.", "Réessayer") { onSend(toSend.map { it.date }) }
        } else if (toSend.isNotEmpty()) item {
            if (canUpload) MainButton(if (toSend.size > 1) "Envoyer les ${toSend.size} journées restantes" else "Envoyer la journée restante", { onSend(toSend.map { it.date }) })
            else SideButton(if (toSend.size > 1) "Partager ces ${toSend.size} journées" else "Partager cette journée", { onShare(toSend.map { it.date }) })
        }
        items(list, key = { it.date }) { d ->
            val open = expanded == d.date
            Panel {
                Row(Modifier.fillMaxWidth().clickable(onClickLabel = if (open) "Réduire" else "Voir le détail") { onExpand(d.date) }, verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) {
                        Text(dayName(d.date), style = MaterialTheme.typography.titleMedium)
                        Muted("${duration(d.summary.minutesRecorded)} enregistrées")
                    }
                    AppIcon(R.drawable.ic_bas, Modifier.rotate(if (open) 180f else 0f), MaterialTheme.colorScheme.onSurfaceVariant)
                }
                DayRibbon(d.segments, from, to, blind = !showResults, height = 24, hours = open)
                StatusLine(d.status, d.statusDetail)
                if (open) {
                    if (showResults) Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                        Figure("Pas", number(d.summary.steps), Modifier.weight(1f))
                        Figure("Marche soutenue", duration(d.summary.activeMinutes), Modifier.weight(1.2f))
                        Figure("Plus longue immobilité", duration(d.summary.longestStill), Modifier.weight(1.2f))
                    }
                    if (d.status != DayStatus.RECORDING) {
                        if (canUpload && d.status != DayStatus.WAITING) SideButton(if (d.status.erasable) "Envoyer de nouveau" else "Envoyer", { onSend(listOf(d.date)) })
                        SideButton("Partager une archive (${megabytes(d.sizeBytes)})", { onShare(listOf(d.date)) })
                        if (d.status.erasable) TextButton(onClick = { onErase(d.date) }) { Text("Effacer de ce téléphone", color = MaterialTheme.colorScheme.error) }
                        else Muted("Cette journée ne peut pas être effacée : elle n'existe que sur ce téléphone.")
                    }
                }
            }
        }
    }
}

@Composable
fun DaysScreen(prefs: Prefs, storage: Storage, tick: Int) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    val recording by LiveState.recording.collectAsState()
    val test by LiveState.testMode.collectAsState()
    var days by remember { mutableStateOf<List<DayItem>?>(null) }
    var message by remember { mutableStateOf("") }
    var open by remember { mutableStateOf<String?>(null) }
    var erase by remember { mutableStateOf<String?>(null) }
    var shared by remember { mutableStateOf<List<String>>(emptyList()) }
    var version by remember { mutableStateOf(0) }
    LaunchedEffect(tick, version, recording) {
        days = withContext(Dispatchers.IO) {
            val today = LocalDate.now().toString()
            val known = days?.associateBy { it.date } ?: emptyMap()
            storage.listDays().map { d ->
                val st = dayStatus(prefs, storage, d, recording && !test && d == today)
                val size = storage.daySizeBytes(d)
                val old = known[d]
                val detail = if (st == DayStatus.SENT) prefs.sentAt(d)?.let { "le ${dayHourOf(it)}" } else null
                if (old != null && old.sizeBytes == size) old.copy(status = st, statusDetail = detail)
                else storage.readEpochs(d).let { DayItem(d, DaySummary.from(d, it), DayStrip.of(it), st, detail, size) }
            }
        }
    }
    DaysContent(days, prefs.showResults, prefs.dropUrl.isNotBlank(), prefs.lastUploadError, message, open,
        onExpand = { open = if (open == it) null else it },
        onSend = { UploadQueue.enqueue(ctx, it); message = ""; version++ },
        onShare = { list ->
            message = "Préparation de l'archive…"
            scope.launch {
                message = try {
                    val sensor = (ctx.getSystemService(Context.SENSOR_SERVICE) as SensorManager).getDefaultSensor(Sensor.TYPE_ACCELEROMETER)
                    val file = withContext(Dispatchers.IO) { storage.export(prefs, list, sensor) }
                    val uri = FileProvider.getUriForFile(ctx, ctx.packageName + ".fileprovider", file)
                    ctx.startActivity(Intent.createChooser(Intent(Intent.ACTION_SEND).apply {
                        type = "application/zip"
                        putExtra(Intent.EXTRA_STREAM, uri)
                        putExtra(Intent.EXTRA_SUBJECT, file.name)
                        addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                    }, "Partager l'archive"))
                    shared = list
                    ""
                } catch (e: Exception) {
                    "L'archive n'a pas pu être préparée : ${e.message}"
                }
            }
        },
        onErase = { erase = it })
    if (shared.isNotEmpty()) AlertDialog(onDismissRequest = { shared = emptyList() },
        confirmButton = { TextButton(onClick = { prefs.markDelivered(shared, System.currentTimeMillis()); shared = emptyList(); version++ }) { Text("Oui, elle est bien arrivée") } },
        dismissButton = { TextButton(onClick = { shared = emptyList() }) { Text("Pas encore") } },
        title = { Text("L'archive est-elle bien arrivée ?") },
        text = { Text("Confirmez seulement si la personne qui suit l'étude l'a reçue. Vous pourrez alors l'effacer de ce téléphone.") })
    erase?.let { d -> AlertDialog(onDismissRequest = { erase = null },
        confirmButton = { TextButton(onClick = { erase = null; scope.launch { withContext(Dispatchers.IO) { storage.deleteDays(listOf(d)) }; prefs.forgetDays(listOf(d)); version++ } }) { Text("Effacer") } },
        dismissButton = { TextButton(onClick = { erase = null }) { Text("Garder") } },
        title = { Text("Effacer cette journée du téléphone ?") },
        text = { Text("${dayName(d)} a été reçue. Elle disparaîtra de ce téléphone, définitivement.") }) }
}
