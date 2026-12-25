package com.firestarterpro.templartv.player

import android.view.KeyEvent

/** What is drawn over the picture. */
enum class Layer { HIDDEN, CONTROLS, PANEL }

sealed interface RemoteAction {
    data object TogglePlay : RemoteAction
    data object Play : RemoteAction
    data object Pause : RemoteAction
    data object SkipBack : RemoteAction
    data object SkipForward : RemoteAction
    data class HoldStart(val forward: Boolean) : RemoteAction
    data object HoldEnd : RemoteAction
    /** The system took the held button away: stay where we are. */
    data object HoldCancel : RemoteAction
    data object ShowControls : RemoteAction
    data object ShowQueue : RemoteAction
    data object HideLayer : RemoteAction
    data object Leave : RemoteAction
    data object Next : RemoteAction
    data object Previous : RemoteAction

    /** Not ours: let the focused button or the system have it. */
    data object PassOn : RemoteAction
}

/**
 * Turns remote buttons into actions. Null means the button was ours and there is nothing to do.
 *
 * A tap skips when the button is let go: only then is it clear it wasn't a hold. The release of a
 * button we handled is always ours too, so it can't press something that appeared in the meantime.
 */
class RemoteKeys {
    private val taken = mutableSetOf<Int>()
    private var skipKey: Int? = null
    private var holding = false

    fun down(keyCode: Int, repeat: Int, layer: Layer): RemoteAction? {
        if (repeat > 0) {
            if (keyCode !in taken) return RemoteAction.PassOn
            if (keyCode != skipKey || holding) return null
            holding = true
            return RemoteAction.HoldStart(isForward(keyCode))
        }
        val action = when (keyCode) {
            KeyEvent.KEYCODE_MEDIA_FAST_FORWARD, KeyEvent.KEYCODE_MEDIA_REWIND -> startSkip(keyCode)
            KeyEvent.KEYCODE_MEDIA_PLAY_PAUSE -> RemoteAction.TogglePlay
            KeyEvent.KEYCODE_MEDIA_PLAY -> RemoteAction.Play
            KeyEvent.KEYCODE_MEDIA_PAUSE -> RemoteAction.Pause
            KeyEvent.KEYCODE_MEDIA_NEXT -> RemoteAction.Next
            KeyEvent.KEYCODE_MEDIA_PREVIOUS -> RemoteAction.Previous
            KeyEvent.KEYCODE_BACK -> null
            else -> if (layer == Layer.HIDDEN) whileHidden(keyCode) else RemoteAction.PassOn
        }
        if (action != RemoteAction.PassOn) taken += keyCode
        return action
    }

    fun up(keyCode: Int, layer: Layer, canceled: Boolean = false): RemoteAction? {
        if (!taken.remove(keyCode)) return RemoteAction.PassOn
        if (canceled) {
            if (keyCode != skipKey) return null
            val wasHolding = holding
            cancel()
            return if (wasHolding) RemoteAction.HoldCancel else null
        }
        if (keyCode == KeyEvent.KEYCODE_BACK) return if (layer == Layer.HIDDEN) RemoteAction.Leave else RemoteAction.HideLayer
        if (keyCode != skipKey) return null
        val wasHolding = holding
        cancel()
        return when {
            wasHolding -> RemoteAction.HoldEnd
            isForward(keyCode) -> RemoteAction.SkipForward
            else -> RemoteAction.SkipBack
        }
    }

    /** The TV slept or the next video started: whatever is still held no longer counts. */
    fun cancel() {
        skipKey = null
        holding = false
    }

    private fun whileHidden(keyCode: Int): RemoteAction? = when (keyCode) {
        KeyEvent.KEYCODE_DPAD_LEFT, KeyEvent.KEYCODE_DPAD_RIGHT -> startSkip(keyCode)
        KeyEvent.KEYCODE_DPAD_CENTER, KeyEvent.KEYCODE_ENTER, KeyEvent.KEYCODE_NUMPAD_ENTER, KeyEvent.KEYCODE_SPACE -> RemoteAction.TogglePlay
        KeyEvent.KEYCODE_DPAD_UP -> RemoteAction.ShowControls
        KeyEvent.KEYCODE_DPAD_DOWN -> RemoteAction.ShowQueue
        else -> RemoteAction.PassOn
    }

    private fun startSkip(keyCode: Int): RemoteAction? {
        skipKey = keyCode
        holding = false
        return null
    }

    private fun isForward(keyCode: Int) =
        keyCode == KeyEvent.KEYCODE_DPAD_RIGHT || keyCode == KeyEvent.KEYCODE_MEDIA_FAST_FORWARD
}
