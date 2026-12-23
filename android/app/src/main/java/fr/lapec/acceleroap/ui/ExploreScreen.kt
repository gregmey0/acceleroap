package fr.lapec.acceleroap.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.rotate
import androidx.compose.ui.graphics.lerp
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import fr.lapec.acceleroap.Bout
import fr.lapec.acceleroap.DayDetail
import fr.lapec.acceleroap.DayMinutes
import fr.lapec.acceleroap.LEVEL_DOWN
import fr.lapec.acceleroap.LEVEL_NONE
import fr.lapec.acceleroap.LiveState
import fr.lapec.acceleroap.Metric
import fr.lapec.acceleroap.Prefs
import fr.lapec.acceleroap.R
import fr.lapec.acceleroap.Segment
import fr.lapec.acceleroap.Storage
import fr.lapec.acceleroap.Trend
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.time.LocalDate
import kotlin.math.roundToInt

private fun clock(minute: Int) = "%02d:%02d".format(minute / 60, minute % 60)
private fun span(b: Bout) = "de ${clock(b.start)} à ${clock(b.end)}"

/** Onglet Explorer : graphiques détaillés, pour les personnes qui aiment regarder de près. */
@Composable
fun ExploreContent(
    days: List<DayDetail>?, frontPocket: Boolean, view: Int, onView: (Int) -> Unit, date: String?, onDate: (String) -> Unit, startMinute: Int? = null, helpOpen: Boolean = false,
) {
    val scroll = key(view) { rememberScrollState() }          // chaque vue s'ouvre en haut
    Column(Modifier.fillMaxSize().verticalScroll(scroll).padding(horizontal = 18.dp, vertical = 12.dp), verticalArrangement = Arrangement.spacedBy(14.dp)) {
        ScreenTitle("Explorer")
        if (days == null) return@Column
        if (days.isEmpty()) {
            Panel { Text("Vos graphiques apparaîtront ici après la première journée mesurée.") }
            return@Column
        }
        Choices(listOf("Une journée", "Dans le temps"), view, onView)
        val index = days.indexOfFirst { it.date == date }.coerceAtLeast(0)
        if (view == 0) OneDay(days, index, frontPocket, onDate, startMinute) else OverTime(days) { onDate(it); onView(0) }
        Explanations(days[index].downKnown, frontPocket, helpOpen)
    }
}

