package fr.lapec.acceleroap

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.util.zip.GZIPInputStream
import kotlin.math.sqrt

/** Le vrai code de l'appli donne les mêmes minutes que l'outil d'analyse (référence créée par analyse/tests/reference_kotlin.py). */
class ProcessingTest {
    private fun res(name: String) = javaClass.classLoader!!.getResourceAsStream(name)!!

    @Test
    fun memesMinutesQueLOutilDAnalyse() {
        val got = ArrayList<MinuteRecord>()
        val agg = MinuteAggregator(Params.FS, { got.add(it) })
        val det = StepDetector(Params.FS.toDouble()) { agg.addStep(it) }
        val rs = Resampler(Params.FS, Params.MAX_GAP_MS,
            { t, x, y, z -> agg.addSample(t, x, y, z); det.add(t, sqrt(x * x + y * y + z * z) - 1.0) }, { det.reset() })
        GZIPInputStream(res("signal_reference.csv.gz")).bufferedReader().forEachLine { l ->
            val p = l.split(',')
            rs.add(p[0].toLong(), p[1].toInt() / 1000.0, p[2].toInt() / 1000.0, p[3].toInt() / 1000.0)
        }
        agg.flush()
        val want = res("minutes_reference.csv").bufferedReader().readLines().drop(1).map { it.split(',') }
        assertEquals(want.size, got.size)
        assertTrue(want.sumOf { it[4].toInt() } > 500)
        want.zip(got).forEach { (w, g) ->
            assertEquals(w[0].toLong(), g.startMs)
            assertEquals("échantillons ${w[0]}", w[1].toInt(), g.n)
            assertEquals("ENMO ${w[0]}", w[2].toDouble(), g.enmoMg, 0.01)
            if (w[3].isNotEmpty()) assertEquals("MAD ${w[0]}", w[3].toDouble(), g.madMg, 0.01)
            assertEquals("pas ${w[0]}", w[4].toInt(), g.steps)
            assertEquals("inclinaison ${w[0]}", w[5].toDouble(), g.inclDeg, 0.05)
            assertEquals("écart-type ${w[0]}", w[6].toDouble(), g.sdMaxMg, 0.01)
        }
    }

    @Test
    fun etatsDEnvoi() {
        fun st(rec: Boolean = false, pend: Boolean = false, ref: Boolean = false, sent: Long? = null, del: Long? = null, last: Long = 100) = DayStatus.of(rec, pend, ref, sent, del, last)
        assertEquals(DayStatus.SENT, st(sent = 150))
        assertEquals("mesures ajoutées après l'envoi", DayStatus.LOCAL, st(sent = 150, last = 200))
        assertEquals(DayStatus.WAITING, st(pend = true, sent = 150, last = 200))
        assertEquals(DayStatus.REFUSED, st(pend = true, ref = true))
        assertEquals(DayStatus.DELIVERED, st(del = 120))
        assertEquals(DayStatus.LOCAL, st(del = 120, last = 130))
        assertEquals(DayStatus.RECORDING, st(rec = true, sent = 150))
        assertEquals(setOf(DayStatus.SENT, DayStatus.DELIVERED), DayStatus.entries.filter { it.erasable }.toSet())
    }

    @Test
    fun friseDeLaJournee() {
        val zone = java.time.ZoneId.of("Europe/Paris")
        val t0 = java.time.ZonedDateTime.of(2026, 12, 7, 9, 0, 0, 0, zone).toInstant().toEpochMilli()
        fun m(i: Int, enmo: Double, steps: Int = 0, n: Int = 1800) = MinuteRecord(t0 + i * 60_000L, n, enmo, 0.0, steps, 0, 0.0)
        val s = DayStrip.of(listOf(m(0, 5.0), m(1, 6.0), m(2, 80.0), m(3, 20.0, 110), m(4, 300.0), m(5, 5.0, n = 100), m(6, 50.0)), zone)
        assertEquals(listOf(Segment(540, 2, 0), Segment(542, 2, 2), Segment(544, 1, 3), Segment(546, 1, 1)), s)
        // mode étude : rien ne distingue les niveaux d'activité
        assertEquals(listOf(Segment(540, 5, 0), Segment(546, 1, 0)), fr.lapec.acceleroap.ui.mergeContiguous(s))
    }
}
