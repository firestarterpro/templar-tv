package com.firestarterpro.templartv.player

import android.view.KeyEvent.KEYCODE_BACK
import android.view.KeyEvent.KEYCODE_DPAD_CENTER
import android.view.KeyEvent.KEYCODE_DPAD_DOWN
import android.view.KeyEvent.KEYCODE_DPAD_LEFT
import android.view.KeyEvent.KEYCODE_DPAD_RIGHT
import android.view.KeyEvent.KEYCODE_DPAD_UP
import android.view.KeyEvent.KEYCODE_F1
import android.view.KeyEvent.KEYCODE_F6
import android.view.KeyEvent.KEYCODE_F7
import android.view.KeyEvent.KEYCODE_F11
import android.view.KeyEvent.KEYCODE_MEDIA_FAST_FORWARD
import android.view.KeyEvent.KEYCODE_MEDIA_NEXT
import android.view.KeyEvent.KEYCODE_MEDIA_SKIP_BACKWARD
import android.view.KeyEvent.KEYCODE_MEDIA_SKIP_FORWARD
import android.view.KeyEvent.KEYCODE_MEDIA_STEP_BACKWARD
import android.view.KeyEvent.KEYCODE_MEDIA_STEP_FORWARD
import android.view.KeyEvent.KEYCODE_PROG_BLUE
import android.view.KeyEvent.KEYCODE_PROG_GREEN
import android.view.KeyEvent.KEYCODE_PROG_RED
import android.view.KeyEvent.KEYCODE_PROG_YELLOW
import android.view.KeyEvent.KEYCODE_VOLUME_UP
import android.view.KeyEvent.KEYCODE_ZOOM_IN
import android.view.KeyEvent.KEYCODE_ZOOM_OUT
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

    @Test fun upOpensTheButtonsAndDownChangesTheStep() {
        assertEquals(RemoteAction.ShowControls to null, tap(KEYCODE_DPAD_UP, Layer.HIDDEN))
        assertEquals(null to RemoteAction.ChangeStep, tap(KEYCODE_DPAD_DOWN, Layer.HIDDEN))
    }

    @Test fun holdingDownStartsOneReplayAndDoesNotChangeTheStep() {
        assertNull(keys.down(KEYCODE_DPAD_DOWN, 0, Layer.HIDDEN))
        assertEquals(RemoteAction.Replay, keys.down(KEYCODE_DPAD_DOWN, 1, Layer.HIDDEN))
        assertNull(keys.down(KEYCODE_DPAD_DOWN, 2, Layer.HIDDEN))
        assertNull(keys.up(KEYCODE_DPAD_DOWN, Layer.HIDDEN))
        assertEquals("the next tap is a tap again", null to RemoteAction.ChangeStep, tap(KEYCODE_DPAD_DOWN, Layer.HIDDEN))
    }

    @Test fun theTabletButtonsWorkEverywhere() {
        for (layer in Layer.entries) {
            assertEquals(RemoteAction.StepFrame(true) to null, tap(KEYCODE_MEDIA_STEP_FORWARD, layer))
            assertEquals(RemoteAction.StepFrame(false) to null, tap(KEYCODE_MEDIA_STEP_BACKWARD, layer))
            assertEquals(RemoteAction.StepFrame(true) to null, tap(KEYCODE_ZOOM_IN, layer))
            assertEquals(RemoteAction.StepFrame(false) to null, tap(KEYCODE_ZOOM_OUT, layer))
            assertEquals(RemoteAction.SkipForward to null, tap(KEYCODE_MEDIA_SKIP_FORWARD, layer))
            assertEquals(RemoteAction.SkipBack to null, tap(KEYCODE_MEDIA_SKIP_BACKWARD, layer))
            assertEquals(RemoteAction.ChangeStep to null, tap(KEYCODE_PROG_RED, layer))
            assertEquals(listOf(-15, -5, -1, 1, 5, 15), (KEYCODE_F1..KEYCODE_F6).map { (tap(it, layer).first as RemoteAction.SkipBy).seconds })
            assertEquals(listOf(0.1f, 0.25f, 0.5f, 1f, 2f), (KEYCODE_F7..KEYCODE_F11).map { (tap(it, layer).first as RemoteAction.SetSpeed).speed })
            assertEquals(RemoteAction.ToggleSlow to null, tap(KEYCODE_PROG_GREEN, layer))
            assertEquals(RemoteAction.Replay to null, tap(KEYCODE_PROG_YELLOW, layer))
            assertEquals(RemoteAction.MarkAb to null, tap(KEYCODE_PROG_BLUE, layer))
        }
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
