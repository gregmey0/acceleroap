package fr.lapec.trailpoche

import android.Manifest
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.hardware.Sensor
import android.hardware.SensorManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.PowerManager
import android.provider.Settings
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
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
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Tab
import androidx.compose.material3.TabRow
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.content.ContextCompat
import kotlinx.coroutines.delay
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale
import kotlin.math.roundToInt

private val VERT = Color(0xFF1F5E4B)
private val FONCE = Color(0xFF17322A)
private val ORANGE = Color(0xFFFF8A4C)
private val ROUGE = Color(0xFFB02A1A)

val EMPLACEMENTS = listOf(
    "poche_arriere" to "Poche arrière (fesses)",
    "sac_poitrine" to "Sac, à la poitrine",
    "poche_avant" to "Poche avant",
    "ceinture" to "Ceinture de course",
    "autre" to "Autre",
)

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            MaterialTheme(colorScheme = lightColorScheme(primary = VERT, secondary = ORANGE)) {
                Surface(modifier = Modifier.fillMaxSize(), color = Color(0xFFF4F5F2)) { Appli() }
            }
        }
    }
}

@Composable
fun Appli() {
    var onglet by remember { mutableIntStateOf(0) }
    Column(Modifier.fillMaxSize()) {
        Box(Modifier.fillMaxWidth().background(FONCE).padding(horizontal = 16.dp, vertical = 12.dp)) {
            Text("▲ TrailPoche", color = Color.White, fontWeight = FontWeight.Bold, fontSize = 20.sp)
        }
        TabRow(selectedTabIndex = onglet) {
            listOf("Course", "Sorties", "Réglages").forEachIndexed { i, t ->
                Tab(selected = onglet == i, onClick = { onglet = i }, text = { Text(t) })
            }
        }
        when (onglet) {
            0 -> EcranCourse()
            1 -> EcranSorties()
            else -> EcranReglages()
        }
    }
}

private fun fmt(v: Double, d: Int = 0): String =
    if (v.isNaN() || v.isInfinite()) "–" else String.format(Locale.FRANCE, "%.${d}f", v)

private fun duree(s: Long): String {
    val h = s / 3600; val m = (s % 3600) / 60; val sec = s % 60
    return if (h > 0) String.format(Locale.FRANCE, "%d:%02d:%02d", h, m, sec) else String.format(Locale.FRANCE, "%d:%02d", m, sec)
}

private fun allure(v: Double): String {
    if (v.isNaN() || v < 0.4) return "–"
    val s = (1000 / v).roundToInt()
    return String.format(Locale.FRANCE, "%d:%02d", s / 60, s % 60)
}

@Composable
private fun Tuile(valeur: String, libelle: String, modifier: Modifier = Modifier, grand: Boolean = false) {
    Card(modifier = modifier.padding(4.dp), shape = RoundedCornerShape(10.dp),
        colors = CardDefaults.cardColors(containerColor = Color.White)) {
        Column(Modifier.padding(horizontal = 12.dp, vertical = 10.dp)) {
            Text(valeur, fontSize = if (grand) 34.sp else 24.sp, fontWeight = FontWeight.SemiBold)
            Text(libelle, fontSize = 12.sp, color = Color(0xFF5C6662))
        }
    }
}

private fun aBaro(ctx: Context): Boolean =
    (ctx.getSystemService(Context.SENSOR_SERVICE) as SensorManager).getDefaultSensor(Sensor.TYPE_PRESSURE) != null

private fun batterieLibre(ctx: Context): Boolean =
    (ctx.getSystemService(Context.POWER_SERVICE) as PowerManager).isIgnoringBatteryOptimizations(ctx.packageName)

private fun demanderBatterie(ctx: Context) {
    try {
        ctx.startActivity(Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, Uri.parse("package:" + ctx.packageName)))
    } catch (_: Exception) {
        ctx.startActivity(Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS))
    }
}

