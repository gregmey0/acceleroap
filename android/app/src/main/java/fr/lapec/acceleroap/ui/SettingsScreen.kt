package fr.lapec.acceleroap.ui

import android.app.TimePickerDialog
import android.content.Context
import android.hardware.Sensor
import android.hardware.SensorManager
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import fr.lapec.acceleroap.LiveState
import fr.lapec.acceleroap.Prefs
import fr.lapec.acceleroap.R
import fr.lapec.acceleroap.Reminder
import fr.lapec.acceleroap.StudyCode
import fr.lapec.acceleroap.UploadOutcome
import fr.lapec.acceleroap.UploadQueue
import fr.lapec.acceleroap.Uploader
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

data class SettingsState(
    val participant: String, val reminder: Boolean, val reminderTime: String, val weekdaysOnly: Boolean, val placement: String,
    val phoneChecked: Boolean, val locked: Boolean, val version: String,
)

@Composable
fun SettingsContent(
    s: SettingsState, onReminder: (Boolean) -> Unit, onTime: () -> Unit, onWeekdays: (Boolean) -> Unit, onPlacement: () -> Unit,
    onCheck: () -> Unit, onHelp: () -> Unit, onInvestigator: () -> Unit,
) {
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(horizontal = 18.dp, vertical = 12.dp), verticalArrangement = Arrangement.spacedBy(14.dp)) {
        ScreenTitle("Réglages", if (s.participant.isNotBlank()) "Votre code : ${s.participant}" else null)
        Panel {
            SwitchRow("Rappel du matin", "Une notification si la mesure n'est pas lancée", s.reminder, onReminder)
            if (s.reminder) {
                HorizontalDivider()
                LinkRow(R.drawable.ic_cloche, "Heure du rappel", s.reminderTime, onTime)
                SwitchRow("Du lundi au vendredi seulement", null, s.weekdaysOnly, onWeekdays)
            }
        }
        Panel {
            LinkRow(R.drawable.ic_telephone, "Où je porte le téléphone", s.placement, onPlacement)
            LinkRow(R.drawable.ic_batterie, "Fiabilité du téléphone", if (s.phoneChecked) "Vérifié" else "À vérifier avant la première journée", onCheck)
            LinkRow(R.drawable.ic_aide, "Comment bien mesurer", null, onHelp)
        }
        Panel { LinkRow(R.drawable.ic_cadenas, "Espace investigateur", if (s.locked) "Réservé à la personne qui suit l'étude, protégé par un code" else "Code du participant, envoi des données, mode étude", onInvestigator) }
        Muted("AccéléroAP ${s.version}")
    }
}

@Composable
fun SettingsScreen(prefs: Prefs, version: String, tick: Int, onCheck: () -> Unit, onInvestigator: () -> Unit) {
    val ctx = LocalContext.current
    var rev by remember { mutableStateOf(0) }
    var places by remember { mutableStateOf(false) }
    var help by remember { mutableStateOf(false) }
    var askPin by remember { mutableStateOf(false) }
    val state = remember(rev, tick) {
        SettingsState(prefs.participant, prefs.reminderEnabled, "%02d:%02d".format(prefs.reminderHour, prefs.reminderMinute), prefs.reminderWeekdaysOnly,
            prefs.placementLabel(), prefs.lastTestPassed, prefs.pin.isNotBlank(), version)
    }
    SettingsContent(state,
        onReminder = { prefs.reminderEnabled = it; Reminder.schedule(ctx); rev++ },
        onTime = {
            TimePickerDialog(ctx, { _, h, m -> prefs.reminderHour = h; prefs.reminderMinute = m; Reminder.schedule(ctx); rev++ },
                prefs.reminderHour, prefs.reminderMinute, true).show()
        },
        onWeekdays = { prefs.reminderWeekdaysOnly = it; rev++ },
        onPlacement = { places = true }, onCheck = onCheck, onHelp = { help = true },
        onInvestigator = { if (prefs.pin.isBlank()) onInvestigator() else askPin = true })
    if (places) AlertDialog(onDismissRequest = { places = false }, confirmButton = { TextButton(onClick = { places = false }) { Text("Fermer") } },
        title = { Text("Où portez-vous le téléphone la plupart du temps ?") },
        text = { Column(Modifier.verticalScroll(rememberScrollState())) { PlacementChoice(prefs.placement) { prefs.placement = it; places = false; rev++ } } })
    if (help) AlertDialog(onDismissRequest = { help = false }, confirmButton = { TextButton(onClick = { help = false }) { Text("Compris") } },
        title = { Text("Comment bien mesurer") }, text = { WearAdvice() })
    if (askPin) PinDialog(prefs.pin, onDismiss = { askPin = false }) { askPin = false; onInvestigator() }
}

