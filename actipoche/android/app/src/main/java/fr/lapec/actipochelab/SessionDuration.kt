package fr.lapec.actipochelab

internal object SessionDuration {
    fun parse(text: String): Int? = text.toIntOrNull()?.takeIf { it in 1..24 }
    fun deadline(start: Long, hours: Int): Long {
        require(hours in 1..24)
        return start + hours * 3_600_000L
    }
    fun expired(timestamp: Long, until: Long) = timestamp >= until
}
