package fr.lapec.acceleroap.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.unit.dp
import fr.lapec.acceleroap.Segment
import fr.lapec.acceleroap.StudyCode

enum class Step { WELCOME, CODE, WEAR, PERMISSIONS, READY }

data class OnboardingState(
    val step: Step, val participant: String = "", val server: String? = null, val placement: String = "poche_avant",
    val battery: Boolean = false, val notifications: Boolean = false, val activity: Boolean = false, val error: String = "",
)

/** Accueil guidé : code, port du téléphone, autorisations. Chaque autorisation est expliquée avant d'être demandée. */
@Composable
fun OnboardingContent(
    s: OnboardingState, onScan: () -> Unit, onManual: (String) -> Unit, onStep: (Step) -> Unit, onPlacement: (String) -> Unit,
    onBattery: () -> Unit, onNotifications: () -> Unit, onActivity: () -> Unit, onFinish: (check: Boolean) -> Unit,
) {
    var typing by rememberSaveable { mutableStateOf(false) }
    var code by rememberSaveable { mutableStateOf("") }
    Column(Modifier.fillMaxSize().padding(horizontal = 22.dp, vertical = 18.dp)) {
        if (s.step != Step.WELCOME) Row(Modifier.fillMaxWidth().padding(bottom = 18.dp).semantics { contentDescription = "Étape ${s.step.ordinal} sur 4" }, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            for (i in 1..4) Box(Modifier.weight(1f).height(5.dp).background(if (i <= s.step.ordinal) MaterialTheme.colorScheme.primary else LocalDataColors.current.track, RoundedCornerShape(3.dp)))
        }
        Column(Modifier.weight(1f).verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(16.dp)) {
            when (s.step) {
                Step.WELCOME -> {
                    Spacer(Modifier.height(28.dp))
                    Text("Votre journée de travail, en mouvement", style = MaterialTheme.typography.headlineMedium)
                    DayRibbon(listOf(Segment(485, 8, 2), Segment(493, 70, 0), Segment(563, 5, 1), Segment(568, 50, 0), Segment(618, 9, 2), Segment(627, 80, 0), Segment(707, 14, 1), Segment(721, 12, 2),
                        Segment(733, 55, 0), Segment(788, 6, 3), Segment(794, 66, 0), Segment(860, 10, 1), Segment(870, 74, 0), Segment(944, 12, 2)), 480, 960, blind = false, height = 44)
                    Text("AccéléroAP utilise le capteur de mouvement du téléphone pour mesurer quand vous êtes assis, debout ou en marche.", style = MaterialTheme.typography.bodyLarge)
                    Text("Ni votre nom, ni votre position, ni vos messages ne sont enregistrés. Vos journées portent seulement un code.", style = MaterialTheme.typography.bodyLarge)
                    if (s.error.isNotBlank()) Notice(Tone.BAD, s.error)
                    if (typing) {
                        OutlinedTextField(code, { code = it.uppercase().filter { c -> c.isLetterOrDigit() }.take(6) }, label = { Text("Votre code") }, placeholder = { Text("ABC123") }, singleLine = true,
                            supportingText = { Text("3 lettres puis 3 chiffres, donnés par la personne qui suit l'étude") }, keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Characters), modifier = Modifier.fillMaxWidth())
                    }
                }
                Step.CODE -> {
                    Text("Votre code est reconnu", style = MaterialTheme.typography.headlineMedium)
                    Panel {
                        Figure("Code", s.participant.ifBlank { "À saisir dans l'espace investigateur" })
                        if (s.server != null) Figure("Vos journées seront envoyées à", s.server)
                        else Muted("Aucun envoi automatique n'est réglé : vos journées resteront sur ce téléphone jusqu'à ce que vous les partagiez.")
                    }
                    Text(if (s.server != null) "Vérifiez que ce code est bien le vôtre et que vous reconnaissez cette adresse." else "Vérifiez que ce code est bien le vôtre.")
                }
                Step.WEAR -> {
                    Text("Où porterez-vous le téléphone ?", style = MaterialTheme.typography.headlineMedium)
                    Panel { PlacementChoice(s.placement, onPlacement) }
                    WearAdvice()
                }
                Step.PERMISSIONS -> {
                    Text("Trois autorisations", style = MaterialTheme.typography.headlineMedium)
                    Text("Elles servent uniquement à la mesure. Vous pourrez les retirer dans les paramètres du téléphone.")
                    Panel {
                        CheckItem(s.notifications, "Notifications", "Pour voir que la mesure est en cours", "Autoriser", onNotifications)
                        CheckItem(s.battery, "Fonctionner écran éteint", "Sans elle, le téléphone coupe la mesure", "Autoriser", onBattery)
                        CheckItem(s.activity, "Activité physique", "Pour comparer avec le podomètre du téléphone", "Autoriser", onActivity)
                    }
                }
                Step.READY -> {
                    Text("Reste à vérifier le téléphone", style = MaterialTheme.typography.headlineMedium)
                    Text("Certaines marques coupent les applis écran éteint. Quelques réglages et un test de 30 minutes, à faire une seule fois, permettent de s'assurer qu'aucune mesure ne sera perdue.", style = MaterialTheme.typography.bodyLarge)
                    Text("Vous pouvez faire autre chose pendant le test, téléphone en poche.", style = MaterialTheme.typography.bodyLarge)
                }
            }
        }
        Column(Modifier.padding(top = 14.dp), verticalArrangement = Arrangement.spacedBy(8.dp), horizontalAlignment = Alignment.CenterHorizontally) {
            when (s.step) {
                Step.WELCOME -> if (typing) {
                    MainButton("Continuer", { onManual(code) }, enabled = StudyCode.PARTICIPANT.matches(code))
                    TextButton(onClick = { typing = false }) { Text("Scanner plutôt un code") }
                } else {
                    MainButton("Scanner mon code", onScan)
                    TextButton(onClick = { typing = true }) { Text("Saisir mon code à la main") }
                }
                Step.CODE -> {
                    MainButton("C'est bien moi", { onStep(Step.WEAR) })
                    TextButton(onClick = { onStep(Step.WELCOME) }) { Text("Ce n'est pas mon code") }
                }
                Step.WEAR -> MainButton("Continuer", { onStep(Step.PERMISSIONS) })
                Step.PERMISSIONS -> {
                    MainButton("Continuer", { onStep(Step.READY) })
                    if (!s.battery) Muted("Vous pouvez continuer, mais des mesures risquent de manquer.")
                }
                Step.READY -> {
                    MainButton("Vérifier maintenant", { onFinish(true) })
                    TextButton(onClick = { onFinish(false) }) { Text("Plus tard") }
                }
            }
        }
    }
}