@Composable
fun PlacementChoice(selected: String, onSelect: (String) -> Unit) {
    Column { Prefs.PLACEMENTS.forEach { (k, label) -> ChoiceRow(if (k == "poche_avant") "$label (recommandé)" else label, selected == k) { onSelect(k) } } }
}

@Composable
fun WearAdvice() {
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Text("Gardez le téléphone sur vous toute la journée, de préférence dans la poche avant du pantalon.")
        Text("Posé sur un bureau ou dans un sac, il ne mesure plus vos mouvements.")
        Text("Vous pouvez l'utiliser normalement : appels, messages, écran éteint.")
        Text("Le soir, la mesure s'arrête seule.")
    }
}

@Composable
private fun PinDialog(pin: String, onDismiss: () -> Unit, onOk: () -> Unit) {
    var v by remember { mutableStateOf("") }
    var wrong by remember { mutableStateOf(false) }
    AlertDialog(onDismissRequest = onDismiss,
        confirmButton = { TextButton(onClick = { if (v == pin) onOk() else { wrong = true; v = "" } }) { Text("Ouvrir") } },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Annuler") } },
        title = { Text("Code de l'espace investigateur") },
        text = {
            OutlinedTextField(v, { t -> v = t.filter { it.isDigit() }.take(8); wrong = false }, singleLine = true, isError = wrong,
                supportingText = { if (wrong) Text("Ce n'est pas le bon code.") }, visualTransformation = PasswordVisualTransformation(),
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.NumberPassword))
        })
}