@Composable
fun EcranCourse() {
    val ctx = LocalContext.current
    val prefs = remember { Prefs(ctx) }
    val e by Direct.etat.collectAsState()
    var maintenant by remember { mutableLongStateOf(System.currentTimeMillis()) }
    var emplacement by remember { mutableStateOf(prefs.emplacement) }
    var confirmerArret by remember { mutableStateOf(false) }
    var refus by remember { mutableStateOf("") }
    LaunchedEffect(e.enregistrement) {
        while (true) { maintenant = System.currentTimeMillis(); delay(1000) }
    }
    val lanceur = rememberLauncherForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) { res ->
        if (prefs.gpsIntervalleS > 0 && res[Manifest.permission.ACCESS_FINE_LOCATION] == false)
            refus = "Sans accès à la position, la sortie est enregistrée sans GPS (vous pourrez coupler le GPX de votre montre au PC)."
        RecordingService.demarrer(ctx)
    }
    fun lancer() {
        val perms = ArrayList<String>()
        if (Build.VERSION.SDK_INT >= 33) perms.add(Manifest.permission.POST_NOTIFICATIONS)
        if (prefs.gpsIntervalleS > 0) { perms.add(Manifest.permission.ACCESS_FINE_LOCATION); perms.add(Manifest.permission.ACCESS_COARSE_LOCATION) }
        val manquantes = perms.filter { ContextCompat.checkSelfPermission(ctx, it) != PackageManager.PERMISSION_GRANTED }
        if (manquantes.isEmpty()) RecordingService.demarrer(ctx) else lanceur.launch(manquantes.toTypedArray())
    }

    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(10.dp)) {
        if (!e.enregistrement) {
            Text("Où sera le téléphone ?", fontWeight = FontWeight.SemiBold, modifier = Modifier.padding(6.dp))
            EMPLACEMENTS.forEach { (cle, nom) ->
                Row(Modifier.fillMaxWidth().selectable(selected = emplacement == cle, onClick = { emplacement = cle; prefs.emplacement = cle })
                    .padding(horizontal = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                    RadioButton(selected = emplacement == cle, onClick = { emplacement = cle; prefs.emplacement = cle })
                    Text(nom)
                }
            }
            Spacer(Modifier.height(10.dp))
            Button(onClick = { lancer() }, modifier = Modifier.fillMaxWidth().height(64.dp),
                colors = ButtonDefaults.buttonColors(containerColor = VERT)) {
                Text("Démarrer l'enregistrement", fontSize = 18.sp)
            }
            Spacer(Modifier.height(8.dp))
            Text(
                "Accéléromètre ${prefs.accHz} Hz · baromètre " + (if (aBaro(ctx)) "présent" else "absent (altitude par GPS)") +
                    " · GPS " + (if (prefs.gpsIntervalleS > 0) "toutes les ${prefs.gpsIntervalleS} s" else "coupé"),
                fontSize = 13.sp, color = Color(0xFF5C6662), modifier = Modifier.padding(6.dp))
            if (!batterieLibre(ctx)) {
                Card(Modifier.fillMaxWidth().padding(4.dp), colors = CardDefaults.cardColors(containerColor = Color(0xFFFFF3E0))) {
                    Column(Modifier.padding(12.dp)) {
                        Text("Optimisation de la batterie active", fontWeight = FontWeight.SemiBold)
                        Text("Le téléphone risque de mettre l'enregistrement en pause pendant une longue sortie. Autorisez TrailPoche à fonctionner en arrière-plan.", fontSize = 13.sp)
                        TextButton(onClick = { demanderBatterie(ctx) }) { Text("Autoriser") }
                    }
                }
            }
            if (refus.isNotEmpty()) Text(refus, color = ROUGE, fontSize = 13.sp, modifier = Modifier.padding(6.dp))
            if (e.message.isNotEmpty()) Text(e.message, color = VERT, fontSize = 13.sp, modifier = Modifier.padding(6.dp))
        } else {
            val dureeS = ((maintenant - e.debutMs) / 1000).coerceAtLeast(0)
            Tuile(duree(dureeS), "temps écoulé", Modifier.fillMaxWidth(), grand = true)
            Row(Modifier.fillMaxWidth()) {
                Tuile(fmt(e.altitude) + " m", if (e.altitudeCalee) "altitude" else "altitude (non recalée)", Modifier.weight(1f))
                Tuile(fmt(e.vz) + " m/h", "vitesse verticale (1 min)", Modifier.weight(1f))
            }
            Row(Modifier.fillMaxWidth()) {
                Tuile("+" + fmt(e.dplus), "D+ (m)", Modifier.weight(1f))
                Tuile("−" + fmt(e.dmoins), "D− (m)", Modifier.weight(1f))
            }
            if (e.gps) {
                Row(Modifier.fillMaxWidth()) {
                    Tuile(fmt(e.distance / 1000, 2) + " km", "distance", Modifier.weight(1f))
                    Tuile(fmt(e.vitesse * 3.6, 1), "km/h · " + allure(e.vitesse) + " /km", Modifier.weight(1f))
                }
            }
            Row(Modifier.fillMaxWidth()) {
                Tuile(if (e.gps) fmt(e.pente * 100, 1) + " %" else "–", "pente (100 m)", Modifier.weight(1f))
                Tuile(fmt(e.cadence), "cadence (pas/min)", Modifier.weight(1f))
            }
            val gpsTxt = when {
                !e.gps -> "GPS coupé"
                e.dernierFixMs == 0L -> "GPS : recherche des satellites…"
                maintenant - e.dernierFixMs > 15_000 -> "GPS : signal perdu"
                else -> "GPS : précision ${fmt(e.gpsPrecision)} m"
            }
            Text("$gpsTxt · baromètre " + (if (e.baro) "actif" else "absent") + " · repères : ${e.nbReperes}",
                fontSize = 13.sp, color = Color(0xFF5C6662), modifier = Modifier.padding(6.dp))
            if (e.message.isNotEmpty()) Text(e.message, fontSize = 13.sp, color = VERT, modifier = Modifier.padding(6.dp))
            Spacer(Modifier.height(8.dp))
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(onClick = { RecordingService.repere(ctx) }, modifier = Modifier.weight(1f).height(56.dp),
                    colors = ButtonDefaults.buttonColors(containerColor = ORANGE, contentColor = Color.Black)) { Text("Repère") }
                OutlinedButton(onClick = { confirmerArret = true }, modifier = Modifier.weight(1f).height(56.dp)) { Text("Arrêter") }
            }
            Text("Le bouton « Repère » de la notification marque aussi un point (ravitaillement, sommet…).",
                fontSize = 12.sp, color = Color(0xFF5C6662), modifier = Modifier.padding(6.dp))
        }
    }
    if (confirmerArret) {
        AlertDialog(
            onDismissRequest = { confirmerArret = false },
            title = { Text("Arrêter l'enregistrement ?") },
            text = { Text("La sortie sera close et enregistrée. Vous pourrez l'analyser dans l'onglet Sorties.") },
            confirmButton = { TextButton(onClick = { confirmerArret = false; RecordingService.arreter(ctx) }) { Text("Arrêter") } },
            dismissButton = { TextButton(onClick = { confirmerArret = false }) { Text("Continuer") } },
        )
    }
}

