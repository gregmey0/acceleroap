package fr.lapec.actipochelab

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
            // fusion des éventuelles lignes en double pour une même minute
            val byMinute = java.util.TreeMap<Long, MinuteRecord>()
            for (r in records) {
                val old = byMinute[r.startMs]
                byMinute[r.startMs] = if (old == null) r else {
                    val main = if (old.n >= r.n) old else r
                    main.copy(steps = old.steps + r.steps, hwSteps = old.hwSteps + r.hwSteps)
                }
            }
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
