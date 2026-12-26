package com.firestarterpro.templartv.player

import org.junit.Assert.assertEquals
import org.junit.Test

class HoldScrubTest {

    private val steady = SkipSettings(10, 10, holdSecPerSec = 60, faster = false)
    private val faster = steady.copy(faster = true)

    private fun forward(settings: SkipSettings, heldMs: Long) =
        HoldScrub(0L, THREE_HOURS, forward = true, settings = settings).targetAt(heldMs)

    @Test fun movesAtTheChosenSpeed() {
        assertEquals(60_000L, forward(steady, 1_000L))
        assertEquals(360_000L, forward(steady, 6_000L))
    }

    @Test fun goesFasterTheLongerItIsHeld() {
        assertEquals(60_000L, forward(faster, 1_000L))
        assertEquals("2 s normal, 1 s double", 240_000L, forward(faster, 3_000L))
        assertEquals("2 s normal, 3 s double, 1 s four times", 720_000L, forward(faster, 6_000L))
    }

    @Test fun backwardsStopsAtTheStart() {
        val back = HoldScrub(90_000L, THREE_HOURS, forward = false, settings = steady)
        assertEquals(30_000L, back.targetAt(1_000L))
        assertEquals(0L, back.targetAt(5_000L))
    }

    @Test fun forwardsStopsJustBeforeTheEndSoTheNextVideoDoesNotStart() {
        val nearEnd = HoldScrub(THREE_HOURS - 5_000L, THREE_HOURS, forward = true, settings = steady)
        assertEquals(THREE_HOURS - 1_000L, nearEnd.targetAt(10_000L))
    }

    @Test fun startingInsideTheLastSecondNeverMovesBackwards() {
        val start = THREE_HOURS - 200L
        assertEquals(start, HoldScrub(start, THREE_HOURS, forward = true, settings = steady).targetAt(3_000L))
    }

    private companion object { const val THREE_HOURS = 3 * 60 * 60_000L }
}
