package com.firestarterpro.templartv.jellyfin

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

    @Test fun aShortClipWatchedToTheEndCounts() {
        gate.open(0, 0L)
        assertTrue(gate.shouldSave(0, 6_000L, 6_000L))
    }

    private companion object {
        const val HOUR = 60 * 60_000L
        const val HALF = HOUR / 2
    }
}