/** Réglages de l'étude : code du participant, envoi, mode étude. Remplis d'un coup par le code QR. */
@Composable
fun InvestigatorScreen(prefs: Prefs, dataFolder: String, onScan: () -> Unit, rev: Int) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    val recording by LiveState.recording.collectAsState()
    val sensorInfo by LiveState.sensorInfo.collectAsState()
    var participant by remember(rev) { mutableStateOf(prefs.participant) }
    var url by remember(rev) { mutableStateOf(prefs.dropUrl) }
    var password by remember(rev) { mutableStateOf(prefs.dropPassword) }
    var auto by remember(rev) { mutableStateOf(prefs.autoUpload) }
    var wifi by remember(rev) { mutableStateOf(prefs.wifiOnly) }
    var show by remember(rev) { mutableStateOf(prefs.showResults) }
    var hours by remember(rev) { mutableStateOf(prefs.maxHours.toString()) }
    var goal by remember(rev) { mutableStateOf(prefs.stepGoal.toString()) }
    var pin by remember(rev) { mutableStateOf(prefs.pin) }
    var testing by remember { mutableStateOf(false) }
    var result by remember { mutableStateOf<Pair<Tone, String>?>(null) }
    val codeOk = StudyCode.PARTICIPANT.matches(participant)
    val urlOk = url.isBlank() || Uploader.parseShare(url) != null

    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(horizontal = 18.dp, vertical = 12.dp), verticalArrangement = Arrangement.spacedBy(14.dp)) {
        if (recording) Notice(Tone.INFO, "Mesure en cours", "Le code et la durée ne peuvent être changés qu'une fois la mesure terminée.")
        Panel {
            PanelTitle("Réglage par code QR")
            Text("Le code créé par le logiciel d'analyse remplit tous les champs ci-dessous.")
            SideButton("Scanner un code", onScan, enabled = !recording)
        }
        Panel {
            PanelTitle("Participant")
            OutlinedTextField(participant, { participant = it.uppercase().filter { c -> c.isLetterOrDigit() }.take(6); if (StudyCode.PARTICIPANT.matches(participant)) prefs.participant = participant },
                label = { Text("Code d'anonymat") }, placeholder = { Text("ABC123") }, isError = participant.isNotBlank() && !codeOk, enabled = !recording,
                supportingText = { Text(if (codeOk || participant.isBlank()) "3 lettres puis 3 chiffres, jamais le nom de la personne" else "Pas encore enregistré : 3 lettres puis 3 chiffres") },
                singleLine = true, keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Characters), modifier = Modifier.fillMaxWidth())
            Muted("Les journées déjà enregistrées gardent le code qu'elles avaient.")
            SwitchRow("Montrer ses résultats au participant", "Pas, mouvements et onglet Explorer. À désactiver pour ne pas influencer ses habitudes", show) { show = it; prefs.showResults = it }
            OutlinedTextField(hours, { v -> hours = v.filter { it.isDigit() }.take(2); hours.toIntOrNull()?.takeIf { it in 1..24 }?.let { prefs.maxHours = it } }, label = { Text("Arrêt automatique après (heures)") },
                isError = hours.toIntOrNull()?.let { it !in 1..24 } ?: true, singleLine = true, enabled = !recording, keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number), modifier = Modifier.fillMaxWidth())
            if (show) OutlinedTextField(goal, { v -> goal = v.filter { it.isDigit() }.take(5); goal.toIntOrNull()?.takeIf { it >= 500 }?.let { prefs.stepGoal = it } }, label = { Text("Repère de pas affiché") },
                singleLine = true, keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number), modifier = Modifier.fillMaxWidth())
        }
        Panel {
            PanelTitle("Envoi des journées")
            OutlinedTextField(url, { url = it.trim(); if (url.isBlank() || Uploader.parseShare(url) != null) { prefs.dropUrl = url; prefs.uploadRefused = false } }, label = { Text("Lien de dépôt Nextcloud") }, placeholder = { Text("https://…/s/…") },
                isError = !urlOk, supportingText = { if (!urlOk) Text("Le lien doit commencer par https:// et contenir /s/") }, singleLine = true,
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri), modifier = Modifier.fillMaxWidth())
            OutlinedTextField(password, { password = it; prefs.dropPassword = it; prefs.uploadRefused = false }, label = { Text("Mot de passe du lien, s'il y en a un") }, singleLine = true,
                visualTransformation = PasswordVisualTransformation(), keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password), modifier = Modifier.fillMaxWidth())
            SwitchRow("Envoyer à la fin de chaque mesure", null, auto) { auto = it; prefs.autoUpload = it }
            SwitchRow("Seulement en Wi-Fi", null, wifi) { wifi = it; prefs.wifiOnly = it }
            SideButton(if (testing) "Test en cours…" else "Tester l'envoi", {
                testing = true
                scope.launch {
                    val r = withContext(Dispatchers.IO) { Uploader.test(ctx, prefs) }
                    result = when (r) {
                        is UploadOutcome.Ok -> Tone.OK to "Envoi réussi : un petit fichier de test est arrivé dans le dossier."
                        is UploadOutcome.Fatal -> Tone.BAD to "Échec : ${r.message}."
                        is UploadOutcome.Transient -> Tone.WARN to "Échec : ${r.message}. Vérifiez la connexion."
                    }
                    if (r is UploadOutcome.Ok && prefs.pendingDays.isNotEmpty()) UploadQueue.enqueue(ctx, prefs.pendingDays)
                    testing = false
                }
            }, enabled = !testing && url.isNotBlank() && urlOk)
            result?.let { Notice(it.first, it.second) }
        }
        Panel {
            PanelTitle("Protection")
            OutlinedTextField(pin, { v -> pin = v.filter { it.isDigit() }.take(8); if (pin.isEmpty() || pin.length >= 4) prefs.pin = pin }, label = { Text("Code de cet espace") },
                supportingText = { Text(if (pin.isEmpty()) "Vide : cet espace s'ouvre sans code" else if (pin.length < 4) "4 à 8 chiffres" else "Demandé à la prochaine ouverture") }, singleLine = true,
                isError = pin.length in 1..3, keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number), modifier = Modifier.fillMaxWidth())
        }
        val info = sensorInfo.ifBlank {
            val sm = ctx.getSystemService(Context.SENSOR_SERVICE) as SensorManager
            (sm.getDefaultSensor(Sensor.TYPE_ACCELEROMETER, true) ?: sm.getDefaultSensor(Sensor.TYPE_ACCELEROMETER))?.let { "${it.name} (${it.vendor}), réveil : ${if (it.isWakeUpSensor) "oui" else "non"}" } ?: "aucun accéléromètre"
        }
        Muted("Capteur : $info")
        Muted("Dossier des données : $dataFolder")
    }
}
