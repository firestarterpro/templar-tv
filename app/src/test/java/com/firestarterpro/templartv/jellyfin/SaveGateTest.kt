package com.firestarterpro.templartv.jellyfin

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** Opening a video and leaving again must not touch the saved position. */
class SaveGateTest {

    private val gate = SaveGate()

    @Test fun backRightAfterResumeSavesNothing() {
        gate.open(0, HALF)
        assertFalse(gate.shouldSave(0, HALF, HOUR))
        assertFalse(gate.shouldSave(0, HALF + 2_000L, HOUR))
    }

    @Test fun backRightAfterStartOverKeepsTheOldSpot() {
        gate.open(0, 0L)
        assertFalse(gate.shouldSave(0, 0L, HOUR))
        assertFalse(gate.shouldSave(0, 2_000L, HOUR))
    }

    @Test fun watchingForAWhileIsSaved() {
        gate.open(0, HALF)
        assertTrue(gate.shouldSave(0, HALF + SaveGate.MIN_MOVE_MS, HOUR))
    }

    @Test fun skippingBackOnPurposeIsSaved() {
        gate.open(0, HALF)
        assertTrue(gate.shouldSave(0, HALF - 60_000L, HOUR))
    }

    @Test fun onceSavingStartedARewindToTheOpeningSpotIsSavedToo() {
        gate.open(0, HALF)
        assertTrue(gate.shouldSave(0, HALF + 60_000L, HOUR))
        assertTrue(gate.shouldSave(0, HALF, HOUR))
    }

    @Test fun wakingFromSleepAndLeavingSavesNothing() {
        gate.open(0, 0L)
        assertTrue(gate.shouldSave(0, HALF, HOUR))
        // The TV slept, someone watched further on another device, the TV woke up on the old spot.
        gate.open(0, HALF)
        assertFalse(gate.shouldSave(0, HALF, HOUR))
    }

    @Test fun nextInTheQueueStartsClosedAgain() {
        gate.open(0, 0L)
        assertTrue(gate.shouldSave(0, HALF, HOUR))
        gate.open(1, HALF)
        assertFalse(gate.shouldSave(1, HALF, HOUR))
        assertFalse("not the open one", gate.shouldSave(0, HALF, HOUR))
    }

    @Test fun nothingIsSavedBeforeAnythingWasOpened() {
        assertFalse(gate.shouldSave(0, HALF, HOUR))
    }

    @Test fun resumeInAFileThatCannotSeekKeepsTheOldSpot() {
        // Asked for the half-way spot, but the file can't jump, so it plays from 0:00.
        gate.open(0, HALF)
        assertFalse(gate.shouldSave(0, 0L, HOUR, canSeek = false))
        assertFalse("watched five minutes from the start", gate.shouldSave(0, 5 * 60_000L, HOUR, canSeek = false))
        assertTrue("past the old spot", gate.shouldSave(0, HALF + SaveGate.MIN_MOVE_MS, HOUR, canSeek = false))
    }

    @Test fun startOverInAFileThatCannotSeekIsSavedAsUsual() {
        gate.open(0, 0L)
        assertFalse(gate.shouldSave(0, 2_000L, HOUR, canSeek = false))
        assertTrue(gate.shouldSave(0, 60_000L, HOUR, canSeek = false))
    }

    @Test fun sleepingInAFileThatCannotSeekStillGuardsTheOldSpot() {
        gate.open(0, HALF)
        val fiveMinutes = 5 * 60_000L
        assertFalse(gate.shouldSave(0, fiveMinutes, HOUR, canSeek = false))
        // Waking opens the file at this spot again, and it plays from 0:00 again.
        gate.open(0, gate.pickUpAt(fiveMinutes, canSeek = false))
        assertFalse(gate.shouldSave(0, fiveMinutes + 60_000L, HOUR, canSeek = false))
    }

    @Test fun sleepingPicksUpWherePlaybackWas() {
        gate.open(0, HALF)
        assertEquals("a normal file", 60_000L, gate.pickUpAt(60_000L, canSeek = true))
        assertTrue(gate.shouldSave(0, HALF + 60_000L, HOUR, canSeek = false))
        assertEquals("past the old spot", HALF + 60_000L, gate.pickUpAt(HALF + 60_000L, canSeek = false))
    }

    @Test fun aShortClipWatchedToTheEndCounts() {
        gate.open(0, 0L)
        assertTrue(gate.shouldSave(0, 6_000L, 6_000L))
    }

    private companion object {
        const val HOUR = 60 * 60_000L
        const val HALF = HOUR / 2
    }
}