@Composable
private fun OneDay(days: List<DayDetail>, index: Int, frontPocket: Boolean, onDate: (String) -> Unit, startMinute: Int?) {
    val d = days[index]
    val c = LocalDataColors.current
    val (from, to) = remember(d) { ribbonRange(listOf(Segment(d.first, (d.end - d.first).coerceAtLeast(1), 0))) }

    Row(verticalAlignment = Alignment.CenterVertically) {
        IconButton(onClick = { onDate(days[index + 1].date) }, enabled = index < days.size - 1, modifier = Modifier.semantics { contentDescription = "Journée précédente" }) {
            AppIcon(R.drawable.ic_suite, Modifier.rotate(180f), arrowTint(index < days.size - 1))
        }
        Column(Modifier.weight(1f), horizontalAlignment = Alignment.CenterHorizontally) {
            Text(dayName(d.date), style = MaterialTheme.typography.titleMedium, textAlign = TextAlign.Center)
            Muted("${duration(d.measured)} mesurées, ${number(d.totalSteps)} pas")
        }
        IconButton(onClick = { onDate(days[index - 1].date) }, enabled = index > 0, modifier = Modifier.semantics { contentDescription = "Journée suivante" }) {
            AppIcon(R.drawable.ic_suite, tint = arrowTint(index > 0))
        }
    }

    Panel {
        var metric by rememberSaveable { mutableIntStateOf(0) }
        var at by remember(d.date) { mutableStateOf(startMinute) }
        PanelTitle("Minute par minute")
        Choices(listOf("Mouvement", "Pas"), metric, { metric = it })
        Column(Modifier.heightIn(min = 44.dp)) {
            val m = at
            if (m == null) Muted("Touchez le graphique, ou glissez le doigt dessus, pour lire une minute.")
            else {
                Text("${clock(m)}, ${levelName(d.level[m]).replaceFirstChar { it.lowercase() }}", style = MaterialTheme.typography.titleSmall)
                if (d.level[m] != LEVEL_NONE) Muted("${plural(d.steps[m], "pas", "pas")} dans la minute, mouvement de ${d.enmo[m].roundToInt()} mg")
            }
        }
        MinuteChart(d, if (metric == 0) MinuteMetric.MOVEMENT else MinuteMetric.STEPS, from, to, at, { at = it })
        Muted(if (metric == 0) "En pointillé, le seuil d'une marche soutenue. En bleu, vous ne bougez pas." else "En pointillé, 100 pas par minute : une marche soutenue.")
    }

    Panel {
        PanelTitle("Répartition du temps")
        val levels = listOf(0, 1, 2, 3, LEVEL_DOWN).map { it to d.minutesAt(it) }
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Donut(levels.map { (l, n) -> n to c.of(l) }, duration(d.measured), "mesurées", Modifier.width(128.dp))
            Spacer(Modifier.width(18.dp))
            Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                levels.filter { it.first != LEVEL_DOWN || it.second > 0 }.forEach { (l, n) -> LegendRow(c.of(l), levelName(l), duration(n)) }
            }
        }
        if (d.worn > 0) Muted("Sur vous, le téléphone a bougé ${percent((d.worn - d.minutesAt(0)) / d.worn.toDouble())} du temps.")
    }

    Panel {
        val usual = remember(days, d) { Trend.usual(days, d.date) }
        PanelTitle("Vos pas au fil de la journée")
        StepsCurve(d, usual?.first, from, to)
        if (usual != null) {
            LegendRow(MaterialTheme.colorScheme.primary, "Cette journée", number(d.totalSteps))
            LegendRow(MaterialTheme.colorScheme.onSurfaceVariant, "Moyenne de vos ${usual.second} autres journées", number(usual.first.last().roundToInt()))
        } else Muted("La comparaison à vos autres journées apparaîtra à partir de 4 journées mesurées.")
    }

    if (frontPocket && d.sittingMinutes + d.standingStill + d.upMoving > 0) Panel {
        PanelTitle("Assis ou debout")
        val standing = lerp(c.still, MaterialTheme.colorScheme.surface, 0.5f)
        ShareBar(listOf(d.sittingMinutes to c.still, d.standingStill to standing, d.upMoving to c.moderate))
        LegendRow(c.still, "Assis", duration(d.sittingMinutes))
        LegendRow(standing, "Debout, sans bouger", duration(d.standingStill))
        LegendRow(c.moderate, "Debout, en mouvement", duration(d.upMoving))
        Muted("${plural(d.standUps, "passage")} de la position assise à debout. Estimé d'après l'inclinaison du téléphone dans la poche avant.")
    }

    Panel {
        PanelTitle("Vos moments sans bouger")
        val max = d.stillness.maxOf { it.minutes }.coerceAtLeast(1)
        d.stillness.forEach { b -> HBar(b.label, if (b.count == 0) "aucun" else "${duration(b.minutes)} en ${b.count} fois", b.minutes / max.toFloat(), c.still) }
        d.longestStill?.let { Muted("Le plus long : ${duration(it.minutes)}, ${span(it)}. Vous avez repris le mouvement ${d.breaks} fois.") }
    }

    Panel {
        PanelTitle("Votre allure de marche")
        val max = d.cadence.maxOf { it.minutes }.coerceAtLeast(1)
        val colors = listOf(c.light, c.light, c.light, c.moderate, c.moderate)
        val paces = listOf("20 à 59", "60 à 79", "80 à 99", "100 à 119", "120 ou plus")
        Muted("Temps passé à chaque allure, en pas par minute.")
        d.cadence.forEachIndexed { i, b -> HBar("${b.label} (${paces[i]})", duration(b.minutes), b.minutes / max.toFloat(), colors[i]) }
        val best = listOfNotNull(
            d.longestWalk?.let { "Votre plus longue marche a duré ${duration(it.minutes)}, ${span(it)}." },
            d.peak30?.takeIf { it > 0 }?.let { "Vos 30 minutes les plus actives : $it pas par minute en moyenne." })
        if (best.isNotEmpty()) Muted(best.joinToString(" "))
    }
}

@Composable
private fun arrowTint(on: Boolean) = if (on) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.outlineVariant

