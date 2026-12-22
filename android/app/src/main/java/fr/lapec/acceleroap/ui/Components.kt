package fr.lapec.acceleroap.ui

import androidx.annotation.DrawableRes
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import fr.lapec.acceleroap.DayStatus
import fr.lapec.acceleroap.R
import fr.lapec.acceleroap.Segment

@Composable
fun AppIcon(@DrawableRes id: Int, modifier: Modifier = Modifier, tint: Color = MaterialTheme.colorScheme.onSurface) =
    Icon(painterResource(id), contentDescription = null, modifier = modifier.size(24.dp), tint = tint)

@Composable
fun ScreenTitle(text: String, sub: String? = null) {
    Column(Modifier.padding(top = 8.dp, bottom = 4.dp)) {
        Text(text, style = MaterialTheme.typography.headlineMedium, modifier = Modifier.semantics { heading() })
        if (sub != null) Text(sub, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
}

@Composable
fun Panel(modifier: Modifier = Modifier, content: @Composable ColumnScope.() -> Unit) {
    Surface(modifier.fillMaxWidth(), shape = RoundedCornerShape(16.dp), color = MaterialTheme.colorScheme.surface) {
        Column(Modifier.padding(18.dp), verticalArrangement = Arrangement.spacedBy(10.dp), content = content)
    }
}

@Composable
fun PanelTitle(text: String) =
    Text(text, style = MaterialTheme.typography.titleMedium, modifier = Modifier.semantics { heading() })

@Composable
fun Muted(text: String, modifier: Modifier = Modifier) =
    Text(text, modifier, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)

@Composable
fun MainButton(text: String, onClick: () -> Unit, modifier: Modifier = Modifier, enabled: Boolean = true) {
    Button(onClick, modifier.fillMaxWidth().heightIn(min = 56.dp), enabled = enabled, shape = RoundedCornerShape(14.dp)) {
        Text(text, style = MaterialTheme.typography.titleMedium, textAlign = TextAlign.Center)
    }
}

@Composable
fun SideButton(text: String, onClick: () -> Unit, modifier: Modifier = Modifier, enabled: Boolean = true) {
    OutlinedButton(onClick, modifier.fillMaxWidth().heightIn(min = 50.dp), enabled = enabled, shape = RoundedCornerShape(14.dp)) {
        Text(text, style = MaterialTheme.typography.labelLarge, textAlign = TextAlign.Center)
    }
}

enum class Tone { OK, WARN, BAD, INFO }

/** Message d'état : une icône et un texte, jamais la couleur seule. */
@Composable
fun Notice(tone: Tone, title: String, text: String? = null, action: String? = null, onAction: () -> Unit = {}) {
    val c = LocalDataColors.current
    val scheme = MaterialTheme.colorScheme
    val (bg, fg, icon) = when (tone) {
        Tone.OK -> Triple(c.okSoft, c.ok, R.drawable.ic_ok)
        Tone.WARN -> Triple(c.warnSoft, c.warn, R.drawable.ic_attention)
        Tone.BAD -> Triple(c.badSoft, scheme.error, R.drawable.ic_erreur)
        Tone.INFO -> Triple(scheme.primaryContainer, scheme.primary, R.drawable.ic_aide)
    }
    Surface(Modifier.fillMaxWidth(), shape = RoundedCornerShape(16.dp), color = bg) {
        Row(Modifier.padding(16.dp)) {
            AppIcon(icon, tint = fg)
            Spacer(Modifier.width(12.dp))
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Text(title, style = MaterialTheme.typography.titleSmall, color = scheme.onSurface)
                if (text != null) Text(text, style = MaterialTheme.typography.bodySmall, color = scheme.onSurface)
                if (action != null) TextButton(onAction, contentPadding = PaddingValues(0.dp)) { Text(action) }
            }
        }
    }
}

/** État d'envoi d'une journée. */
@Composable
fun StatusLine(status: DayStatus, detail: String? = null) {
    val c = LocalDataColors.current
    val muted = MaterialTheme.colorScheme.onSurfaceVariant
    val (icon, color, text) = when (status) {
        DayStatus.RECORDING -> Triple(R.drawable.ic_jour, MaterialTheme.colorScheme.primary, "Mesure en cours")
        DayStatus.WAITING -> Triple(R.drawable.ic_attente, muted, "Partira dès que le réseau le permet")
        DayStatus.REFUSED -> Triple(R.drawable.ic_erreur, MaterialTheme.colorScheme.error, "Envoi refusé")
        DayStatus.SENT -> Triple(R.drawable.ic_ok, c.ok, "Envoyée")
        DayStatus.DELIVERED -> Triple(R.drawable.ic_ok, c.ok, "Remise à la main")
        DayStatus.LOCAL -> Triple(R.drawable.ic_telephone, muted, "Sur ce téléphone seulement")
    }
    Row(verticalAlignment = Alignment.CenterVertically) {
        AppIcon(icon, Modifier.size(20.dp), color)
        Spacer(Modifier.width(8.dp))
        Text(if (detail != null) "$text, $detail" else text, style = MaterialTheme.typography.labelMedium, color = color)
    }
}

/**
 * Frise de la journée, minute par minute : la même que dans le logiciel d'analyse. En mode étude,
 * une seule couleur montre que la mesure fonctionne, sans dévoiler l'activité.
 */
@Composable
fun DayRibbon(segments: List<Segment>, fromMin: Int, toMin: Int, blind: Boolean, modifier: Modifier = Modifier, height: Int = 34, hours: Boolean = true) {
    val c = LocalDataColors.current
    val colors = listOf(c.still, c.light, c.moderate, c.vigorous)
    val shown = if (blind) mergeContiguous(segments) else segments
    val total = segments.sumOf { it.minutes }
    val label = if (blind) "Mesuré pendant ${duration(total)}" else
        "Frise de la journée : sans bouger ${duration(segments.filter { it.level == 0 }.sumOf { it.minutes })}, " +
            "en mouvement ${duration(segments.filter { it.level > 0 }.sumOf { it.minutes })}"
    Column(modifier.semantics { contentDescription = label }) {
        Canvas(Modifier.fillMaxWidth().height(height.dp).clip(RoundedCornerShape(6.dp)).background(c.track)) {
            val k = size.width / (toMin - fromMin).coerceAtLeast(1)
            for (s in shown) {
                val x = (s.startMin - fromMin) * k
                drawRect(if (blind) c.recorded else colors[s.level], Offset(x, 0f), Size((s.minutes * k + 0.5f).coerceAtLeast(1f), size.height))
            }
        }
        if (hours) {
            val step = if (toMin - fromMin > 600) 180 else 120
            Row(Modifier.fillMaxWidth().padding(top = 3.dp), horizontalArrangement = Arrangement.SpaceBetween) {
                var m = fromMin
                while (m <= toMin) {
                    Text("${m / 60} h", style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    m += step
                }
            }
        }
    }
}

/** Mode étude : un seul bloc par période mesurée, sans joints qui laisseraient deviner l'activité. */
fun mergeContiguous(segments: List<Segment>): List<Segment> = segments.fold(ArrayList()) { out, s ->
    val last = out.lastOrNull()
    if (last != null && last.startMin + last.minutes == s.startMin) out[out.size - 1] = last.copy(minutes = last.minutes + s.minutes, level = 0)
    else out.add(s.copy(level = 0))
    out
}

/** Heures de la frise : multiples de 2 ou 3 h autour de la journée, au moins 8 h. */
fun ribbonRange(segments: List<Segment>, startMin: Int? = null, endMin: Int? = null): Pair<Int, Int> {
    val a = listOfNotNull(segments.minOfOrNull { it.startMin }, startMin).minOrNull() ?: 480
    val b = listOfNotNull(segments.maxOfOrNull { it.startMin + it.minutes }, endMin).maxOrNull() ?: 960
    val from = a / 60 * 60
    var to = ((b + 59) / 60 * 60).coerceAtMost(1440).coerceAtLeast(from + 480).coerceAtMost(1440)
    val step = if (to - from > 600) 180 else 120
    val rest = (to - from) % step
    if (rest != 0) to += step - rest
    return if (to <= 1440) from to to else (from - (to - 1440)).coerceAtLeast(0) to 1440
}

@Composable
fun RibbonLegend() {
    val c = LocalDataColors.current
    @Composable
    fun item(color: Color, text: String) = Row(verticalAlignment = Alignment.CenterVertically) {
        Box(Modifier.size(12.dp).background(color, RoundedCornerShape(3.dp)))
        Spacer(Modifier.width(6.dp))
        Text(text, style = MaterialTheme.typography.bodySmall)
    }
    Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Row(horizontalArrangement = Arrangement.spacedBy(18.dp)) { item(c.still, "Sans bouger"); item(c.light, "Activité légère") }
        Row(horizontalArrangement = Arrangement.spacedBy(18.dp)) { item(c.moderate, "Marche soutenue"); item(c.vigorous, "Intense") }
    }
}

@Composable
fun Figure(label: String, value: String, modifier: Modifier = Modifier) {
    Column(modifier) {
        Text(label, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        Text(value, style = MaterialTheme.typography.titleLarge)
    }
}

/** Pas par heure : l'heure la plus active porte sa valeur. */
@Composable
fun HourlySteps(steps: IntArray) {
    val used = steps.indices.filter { steps[it] > 0 }
    if (used.isEmpty()) return
    var first = used.first()
    var last = used.last()
    while (last - first < 7) { if (last < 23) last++ else first--; if (last - first < 7 && first > 0) first-- }
    val max = steps.max().coerceAtLeast(1)
    val top = steps.indexOfFirst { it == max }
    val color = MaterialTheme.colorScheme.primary
    val soft = MaterialTheme.colorScheme.primary.copy(alpha = 0.45f)
    Column(Modifier.semantics { contentDescription = "Pas par heure, maximum $max pas à $top heures" }) {
        Text("${number(max)} pas à $top h", style = MaterialTheme.typography.labelMedium)
        Canvas(Modifier.fillMaxWidth().height(96.dp).padding(top = 6.dp)) {
            val w = size.width / (last - first + 1)
            for (h in first..last) {
                val bh = size.height * steps[h] / max
                if (bh > 0) drawRoundRect(if (h == top) color else soft, Offset((h - first) * w + w * 0.18f, size.height - bh), Size(w * 0.64f, bh), CornerRadius(4.dp.toPx()))
            }
        }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            Text("$first h", style = MaterialTheme.typography.labelSmall)
            Text("${last + 1} h", style = MaterialTheme.typography.labelSmall)
        }
    }
}

@Composable
fun SwitchRow(title: String, sub: String?, checked: Boolean, onChange: (Boolean) -> Unit) {
    Row(Modifier.fillMaxWidth().toggleable(checked, role = Role.Switch, onValueChange = onChange).padding(vertical = 6.dp), verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f).padding(end = 12.dp)) {
            Text(title, style = MaterialTheme.typography.bodyLarge)
            if (sub != null) Muted(sub)
        }
        Switch(checked, onCheckedChange = null)
    }
}

