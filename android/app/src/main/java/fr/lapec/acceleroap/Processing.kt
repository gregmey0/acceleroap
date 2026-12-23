package fr.lapec.acceleroap

import java.util.TreeMap
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.acos
import kotlin.math.ceil
import kotlin.math.cos
import kotlin.math.floor
import kotlin.math.max
import kotlin.math.min
import kotlin.math.sin
import kotlin.math.sqrt

/*
 * Traitement « au fil de l'eau » du signal. Ces classes sont la traduction
 * exacte de l'outil d'analyse Python (traitement.py, pas.py, metriques.py) ;
 * leur équivalence est vérifiée par analyse/tests/test_equivalence.py via le
 * portage Python ligne à ligne (analyse/tests/appli_reference.py).
 * Ne modifier l'une qu'en modifiant l'autre.
 */

/** Paramètres partagés avec l'outil d'analyse (config_defaut.toml). */
object Params {
    const val FS = 30                     // grille de rééchantillonnage (Hz)
    const val MAX_GAP_MS = 1000L          // au-delà : pas d'interpolation
    const val STEP_THRESHOLD_G = 0.05
    const val STEP_F_LOW = 0.5
    const val STEP_F_HIGH = 3.0
    const val STEP_MIN_DT_S = 0.25
    const val STEP_MAX_DT_S = 2.0
    const val STEP_MIN_SEQ = 4
    const val MAD_EPOCH_S = 6
    // Seuils utilisés pour l'affichage au participant (Hildebrand hanche, Tudor-Locke)
    const val ENMO_LIGHT_MG = 47.4
    const val ENMO_MODERATE_MG = 69.1
    const val ENMO_VIGOROUS_MG = 258.7
    const val CADENCE_MODERATE = 100
    const val CADENCE_ACTIVE = 20
    // Téléphone posé et posture, pour l'onglet Explorer ([non_port] et [posture] de l'outil)
    const val DOWN_FACTOR = 2.5
    const val DOWN_MAX_MG = 5.0
    const val DOWN_MIN_MINUTES = 10
    const val SITTING_DEG = 45.0
}

/** Filtre biquad (formules RBJ), forme directe I, état initial nul. */
class Biquad(lowPass: Boolean, fc: Double, fs: Double) {
    private val b0: Double
    private val b1: Double
    private val b2: Double
    private val a1: Double
    private val a2: Double
    private var x1 = 0.0
    private var x2 = 0.0
    private var y1 = 0.0
    private var y2 = 0.0

    init {
        val q = 1.0 / sqrt(2.0)
        val w0 = 2.0 * PI * fc / fs
        val cosw = cos(w0)
        val sinw = sin(w0)
        val alpha = sinw / (2.0 * q)
        val a0 = 1.0 + alpha
        if (lowPass) {
            b0 = (1.0 - cosw) / 2.0 / a0
            b1 = (1.0 - cosw) / a0
            b2 = (1.0 - cosw) / 2.0 / a0
        } else {
            b0 = (1.0 + cosw) / 2.0 / a0
            b1 = -(1.0 + cosw) / a0
            b2 = (1.0 + cosw) / 2.0 / a0
        }
        a1 = -2.0 * cosw / a0
        a2 = (1.0 - alpha) / a0
    }

    fun reset() {
        x1 = 0.0; x2 = 0.0; y1 = 0.0; y2 = 0.0
    }

    fun process(x: Double): Double {
        val y = b0 * x + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2
        x2 = x1; x1 = x
        y2 = y1; y1 = y
        return y
    }
}

/**
 * Rééchantillonnage sur la grille absolue t_k = k * 1000 / fs (ms), par
 * interpolation linéaire ; un trou de plus de maxGapMs démarre un nouveau segment.
 */
class Resampler(
    private val fs: Int,
    private val maxGapMs: Long,
    private val onSample: (Double, Double, Double, Double) -> Unit,
    private val onGap: () -> Unit,
) {
    private val step = 1000.0 / fs
    private var hasPrev = false
    private var tPrev = 0L
    private var px = 0.0
    private var py = 0.0
    private var pz = 0.0
    private var kNext = 0L

    private fun start(t: Long, x: Double, y: Double, z: Double) {
        kNext = ceil(t.toDouble() * fs / 1000.0).toLong()
        if (kNext * step == t.toDouble()) {
            onSample(t.toDouble(), x, y, z)
            kNext++
        }
        hasPrev = true
        tPrev = t; px = x; py = y; pz = z
    }

    /** t en ms (UTC), x, y, z en g. */
    fun add(t: Long, x: Double, y: Double, z: Double) {
        if (!hasPrev) {
            start(t, x, y, z); return
        }
        if (t <= tPrev) return
        if (t - tPrev > maxGapMs) {
            onGap()
            start(t, x, y, z)
            return
        }
        val dt = (t - tPrev).toDouble()
        while (kNext * step <= t.toDouble()) {
            val tg = kNext * step
            val f = (tg - tPrev) / dt
            onSample(tg, px + f * (x - px), py + f * (y - py), pz + f * (z - pz))
            kNext++
        }
        tPrev = t; px = x; py = y; pz = z
    }
}