@Composable
fun EcranSorties() {
    val ctx = LocalContext.current
    val prefs = remember { Prefs(ctx) }
    val e by Direct.etat.collectAsState()
    var version by remember { mutableIntStateOf(0) }
    var aSupprimer by remember { mutableStateOf<ResumeSortie?>(null) }
    var erreur by remember { mutableStateOf("") }
    val liste = remember(version, e.enregistrement) { Sorties.liste(ctx, prefs.sortieEnCours) }
    val fmtDate = remember { DateTimeFormatter.ofPattern("EEEE d MMMM yyyy · HH:mm", Locale.FRANCE).withZone(ZoneId.systemDefault()) }
    Column(Modifier.fillMaxSize()) {
        if (liste.isEmpty()) Text("Aucune sortie enregistrée pour l'instant.", modifier = Modifier.padding(16.dp))
        if (erreur.isNotEmpty()) Text(erreur, color = ROUGE, modifier = Modifier.padding(10.dp))
        LazyColumn(Modifier.fillMaxSize().padding(8.dp)) {
            items(liste, key = { it.id }) { s ->
                Card(Modifier.fillMaxWidth().padding(4.dp), colors = CardDefaults.cardColors(containerColor = Color.White)) {
                    Column(Modifier.padding(12.dp)) {
                        Text(fmtDate.format(Instant.ofEpochMilli(s.debutMs)).replaceFirstChar { it.uppercase() }, fontWeight = FontWeight.SemiBold)
                        val d = if (s.finMs > 0) duree((s.finMs - s.debutMs) / 1000) else "–"
                        Text(
                            (if (s.enCours) "En cours · " else "") + "durée $d · " +
                                (if (!s.distance.isNaN() && s.distance > 0) fmt(s.distance / 1000, 2) + " km · " else "") +
                                "D+ ${fmt(s.dplus)} m · D− ${fmt(s.dmoins)} m",
                            fontSize = 13.sp)
                        Text((EMPLACEMENTS.firstOrNull { it.first == s.emplacement }?.second ?: s.emplacement) +
                            " · " + fmt(s.tailleOctets / 1e6, 1) + " Mo", fontSize = 12.sp, color = Color(0xFF5C6662))
                        Row(horizontalArrangement = Arrangement.spacedBy(6.dp), modifier = Modifier.padding(top = 6.dp)) {
                            Button(onClick = {
                                ctx.startActivity(Intent(ctx, AnalyseActivity::class.java).putExtra(AnalyseActivity.EXTRA_ID, s.id))
                            }, enabled = !s.enCours, colors = ButtonDefaults.buttonColors(containerColor = VERT)) { Text("Analyser") }
                            OutlinedButton(onClick = {
                                try { Sorties.partager(ctx, Sorties.zip(ctx, s.id), "application/zip", "Envoyer la sortie") }
                                catch (ex: Exception) { erreur = "Partage impossible : ${ex.message}" }
                            }, enabled = !s.enCours) { Text("Partager") }
                            TextButton(onClick = { aSupprimer = s }, enabled = !s.enCours) { Text("Supprimer", color = ROUGE) }
                        }
                    }
                }
            }
        }
    }
    aSupprimer?.let { s ->
        AlertDialog(
            onDismissRequest = { aSupprimer = null },
            title = { Text("Supprimer cette sortie ?") },
            text = { Text("Les fichiers de la sortie du ${fmtDate.format(Instant.ofEpochMilli(s.debutMs))} seront effacés du téléphone. Cette action est définitive.") },
            confirmButton = { TextButton(onClick = { Sorties.supprimer(ctx, s.id); aSupprimer = null; version++ }) { Text("Supprimer", color = ROUGE) } },
            dismissButton = { TextButton(onClick = { aSupprimer = null }) { Text("Annuler") } },
        )
    }
}

