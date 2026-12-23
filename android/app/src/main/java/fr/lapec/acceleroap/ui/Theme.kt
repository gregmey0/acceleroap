package fr.lapec.acceleroap.ui

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp
import fr.lapec.acceleroap.R

/** Police conçue pour rester lisible malgré une vue basse (Braille Institute, licence OFL). */
private val Atkinson = FontFamily(
    Font(R.font.atkinson_regular, FontWeight.Normal),
    Font(R.font.atkinson_semibold, FontWeight.Medium),
    Font(R.font.atkinson_semibold, FontWeight.SemiBold),
    Font(R.font.atkinson_bold, FontWeight.Bold),
)

private fun style(size: Int, line: Int, weight: FontWeight = FontWeight.Normal) =
    TextStyle(fontFamily = Atkinson, fontSize = size.sp, lineHeight = line.sp, fontWeight = weight)

private val AppType = Typography(
    displaySmall = style(40, 44, FontWeight.Bold),
    headlineMedium = style(28, 34, FontWeight.Bold),
    headlineSmall = style(24, 30, FontWeight.Bold),
    titleLarge = style(21, 27, FontWeight.Bold),
    titleMedium = style(17, 23, FontWeight.Bold),
    titleSmall = style(15, 20, FontWeight.SemiBold),
    bodyLarge = style(17, 25),
    bodyMedium = style(16, 23),
    bodySmall = style(14, 20),
    labelLarge = style(16, 20, FontWeight.SemiBold),
    labelMedium = style(14, 18, FontWeight.SemiBold),
    labelSmall = style(12, 16, FontWeight.SemiBold),
)

/** Couleurs des données et des états, choisies séparément pour le clair et le sombre. */
@Immutable
data class DataColors(
    val still: Color, val light: Color, val moderate: Color, val vigorous: Color, val down: Color, val recorded: Color, val track: Color,
    val ok: Color, val okSoft: Color, val warn: Color, val warnSoft: Color, val badSoft: Color,
)

private val LightData = DataColors(
    still = Color(0xFF5F95CC), light = Color(0xFFE0A520), moderate = Color(0xFFDF5A1C), vigorous = Color(0xFF95204A), down = Color(0xFFB3C1C7),
    recorded = Color(0xFF0B6470), track = Color(0xFFE3EBED),
    ok = Color(0xFF1A7446), okSoft = Color(0xFFE0F2E8), warn = Color(0xFF8A5300), warnSoft = Color(0xFFFDEFD3), badSoft = Color(0xFFFBE6E4),
)
private val DarkData = DataColors(
    still = Color(0xFF5B8FC6), light = Color(0xFFDBA52C), moderate = Color(0xFFEE6E36), vigorous = Color(0xFFD7588A), down = Color(0xFF56707A),
    recorded = Color(0xFF7CC7D2), track = Color(0xFF24383F),
    ok = Color(0xFF7ED3A4), okSoft = Color(0xFF17382A), warn = Color(0xFFF2BD45), warnSoft = Color(0xFF3B2E12), badSoft = Color(0xFF45201D),
)

val LocalDataColors = staticCompositionLocalOf { LightData }

private val LightScheme = lightColorScheme(
    primary = Color(0xFF0B6470), onPrimary = Color.White, primaryContainer = Color(0xFFD3E9EC), onPrimaryContainer = Color(0xFF063A42),
    secondary = Color(0xFF3F5B63), onSecondary = Color.White, secondaryContainer = Color(0xFFD9E7EA), onSecondaryContainer = Color(0xFF12262C),
    background = Color(0xFFF1F5F6), onBackground = Color(0xFF12262C), surface = Color(0xFFFFFFFF), onSurface = Color(0xFF12262C),
    surfaceVariant = Color(0xFFE6EDEF), onSurfaceVariant = Color(0xFF4A5F67), surfaceContainer = Color(0xFFFFFFFF),
    surfaceContainerHigh = Color(0xFFFFFFFF), surfaceContainerHighest = Color(0xFFE6EDEF), surfaceContainerLow = Color(0xFFF7FAFA),
    outline = Color(0xFF7C9097), outlineVariant = Color(0xFFD0DBDF), error = Color(0xFFA8231C), onError = Color.White,
)
private val DarkScheme = darkColorScheme(
    primary = Color(0xFF7CC7D2), onPrimary = Color(0xFF00363D), primaryContainer = Color(0xFF164A54), onPrimaryContainer = Color(0xFFD3E9EC),
    secondary = Color(0xFFB4CBD1), onSecondary = Color(0xFF1D343A), secondaryContainer = Color(0xFF27424A), onSecondaryContainer = Color(0xFFDCEBEE),
    background = Color(0xFF0E1A1E), onBackground = Color(0xFFE4EEF0), surface = Color(0xFF16262C), onSurface = Color(0xFFE4EEF0),
    surfaceVariant = Color(0xFF24383F), onSurfaceVariant = Color(0xFFA9BDC3), surfaceContainer = Color(0xFF16262C),
    surfaceContainerHigh = Color(0xFF1C2F36), surfaceContainerHighest = Color(0xFF24383F), surfaceContainerLow = Color(0xFF122025),
    outline = Color(0xFF7F959C), outlineVariant = Color(0xFF30474F), error = Color(0xFFFFB4AB), onError = Color(0xFF690005),
)

@Composable
fun AcceleroTheme(dark: Boolean = isSystemInDarkTheme(), content: @Composable () -> Unit) {
    CompositionLocalProvider(LocalDataColors provides if (dark) DarkData else LightData) {
        MaterialTheme(colorScheme = if (dark) DarkScheme else LightScheme, typography = AppType, content = content)
    }
}
