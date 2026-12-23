package fr.lapec.acceleroap

import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import java.time.temporal.ChronoUnit
import kotlin.math.floor
import kotlin.math.min
import kotlin.math.roundToInt

/*
 * Calculs de l'onglet Explorer, sans dépendance à l'écran. Les règles sont celles de l'outil
 * d'analyse (classification.py, resumes.py) ; seule la règle de non-port de van Hees, qui demande
 * le signal brut, n'est pas appliquée ici.
 */

/** Niveaux d'une minute : 0 à 3 comme la frise (DayStrip), plus les deux cas sans mouvement mesurable. */
const val LEVEL_DOWN = 4        // téléphone posé
const val LEVEL_NONE = -1       // pas de mesure

/** Minutes d'une journée, telles que lues dans le fichier, rangées depuis minuit. */
class DayMinutes(val date: String, val owner: String?, val bytes: Long, records: List<MinuteRecord>, zone: ZoneId = ZoneId.systemDefault()) {
    val measured = BooleanArray(DAY)
    val level = ByteArray(DAY) { LEVEL_NONE.toByte() }
    val enmo = FloatArray(DAY)
    val steps = IntArray(DAY)
    val incl = FloatArray(DAY) { Float.NaN }
    val sd = FloatArray(DAY) { Float.NaN }

    init {
        for ((start, r) in mergeMinutes(records)) {
            val t = Instant.ofEpochMilli(start).atZone(zone)
            val m = t.hour * 60 + t.minute
            steps[m] += r.steps
            if (r.n < Params.FS * 30) continue          // moins de 30 s de signal : minute ignorée
            measured[m] = true
            level[m] = DayStrip.level(r).toByte()
            enmo[m] = if (r.enmoMg.isNaN()) 0f else r.enmoMg.toFloat()
            incl[m] = r.inclDeg.toFloat()
            sd[m] = r.sdMaxMg.toFloat()
        }
    }

    companion object { const val DAY = 1440 }
}

/** Suite de minutes consécutives. */
data class Bout(val start: Int, val minutes: Int) { val end: Int get() = start + minutes }

/** Temps cumulé et nombre de périodes d'une même classe de durée ou de cadence. */
data class Band(val label: String, val minutes: Int, val count: Int = 0)

/** Une journée prête à dessiner. */
class DayDetail(val raw: DayMinutes, downBelowMg: Double?) {
    val date: String get() = raw.date
    val enmo: FloatArray get() = raw.enmo
    val steps: IntArray get() = raw.steps

    /** Faux si la journée ne contient pas l'écart-type : le téléphone posé compte alors comme « sans bouger ». */
    val downKnown = raw.sd.any { !it.isNaN() }
    val level = IntArray(DayMinutes.DAY) { raw.level[it].toInt() }.also { l ->
        if (downBelowMg != null) for (b in runs(DayMinutes.DAY) { raw.measured[it] && raw.sd[it] < downBelowMg }) {
            if (b.minutes >= Params.DOWN_MIN_MINUTES) for (i in b.start until b.end) l[i] = LEVEL_DOWN
        }
    }
    val measured = level.count { it != LEVEL_NONE }
    val totalSteps = steps.sum()
    val first = level.indexOfFirst { it != LEVEL_NONE }.coerceAtLeast(0)
    val end = level.indexOfLast { it != LEVEL_NONE } + 1

    fun minutesAt(l: Int) = level.count { it == l }
    val active = level.count { it == 2 || it == 3 }
    /** Temps mesuré sur soi : le téléphone posé en est exclu. */
    val worn = measured - minutesAt(LEVEL_DOWN)

    val stillBouts: List<Bout> = runs(DayMinutes.DAY) { level[it] == 0 }
    val longestStill: Bout? = stillBouts.maxByOrNull { it.minutes }
    /** Marche continue : au moins 60 pas par minute, sans interruption. */
    val longestWalk: Bout? = runs(DayMinutes.DAY) { steps[it] >= WALK }.maxByOrNull { it.minutes }
    val breaks = (1 until DayMinutes.DAY).count { level[it - 1] == 0 && level[it] in 1..3 }