/**
 * Détection des pas : norme - 1 g, passe-bande 0,5–3 Hz, pics > seuil,
 * période réfractaire, séquences d'au moins STEP_MIN_SEQ pas.
 */
class StepDetector(
    fs: Double,
    private val onStep: (Double) -> Unit,
) {
    private val hp = Biquad(false, Params.STEP_F_LOW, fs)
    private val lp = Biquad(true, Params.STEP_F_HIGH, fs)
    private val thr = Params.STEP_THRESHOLD_G
    private val minDt = Params.STEP_MIN_DT_S * 1000.0
    private val maxDt = Params.STEP_MAX_DT_S * 1000.0
    private val minSeq = Params.STEP_MIN_SEQ
    private var n = 0
    private var y1 = 0.0
    private var y2 = 0.0
    private var t1 = 0.0
    private val boutT = ArrayList<Double>()
    private val boutA = ArrayList<Double>()
    private var confirmed = false

    fun reset() {
        hp.reset(); lp.reset()
        n = 0; y1 = 0.0; y2 = 0.0; t1 = 0.0
        boutT.clear(); boutA.clear()
        confirmed = false
    }

    fun add(t: Double, vmMinus1: Double) {
        val y = lp.process(hp.process(vmMinus1))
        if (n >= 2 && y1 > y2 && y1 >= y && y1 > thr) peak(t1, y1)
        y2 = y1; y1 = y; t1 = t
        n++
    }

    private fun peak(t: Double, a: Double) {
        if (boutT.isNotEmpty() && t - boutT.last() < minDt) {
            if (a > boutA.last()) {
                boutT[boutT.size - 1] = t
                boutA[boutA.size - 1] = a
            }
            return
        }
        if (boutT.isNotEmpty() && t - boutT.last() > maxDt) {
            boutT.clear(); boutA.clear(); confirmed = false
        }
        boutT.add(t); boutA.add(a)
        if (confirmed) {
            onStep(t)
            // seule la dernière valeur sert ensuite : on évite que la liste grandisse
            if (boutT.size > 8) {
                val lt = boutT.last(); val la = boutA.last()
                boutT.clear(); boutA.clear(); boutT.add(lt); boutA.add(la)
            }
        } else if (boutT.size >= minSeq) {
            for (tt in boutT) onStep(tt)
            confirmed = true
        }
    }
}

/** Une minute calculée par le téléphone (ligne de epochs_60s.csv). */
data class MinuteRecord(
    val startMs: Long,
    val n: Int,
    val enmoMg: Double,
    val madMg: Double,
    val steps: Int,
    val hwSteps: Int,
    val inclDeg: Double,
    /** Plus grand écart-type des trois axes (mg) ; absent des journées d'avant la version 2.1. */
    val sdMaxMg: Double = Double.NaN,
) {
    /** @param sd faux pour compléter un fichier commencé par une version sans l'écart-type */
    fun toCsv(sd: Boolean = true): String = buildString {
        append(startMs).append(',').append(n).append(',')
        append(fmt(enmoMg)).append(',').append(fmt(madMg)).append(',')
        append(steps).append(',').append(hwSteps).append(',').append(fmt(inclDeg))
        if (sd) append(',').append(fmt(sdMaxMg))
    }

    companion object {
        const val HEADER = "debut_ms,n,enmo_mg,mad_mg,pas,pas_compteur,inclinaison_deg,ecart_type_max_mg"
        private fun fmt(v: Double): String =
            if (v.isNaN()) "" else String.format(java.util.Locale.ROOT, "%.2f", v)

        fun fromCsv(line: String): MinuteRecord? {
            val p = line.split(',')
            if (p.size < 7) return null
            return try {
                MinuteRecord(
                    p[0].toLong(), p[1].toInt(),
                    p[2].toDoubleOrNull() ?: Double.NaN, p[3].toDoubleOrNull() ?: Double.NaN,
                    p[4].toInt(), p[5].toInt(), p[6].toDoubleOrNull() ?: Double.NaN,
                    p.getOrNull(7)?.toDoubleOrNull() ?: Double.NaN,
                )
            } catch (e: NumberFormatException) {
                null
            }
        }
    }
}

