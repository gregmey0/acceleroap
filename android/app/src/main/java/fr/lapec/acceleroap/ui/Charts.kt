package fr.lapec.acceleroap.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.detectHorizontalDragGestures
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.inset
import androidx.compose.ui.graphics.lerp
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.TextLayoutResult
import androidx.compose.ui.text.TextMeasurer
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.drawText
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import fr.lapec.acceleroap.DayDetail
import fr.lapec.acceleroap.LEVEL_DOWN
import fr.lapec.acceleroap.LEVEL_NONE
import fr.lapec.acceleroap.Params
import fr.lapec.acceleroap.TrendPoint
import java.time.LocalDate
import kotlin.math.ceil
import kotlin.math.floor
import kotlin.math.log10
import kotlin.math.max
import kotlin.math.pow

/* Graphiques de l'onglet Explorer, dessinés sans bibliothèque. Mêmes couleurs que la frise. */

/** Couleur d'un niveau, téléphone posé compris. */
fun DataColors.of(level: Int): Color = when (level) {
    0 -> still
    1 -> light
    2 -> moderate
    3 -> vigorous
    LEVEL_DOWN -> down
    else -> track
}

fun levelName(level: Int): String = when (level) {
    0 -> "Sans bouger"
    1 -> "Activité légère"
    2 -> "Marche soutenue"
    3 -> "Intense"
    LEVEL_DOWN -> "Téléphone posé"
    else -> "Pas de mesure"
}

/** Graduation ronde et entière (1, 2, 5, 10, 20, 25, 50…) telle que `parts` graduations couvrent `max`. */
fun niceStep(max: Double, parts: Int = 3): Double {
    val raw = (max / parts).coerceAtLeast(1e-9)
    val p = 10.0.pow(floor(log10(raw)).coerceAtLeast(0.0))
    return (if (p < 10) listOf(1.0, 2.0, 5.0, 10.0) else listOf(1.0, 2.0, 2.5, 5.0, 10.0)).first { it * p >= raw * 0.999 } * p
}

private fun DrawScope.label(tm: TextMeasurer, text: String, style: TextStyle, centerX: Float, top: Float) {
    val l = tm.measure(text, style)
    drawText(l, topLeft = Offset((centerX - l.size.width / 2f).coerceIn(0f, max(0f, size.width - l.size.width)), top))
}

/** Heures sous un graphique, avec un trait léger tous les 2 ou 3 h. */
private fun DrawScope.hours(tm: TextMeasurer, style: TextStyle, grid: Color, from: Int, to: Int, plot: Float) {
    val step = if (to - from > 600) 180 else 120
    var m = from
    while (m <= to) {
        val x = size.width * (m - from) / (to - from)
        drawLine(grid, Offset(x, 0f), Offset(x, plot), 1.dp.toPx())
        label(tm, "${m / 60} h", style, x, plot + 4.dp.toPx())
        m += step
    }
}

private fun DrawScope.dashes(color: Color, y: Float) =
    drawLine(color, Offset(0f, y), Offset(size.width, y), 1.5.dp.toPx(), pathEffect = PathEffect.dashPathEffect(floatArrayOf(6.dp.toPx(), 5.dp.toPx())))

/** Graduations d'un axe vertical et la place à leur laisser à gauche des barres. */
private class Scale(val ticks: List<Pair<Double, TextLayoutResult>>, val top: Double, val gutter: Float)

@Composable
private fun rememberScale(max: Double, step: Double, tm: TextMeasurer, style: TextStyle, format: (Double) -> String): Scale {
    val space = with(LocalDensity.current) { 8.dp.toPx() }
    val n = ceil(max / step - 1e-9).toInt().coerceAtLeast(1)
    val ticks = (0..n).map { it * step to tm.measure(format(it * step), style) }
    return Scale(ticks, n * step, ticks.maxOf { it.second.size.width } + space)
}

private fun DrawScope.scale(s: Scale, grid: Color, plot: Float) {
    for ((v, l) in s.ticks) {
        val y = (plot * (1 - v / s.top)).toFloat()
        drawLine(grid, Offset(s.gutter, y), Offset(size.width, y), 1.dp.toPx())
        drawText(l, topLeft = Offset(s.gutter - 6.dp.toPx() - l.size.width, (y - l.size.height / 2f).coerceAtLeast(0f)))
    }
}

enum class MinuteMetric { MOVEMENT, STEPS }

