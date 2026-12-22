package fr.lapec.acceleroap.ui

import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale
import kotlin.math.roundToInt

private val HHMM: DateTimeFormatter = DateTimeFormatter.ofPattern("HH:mm")
private val DAY: DateTimeFormatter = DateTimeFormatter.ofPattern("EEEE d MMMM", Locale.FRENCH)
private val DAY_HOUR: DateTimeFormatter = DateTimeFormatter.ofPattern("d MMMM 'à' HH:mm", Locale.FRENCH)

fun hourOf(ms: Long): String = if (ms <= 0) "–" else Instant.ofEpochMilli(ms).atZone(ZoneId.systemDefault()).format(HHMM)
fun dayHourOf(ms: Long): String = Instant.ofEpochMilli(ms).atZone(ZoneId.systemDefault()).format(DAY_HOUR)

fun dayName(date: String): String = try {
    LocalDate.parse(date).format(DAY).replaceFirstChar { it.titlecase(Locale.FRENCH) }
} catch (e: Exception) {
    date
}

fun duration(min: Int): String = if (min < 60) "$min min" else "${min / 60} h ${"%02d".format(min % 60)}"
fun number(v: Int): String = String.format(Locale.FRENCH, "%,d", v).replace('\u202F', '\u00A0')
fun percent(v: Double): String = "${(v * 100).roundToInt()} %"
fun megabytes(bytes: Long): String = String.format(Locale.FRENCH, "%.1f Mo", bytes / 1_000_000.0)
fun minSec(s: Long): String = if (s < 60) "$s s" else "${s / 60} min ${"%02d".format(s % 60)} s"
fun plural(n: Int, one: String, many: String = one + "s"): String = "$n ${if (n > 1) many else one}"
