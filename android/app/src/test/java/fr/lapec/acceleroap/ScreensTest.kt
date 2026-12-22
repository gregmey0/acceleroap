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
import fr.lapec.acceleroap.ui.HomeContent
import fr.lapec.acceleroap.ui.HomeState
import fr.lapec.acceleroap.ui.OnboardingContent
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

    @Test fun reglages() = shot("reglages") { SettingsContent(SettingsState("ABC123", true, "08:15", true, "Poche avant du pantalon", false, true, "2.0.0"), {}, {}, {}, {}, {}, {}, {}) }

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
