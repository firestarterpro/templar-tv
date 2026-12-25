package com.firestarterpro.templartv.player

import android.view.KeyEvent.KEYCODE_BACK
import android.view.KeyEvent.KEYCODE_DPAD_CENTER
import android.view.KeyEvent.KEYCODE_DPAD_DOWN
import android.view.KeyEvent.KEYCODE_DPAD_LEFT
import android.view.KeyEvent.KEYCODE_DPAD_RIGHT
import android.view.KeyEvent.KEYCODE_DPAD_UP
import android.view.KeyEvent.KEYCODE_MEDIA_FAST_FORWARD
import android.view.KeyEvent.KEYCODE_MEDIA_NEXT
import android.view.KeyEvent.KEYCODE_VOLUME_UP
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class RemoteKeysTest {

    private val keys = RemoteKeys()

    private fun tap(code: Int, layer: Layer) = keys.down(code, 0, layer) to keys.up(code, layer)

    @Test fun aTapSkipsWhenTheButtonIsLetGo() {
        assertEquals(null to RemoteAction.SkipBack, tap(KEYCODE_DPAD_LEFT, Layer.HIDDEN))
        assertEquals(null to RemoteAction.SkipForward, tap(KEYCODE_DPAD_RIGHT, Layer.HIDDEN))
    }

    @Test fun aHoldMovesAndNeverSkipsToo() {
        assertNull(keys.down(KEYCODE_DPAD_LEFT, 0, Layer.HIDDEN))
        assertEquals(RemoteAction.HoldStart(forward = false), keys.down(KEYCODE_DPAD_LEFT, 1, Layer.HIDDEN))
        assertNull("only starts once", keys.down(KEYCODE_DPAD_LEFT, 2, Layer.HIDDEN))
        assertEquals(RemoteAction.HoldEnd, keys.up(KEYCODE_DPAD_LEFT, Layer.HIDDEN))
        assertEquals("the next tap is a tap again", null to RemoteAction.SkipBack, tap(KEYCODE_DPAD_LEFT, Layer.HIDDEN))
    }

    @Test fun sleepOrTheNextVideoDropsTheHold() {
        keys.down(KEYCODE_DPAD_RIGHT, 0, Layer.HIDDEN)
        keys.down(KEYCODE_DPAD_RIGHT, 1, Layer.HIDDEN)
        keys.cancel()
        assertNull("still held", keys.down(KEYCODE_DPAD_RIGHT, 2, Layer.HIDDEN))
        assertNull(keys.up(KEYCODE_DPAD_RIGHT, Layer.HIDDEN))
    }

    @Test fun backHidesFirstAndThenLeaves() {
        assertEquals(null to RemoteAction.HideLayer, tap(KEYCODE_BACK, Layer.PANEL))
        assertEquals(null to RemoteAction.HideLayer, tap(KEYCODE_BACK, Layer.CONTROLS))
        assertEquals(null to RemoteAction.Leave, tap(KEYCODE_BACK, Layer.HIDDEN))
    }

    @Test fun arrowsAndOkMoveTheFocusWhileButtonsAreShown() {
        for (layer in listOf(Layer.CONTROLS, Layer.PANEL)) {
            for (code in listOf(KEYCODE_DPAD_LEFT, KEYCODE_DPAD_RIGHT, KEYCODE_DPAD_UP, KEYCODE_DPAD_DOWN, KEYCODE_DPAD_CENTER)) {
                assertEquals(RemoteAction.PassOn to RemoteAction.PassOn, tap(code, layer))
            }
        }
    }

    @Test fun hiddenLayerOpensTheButtonsAndTheQueue() {
        assertEquals(RemoteAction.ShowControls to null, tap(KEYCODE_DPAD_UP, Layer.HIDDEN))
        assertEquals(RemoteAction.ShowQueue to null, tap(KEYCODE_DPAD_DOWN, Layer.HIDDEN))
    }

    @Test fun okPausesAndItsReleaseDoesNotPressTheButtonThatAppears() {
        assertEquals(RemoteAction.TogglePlay, keys.down(KEYCODE_DPAD_CENTER, 0, Layer.HIDDEN))
        assertNull("the controls showed up in between", keys.up(KEYCODE_DPAD_CENTER, Layer.CONTROLS))
    }

    @Test fun mediaKeysWorkEverywhere() {
        assertEquals(null to RemoteAction.SkipForward, tap(KEYCODE_MEDIA_FAST_FORWARD, Layer.PANEL))
        assertEquals(RemoteAction.Next to null, tap(KEYCODE_MEDIA_NEXT, Layer.CONTROLS))
    }

    @Test fun otherKeysAreLeftAlone() {
        assertEquals(RemoteAction.PassOn to RemoteAction.PassOn, tap(KEYCODE_VOLUME_UP, Layer.HIDDEN))
    }
}
