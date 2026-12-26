package com.firestarterpro.templartv.player

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class PlaybackExtrasTest {

    @Test fun speedMovesInSmallStepsAndStopsAtTheEnds() {
        assertEquals(1.05f, Speeds.step(1f, up = true), 0f)
        assertEquals(2f, Speeds.step(2f, up = true), 0f)
        assertEquals(0.1f, Speeds.step(0.1f, up = false), 0f)
    }

    @Test fun twentyStepsUpAndDownEndExactlyWhereTheyBegan() {
        var speed = 1f
        repeat(20) { speed = Speeds.step(speed, up = true) }
        assertEquals(2f, speed, 0f)
        repeat(20) { speed = Speeds.step(speed, up = false) }
        assertEquals(1f, speed, 0f)
    }

    @Test fun speedLabels() {
        assertEquals("Normal", Speeds.label(1f))
        assertEquals("0.1x", Speeds.label(0.1f))
        assertEquals("0.5x", Speeds.label(0.5f))
        assertEquals("1.25x", Speeds.label(1.25f))
        assertEquals("2x", Speeds.label(2f))
    }

    @Test fun slowMotionGoesBackToTheSpeedUsedBefore() {
        val slow = SlowMotion()
        assertEquals(0.5f, slow.toggle(1.25f, 0.5f), 0f)
        assertEquals(1.25f, slow.toggle(0.5f, 0.5f), 0f)
    }

    @Test fun slowMotionPickedByHandGoesBackToNormal() {
        assertEquals(1f, SlowMotion().toggle(0.5f, 0.5f), 0f)
    }

    @Test fun abRepeatJumpsBackAtB() {
        val ab = AbRepeat()
        assertEquals(AbState.A_SET, ab.mark(10_000L))
        assertNull("no B yet", ab.jumpBackTo(50_000L))
        assertEquals(AbState.ON, ab.mark(20_000L))
        assertNull(ab.jumpBackTo(19_000L))
        assertEquals(10_000L, ab.jumpBackTo(20_000L))
        assertEquals(AbState.OFF, ab.mark(15_000L))
        assertNull(ab.jumpBackTo(20_000L))
    }

    @Test fun abPointsInTheWrongOrderAreSwapped() {
        val ab = AbRepeat()
        ab.mark(20_000L)
        ab.mark(10_000L)
        assertEquals(10_000L, ab.jumpBackTo(20_000L))
    }

    @Test fun bRightOnTopOfAIsIgnored() {
        val ab = AbRepeat()
        ab.mark(20_000L)
        assertEquals(AbState.A_SET, ab.mark(20_900L))
        assertEquals("still waiting for B", AbState.ON, ab.mark(25_000L))
    }

    @Test fun sleepTimerGoesOffOnce() {
        val timer = SleepTimer()
        assertFalse(timer.due(0L))
        timer.set(30, nowMs = 1_000L)
        assertFalse(timer.due(30 * 60_000L))
        assertTrue(timer.due(30 * 60_000L + 1_000L))
        assertFalse(timer.due(30 * 60_000L + 2_000L))
    }

    @Test fun sleepAtTheEndOfTheVideo() {
        val timer = SleepTimer()
        assertFalse(timer.dueAtEnd())
        timer.atEndOfVideo()
        assertFalse("not on the clock", timer.due(Long.MAX_VALUE))
        assertTrue(timer.dueAtEnd())
        assertFalse(timer.dueAtEnd())
    }

    @Test fun aNewChoiceReplacesTheOldTimer() {
        val timer = SleepTimer()
        timer.set(15, nowMs = 0L)
        timer.cancel()
        assertFalse(timer.due(Long.MAX_VALUE))
        timer.atEndOfVideo()
        timer.set(15, nowMs = 0L)
        assertFalse(timer.dueAtEnd())
    }
}
