package com.firestarterpro.templartv.player

import android.view.KeyEvent.KEYCODE_BACK
import android.view.KeyEvent.KEYCODE_FORWARD
import android.view.KeyEvent.KEYCODE_VOLUME_UP
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class DialpadTest {
    private val pad = Dialpad()

    @Test fun slowClicksCountOnce() {
        pad.turn(1f); pad.turn(1f)
        assertEquals(2, pad.takeClicks())
        assertFalse(pad.waiting)
        pad.turn(-0.3f)
        assertEquals(-1, pad.takeClicks())
    }

    @Test fun aFastTurnIsLimited() {
        pad.turn(36f)
        assertEquals(3, pad.takeClicks())
    }

    @Test fun turningBackDropsWhatWasWaiting() {
        pad.turn(3f); pad.turn(-1f)
        assertEquals(-1, pad.takeClicks())
    }

    @Test fun oneRollIsOneStep() {
        assertEquals(true, pad.roll(1f, 1_000))
        assertNull(pad.roll(2f, 1_050))
        assertEquals(false, pad.roll(-1f, 1_300))
        assertNull(pad.roll(0f, 2_000))
    }

    @Test fun tapAndHoldDoDifferentThings() {
        assertTrue(pad.down(KEYCODE_BACK, 0))
        assertEquals(RemoteAction.Replay, pad.up(KEYCODE_BACK, false))
        assertTrue(pad.down(KEYCODE_BACK, 0))
        assertEquals(RemoteAction.MarkAb, pad.held())
        assertNull("the hold already counted", pad.up(KEYCODE_BACK, false))
        pad.down(KEYCODE_FORWARD, 0)
        assertEquals(RemoteAction.TogglePlay, pad.up(KEYCODE_FORWARD, false))
        pad.down(KEYCODE_FORWARD, 0)
        assertEquals(RemoteAction.ToggleSlow, pad.held())
    }

    @Test fun repeatsCancelsAndOtherKeysDoNothing() {
        assertFalse(pad.down(KEYCODE_VOLUME_UP, 0))
        pad.down(KEYCODE_BACK, 0)
        assertFalse(pad.down(KEYCODE_BACK, 1))
        assertNull(pad.up(KEYCODE_BACK, true))
        pad.down(KEYCODE_BACK, 0)
        pad.cancel()
        assertNull(pad.held())
    }

    @Test fun onlyTheDialpadIsTheDialpad() {
        assertTrue(Dialpad.isDialpad(0x046D, 0xBC00))
        assertFalse(Dialpad.isDialpad(0x046D, 0xB35B))
    }

    @Test fun theRollerStopsAtTheEnds() {
        assertEquals(ReplayStep(5, false), ReplayStep.next(1, false, bigger = true, frames = true))
        assertEquals(ReplayStep(15, false), ReplayStep.next(15, false, bigger = true, frames = true))
        assertEquals(ReplayStep(1, true), ReplayStep.next(1, false, bigger = false, frames = true))
        assertEquals(ReplayStep(1, true), ReplayStep.next(1, true, bigger = false, frames = true))
        assertEquals(ReplayStep(1, false), ReplayStep.next(1, true, bigger = true, frames = true))
        assertEquals("music has no frames", ReplayStep(1, false), ReplayStep.next(1, false, bigger = false, frames = false))
        assertEquals("30 from an old setting", ReplayStep(15, false), ReplayStep.next(30, false, bigger = false, frames = true))
    }
}
