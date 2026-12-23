package fr.lapec.acceleroap

import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.LocalDate
import java.time.ZoneId

/** Calculs de l'onglet Explorer, sur des journées dont on connaît le contenu minute par minute. */
class InsightsTest {
    private val zone = ZoneId.of("Europe/Paris")

    /** Chaque bloc : nombre de minutes, ENMO, pas par minute, inclinaison, écart-type. */
    private class Block(val n: Int, val enmo: Double, val steps: Int, val incl: Double, val sd: Double)
    private fun sit(n: Int) = Block(n, 6.0, 0, 80.0, 8.0)
    private fun stand(n: Int) = Block(n, 12.0, 4, 10.0, 25.0)
    private fun walk(n: Int, pace: Int = 110) = Block(n, 95.0, pace, 15.0, 300.0)
    private fun down(n: Int) = Block(n, 1.0, 0, 89.0, 1.0)

    private fun records(date: String, vararg blocks: Block): List<MinuteRecord> {
        var t = LocalDate.parse(date).atTime(9, 0).atZone(zone).toInstant().toEpochMilli()
        return blocks.flatMap { b -> List(b.n) { MinuteRecord(t, 1800, b.enmo, 0.0, b.steps, 0, b.incl, b.sd).also { t += 60_000 } } }
    }
    private fun day(date: String, vararg blocks: Block) = DayMinutes(date, null, 1L, records(date, *blocks), zone)

    @Test
    fun uneJournee() {
        val rec = records("2026-12-07", sit(40), walk(5), stand(10), down(30), sit(12), walk(20, 125), sit(65))
        val d = DayDetail.all(listOf(DayMinutes("2026-12-07", null, 1L, rec, zone))).single()
        assertEquals(182, d.measured)
        assertEquals(30, d.minutesAt(LEVEL_DOWN))
        assertEquals(152, d.worn)
        assertEquals(40 + 10 + 12 + 65, d.minutesAt(0))
        assertEquals(25, d.active)
        assertEquals(5 * 110 + 10 * 4 + 20 * 125, d.totalSteps)
        // le téléphone posé interrompt une immobilité : 10 min debout, puis 12 min assis
        assertEquals(listOf(40, 10, 12, 65), d.stillBouts.map { it.minutes })
        assertEquals(Bout(9 * 60 + 117, 65), d.longestStill)
        assertEquals(Bout(9 * 60 + 97, 20), d.longestWalk)
        assertEquals(2, d.breaks)
        assertEquals(listOf(0 to 0, 22 to 2, 40 to 1, 65 to 1), d.stillness.map { it.minutes to it.count })
        assertEquals(listOf(0, 0, 0, 5, 20), d.cadence.map { it.minutes })
        assertEquals((20 * 125 + 5 * 110 + 5 * 4) / 30, d.peak30!!, 1)
        assertEquals(40 + 12 + 65, d.sittingMinutes)
        assertEquals(10, d.standingStill)
        assertEquals(25, d.upMoving)
        assertEquals(2, d.standUps)
        assertEquals(5 / 55.0, d.movingShare(9)!!, 1e-9)        // 9 h : 40 assis, 5 marche, 10 debout, 5 posé
        assertNull(d.movingShare(8))
        val c = d.cumulative()
        assertEquals(0, c[9 * 6])
        assertEquals(d.totalSteps, c.last())
        assertTrue(c.toList().zipWithNext().all { (a, b) -> b >= a })
        // mêmes chiffres que l'écran d'accueil, au temps posé près
        val s = DaySummary.from("2026-12-07", rec, zone)
        assertEquals(s.steps, d.totalSteps)
        assertEquals(s.activeMinutes, d.active)
        assertEquals(s.stillMinutes, d.minutesAt(0) + d.minutesAt(LEVEL_DOWN))
        assertArrayEquals(s.stepsByHour, IntArray(24) { d.stepsIn(it) })
    }

    private fun assertEquals(want: Int, got: Int, within: Int) = assertTrue("$got au lieu de $want", kotlin.math.abs(want - got) <= within)