/** La journée minute par minute. On touche ou on glisse le doigt pour lire une minute. */
@Composable
fun MinuteChart(d: DayDetail, metric: MinuteMetric, from: Int, to: Int, selected: Int?, onSelect: (Int) -> Unit, modifier: Modifier = Modifier) {
    val c = LocalDataColors.current
    val scheme = MaterialTheme.colorScheme
    val tm = rememberTextMeasurer()
    val style = MaterialTheme.typography.labelSmall.copy(color = scheme.onSurfaceVariant)
    val pick by rememberUpdatedState(onSelect)
    fun value(m: Int): Float = if (metric == MinuteMetric.MOVEMENT) d.enmo[m] else d.steps[m].toFloat()
    // un choc isolé ne doit pas écraser le reste : l'échelle suit le 99e centile
    val shown = (from until minOf(to, 1440)).filter { d.level[it] != LEVEL_NONE }.map { value(it) }.sorted()
    val high = (shown.getOrNull((shown.size * 0.99).toInt()) ?: 0f) * 1.08f
    val top = max(high, if (metric == MinuteMetric.MOVEMENT) 120f else 130f)
    fun minute(x: Float, width: Int) = (from + (to - from) * x / width.coerceAtLeast(1)).toInt().coerceIn(from, minOf(to, 1440) - 1)
    Canvas(modifier.fillMaxWidth().height(196.dp)
        .semantics { contentDescription = "Graphique minute par minute de la journée. ${duration(d.minutesAt(0))} sans bouger, ${duration(d.active)} de marche soutenue." }
        .pointerInput(from, to) { detectTapGestures { pick(minute(it.x, size.width)) } }
        .pointerInput(from, to) { detectHorizontalDragGestures { change, _ -> change.consume(); pick(minute(change.position.x, size.width)) } }) {
        val plot = size.height - 22.dp.toPx()
        val k = size.width / (to - from)
        hours(tm, style, scheme.outlineVariant, from, to, plot)
        for (m in from until minOf(to, 1440)) {
            val l = d.level[m]
            if (l == LEVEL_NONE) continue
            val h = (plot * value(m) / top).coerceIn(3.dp.toPx(), plot)
            drawRect(c.of(l), Offset((m - from) * k, plot - h), Size(k + 0.4f, h))
        }
        dashes(scheme.onSurface, plot * (1 - (if (metric == MinuteMetric.MOVEMENT) Params.ENMO_MODERATE_MG.toFloat() else Params.CADENCE_MODERATE.toFloat()) / top))
        drawLine(scheme.outline, Offset(0f, plot), Offset(size.width, plot), 1.dp.toPx())
        if (selected != null && selected in from until to) {
            val x = (selected - from + 0.5f) * k
            drawLine(scheme.onSurface, Offset(x, 0f), Offset(x, plot), 2.dp.toPx())
            drawCircle(scheme.onSurface, 5.dp.toPx(), Offset(x, plot))
        }
    }
}

