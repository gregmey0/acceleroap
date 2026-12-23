package fr.lapec.acceleroap

import java.time.Instant
import java.time.ZoneId

/**
 * Indicateurs simples affichés au participant. Les analyses complètes
 * (non-port, bouts, intensity gradient, etc.) sont faites par l'outil d'analyse.
 */
data class DaySummary(
    val date: String,
    val minutesRecorded: Int,
    val steps: Int,
    val hwSteps: Int,
    val activeMinutes: Int,
    val stillMinutes: Int,
    val longestStill: Int,
    val activeBreaks: Int,
    val stepsByHour: IntArray,
) {
    companion object {
        fun from(date: String, records: List<MinuteRecord>, zone: ZoneId = ZoneId.systemDefault()): DaySummary {
            val byMinute = mergeMinutes(records)
            val hours = IntArray(24)
            var steps = 0; var hw = 0; var active = 0; var still = 0
            var longest = 0; var run = 0; var breaks = 0; var recorded = 0
            var prevStart = Long.MIN_VALUE
            var prevStill = false
            for ((start, r) in byMinute) {
                val h = Instant.ofEpochMilli(start).atZone(zone).hour
                steps += r.steps; hw += r.hwSteps
                hours[h] += r.steps
                if (r.n < Params.FS * 30) { // moins de 30 s de signal : minute ignorée
                    prevStill = false; run = 0; prevStart = start; continue
                }
                recorded++
                val enmo = if (r.enmoMg.isNaN()) 0.0 else r.enmoMg
                val isActive = enmo >= Params.ENMO_MODERATE_MG || r.steps >= Params.CADENCE_MODERATE
                val isStill = enmo < Params.ENMO_LIGHT_MG && r.steps < Params.CADENCE_ACTIVE
                if (isActive) active++
                val contiguous = start - prevStart == 60_000L
                if (isStill) {
                    still++
                    run = if (contiguous && prevStill) run + 1 else 1
                    if (run > longest) longest = run
                } else {
                    if (prevStill && contiguous) breaks++
                    run = 0
                }
                prevStill = isStill
                prevStart = start
            }
            return DaySummary(date, recorded, steps, hw, active, still, longest, breaks, hours)
        }
    }
}

/** Une seule ligne par minute, dans l'ordre : une mesure relancée peut en écrire deux. */
fun mergeMinutes(records: List<MinuteRecord>): java.util.TreeMap<Long, MinuteRecord> {
    val out = java.util.TreeMap<Long, MinuteRecord>()
    for (r in records) {
        val old = out[r.startMs]
        out[r.startMs] = if (old == null) r else {
            val main = if (old.n >= r.n) old else r
            main.copy(steps = old.steps + r.steps, hwSteps = old.hwSteps + r.hwSteps)
        }
    }
    return out
}

/** Portion de la frise d'une journée : minutes consécutives de même niveau. */
data class Segment(val startMin: Int, val minutes: Int, val level: Int)

object DayStrip {
    /** Niveau d'une minute : 0 sans bouger, 1 léger, 2 marche soutenue, 3 intense. */
    fun level(r: MinuteRecord): Int {
        val e = if (r.enmoMg.isNaN()) 0.0 else r.enmoMg
        return when {
            e >= Params.ENMO_VIGOROUS_MG -> 3
            e >= Params.ENMO_MODERATE_MG || r.steps >= Params.CADENCE_MODERATE -> 2
            e >= Params.ENMO_LIGHT_MG || r.steps >= Params.CADENCE_ACTIVE -> 1
            else -> 0
        }
    }

    /** Segments de la journée, en minutes depuis minuit ; les minutes peu renseignées sont omises. */
    fun of(records: List<MinuteRecord>, zone: ZoneId = ZoneId.systemDefault()): List<Segment> {
        val out = ArrayList<Segment>()
        for (r in records.filter { it.n >= Params.FS * 30 }.distinctBy { it.startMs }.sortedBy { it.startMs }) {
            val t = Instant.ofEpochMilli(r.startMs).atZone(zone)
            val m = t.hour * 60 + t.minute
            val l = level(r)
            val last = out.lastOrNull()
            if (last != null && last.level == l && last.startMin + last.minutes == m) out[out.size - 1] = last.copy(minutes = last.minutes + 1)
            else out.add(Segment(m, 1, l))
        }
        return out
    }
}