    @Test
    fun telephonePose() {
        // bruit de 1 mg : seuil à 2,5 mg ; moins de 10 min consécutives ne suffisent pas
        assertEquals(2.5, DayDetail.downLimit(listOf(day("2026-12-07", sit(50), down(30))))!!, 1e-6)
        assertEquals(5.0, DayDetail.downLimit(listOf(day("2026-12-07", sit(50), walk(10))))!!, 1e-6)
        assertNull(DayDetail.downLimit(listOf(day("2026-12-07", sit(20)))))
        val d = DayDetail.all(listOf(day("2026-12-07", sit(50), down(9), walk(3), down(10)))).single()
        assertEquals(10, d.minutesAt(LEVEL_DOWN))
        // journée d'une version sans écart-type : rien n'est mis à part, et on le dit
        val old = DayDetail.all(listOf(DayMinutes("2026-12-07", null, 1L, records("2026-12-07", sit(50), down(30)).map { it.copy(sdMaxMg = Double.NaN) }, zone))).single()
        assertFalse(old.downKnown)
        assertEquals(80, old.minutesAt(0))
    }

    @Test
    fun suivi() {
        val days = DayDetail.all(listOf("2026-12-07" to 10, "2026-12-08" to 20, "2026-12-10" to 30, "2026-12-15" to 40).map { (date, n) -> day(date, sit(60), walk(n, 100), sit(60)) })
        assertEquals("2026-12-15", days.first().date)
        val daily = Trend.daily(days, Metric.STEPS, false)
        assertEquals(14, daily.size)
        assertEquals(LocalDate.parse("2026-12-02"), daily.first().from)
        assertEquals(listOf(1000.0, 2000.0, null, 3000.0), daily.subList(5, 9).map { it.value })
        val weekly = Trend.weekly(days, Metric.STEPS, false)
        assertEquals(listOf(null, null, 2000.0, 4000.0), weekly.map { it.value })
        assertEquals(listOf(0, 0, 3, 1), weekly.map { it.days })
        assertEquals(1000 * 480 / 130.0, Metric.STEPS.value(days.last(), true)!!, 1e-9)
        val (curve, n) = Trend.usual(days, "2026-12-15")!!
        assertEquals(3, n)
        assertEquals(2000.0, curve.last(), 1e-9)
        assertNull(Trend.usual(days, "").takeIf { days.size < 3 })
        assertNull(Trend.usual(days.take(3), "2026-12-15"))
        val typical = Trend.typicalDay(days)
        assertEquals(0.0, typical[9]!!, 1e-9)
        assertEquals(listOf(10, 20, 30, 40).map { it / 60.0 }.average(), typical[10]!!, 1e-9)
    }

    @Test
    fun fichierDesMinutes() {
        val r = MinuteRecord(1000L, 1800, 5.5, 4.25, 3, 2, 80.0, 6.5)
        assertEquals(r, MinuteRecord.fromCsv(r.toCsv()))
        assertEquals(MinuteRecord.HEADER.count { it == ',' }, r.toCsv().count { it == ',' })
        // ligne d'avant la version 2.1 : lue, sans écart-type
        assertTrue(MinuteRecord.fromCsv(r.toCsv(sd = false))!!.sdMaxMg.isNaN())
    }

    @Test
    fun ongletsEnModeEtude() {
        assertEquals(listOf(Tab.TODAY, Tab.DAYS, Tab.SETTINGS), Tab.shown(showResults = false))
        assertEquals(Tab.entries.toList(), Tab.shown(showResults = true))
    }

    @Test
    fun graduations() {
        assertEquals(5000.0, fr.lapec.acceleroap.ui.niceStep(11_000.0), 1e-9)
        assertEquals(1.0, fr.lapec.acceleroap.ui.niceStep(2.0), 1e-9)
        assertEquals(5.0, fr.lapec.acceleroap.ui.niceStep(7.0), 1e-9)
        assertEquals(120.0, fr.lapec.acceleroap.ui.hourStep(330.0), 1e-9)
    }
}
