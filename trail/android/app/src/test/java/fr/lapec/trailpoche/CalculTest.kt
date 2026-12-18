package fr.lapec.trailpoche

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.sin

class CalculTest {
    @Test
    fun altitudeStandard() {
        assertEquals(0.0, Geo.altitudePression(1013.25), 0.01)
        assertEquals(1000.0, Geo.altitudePression(898.75), 3.0)
    }

    @Test
    fun distanceHaversine() {
        // 1/1000 de degré de latitude ≈ 111 m
        assertEquals(111.2, Geo.distance(44.0, 4.8, 44.001, 4.8), 0.3)
    }

    /** Course simulée à 170 pas/min, téléphone de travers : la cadence doit être retrouvée. */
    @Test
    fun cadenceQuelleQueSoitLOrientation() {
        val fs = 100.0
        var nb = 0
        val d = DetecteurPas(fs) { nb++ }
        val f = 170.0 / 60.0
        val n = (60 * fs).toInt()
        val a = 0.7; val b = 0.5 // téléphone incliné
        for (i in 0 until n) {
            val t = i / fs
            val av = 0.8 * cos(2 * PI * f * t)
            val up = 1.0 + av
            // vecteur vertical exprimé dans le repère du téléphone (rotation fixe)
            val x = up * sin(a) * cos(b)
            val y = up * sin(a) * sin(b)
            val z = up * cos(a)
            d.ajouter((t * 1000).toLong(), x, y, z)
        }
        assertTrue("pas détectés : $nb", nb in 160..175)
    }

    @Test
    fun deniveleEtRecalage() {
        val c = CalculDirect()
        var t = 0L
        // montée de 100 m en 10 min à pression décroissante, GPS précis à 350 m au départ
        for (s in 0..600) {
            val alt = 300.0 + s / 6.0
            val p = 1013.25 * Math.pow(1 - alt / 44330.77, 1 / 0.190263)
            for (k in 0 until 10) { c.pression(t, p); t += 100 }
            c.position(t, 44.0 + s * 1e-5, 4.8, 4.0, 1.0, alt + 50.0, 5.0)
        }
        val e = c.instantane(EtatDirect(), t)
        assertTrue(e.altitudeCalee)
        assertEquals(450.0, e.altitude, 3.0)
        assertEquals(100.0, e.dplus, 4.0)
        assertEquals(600.0, e.vz, 60.0)
    }
}
