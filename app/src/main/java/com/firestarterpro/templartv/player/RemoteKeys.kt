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
    /** One picture back or forward. */
    data class StepFrame(val forward: Boolean) : RemoteAction
    /** A jump of its own size, whatever the step is set to. */
    data class SkipBy(val seconds: Int) : RemoteAction
    data class SetSpeed(val speed: Float) : RemoteAction
    /** Down: the next step size. */
    data object ChangeStep : RemoteAction
    /** Down, held. */
    data object Replay : RemoteAction
    data object ToggleSlow : RemoteAction
    data object MarkAb : RemoteAction
    /** Dialpad: between normal speed and the last slow one. */
    data object DialSpeed : RemoteAction
    /** Dialpad: slow motion, then the next step and speed. */
    data object DialSlow : RemoteAction
    /** Dialpad: instant replay, or back to the furthest spot after a rewind. */
    data object ReplayOrReturn : RemoteAction
    data object ShowControls : RemoteAction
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
 * Down changes the step when it is let go, and starts the instant replay when it is held.
 *
 * A tap skips when the button is let go: only then is it clear it wasn't a hold. The release of a
 * button we handled is always ours too, so it can't press something that appeared in the meantime.
 */
class RemoteKeys {
    private val taken = mutableSetOf<Int>()
    private var skipKey: Int? = null
    private var holding = false
    private var replayed = false

    fun down(keyCode: Int, repeat: Int, layer: Layer): RemoteAction? {
        if (repeat > 0) {
            if (keyCode !in taken) return RemoteAction.PassOn
            oneStep(keyCode)?.let { return it }
            if (keyCode == KeyEvent.KEYCODE_DPAD_DOWN && !replayed) {
                replayed = true
                return RemoteAction.Replay
            }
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
            KeyEvent.KEYCODE_MEDIA_STEP_BACKWARD, KeyEvent.KEYCODE_MEDIA_STEP_FORWARD,
            KeyEvent.KEYCODE_PROG_RED, KeyEvent.KEYCODE_F12,
            KeyEvent.KEYCODE_MEDIA_SKIP_BACKWARD, KeyEvent.KEYCODE_MEDIA_SKIP_FORWARD,
            in KeyEvent.KEYCODE_F1..KeyEvent.KEYCODE_F6 -> oneStep(keyCode)
            // No remote for this TV has colour buttons, so the tablet remote uses their codes.
            KeyEvent.KEYCODE_PROG_GREEN -> RemoteAction.ToggleSlow
            KeyEvent.KEYCODE_PROG_YELLOW -> RemoteAction.Replay
            KeyEvent.KEYCODE_PROG_BLUE -> RemoteAction.MarkAb
            in KeyEvent.KEYCODE_F7..KeyEvent.KEYCODE_F11 -> RemoteAction.SetSpeed(SPEEDS[keyCode - KeyEvent.KEYCODE_F7])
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
        if (keyCode == KeyEvent.KEYCODE_DPAD_DOWN) return if (replayed) null else RemoteAction.ChangeStep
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
        KeyEvent.KEYCODE_DPAD_DOWN -> { replayed = false; null }
        else -> RemoteAction.PassOn
    }

    private fun startSkip(keyCode: Int): RemoteAction? {
        skipKey = keyCode
        holding = false
        return null
    }

    /** Keys for a jog wheel and fixed step buttons: each press counts at once, without waiting to see if it is held. */
    private fun oneStep(keyCode: Int): RemoteAction? = when (keyCode) {
        // The Streamer's remote service only passes on F1 to F12 and the colour buttons of all these.
        KeyEvent.KEYCODE_MEDIA_STEP_BACKWARD, KeyEvent.KEYCODE_PROG_RED -> RemoteAction.StepFrame(forward = false)
        KeyEvent.KEYCODE_MEDIA_STEP_FORWARD, KeyEvent.KEYCODE_F12 -> RemoteAction.StepFrame(forward = true)
        KeyEvent.KEYCODE_MEDIA_SKIP_BACKWARD -> RemoteAction.SkipBack
        KeyEvent.KEYCODE_MEDIA_SKIP_FORWARD -> RemoteAction.SkipForward
        in KeyEvent.KEYCODE_F1..KeyEvent.KEYCODE_F6 -> RemoteAction.SkipBy(FIXED_STEPS[keyCode - KeyEvent.KEYCODE_F1])
        else -> null
    }

    private fun isForward(keyCode: Int) =
        keyCode == KeyEvent.KEYCODE_DPAD_RIGHT || keyCode == KeyEvent.KEYCODE_MEDIA_FAST_FORWARD

    private companion object {
        /** F1 to F6, in seconds. */
        val FIXED_STEPS = listOf(-15, -5, -1, 1, 5, 15)

        /** F7 to F11. */
        val SPEEDS = listOf(0.1f, 0.25f, 0.5f, 1f, 2f)
    }
}