@Composable
private fun OverTime(days: List<DayDetail>, onOpenDay: (String) -> Unit) {
    if (days.size < 2) {
        Panel { Text("Deux journées mesurées suffisent pour voir une évolution. Il en manque une.") }
        return
    }
    var metric by rememberSaveable { mutableStateOf(Metric.STEPS) }
    var weekly by rememberSaveable { mutableStateOf(false) }
    var per8h by rememberSaveable { mutableStateOf(false) }
    val hoursScale = metric == Metric.ACTIVE || metric == Metric.STILL
    fun show(v: Double) = if (hoursScale) duration(v.roundToInt()) else number(v.roundToInt())

    Panel {
        PanelTitle("D'une journée à l'autre")
        Choices(Metric.entries.map { it.label }, metric.ordinal, { metric = Metric.entries[it] }, perRow = 2)
        val points = remember(days, metric, weekly, per8h) { if (weekly) Trend.weekly(days, metric, per8h) else Trend.daily(days, metric, per8h) }
        var picked by remember(points.size, weekly) { mutableIntStateOf(points.size - 1) }
        val p = points[picked.coerceIn(points.indices)]
        Column(Modifier.heightIn(min = 52.dp)) {
            val name = if (weekly) "Semaine du ${dayOnly(p.from)}" else dayName(p.from.toString())
            Text(if (p.value == null) "Pas de mesure" else show(p.value) + (if (metric == Metric.STEPS) " pas" else ""), style = MaterialTheme.typography.titleLarge)
            Muted(name + if (weekly && p.days > 0) ", moyenne de ${plural(p.days, "journée")}" else "")
        }
        TrendBars(points, weekly, ::show, hoursScale, picked, { picked = it })
        points.mapNotNull { it.value }.takeIf { it.size > 1 }?.let { Muted("En pointillé, la moyenne : ${show(it.average())}${if (metric == Metric.STEPS) " pas" else ""}.") }
        SwitchRow("Une barre par semaine", null, weekly) { weekly = it }
        SwitchRow("Ramener à 8 h de mesure", "Pour comparer des journées de durées différentes", per8h) { per8h = it }
        if (!weekly && p.days > 0) SideButton("Voir cette journée", { onOpenDay(p.from.toString()) })
    }

    val recent = remember(days) { days.take(14) }
    val used = remember(recent) { (0..23).filter { h -> recent.any { it.movingShare(h) != null } } }
    if (used.isNotEmpty()) {
        val (first, last) = remember(used) { hourWindow(used.first(), used.last()) }
        Panel {
            var cell by remember(recent) { mutableStateOf<Pair<Int, Int>?>(null) }
            PanelTitle("Vos heures actives")
            Column(Modifier.heightIn(min = 44.dp)) {
                val s = cell
                if (s == null) Muted("Part du temps en mouvement, heure par heure. Touchez une case pour la lire.")
                else {
                    val d = recent[s.first]
                    val v = d.movingShare(s.second)
                    Text("${dayName(d.date)}, ${s.second} h à ${s.second + 1} h", style = MaterialTheme.typography.titleSmall)
                    Muted(if (v == null) "Moins de 20 minutes de mesure sur vous" else "En mouvement ${percent(v)} du temps, ${number(d.stepsIn(s.second))} pas")
                }
            }
            HourGrid(recent, first, last, cell, { i, h -> cell = i to h })
            ShadeLegend()
        }
        Panel {
            val shares = remember(recent) { Trend.typicalDay(recent) }
            PanelTitle("Votre journée type")
            TypicalDayBars(shares, first, last)
            val best = shares.indices.filter { shares[it] != null }.maxByOrNull { shares[it]!! }
            if (best != null) Muted("Vous bougez le plus entre $best h et ${best + 1} h : ${percent(shares[best]!!)} du temps, en moyenne sur ${recent.size} journées.")
        }
    }

    Panel {
        PanelTitle("Vos repères")
        val steps = days.maxByOrNull { it.totalSteps }!!
        val walk = days.filter { it.longestWalk != null }.maxByOrNull { it.longestWalk!!.minutes }
        val breaks = days.maxByOrNull { it.breaks }!!
        Record("Journée avec le plus de pas", number(steps.totalSteps), steps.date, onOpenDay)
        if (walk != null) Record("Plus longue marche", duration(walk.longestWalk!!.minutes), walk.date, onOpenDay)
        if (breaks.breaks > 0) Record("Journée avec le plus de pauses actives", number(breaks.breaks), breaks.date, onOpenDay)
        Muted("Parmi les ${days.size} journées présentes sur ce téléphone.")
    }
}

