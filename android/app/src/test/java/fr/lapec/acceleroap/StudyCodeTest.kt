package fr.lapec.acceleroap

import android.content.Context
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Assert.assertThrows
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.annotation.Config
import java.io.File
import java.util.zip.ZipFile

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34])
class StudyCodeTest {
    private val ctx: Context get() = RuntimeEnvironment.getApplication()

    // même exemple que analyse/tests/test_logiciel.py (test_code_qr)
    private val sample = "ACCELEROAP1:eyJjIjoiQUJDMTIzIiwiZSI6MSwiaCI6MTEsImoiOjEsImsiOiIyNDY4IiwibCI6InBvY2hlX2F2YW50IiwicCI6IsOpdMOpIiwiciI6IjA4OjE1IiwidSI6Imh0dHBzOi8vY2xvdWQuZXhlbXBsZS5mci9zL0FiQ2QxMjM0In0"

    @Test
    fun litLeCodeDuLogiciel() {
        val c = StudyCode.parse(sample)
        assertEquals("ABC123", c.participant)
        assertEquals("cloud.exemple.fr", c.server)
        val p = Prefs(ctx)
        c.apply(p)
        assertEquals("été", p.dropPassword)
        assertEquals("https://cloud.exemple.fr/s/AbCd1234", p.dropUrl)
        assertEquals(false, p.showResults)
        assertEquals(11, p.maxHours)
        assertTrue(p.reminderEnabled && p.reminderHour == 8 && p.reminderMinute == 15 && p.reminderWeekdaysOnly)
        assertEquals("2468", p.pin)
    }

    @Test
    fun refuseLesAutresCodes() {
        for (bad in listOf("https://exemple.fr", "ACCELEROAP1:@@@", "ACCELEROAP1:e30x", ""))
            assertThrows(IllegalArgumentException::class.java) { StudyCode.parse(bad) }
        // lien non chiffré : refusé
        val http = android.util.Base64.encodeToString("""{"u":"http://x.fr/s/abc"}""".toByteArray(), android.util.Base64.URL_SAFE or android.util.Base64.NO_WRAP)
        assertThrows(IllegalArgumentException::class.java) { StudyCode.parse("ACCELEROAP1:$http") }
    }

    @Test
    fun uneJourneeGardeLeCodeDeLaPersonneMesuree() {
        val p = Prefs(ctx)
        val s = Storage(ctx)
        p.participant = "AAA111"
        s.bindDay("2026-12-07", "AAA111")
        File(s.dayDir("2026-12-07"), "epochs_60s.csv").writeText(MinuteRecord.HEADER + "\n")
        p.participant = "BBB222"                       // le téléphone passe à une autre personne
        s.bindDay("2026-12-07", "BBB222")              // sans effet : déjà attribuée
        s.bindDay("2026-12-08", "BBB222")
        File(s.dayDir("2026-12-08"), "epochs_60s.csv").writeText(MinuteRecord.HEADER + "\n")
        assertEquals("AAA111", s.dayParticipant("2026-12-07"))
        val out = File(ctx.cacheDir, "t.zip")
        s.buildZip(p, listOf("2026-12-07", "2026-12-08"), null, out)
        val names = ZipFile(out).use { z -> z.entries().asSequence().map { it.name }.toSet() }
        assertEquals(setOf("AcceleroAP_AAA111/meta.json", "AcceleroAP_AAA111/2026-12-07/epochs_60s.csv",
            "AcceleroAP_BBB222/meta.json", "AcceleroAP_BBB222/2026-12-08/epochs_60s.csv"), names)
        ZipFile(out).use { z -> assertTrue(z.getInputStream(z.getEntry("AcceleroAP_AAA111/meta.json")).bufferedReader().readText().contains("\"participant\": \"AAA111\"")) }
    }

    @Test
    fun demarrageBloque() {
        val p = Prefs(ctx)
        val s = Storage(ctx)
        p.participant = "AB1"
        assertTrue(RecordingService.blocker(p, s)!!.contains("3 lettres"))
        p.participant = "CCC333"
        assertNull(RecordingService.blocker(p, s))
        s.bindDay(java.time.LocalDate.now().toString(), "DDD444")
        assertTrue(RecordingService.blocker(p, s)!!.contains("DDD444"))
    }

    @Test
    fun remiseALaMainEtOubli() {
        val p = Prefs(ctx)
        p.pendingDays = setOf("2026-12-07", "2026-12-08")
        p.markDelivered(listOf("2026-12-07"), 50)
        assertEquals(50L, p.deliveredAt("2026-12-07"))
        assertEquals(setOf("2026-12-08"), p.pendingDays)
        p.markSent("2026-12-08", 60)
        p.forgetDays(listOf("2026-12-07", "2026-12-08"))
        assertNull(p.deliveredAt("2026-12-07"))
        assertNull(p.sentAt("2026-12-08"))
    }
}