    /** Cadence moyenne des 30 minutes les plus actives, consécutives ou non (Tudor-Locke). */
    val peak30: Int? = if (worn < 30) null else (steps.sortedDescending().take(30).sum() / 30.0).roundToInt()

    val cadence: List<Band> = CADENCES.mapIndexed { i, (low, label) ->
        val high = CADENCES.getOrNull(i + 1)?.first ?: Int.MAX_VALUE
        Band(label, steps.count { it in low until high })
    }

    val stillness: List<Band> = STILLNESS.mapIndexed { i, (low, label) ->
        val high = STILLNESS.getOrNull(i + 1)?.first ?: Int.MAX_VALUE
        stillBouts.filter { it.minutes in low until high }.let { b -> Band(label, b.sumOf { it.minutes }, b.size) }
    }

    /** Posture, téléphone en poche avant : 1 assis, 0 debout ou en marche, null si inconnue. */
    private fun sitting(m: Int): Boolean? = when {
        level[m] !in 0..3 || raw.incl[m].isNaN() -> null
        else -> raw.incl[m] > Params.SITTING_DEG && steps[m] < Params.CADENCE_ACTIVE
    }
    val sittingMinutes = (0 until DayMinutes.DAY).count { sitting(it) == true }
    val standingStill = (0 until DayMinutes.DAY).count { sitting(it) == false && level[it] == 0 }
    val upMoving = (0 until DayMinutes.DAY).count { sitting(it) == false && level[it] != 0 }
    val standUps = (1 until DayMinutes.DAY).count { sitting(it - 1) == true && sitting(it) == false }

    fun stepsIn(hour: Int) = (hour * 60 until hour * 60 + 60).sumOf { steps[it] }
    fun wornIn(hour: Int) = (hour * 60 until hour * 60 + 60).count { level[it] in 0..3 }
    /** Part du temps en mouvement dans l'heure, null si l'heure est trop peu mesurée. */
    fun movingShare(hour: Int): Double? = wornIn(hour).takeIf { it >= MIN_PER_HOUR }
        ?.let { w -> (hour * 60 until hour * 60 + 60).count { level[it] in 1..3 } / w.toDouble() }

    /** Pas cumulés à la fin de chaque tranche de `step` minutes ; premier point à minuit. */
    fun cumulative(step: Int = CURVE_STEP): IntArray {
        val out = IntArray(DayMinutes.DAY / step + 1)
        for (i in 1 until out.size) out[i] = out[i - 1] + ((i - 1) * step until i * step).sumOf { steps[it] }
        return out
    }

    companion object {
        const val WALK = 60
        const val CURVE_STEP = 10
        const val MIN_PER_HOUR = 20
        private val CADENCES = listOf(20 to "Piétinement", 60 to "Marche lente", 80 to "Marche tranquille", 100 to "Marche soutenue", 120 to "Marche rapide ou course")
        private val STILLNESS = listOf(1 to "Moins de 10 min", 10 to "10 à 29 min", 30 to "30 à 59 min", 60 to "1 h ou plus")

        /** Prépare les journées d'une même personne, de la plus récente à la plus ancienne. */
        fun all(days: List<DayMinutes>): List<DayDetail> {
            val limit = downLimit(days)
            return days.filter { d -> d.measured.any { it } }.sortedByDescending { it.date }.map { DayDetail(it, limit) }
        }

        /**
         * Seuil sous lequel le téléphone est posé (mg) : min(2,5 × bruit du capteur, 5 mg). Le bruit
         * est le 1er centile de l'écart-type par minute, toutes journées confondues.
         */
        fun downLimit(days: List<DayMinutes>): Double? {
            val v = days.flatMap { d -> d.sd.filter { !it.isNaN() } }.map { it.toDouble() }.sorted()
            if (v.size < 30) return null
            val x = 0.01 * (v.size - 1)
            val i = floor(x).toInt()
            val noise = v[i] + (x - i) * (v[min(i + 1, v.size - 1)] - v[i])
            return min(Params.DOWN_FACTOR * noise, Params.DOWN_MAX_MG)
        }

        inline fun runs(n: Int, on: (Int) -> Boolean): List<Bout> {
            val out = ArrayList<Bout>()
            var start = -1
            for (i in 0 until n) {
                if (on(i)) { if (start < 0) start = i } else if (start >= 0) { out.add(Bout(start, i - start)); start = -1 }
            }
            if (start >= 0) out.add(Bout(start, n - start))
            return out
        }
    }
}

