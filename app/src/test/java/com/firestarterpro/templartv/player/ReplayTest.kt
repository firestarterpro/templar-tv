package com.firestarterpro.templartv.player

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class ReplayTest {

    /** What the player does: it shows the first picture at or after the spot. */
    private fun shownAfterSeek(pictures: List<Long>, targetMs: Long) = pictures.first { it >= targetMs * 1_000 }

    @Test fun oneButtonWalksThroughTheSteps() {
        var step = ReplayStep(1, false)
        val seen = List(4) { step = ReplayStep.after(step.seconds, step.frame); step.label }
        assertEquals(listOf("5 seconds", "15 seconds", "1 frame", "1 second"), seen)
        assertEquals("from a step that isn't on the list", ReplayStep(15, false), ReplayStep.after(10, false))
        assertTrue(ReplayStep.after(30, false).frame)
    }

    @Test fun everyStepIsExactlyOnePictureAtUsualFrameRates() {
        for (rate in listOf(23.976, 25.0, 29.97, 30.0, 50.0, 59.94, 60.0)) {
            val pictures = List(400) { (it * 1_000_000 / rate).toLong() + 1_433 }
            val frames = FrameStepper()
            var at = 0
            while (at < 200) frames.onFrame(pictures[at++])
            at--
            for (forward in List(60) { true } + List(120) { false }) {
                val shown = shownAfterSeek(pictures, frames.step(forward, 0, null))
                at += if (forward) 1 else -1
                assertEquals("$rate", pictures[at], shown)
                assertFalse(frames.settled)
                frames.onFrame(shown)
                assertTrue(frames.settled)
            }
        }
    }

    @Test fun quickTapsAddUpBeforeThePictureArrives() {
        val pictures = List(100) { it * 33_367L }
        val frames = FrameStepper()
        for (i in 0..20) frames.onFrame(pictures[i])
        frames.step(true, 0, null)
        frames.step(true, 0, null)
        val target = frames.step(true, 0, null)
        frames.onFrame(pictures[21])
        assertFalse("an earlier picture is not the last one asked for", frames.settled)
        assertEquals(pictures[23], shownAfterSeek(pictures, target))
    }

    @Test fun steppingStopsAtTheStart() {
        val frames = FrameStepper()
        frames.onFrame(0L)
        assertEquals(0L, frames.step(false, 0L, 30f))
    }

    @Test fun replayRunsToWhereItWasPressedAndCanBeRestarted() {
        val replay = InstantReplay()
        assertFalse(replay.isOver(100_000L))
        assertEquals(52_000L, replay.start(60_000L, 8_000L))
        assertFalse(replay.isOver(59_000L))
        assertEquals("pressed again: the same play", 52_000L, replay.start(56_000L, 8_000L))
        assertTrue(replay.isOver(60_000L))
        replay.end()
        assertEquals("not before the start", 0L, replay.start(3_000L, 8_000L))
    }

    @Test fun preciseClockShowsHundredths() = assertEquals("1:23.45", preciseClock(83_456L))
}
