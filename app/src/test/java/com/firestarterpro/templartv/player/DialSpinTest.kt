package com.firestarterpro.templartv.player

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class DialSpinTest {
    private val dial = DialSpin()
    private val hour = 3_600_000L

    /** One hard spin of the real Dialpad, recorded on the Streamer: time in ms and amount. */
    private val hardSpin = listOf(
        0 to 2f, 17 to 36f, 39 to 15.3f, 62 to 16f, 73 to 16f, 108 to 12f, 119 to 12f, 176 to 3f, 180 to 12f, 186 to 12f,
        220 to 8f, 232 to 3f, 253 to 8f, 287 to 2f, 298 to 6.9f, 324 to 4f, 344 to 8f, 366 to 3.7f, 388 to 3.9f, 423 to 1f, 456 to 1.8f,
    )

    private fun spin(turns: List<Pair<Int, Float>>, durationMs: Long): Long {
        dial.clear()
        return turns.sumOf { (at, amount) ->
            dial.turn(amount, 1_000L + at, durationMs, pictures = true)
            when (val move = dial.take()) { is DialMove.Jump -> move.ms; is DialMove.Frames -> move.count * 33L; null -> 0L }
        }
    }

    @Test fun slowClicksAreSinglePictures() {
        repeat(5) {
            dial.turn(1f, 1_000L + it * 100L, hour, pictures = true)
            assertEquals(DialMove.Frames(1), dial.take())
        }
        dial.turn(-0.3f, 3_000L, hour, pictures = true)
        assertEquals(DialMove.Frames(-1), dial.take())
        assertNull(dial.take())
    }

    @Test fun aBitQuickerIsBetweenAPictureAndASecond() {
        repeat(6) { dial.turn(1f, 1_000L + it * 40L, hour, pictures = true); if (it < 5) dial.take() }
        val move = dial.take() as DialMove.Jump
        assertTrue("${move.ms}", move.ms in 40L..999L)
        assertFalse(move.coarse)
    }

    @Test fun theStepOnlyGrowsWithSpeed() {
        val steps = (1..900).map { DialSpin.stepMs(it.toFloat(), 2 * hour) }
        assertEquals(steps.sorted(), steps)
        assertEquals(1_000.0, DialSpin.stepMs(DialSpin.SECOND_RATE, hour), 0.5)
        assertEquals("a hundredth of two hours", 72_000.0, steps.last(), 0.5)
    }

    @Test fun oneHardSpinGoesThroughAboutTheWholeVideo() {
        for (minutes in listOf(30, 60, 120, 180)) {
            val length = minutes * 60_000L
            val share = spin(hardSpin, length).toDouble() / length
            assertTrue("$minutes min: $share", share in 0.8..1.3)
        }
    }

    @Test fun slowingDownAfterASpinIsNotLookingForAPicture() {
        spin(hardSpin, hour)
        dial.turn(1f, 1_000L + 700, hour, pictures = true)
        assertTrue((dial.take() as DialMove.Jump).coarse)
        dial.turn(1f, 1_000L + 1_600, hour, pictures = true)
        assertEquals("still turning slowly a second later", DialMove.Frames(1), dial.take())
    }

    @Test fun aShortClipNeverGetsSmallerStepsThanASecond() =
        assertEquals(1_000.0, DialSpin.stepMs(900f, 20_000L), 0.5)

    @Test fun turningBackDropsWhatWasWaiting() {
        dial.turn(1f, 1_000L, hour, pictures = true)
        dial.turn(-1f, 1_100L, hour, pictures = true)
        assertEquals(DialMove.Frames(-1), dial.take())
    }

    @Test fun rockingBackAfterAHardSpinIsIgnored() {
        spin(hardSpin, hour)
        dial.turn(-1f, 1_000L + 523, hour, pictures = true)
        assertFalse(dial.waiting)
        dial.turn(-1f, 1_000L + 700, hour, pictures = true)
        assertEquals("really turned back", DialMove.Frames(-1), dial.take())
    }

    @Test fun musicMovesByAtLeastASecond() {
        dial.turn(1f, 1_000L, 200_000L, pictures = false)
        assertEquals(DialMove.Jump(1_000L, coarse = true), dial.take())
    }

    @Test fun aPauseStartsANewSpin() {
        assertFalse(dial.goesOn(1_000L))
        dial.turn(1f, 1_000L, hour, pictures = true)
        assertTrue(dial.goesOn(1_300L))
        assertFalse(dial.goesOn(1_700L))
    }
}