/** Ce qu'on peut suivre d'une journée à l'autre. */
enum class Metric(val label: String) {
    STEPS("Pas"), ACTIVE("Marche soutenue"), STILL("Sans bouger"), BREAKS("Pauses actives");

    fun of(d: DayDetail): Int = when (this) {
        STEPS -> d.totalSteps
        ACTIVE -> d.active
        STILL -> d.minutesAt(0)
        BREAKS -> d.breaks
    }

    /** Valeur, ramenée si demandé à 8 h sur soi ; null si la journée est trop courte pour cela (moins de 1 h). */
    fun value(d: DayDetail, per8h: Boolean): Double? =
        if (!per8h) of(d).toDouble() else if (d.worn < 60) null else of(d) * 480.0 / d.worn
}

/** Une barre du suivi : un jour, ou une semaine (moyenne de ses journées mesurées). */
data class TrendPoint(val from: LocalDate, val value: Double?, val days: Int)

object Trend {
    /** Les `n` derniers jours du calendrier jusqu'à la dernière journée mesurée ; les jours sans mesure restent vides. */
    fun daily(days: List<DayDetail>, metric: Metric, per8h: Boolean, n: Int = 14): List<TrendPoint> {
        val last = days.maxOfOrNull { LocalDate.parse(it.date) } ?: return emptyList()
        val by = days.associateBy { it.date }
        return (n - 1 downTo 0).map { back ->
            val date = last.minusDays(back.toLong())
            val v = by[date.toString()]?.let { metric.value(it, per8h) }
            TrendPoint(date, v, if (v == null) 0 else 1)
        }
    }

    /** Moyenne par semaine (du lundi), sur les journées mesurées. */
    fun weekly(days: List<DayDetail>, metric: Metric, per8h: Boolean, n: Int = 8): List<TrendPoint> {
        fun monday(d: LocalDate) = d.minusDays((d.dayOfWeek.value - 1).toLong())
        val last = days.maxOfOrNull { LocalDate.parse(it.date) }?.let(::monday) ?: return emptyList()
        val by = days.groupBy { monday(LocalDate.parse(it.date)) }
        val first = by.keys.min()
        val shown = (ChronoUnit.WEEKS.between(first, last).toInt() + 1).coerceIn(4, n)
        return (shown - 1 downTo 0).map { back ->
            val w = last.minusWeeks(back.toLong())
            val v = by[w].orEmpty().mapNotNull { metric.value(it, per8h) }
            TrendPoint(w, if (v.isEmpty()) null else v.average(), v.size)
        }
    }

    /** Courbe moyenne des pas cumulés des autres journées ; null s'il y en a moins de 3. */
    fun usual(days: List<DayDetail>, except: String): Pair<DoubleArray, Int>? {
        val curves = days.filter { it.date != except }.take(20).map { it.cumulative() }
        if (curves.size < 3) return null
        return DoubleArray(curves[0].size) { i -> curves.sumOf { it[i] } / curves.size.toDouble() } to curves.size
    }

    /** Part du temps en mouvement, heure par heure, moyenne des journées où l'heure est mesurée. */
    fun typicalDay(days: List<DayDetail>): Array<Double?> =
        Array(24) { h -> days.mapNotNull { it.movingShare(h) }.takeIf { it.isNotEmpty() }?.average() }
}
