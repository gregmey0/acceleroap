package fr.lapec.trailpoche

import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.asin
import kotlin.math.cos
import kotlin.math.max
import kotlin.math.min
import kotlin.math.pow
import kotlin.math.sin
import kotlin.math.sqrt

/*
 * Calculs « en direct » affichés pendant la course. Ils sont volontairement simples :
 * l'analyse fine (recalage du baromètre sur toute la sortie, segments, pentes) est faite
 * après coup par le moteur commun à l'appli et au logiciel PC (assets/analyse.html).
 * Aucune dépendance Android ici : testable sur ordinateur (test unitaire).
 */

object Geo {
    private const val R = 6371008.8
    fun distance(la1: Double, lo1: Double, la2: Double, lo2: Double): Double {
        val r = PI / 180
        val dla = (la2 - la1) * r
        val dlo = (lo2 - lo1) * r
        val a = sin(dla / 2).pow(2) + cos(la1 * r) * cos(la2 * r) * sin(dlo / 2).pow(2)
        return 2 * R * asin(min(1.0, sqrt(a)))
    }

    /** Altitude « atmosphère standard » (m) à partir de la pression (hPa). */
    fun altitudePression(hPa: Double): Double = 44330.77 * (1 - (hPa / 1013.25).pow(0.190263))
}

/** Biquad RBJ (Q = 1/√2), en continu. */
class Filtre(passeBas: Boolean, fc: Double, fs: Double) {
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
        val w0 = 2 * PI * fc / fs
        val cw = cos(w0)
        val al = sin(w0) / (2 / sqrt(2.0))
        val a0 = 1 + al
        if (passeBas) {
            b0 = (1 - cw) / 2 / a0; b1 = (1 - cw) / a0; b2 = (1 - cw) / 2 / a0
        } else {
            b0 = (1 + cw) / 2 / a0; b1 = -(1 + cw) / a0; b2 = (1 + cw) / 2 / a0
        }
        a1 = -2 * cw / a0
        a2 = (1 - al) / a0
    }

    fun traiter(x: Double): Double {
        val y = b0 * x + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2
        x2 = x1; x1 = x; y2 = y1; y1 = y
        return y
    }

    fun amorcer(v: Double) { x1 = v; x2 = v; y1 = v; y2 = v }
}

/**
 * Détection des pas en direct, quelle que soit l'orientation du téléphone : gravité par
 * passe-bas, projection sur la verticale, passe-bande 0,7–4 Hz, pics au-dessus d'un seuil
 * adaptatif, au moins 0,25 s entre deux pas. Les échantillons doivent arriver à peu près
 * régulièrement (fs nominale).
 */
class DetecteurPas(private val fs: Double, private val surPas: (Long) -> Unit) {
    private val gx = Filtre(true, 0.3, fs)
    private val gy = Filtre(true, 0.3, fs)
    private val gz = Filtre(true, 0.3, fs)
    private val bas = Filtre(true, 4.0, fs)
    private val haut = Filtre(false, 0.7, fs)
    private var amorce = false
    private var p2 = 0.0
    private var p1 = 0.0
    private var tP1 = 0L
    private var moyAbs = 0.0
    private var dernierPas = 0L
    private val alpha = 1.0 / (2.0 * fs)

    /** x, y, z en g ; t en ms. */
    fun ajouter(t: Long, x: Double, y: Double, z: Double) {
        if (!amorce) { gx.amorcer(x); gy.amorcer(y); gz.amorcer(z); amorce = true }
        val ggx = gx.traiter(x)
        val ggy = gy.traiter(y)
        val ggz = gz.traiter(z)
        val gn = sqrt(ggx * ggx + ggy * ggy + ggz * ggz).takeIf { it > 0.1 } ?: 1.0
        val av = (x * ggx + y * ggy + z * ggz) / gn - gn
        val bp = haut.traiter(bas.traiter(av))
        moyAbs += alpha * (abs(bp) - moyAbs)
        // p1 est-il un pic ?
        if (p1 > p2 && p1 >= bp) {
            val seuil = max(SEUIL_MIN_G, moyAbs)
            if (p1 >= seuil && tP1 - dernierPas >= 250) {
                dernierPas = tP1
                surPas(tP1)
            }
        }
        p2 = p1; p1 = bp; tP1 = t
    }

    companion object {
        const val SEUIL_MIN_G = 0.10
    }
}

/** Ce qu'affiche l'écran « Course ». */
data class EtatDirect(
    val enregistrement: Boolean = false,
    val debutMs: Long = 0L,
    val altitude: Double = Double.NaN,
    val altitudeCalee: Boolean = false,
    val dplus: Double = 0.0,
    val dmoins: Double = 0.0,
    val vz: Double = Double.NaN,          // m/h, sur la dernière minute
    val distance: Double = 0.0,           // m
    val vitesse: Double = Double.NaN,     // m/s
    val pente: Double = Double.NaN,       // fraction, sur les 100 derniers mètres
    val cadence: Double = Double.NaN,     // pas/min sur 10 s
    val gpsPrecision: Double = Double.NaN,
    val dernierFixMs: Long = 0L,
    val baro: Boolean = false,
    val gps: Boolean = false,
    val nbReperes: Int = 0,
    val message: String = "",
)

/**
 * Agrège baromètre, GPS et pas en indicateurs affichables. Altitude : baromètre lissé,
 * recalé sur l'altitude GPS quand elle est assez précise (médiane des 30 premiers
 * points, puis suivi lent de la dérive météo).
 */