/**
 * Cumuls par minute (ENMO, MAD sur 6 s, inclinaison du grand axe, écart-type, pas).
 * Une minute est clôturée 10 s après sa fin, le temps que les pas d'une
 * séquence en cours soient confirmés.
 */
class MinuteAggregator(
    private val fs: Int,
    private val onMinute: (MinuteRecord) -> Unit,
    private val madS: Int = Params.MAD_EPOCH_S,
    private val delayMs: Long = 10_000L,
) {
    private class Acc {
        var n = 0
        var enmo = 0.0
        var sx = 0.0
        var sy = 0.0
        var sz = 0.0
        var qx = 0.0
        var qy = 0.0
        var qz = 0.0
        var madSum = 0.0
        var madN = 0
        var steps = 0
        var hw = 0
    }

    private val minutes = TreeMap<Long, Acc>()
    private var madBin = NONE
    private var madVals = DoubleArray(512)
    private var madCount = 0

    private fun acc(idx: Long): Acc = minutes.getOrPut(idx) { Acc() }

    private fun closeMadBin() {
        if (madBin == NONE) return
        if (madCount >= 0.8 * fs * madS) {
            var s = 0.0
            for (i in 0 until madCount) s += madVals[i]
            val mean = s / madCount
            var d = 0.0
            for (i in 0 until madCount) d += abs(madVals[i] - mean)
            val a = acc(Math.floorDiv(madBin * madS * 1000L, 60000L))
            a.madSum += d / madCount
            a.madN++
        }
        madBin = NONE
        madCount = 0
    }

    fun addSample(t: Double, x: Double, y: Double, z: Double) {
        val vm = sqrt(x * x + y * y + z * z)
        val b = floor(t / (madS * 1000.0)).toLong()
        if (b != madBin) {
            closeMadBin()
            madBin = b
        }
        if (madCount == madVals.size) madVals = madVals.copyOf(madCount * 2)
        madVals[madCount++] = vm
        val a = acc(floor(t / 60000.0).toLong())
        a.n++
        a.enmo += max(vm - 1.0, 0.0)
        a.sx += x; a.sy += y; a.sz += z
        a.qx += x * x; a.qy += y * y; a.qz += z * z
        closeReady(t, false)
    }

    fun addStep(t: Double) {
        acc(floor(t / 60000.0).toLong()).steps++
    }

    fun addHwSteps(tMs: Long, count: Int) {
        acc(Math.floorDiv(tMs, 60000L)).hw += count
    }

    private fun closeReady(t: Double, force: Boolean) {
        while (minutes.isNotEmpty()) {
            val idx = minutes.firstKey()
            if (!force) {
                if (t < (idx + 1) * 60000.0 + delayMs) break
                if (madBin != NONE && Math.floorDiv(madBin * madS * 1000L, 60000L) == idx) break
            }
            val a = minutes.remove(idx) ?: break
            emit(idx, a)
        }
    }

    private fun emit(idx: Long, a: Acc) {
        val n = a.n
        var incl = Double.NaN
        if (n > 0) {
            val mx = a.sx / n; val my = a.sy / n; val mz = a.sz / n
            val norm = sqrt(mx * mx + my * my + mz * mz)
            if (norm > 0) incl = Math.toDegrees(acos(min(1.0, abs(my) / norm)))
        }
        onMinute(
            MinuteRecord(
                startMs = idx * 60000L,
                n = n,
                enmoMg = if (n > 0) a.enmo / n * 1000.0 else Double.NaN,
                madMg = if (a.madN > 0) a.madSum / a.madN * 1000.0 else Double.NaN,
                steps = a.steps,
                hwSteps = a.hw,
                inclDeg = incl,
                sdMaxMg = if (n > 1) 1000.0 * max(sd(a.sx, a.qx, n), max(sd(a.sy, a.qy, n), sd(a.sz, a.qz, n))) else Double.NaN,
            )
        )
    }

    /** À l'arrêt : clôture de tout ce qui reste ouvert. */
    fun flush() {
        closeMadBin()
        closeReady(0.0, true)
    }

    private companion object {
        const val NONE = Long.MIN_VALUE
        fun sd(sum: Double, squares: Double, n: Int): Double = sqrt(max(squares / n - (sum / n) * (sum / n), 0.0) * n / (n - 1))
    }
}