@Composable
private fun Choix(titre: String, options: List<Pair<Int, String>>, valeur: Int, surChoix: (Int) -> Unit) {
    Text(titre, fontWeight = FontWeight.SemiBold, modifier = Modifier.padding(top = 12.dp, start = 4.dp))
    options.forEach { (v, nom) ->
        Row(Modifier.fillMaxWidth().selectable(selected = valeur == v, onClick = { surChoix(v) }), verticalAlignment = Alignment.CenterVertically) {
            RadioButton(selected = valeur == v, onClick = { surChoix(v) })
            Text(nom)
        }
    }
}

@Composable
fun EcranReglages() {
    val ctx = LocalContext.current
    val prefs = remember { Prefs(ctx) }
    val e by Direct.etat.collectAsState()
    var hz by remember { mutableIntStateOf(prefs.accHz) }
    var gps by remember { mutableIntStateOf(prefs.gpsIntervalleS) }
    var baroHz by remember { mutableIntStateOf(prefs.baroHz) }
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(12.dp)) {
        if (e.enregistrement) Text("Les réglages s'appliqueront à la prochaine sortie.", color = ROUGE, fontSize = 13.sp)
        Choix("Accéléromètre", listOf(100 to "100 Hz (recommandé : impacts en descente)", 50 to "50 Hz (fichiers deux fois plus petits)"), hz) { hz = it; prefs.accHz = it }
        Choix("GPS du téléphone", listOf(1 to "Toutes les secondes (le plus précis)", 2 to "Toutes les 2 s", 5 to "Toutes les 5 s (économise la batterie)",
            0 to "Coupé : je couplerai le GPX de ma montre"), gps) { gps = it; prefs.gpsIntervalleS = it }
        Choix("Baromètre", listOf(25 to "25 mesures par seconde", 10 to "10 mesures par seconde"), baroHz) { baroHz = it; prefs.baroHz = it }
        Spacer(Modifier.height(14.dp))
        Text("Batterie", fontWeight = FontWeight.SemiBold, modifier = Modifier.padding(start = 4.dp))
        Text(if (batterieLibre(ctx)) "TrailPoche peut fonctionner en arrière-plan sans restriction ✓"
            else "L'optimisation de batterie peut interrompre l'enregistrement.", fontSize = 13.sp, modifier = Modifier.padding(4.dp))
        if (!batterieLibre(ctx)) OutlinedButton(onClick = { demanderBatterie(ctx) }) { Text("Autoriser en arrière-plan") }
        Spacer(Modifier.height(14.dp))
        Text("Où sont les fichiers ?", fontWeight = FontWeight.SemiBold, modifier = Modifier.padding(start = 4.dp))
        Text("Chaque sortie est un dossier dans Android/data/fr.lapec.trailpoche/files/sorties (accessible par câble USB). " +
            "Le bouton « Partager » d'une sortie crée un ZIP à ouvrir dans le logiciel d'analyse sur ordinateur (TrailPoche_Analyse.html). " +
            "Rien n'est envoyé sur Internet.", fontSize = 13.sp, modifier = Modifier.padding(4.dp))
        Spacer(Modifier.height(14.dp))
        Text("Version ${BuildConfigLite.version(ctx)}", fontSize = 12.sp, color = Color(0xFF5C6662), modifier = Modifier.padding(4.dp))
        Spacer(Modifier.width(1.dp))
    }
}

object BuildConfigLite {
    fun version(ctx: Context): String = try {
        ctx.packageManager.getPackageInfo(ctx.packageName, 0).versionName ?: "?"
    } catch (_: Exception) { "?" }
}