class CalculDirect {
    private var altBaro = Double.NaN
    private var tBaro = 0L
    private var decalage = Double.NaN
    private val diffs = ArrayList<Double>()
    private var refDplus = Double.NaN
    var dplus = 0.0; private set
    var dmoins = 0.0; private set
    var distance = 0.0; private set
    var vitesse = Double.NaN; private set
    var gpsPrecision = Double.NaN; private set
    var dernierFixMs = 0L; private set
    private var dernierLat = Double.NaN
    private var dernierLon = Double.NaN
    private var tFix = 0L
    private val histAlt = ArrayDeque<Pair<Long, Double>>()   // (t, alt) toutes les secondes
    private val histDist = ArrayDeque<Pair<Double, Double>>() // (distance, alt)
    private val tempsPas = ArrayDeque<Long>()
    private var derniereSeconde = 0L

    val altitude: Double get() = if (decalage.isNaN()) altBaro else altBaro + decalage
    val altitudeCalee: Boolean get() = !decalage.isNaN()

    fun pression(t: Long, hPa: Double) {
        if (hPa < 200 || hPa > 1100) return
        val a = Geo.altitudePression(hPa)
        if (altBaro.isNaN()) altBaro = a
        else {
            val dt = ((t - tBaro).coerceIn(1, 2000)) / 1000.0
            altBaro += (a - altBaro) * min(1.0, dt / 2.0) // lissage ~2 s
        }
        tBaro = t
        if (t - derniereSeconde >= 1000) {
            derniereSeconde = t
            val alt = altitude
            histAlt.addLast(t to alt)
            while (histAlt.isNotEmpty() && t - histAlt.first().first > 70_000) histAlt.removeFirst()
            if (refDplus.isNaN()) refDplus = alt
            if (alt - refDplus >= 2.0) { dplus += alt - refDplus; refDplus = alt }
            else if (refDplus - alt >= 2.0) { dmoins += refDplus - alt; refDplus = alt }
        }
    }

    /** Point GPS. altRef : altitude au-dessus du niveau de la mer si connue, sinon NaN. */
    fun position(t: Long, lat: Double, lon: Double, precision: Double, vitesseDoppler: Double,
                 altRef: Double, precisionV: Double) {
        gpsPrecision = precision
        dernierFixMs = t
        if (precision > 25) return
        if (!dernierLat.isNaN()) {
            val dt = (t - tFix) / 1000.0
            val d = if (!vitesseDoppler.isNaN() && dt in 0.5..3.0) vitesseDoppler * dt
            else Geo.distance(dernierLat, dernierLon, lat, lon)
            if (dt > 0 && dt < 120 && (vitesseDoppler.isNaN() || vitesseDoppler > 0.4)) distance += d
        }
        dernierLat = lat; dernierLon = lon; tFix = t
        vitesse = if (vitesseDoppler.isNaN()) Double.NaN
        else if (vitesse.isNaN()) vitesseDoppler else vitesse + 0.3 * (vitesseDoppler - vitesse)
        // recalage du baromètre
        val bonneAlt = !altRef.isNaN() && (if (!precisionV.isNaN()) precisionV <= 15 else precision <= 12)
        if (bonneAlt && !altBaro.isNaN()) {
            val d = altRef - altBaro
            if (decalage.isNaN()) {
                diffs.add(d)
                if (diffs.size >= 30) {
                    val ancien = altitude
                    decalage = diffs.sorted()[diffs.size / 2]
                    // garder D+/D- cohérents : on décale la référence
                    if (!refDplus.isNaN()) refDplus += altitude - ancien
                    val dec = decalage
                    for (i in histAlt.indices) histAlt[i] = histAlt[i].first to histAlt[i].second + dec
                    for (i in histDist.indices) histDist[i] = histDist[i].first to histDist[i].second + dec
                }
            } else {
                val avant = decalage
                decalage += 0.002 * (d - decalage)
                if (!refDplus.isNaN()) refDplus += decalage - avant
            }
        }
        val alt = altitude
        if (!alt.isNaN()) {
            histDist.addLast(distance to alt)
            while (histDist.size > 2 && distance - histDist.first().first > 120) histDist.removeFirst()
        }
    }

    fun pas(t: Long) {
        tempsPas.addLast(t)
        while (tempsPas.isNotEmpty() && t - tempsPas.first() > 10_000) tempsPas.removeFirst()
    }

    fun instantane(base: EtatDirect, maintenant: Long): EtatDirect {
        while (tempsPas.isNotEmpty() && maintenant - tempsPas.first() > 10_000) tempsPas.removeFirst()
        val cadence = tempsPas.size * 6.0
        var vz = Double.NaN
        if (histAlt.size >= 2) {
            val (t1, a1) = histAlt.first()
            val (t2, a2) = histAlt.last()
            if (t2 - t1 >= 30_000) vz = (a2 - a1) / ((t2 - t1) / 1000.0) * 3600.0
        }
        var pente = Double.NaN
        if (histDist.size >= 2) {
            val (d1, a1) = histDist.first()
            val (d2, a2) = histDist.last()
            if (d2 - d1 >= 60) pente = (a2 - a1) / (d2 - d1)
        }
        val v = if (maintenant - dernierFixMs > 10_000) Double.NaN else vitesse
        return base.copy(
            altitude = altitude, altitudeCalee = altitudeCalee, dplus = dplus, dmoins = dmoins,
            vz = vz, distance = distance, vitesse = v, pente = pente, cadence = cadence,
            gpsPrecision = gpsPrecision, dernierFixMs = dernierFixMs,
        )
    }
}
