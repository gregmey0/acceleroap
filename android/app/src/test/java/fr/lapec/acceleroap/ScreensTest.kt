package fr.lapec.acceleroap

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onRoot
import com.github.takahirom.roborazzi.captureRoboImage
import fr.lapec.acceleroap.ui.AcceleroTheme
import fr.lapec.acceleroap.ui.CheckContent
import fr.lapec.acceleroap.ui.CheckState
import fr.lapec.acceleroap.ui.DayItem
import fr.lapec.acceleroap.ui.DaysContent
import fr.lapec.acceleroap.ui.ExploreContent
import fr.lapec.acceleroap.ui.HomeContent
import fr.lapec.acceleroap.ui.HomeState
import fr.lapec.acceleroap.ui.OnboardingContent
import fr.lapec.acceleroap.ui.Panel
import fr.lapec.acceleroap.ui.TrendBars
import fr.lapec.acceleroap.ui.duration
import fr.lapec.acceleroap.ui.number
import fr.lapec.acceleroap.ui.OnboardingState
import fr.lapec.acceleroap.ui.SettingsContent
import fr.lapec.acceleroap.ui.SettingsState
import fr.lapec.acceleroap.ui.Step
import fr.lapec.acceleroap.ui.TestResult
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import java.time.ZoneId
import java.time.ZonedDateTime

/** Dessine les vrais écrans de l'appli dans build/ecrans (relecture visuelle et documentation). */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34], qualifiers = "fr-w393dp-h851dp-xhdpi")
class ScreensTest {
    @get:Rule
    val rule = createComposeRule()

    private val zone = ZoneId.systemDefault()
    private fun at(h: Int, m: Int, d: Int = 7) = ZonedDateTime.of(2026, 12, d, h, m, 0, 0, zone).toInstant().toEpochMilli()

    private fun day(until: Int = 480, seed: Int = 1): List<MinuteRecord> {
        val r = java.util.Random(seed.toLong())
        val out = ArrayList<MinuteRecord>()
        var m = 0
        while (m < until) {
            val still = 25 + r.nextInt(60)
            repeat(still) { if (m < until) out.add(MinuteRecord(at(8, 10) + m++ * 60_000L, 1800, 6.0, 5.0, 0, 0, 80.0)) }
            repeat(3 + r.nextInt(7)) { if (m < until) out.add(MinuteRecord(at(8, 10) + m++ * 60_000L, 1800, 55.0, 40.0, 60, 58, 20.0)) }
            repeat(3 + r.nextInt(9)) { if (m < until) out.add(MinuteRecord(at(8, 10) + m++ * 60_000L, 1800, 95.0, 90.0, 108, 107, 15.0)) }
        }
        return out
    }

    private fun shot(name: String, dark: Boolean = false, content: @Composable () -> Unit) {
        rule.setContent { AcceleroTheme(dark) { Surface(Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background) { Box(Modifier.background(MaterialTheme.colorScheme.background)) { content() } } } }
        rule.onRoot().captureRoboImage("build/ecrans/$name.png")
    }

    private fun home(records: List<MinuteRecord>, f: (HomeState) -> HomeState = { it }) =
        f(HomeState("2026-12-07", segments = DayStrip.of(records), summary = DaySummary.from("2026-12-07", records), canUpload = true))

    @Composable
    private fun Home(s: HomeState) = HomeContent(s, {}, {}, {}, {})

    @Test fun accueil_pret() = shot("accueil_pret") { Home(home(emptyList()) { it.copy(phoneChecked = false, summary = null) }) }
    @Test fun accueil_mesure() = shot("accueil_mesure") { Home(home(day(300)) { it.copy(recording = true, sinceMs = at(8, 10), untilMs = at(19, 10), coverage = 1.0) }) }
    @Test fun accueil_mesure_sombre() = shot("accueil_mesure_sombre", true) { Home(home(day(300)) { it.copy(recording = true, sinceMs = at(8, 10), untilMs = at(19, 10), coverage = 1.0) }) }
    @Test fun accueil_etude() = shot("accueil_etude") { Home(home(day(300)) { it.copy(recording = true, showResults = false, sinceMs = at(8, 10), untilMs = at(19, 10), coverage = 0.71) }) }
    @Test fun accueil_termine() = shot("accueil_termine") { Home(home(day()) { it.copy(status = DayStatus.SENT, statusDetail = "le 7 décembre à 17:42") }) }

    private fun days() = listOf(DayStatus.RECORDING to null, DayStatus.SENT to "le 6 décembre à 17:31", DayStatus.WAITING to null, DayStatus.LOCAL to null).mapIndexed { i, (st, d) ->
        val rec = day(if (i == 0) 260 else 470, i + 3)
        val date = "2026-12-0${7 - i}"
        DayItem(date, DaySummary.from(date, rec), DayStrip.of(rec), st, d, 7_900_000)
    }

    @Test fun journees() = shot("journees") { DaysContent(days(), true, true, "", "", "2026-12-06", {}, {}, {}, {}) }
    @Test fun journees_refus() = shot("journees_refus", true) { DaysContent(days().map { if (it.status == DayStatus.WAITING) it.copy(status = DayStatus.REFUSED) else it }, false, true, "le lien d'envoi n'existe plus (expiré ou supprimé)", "", null, {}, {}, {}, {}) }

