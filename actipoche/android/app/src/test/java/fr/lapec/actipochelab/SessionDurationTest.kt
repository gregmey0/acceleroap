package fr.lapec.actipochelab

import org.junit.Assert.*
import org.junit.Test

class SessionDurationTest {
    @Test fun boundaries() {
        for (h in 1..24) assertEquals(h, SessionDuration.parse(h.toString()))
        for (s in listOf("", "0", "25", "99", "-1", "2.5", "abc")) assertNull(SessionDuration.parse(s))
    }
    @Test fun overnight() {
        val start = 23L * 3600000
        assertEquals(25L * 3600000, SessionDuration.deadline(start, 2))
        assertEquals(start + 86400000L, SessionDuration.deadline(start, 24))
    }
    @Test fun stopAtDeadline() {
        val end = SessionDuration.deadline(123L, 1)
        assertFalse(SessionDuration.expired(end - 1, end))
        assertTrue(SessionDuration.expired(end, end))
        assertTrue(SessionDuration.expired(end + 1, end))
    }
}