@Composable
fun ChoiceRow(title: String, selected: Boolean, onClick: () -> Unit) {
    Row(Modifier.fillMaxWidth().selectable(selected, role = Role.RadioButton, onClick = onClick).padding(vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
        RadioButton(selected, onClick = null)
        Spacer(Modifier.width(12.dp))
        Text(title, style = MaterialTheme.typography.bodyLarge)
    }
}

@Composable
fun LinkRow(@DrawableRes icon: Int, title: String, sub: String?, onClick: () -> Unit, trailing: @Composable () -> Unit = {}) {
    Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(10.dp)).clickable(role = Role.Button, onClick = onClick).padding(vertical = 10.dp), verticalAlignment = Alignment.CenterVertically) {
        AppIcon(icon, tint = MaterialTheme.colorScheme.primary)
        Spacer(Modifier.width(14.dp))
        Column(Modifier.weight(1f)) {
            Text(title, style = MaterialTheme.typography.bodyLarge)
            if (sub != null) Muted(sub)
        }
        trailing()
        AppIcon(R.drawable.ic_suite, Modifier.size(20.dp), MaterialTheme.colorScheme.onSurfaceVariant)
    }
}

/** Contrôle : fait, ou à faire avec le bouton qui ouvre le bon écran. */
@Composable
fun CheckItem(ok: Boolean, title: String, sub: String?, action: String, onAction: () -> Unit) {
    val c = LocalDataColors.current
    Row(Modifier.fillMaxWidth().padding(vertical = 6.dp), verticalAlignment = Alignment.CenterVertically) {
        AppIcon(if (ok) R.drawable.ic_ok else R.drawable.ic_attention, tint = if (ok) c.ok else c.warn)
        Spacer(Modifier.width(12.dp))
        Column(Modifier.weight(1f)) {
            Text(title, style = MaterialTheme.typography.bodyLarge)
            if (sub != null) Muted(sub)
        }
        if (!ok) TextButton(onAction) { Text(action) }
    }
}