    @Test fun reglages() = shot("reglages") { SettingsContent(SettingsState("ABC123", true, "08:15", true, "Poche avant du pantalon", false, true, "2.1.0"), {}, {}, {}, {}, {}, {}, {}) }

    // ---- onglet Explorer : écrans hauts pour montrer toute la page
    private val explored by lazy {
        fun minutes(day: Int): List<MinuteRecord> {
            val r = java.util.Random(day * 7L)
            val out = ArrayList<MinuteRecord>()
            val start = at(8, 10 + r.nextInt(25), 1) + (day - 1) * 86_400_000L
            val n = 440 + r.nextInt(70)
            fun put(count: Int, f: () -> MinuteRecord) = repeat(count) { if (out.size < n) out.add(f().copy(startMs = start + out.size * 60_000L)) }
            fun walk(count: Int, pace: Int) = put(count) { val p = pace - 6 + r.nextInt(13); MinuteRecord(0, 1800, 30.0 + p * 0.62 + r.nextInt(14), 70.0, p, p, 18.0, 260.0) }
            walk(5, 108)
            while (out.size < n) {
                when (r.nextInt(6)) {
                    0 -> put(12 + r.nextInt(25)) { MinuteRecord(0, 1800, 1.4, 0.8, 0, 0, 89.0, 1.1 + r.nextInt(3) / 10.0) }                      // posé
                    1 -> put(8 + r.nextInt(14)) { MinuteRecord(0, 1800, 9.0 + r.nextInt(20), 12.0, r.nextInt(12), 0, 14.0, 30.0) }                // debout
                    else -> put(14 + r.nextInt(48)) { MinuteRecord(0, 1800, 4.0 + r.nextInt(9), 5.0, 0, 0, 79.0, 7.0 + r.nextInt(8)) }              // assis
                }
                walk(2 + r.nextInt(5), 55 + r.nextInt(40))
                if (r.nextInt(3) == 0) walk(3 + r.nextInt(9), 98 + r.nextInt(24))
            }
            return out
        }
        // des jours ouvrés, sur trois semaines
        val dates = listOf(16, 17, 18, 15, 14, 11, 10, 9, 8, 7, 4, 3, 2, 1)
        DayDetail.all(dates.map { DayMinutes("2026-12-%02d".format(it), "ABC123", 1L, minutes(it)) })
    }

    @Composable
    private fun Explorer(view: Int, minute: Int? = null, days: List<DayDetail>? = explored, help: Boolean = false) =
        ExploreContent(days, true, view, {}, days?.firstOrNull()?.date, {}, minute, help)

    @Test @Config(qualifiers = "fr-w393dp-h2560dp-xhdpi") fun explorer_journee() = shot("explorer_journee") { Explorer(0, 12 * 60 + 5, help = true) }
    @Test @Config(qualifiers = "fr-w393dp-h2300dp-xhdpi") fun explorer_journee_sombre() = shot("explorer_journee_sombre", true) { Explorer(0) }
    @Test @Config(qualifiers = "fr-w393dp-h2000dp-xhdpi") fun explorer_temps() = shot("explorer_temps") { Explorer(1) }
    @Test @Config(qualifiers = "fr-w320dp-h2300dp-xhdpi") fun explorer_petit_ecran() = shot("explorer_petit_ecran", true) { Explorer(1) }
    @Test fun explorer_semaines() = shot("explorer_semaines") {
        Panel { TrendBars(Trend.weekly(explored, Metric.STILL, true), true, { duration(it.toInt()) }, true, 3, {}); TrendBars(Trend.daily(explored, Metric.BREAKS, false, 5), false, { number(it.toInt()) }, false, 1, {}) }
    }
    @Test fun explorer_vide() = shot("explorer_vide") { Explorer(0, days = emptyList()) }
    @Test @Config(qualifiers = "fr-w320dp-h200dp-xhdpi") fun onglets() = shot("onglets") { TabBar(Tab.shown(true), Tab.EXPLORE) {} }

    private fun check(f: (CheckState) -> CheckState = { it }) = f(CheckState(true, true, true, false, "Samsung", listOf(
        BrandStep("a", "Batterie de l'appli : Non restreinte", "Infos sur l'appli > Batterie > Non restreinte."),
        BrandStep("b", "Appli jamais en veille", "Paramètres > Batterie > Limites d'utilisation en arrière-plan : ajoutez AccéléroAP aux « Applis jamais en veille ».")), setOf("a"), phone = "samsung SM-S911B, Android 15"))

    @Test fun fiabilite() = shot("fiabilite") { CheckContent(check { it.copy(last = TestResult(at(9, 0), false, 0.62, 30, 684, 402, 2)) }, {}, {}, {}, {}, {}, { _, _ -> }, {}, {}) }

    @Composable
    private fun Onb(s: OnboardingState) = OnboardingContent(s, {}, {}, {}, {}, {}, {}, {}, {})

    @Test fun bienvenue() = shot("bienvenue") { Onb(OnboardingState(Step.WELCOME)) }
    @Test fun bienvenue_code() = shot("bienvenue_code") { Onb(OnboardingState(Step.CODE, "ABC123", "cloud.exemple.fr")) }
    @Test fun bienvenue_port() = shot("bienvenue_port") { Onb(OnboardingState(Step.WEAR)) }
    @Test fun bienvenue_autorisations() = shot("bienvenue_autorisations", true) { Onb(OnboardingState(Step.PERMISSIONS, battery = true)) }
}