/** Anneau de répartition : le total au centre, le détail dans la légende. */
@Composable
fun Donut(parts: List<Pair<Int, Color>>, center: String, sub: String, modifier: Modifier = Modifier) {
    val total = parts.sumOf { it.first }.coerceAtLeast(1)
    val used = parts.filter { it.first > 0 }
    Box(modifier.aspectRatio(1f), contentAlignment = Alignment.Center) {
        Canvas(Modifier.fillMaxWidth().aspectRatio(1f)) {
            val w = 22.dp.toPx()
            val gap = if (used.size > 1) 360f * 2.dp.toPx() / (Math.PI.toFloat() * (size.width - w)) else 0f
            var a = -90f
            for ((v, color) in used) {
                val sweep = 360f * v / total
                drawArc(color, a + gap / 2, (sweep - gap).coerceAtLeast(0.8f), false, Offset(w / 2, w / 2), Size(size.width - w, size.height - w), style = Stroke(w))
                a += sweep
            }
        }
        Column(horizontalAlignment = Alignment.CenterHorizontally) {
            Text(center, style = MaterialTheme.typography.titleLarge)
            Text(sub, style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
}

/** Ligne de légende : couleur, nom, durée. */
@Composable
fun LegendRow(color: Color, name: String, value: String) {
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        Box(Modifier.size(12.dp).background(color, RoundedCornerShape(3.dp)))
        Spacer(Modifier.width(8.dp))
        Text(name, Modifier.weight(1f), style = MaterialTheme.typography.bodySmall)
        Text(value, style = MaterialTheme.typography.labelMedium)
    }
}

/** Barre empilée : parts d'un tout, séparées par un filet. */
@Composable
fun ShareBar(parts: List<Pair<Int, Color>>, modifier: Modifier = Modifier) {
    val used = parts.filter { it.first > 0 }
    Row(modifier.fillMaxWidth().height(26.dp).clip(RoundedCornerShape(6.dp)), horizontalArrangement = Arrangement.spacedBy(2.dp)) {
        for ((v, color) in used) Box(Modifier.weight(v.toFloat()).height(26.dp).background(color))
    }
}

/** Barre horizontale avec son nom au-dessus et sa valeur à droite. */
@Composable
fun HBar(name: String, value: String, share: Float, color: Color) {
    Column(Modifier.semantics(mergeDescendants = true) {}, verticalArrangement = Arrangement.spacedBy(3.dp)) {
        Row(Modifier.fillMaxWidth()) {
            Text(name, Modifier.weight(1f), style = MaterialTheme.typography.bodySmall)
            Text(value, style = MaterialTheme.typography.labelMedium)
        }
        Box(Modifier.fillMaxWidth().height(10.dp).clip(RoundedCornerShape(3.dp)).background(LocalDataColors.current.track)) {
            if (share > 0f) Box(Modifier.fillMaxWidth(share.coerceIn(0.01f, 1f)).height(10.dp).clip(RoundedCornerShape(3.dp)).background(color))
        }
    }
}

/** Pas cumulés de la journée, comparés à la moyenne des autres journées. */
@Composable
fun StepsCurve(d: DayDetail, usual: DoubleArray?, from: Int, to: Int, modifier: Modifier = Modifier) {
    val scheme = MaterialTheme.colorScheme
    val tm = rememberTextMeasurer()
    val style = MaterialTheme.typography.labelSmall.copy(color = scheme.onSurfaceVariant)
    val today = d.cumulative()
    val slot = DayDetail.CURVE_STEP
    val step = niceStep(max(today.last().toDouble(), usual?.last() ?: 0.0).coerceAtLeast(300.0))
    val top = (step * ceil(max(today.last().toDouble(), usual?.last() ?: 0.0) / step)).coerceAtLeast(step).toFloat()
    Canvas(modifier.fillMaxWidth().height(180.dp).semantics { contentDescription = "Pas cumulés au fil de la journée : ${number(d.totalSteps)} pas" }) {
        val plot = size.height - 22.dp.toPx()
        val k = size.width / (to - from)
        hours(tm, style, scheme.outlineVariant, from, to, plot)
        var g = step
        while (g <= top * 1.001) {
            val y = plot * (1 - g.toFloat() / top)
            val l = tm.measure(number(g.toInt()), style)
            drawLine(scheme.outlineVariant, Offset(0f, y), Offset(size.width, y), 1.dp.toPx())
            drawText(l, topLeft = Offset(4.dp.toPx(), if (y < l.size.height) y + 2.dp.toPx() else y - l.size.height))
            g += step
        }
        fun path(last: Int, v: (Int) -> Float) = Path().also { p ->
            var begun = false
            for (i in from / slot..minOf(last, to / slot)) {
                val x = (i * slot - from) * k
                val y = plot * (1 - v(i) / top)
                if (begun) p.lineTo(x, y) else { p.moveTo(x, y); begun = true }
            }
        }
        if (usual != null) drawPath(path(usual.size - 1) { usual[it].toFloat() }, scheme.onSurfaceVariant,
            style = Stroke(2.dp.toPx(), cap = StrokeCap.Round, join = StrokeJoin.Round, pathEffect = PathEffect.dashPathEffect(floatArrayOf(6.dp.toPx(), 5.dp.toPx()))))
        val lastSlot = ceil(d.end / slot.toDouble()).toInt()
        drawPath(path(lastSlot) { today[it].toFloat() }, scheme.primary, style = Stroke(3.dp.toPx(), cap = StrokeCap.Round, join = StrokeJoin.Round))
        val i = minOf(lastSlot, today.size - 1, to / slot)
        drawCircle(scheme.primary, 5.dp.toPx(), Offset((i * slot - from) * k, plot * (1 - today[i] / top)))
        drawLine(scheme.outline, Offset(0f, plot), Offset(size.width, plot), 1.dp.toPx())
    }
}

/** Suivi d'une journée ou d'une semaine à l'autre ; la barre choisie est la plus foncée. */
@Composable
fun TrendBars(points: List<TrendPoint>, weekly: Boolean, format: (Double) -> String, hoursScale: Boolean, selected: Int, onSelect: (Int) -> Unit, modifier: Modifier = Modifier) {
    val scheme = MaterialTheme.colorScheme
    val tm = rememberTextMeasurer()
    val style = MaterialTheme.typography.labelSmall.copy(color = scheme.onSurfaceVariant)
    val pick by rememberUpdatedState(onSelect)
    val known = points.mapNotNull { it.value }
    val high = known.maxOrNull() ?: 0.0
    val step = if (hoursScale) hourStep(high) else niceStep(high.coerceAtLeast(4.0))
    val axis = rememberScale(high, step, tm, style) { if (it == 0.0) "0" else format(it) }
    val mean = if (known.isEmpty()) null else known.average()
    Canvas(modifier.fillMaxWidth().height(190.dp)
        .semantics { contentDescription = if (mean == null) "Aucune mesure" else "Moyenne ${format(mean)}, maximum ${format(high)}" }
        .pointerInput(points.size, axis.gutter) { detectTapGestures { p -> pick(((p.x - axis.gutter) / (size.width - axis.gutter) * points.size).toInt().coerceIn(0, points.size - 1)) } }) {
        val plot = size.height - 22.dp.toPx()
        val x0 = axis.gutter
        val w = (size.width - x0) / points.size
        scale(axis, scheme.outlineVariant, plot)
        points.forEachIndexed { i, p ->
            if (p.value != null) {
                val h = (plot * p.value / axis.top).toFloat().coerceAtLeast(2.dp.toPx())
                val bw = (w * 0.68f).coerceAtMost(34.dp.toPx())
                drawRoundRect(if (i == selected) scheme.primary else scheme.primary.copy(alpha = 0.42f), Offset(x0 + i * w + (w - bw) / 2, plot - h), Size(bw, h), CornerRadius(4.dp.toPx()))
            }
            label(tm, if (weekly) "${p.from.dayOfMonth}/${p.from.monthValue}" else DAY_LETTERS[p.from.dayOfWeek.value - 1],
                if (i == selected) style.copy(color = scheme.onSurface) else style, x0 + (i + 0.5f) * w, plot + 4.dp.toPx())
        }
        drawLine(scheme.outline, Offset(x0, plot), Offset(size.width, plot), 1.dp.toPx())
        if (mean != null && known.size > 1) inset(x0, 0f, 0f, 0f) { dashes(scheme.onSurface, (plot * (1 - mean / axis.top)).toFloat()) }
    }
}

private val DAY_LETTERS = listOf("L", "M", "M", "J", "V", "S", "D")

/** Graduation en minutes : 5, 10, 15, 30 min puis des heures entières. */
fun hourStep(max: Double): Double = listOf(5.0, 10.0, 15.0, 30.0, 60.0, 120.0, 180.0, 240.0, 360.0).firstOrNull { it * 3 >= max * 0.999 } ?: 480.0

/** Part du temps en mouvement : une ligne par jour, une colonne par heure. */
@Composable
fun HourGrid(days: List<DayDetail>, firstHour: Int, lastHour: Int, selected: Pair<Int, Int>?, onSelect: (Int, Int) -> Unit, modifier: Modifier = Modifier) {
    val c = LocalDataColors.current
    val scheme = MaterialTheme.colorScheme
    val tm = rememberTextMeasurer()
    val style = MaterialTheme.typography.labelSmall.copy(color = scheme.onSurfaceVariant)
    val pick by rememberUpdatedState(onSelect)
    val cols = lastHour - firstHour + 1
    val row = 26.dp
    val left = 40.dp
    Canvas(modifier.fillMaxWidth().height(row * days.size + 20.dp)
        .semantics { contentDescription = "Part du temps en mouvement, heure par heure, pour ${days.size} journées" }
        .pointerInput(days.size, firstHour, cols) {
            detectTapGestures { p ->
                val i = (p.y / row.toPx()).toInt()
                val h = ((p.x - left.toPx()) / ((size.width - left.toPx()) / cols)).toInt()
                if (i in days.indices && p.x >= left.toPx() && h in 0 until cols) pick(i, firstHour + h)
            }
        }) {
        val x0 = left.toPx()
        val w = (size.width - x0) / cols
        val rh = row.toPx()
        val gap = 2.dp.toPx()
        days.forEachIndexed { i, d ->
            val date = LocalDate.parse(d.date)
            drawText(tm.measure("${DAY_LETTERS[date.dayOfWeek.value - 1]} ${date.dayOfMonth}", style), topLeft = Offset(0f, i * rh + 5.dp.toPx()))
            for (h in firstHour..lastHour) {
                val v = d.movingShare(h) ?: continue
                val at = Offset(x0 + (h - firstHour) * w + gap / 2, i * rh + gap / 2)
                drawRoundRect(shade(c.track, scheme.primary, v), at, Size(w - gap, rh - gap), CornerRadius(4.dp.toPx()))
                if (selected == i to h) drawRoundRect(scheme.onSurface, at, Size(w - gap, rh - gap), CornerRadius(4.dp.toPx()), style = Stroke(2.dp.toPx()))
            }
        }
        for (h in firstHour..lastHour step 2) label(tm, "$h h", style, x0 + (h - firstHour + 0.5f) * w, rh * days.size + 3.dp.toPx())
    }
}

/** Cinq teintes d'une même couleur, de l'immobilité à 40 % du temps en mouvement et plus. */
val SHADES = listOf(0.05, 0.10, 0.20, 0.40)

fun shade(low: Color, high: Color, share: Double): Color = lerp(low, high, SHADES.count { share >= it } / SHADES.size.toFloat())

@Composable
fun ShadeLegend() {
    val c = LocalDataColors.current
    val primary = MaterialTheme.colorScheme.primary
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(4.dp)) {
        listOf(0.0 to "0", 0.05 to "5", 0.10 to "10", 0.20 to "20", 0.40 to "40 % ou +").forEach { (v, t) ->
            Box(Modifier.size(16.dp, 12.dp).background(shade(c.track, primary, v), RoundedCornerShape(3.dp)))
            Text(t, style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            Spacer(Modifier.width(2.dp))
        }
    }
}

/** Journée type : part du temps en mouvement pour chaque heure. */
@Composable
fun TypicalDayBars(shares: Array<Double?>, firstHour: Int, lastHour: Int, modifier: Modifier = Modifier) {
    val scheme = MaterialTheme.colorScheme
    val tm = rememberTextMeasurer()
    val style = MaterialTheme.typography.labelSmall.copy(color = scheme.onSurfaceVariant)
    val high = shares.filterNotNull().maxOrNull() ?: 0.0
    val step = niceStep((high * 100).coerceAtLeast(6.0), 2)
    val axis = rememberScale(high * 100, step, tm, style) { "${number(it.toInt())} %" }
    val best = shares.indexOfFirst { it == high }
    Canvas(modifier.fillMaxWidth().height(130.dp).semantics { contentDescription = "Heure la plus active en moyenne : $best heures, ${percent(high)} du temps en mouvement" }) {
        val plot = size.height - 22.dp.toPx()
        val x0 = axis.gutter
        val w = (size.width - x0) / (lastHour - firstHour + 1)
        scale(axis, scheme.outlineVariant, plot)
        for (h in firstHour..lastHour) {
            shares[h]?.let { v ->
                val bh = (plot * v * 100 / axis.top).toFloat().coerceAtLeast(2.dp.toPx())
                drawRoundRect(if (h == best) scheme.primary else scheme.primary.copy(alpha = 0.42f), Offset(x0 + (h - firstHour) * w + w * 0.14f, plot - bh), Size(w * 0.72f, bh), CornerRadius(4.dp.toPx()))
            }
            if ((h - firstHour) % 2 == 0) label(tm, "$h h", style, x0 + (h - firstHour + 0.5f) * w, plot + 4.dp.toPx())
        }
        drawLine(scheme.outline, Offset(x0, plot), Offset(size.width, plot), 1.dp.toPx())
    }
}

/** Choix exclusifs, côte à côte, sur plusieurs lignes s'il le faut. */
@Composable
fun Choices(options: List<String>, selected: Int, onSelect: (Int) -> Unit, modifier: Modifier = Modifier, perRow: Int = options.size) {
    val scheme = MaterialTheme.colorScheme
    Column(modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).background(scheme.surfaceVariant)) {
        options.chunked(perRow).forEachIndexed { r, line ->
            Row(Modifier.fillMaxWidth()) {
                line.forEachIndexed { k, t ->
                    val i = r * perRow + k
                    val on = i == selected
                    Box(Modifier.weight(1f).clip(RoundedCornerShape(12.dp)).background(if (on) scheme.primary else Color.Transparent)
                        .selectable(on, role = Role.Tab) { onSelect(i) }.heightIn(min = 44.dp), contentAlignment = Alignment.Center) {
                        Text(t, style = MaterialTheme.typography.labelMedium, color = if (on) scheme.onPrimary else scheme.onSurface, textAlign = TextAlign.Center)
                    }
                }
            }
        }
    }
}