/** Au moins 6 heures affichées, autour des heures mesurées. */
private fun hourWindow(first: Int, last: Int): Pair<Int, Int> {
    var a = first
    var b = last
    while (b - a < 5) { if (b < 23) b++; if (b - a < 5 && a > 0) a-- }
    return a to b
}

private val DAY_ONLY = java.time.format.DateTimeFormatter.ofPattern("d MMMM", java.util.Locale.FRENCH)
private fun dayOnly(d: LocalDate) = d.format(DAY_ONLY)

@Composable
private fun Record(name: String, value: String, date: String, onOpenDay: (String) -> Unit) {
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f)) {
            Muted(name)
            Text(value, style = MaterialTheme.typography.titleLarge)
        }
        TextButton(onClick = { onOpenDay(date) }, contentPadding = PaddingValues(0.dp)) { Text(dayOnly(LocalDate.parse(date))) }
    }
}

@Composable
private fun Explanations(downKnown: Boolean, frontPocket: Boolean, startOpen: Boolean) {
    var open by rememberSaveable { mutableStateOf(startOpen) }
    Panel {
        PanelTitle("Comprendre ces chiffres")
        if (open) {
            Explain("Mouvement (mg)", "L'accélération moyenne de la minute, une fois la pesanteur retirée, en millièmes de g. Assis, elle reste sous 47 mg ; une marche soutenue dépasse 69 mg ; un effort intense, 259 mg.")
            Explain("Pas", "Comptés par l'appli à partir du mouvement, par séquences d'au moins 4 pas. Le chiffre peut différer du podomètre de votre téléphone.")
            Explain("Pause active", "Chaque reprise du mouvement après un moment sans bouger.")
            Explain("Téléphone posé", if (downKnown) "Quand il ne mesure plus rien pendant 10 minutes, il est sans doute sur un meuble : ce temps est mis à part. L'écran « Aujourd'hui » le compte avec « sans bouger »."
                else "Cette journée date d'une version plus ancienne de l'appli : le téléphone posé y compte comme « sans bouger »${if (frontPocket) " et comme « assis »" else ""}.")
            Explain("Précision", "Ces repères viennent d'études faites avec un capteur à la ceinture, pas avec un téléphone en poche. Ils sont indicatifs et ne remplacent pas un avis médical.")
        }
        TextButton(onClick = { open = !open }, contentPadding = PaddingValues(0.dp)) { Text(if (open) "Réduire" else "Voir les explications") }
    }
}

@Composable
private fun Explain(title: String, text: String) = Column {
    Text(title, style = MaterialTheme.typography.titleSmall)
    Text(text, style = MaterialTheme.typography.bodySmall)
}

/** Journées gardées pour les graphiques : environ trois mois de travail. */
private const val MAX_DAYS = 70

@Composable
fun ExploreScreen(prefs: Prefs, storage: Storage, tick: Int) {
    val recording by LiveState.recording.collectAsState()
    var raw by remember { mutableStateOf<List<DayMinutes>?>(null) }
    var days by remember { mutableStateOf<List<DayDetail>?>(null) }
    var view by rememberSaveable { mutableIntStateOf(0) }
    var date by rememberSaveable { mutableStateOf<String?>(null) }
    LaunchedEffect(tick, recording) {
        val known = raw
        val next = withContext(Dispatchers.IO) {
            val old = known?.associateBy { it.date } ?: emptyMap()
            storage.listDays().take(MAX_DAYS).map { d ->
                val size = storage.epochsBytes(d)
                old[d]?.takeIf { it.bytes == size } ?: DayMinutes(d, storage.dayParticipant(d), size, storage.readEpochs(d))
            }
        }
        if (next != known) {
            // un téléphone prêté à plusieurs personnes : chacune ne voit que ses journées
            days = withContext(Dispatchers.Default) { DayDetail.all(next.filter { it.owner == null || it.owner == prefs.participant }) }
            raw = next
        }
    }
    ExploreContent(days, prefs.placement == "poche_avant", view, { view = it }, date, { date = it })
}
