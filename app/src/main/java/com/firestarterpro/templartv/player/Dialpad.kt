package com.firestarterpro.templartv.player

import android.view.KeyEvent
import kotlin.math.abs
import kotlin.math.roundToInt

/**
 * A Logitech MX Dialpad paired straight to the TV. Android sees it as a mouse: the big dial scrolls
 * sideways, the roller scrolls up and down, and the four buttons arrive as only two keys, in
 * diagonal pairs. So each pair does one thing when tapped and another when held.
 *
 * The dial moves through the video by its own step, which is tied to a slow speed: see [PRESETS].
 */
class Dialpad {
    private var clicks = 0
    private var rolledAt: Long? = null
    private var pressed: Int? = null
    private var chosen = 0

    /** The dial's step and the slow speed that goes with it. */
    val preset: DialPreset get() = PRESETS[chosen]

    /** Button 1 held. The first time starts slow motion as it is set; while slow, moves on to the next pair. */
    fun nextPreset(slow: Boolean): DialPreset {
        if (slow) chosen = (chosen + 1) % PRESETS.size
        return preset
    }

    /** The dial turned. Android multiplies fast turns, up to 4 times, so one report counts for a few clicks at most. */
    fun turn(scroll: Float) {
        if (scroll == 0f) return
        val turned = scroll.roundToInt().coerceIn(-MOST_CLICKS, MOST_CLICKS).let { if (it != 0) it else if (scroll > 0) 1 else -1 }
        // The other way: what is still waiting no longer counts.
        clicks = if (clicks != 0 && (clicks > 0) != (turned > 0)) turned else clicks + turned
    }

    val waiting: Boolean get() = clicks != 0

    /** The clicks since the last time: forward is positive. */
    fun takeClicks(): Int = clicks.also { clicks = 0 }

    /** The roller moved: true to turn the sound up, false to turn it down, null while the same roll goes on. */
    fun roll(scroll: Float, nowMs: Long): Boolean? {
        if (abs(scroll) == 0f) return null
        val last = rolledAt
        if (last != null && nowMs - last < ROLL_PAUSE_MS) return null
        rolledAt = nowMs
        return scroll > 0
    }

    /** True when this button can be held, so the caller starts waiting [HOLD_MS]. */
    fun down(keyCode: Int, repeat: Int): Boolean {
        if (repeat > 0 || keyCode !in BUTTONS) return false
        pressed = keyCode
        return true
    }

    /** Still down after [HOLD_MS]. */
    fun held(): RemoteAction? = when (pressed.also { pressed = null }) {
        KeyEvent.KEYCODE_BACK -> RemoteAction.DialSlow
        KeyEvent.KEYCODE_FORWARD -> RemoteAction.ReplayOrReturn
        else -> null
    }

    /** Null after a hold: that already did its thing. */
    fun up(keyCode: Int, canceled: Boolean): RemoteAction? {
        if (pressed != keyCode) return null
        pressed = null
        if (canceled) return null
        return if (keyCode == KeyEvent.KEYCODE_BACK) RemoteAction.DialSpeed else RemoteAction.TogglePlay
    }

    fun cancel() {
        clicks = 0
        pressed = null
    }

    companion object {
        val PRESETS = listOf(DialPreset(0, 0.25f), DialPreset(2, 0.5f), DialPreset(7, 0.75f))
        const val HOLD_MS = 500L
        private const val MOST_CLICKS = 3
        private const val ROLL_PAUSE_MS = 180L

        /** Top left and bottom right are Back; top right and bottom left are Forward. */
        private val BUTTONS = setOf(KeyEvent.KEYCODE_BACK, KeyEvent.KEYCODE_FORWARD)

        fun isDialpad(vendorId: Int, productId: Int) = vendorId == 0x046D && productId == 0xBC00
    }
}

/** [seconds] 0 is one picture a click. */
data class DialPreset(val seconds: Int, val slow: Float) {
    val frame: Boolean get() = seconds == 0
    val label: String get() = if (frame) "1 frame" else "$seconds seconds"
}

/** The furthest spot this video was watched to, so that one button can go back there after a rewind. */
class FurthestSpot {
    private var ms = 0L

    fun saw(positionMs: Long) { if (positionMs > ms) ms = positionMs }

    /** Where to return to, or null when already there. */
    fun returnFrom(positionMs: Long): Long? = ms.takeIf { it - positionMs > NEAR_MS }

    fun reset() { ms = 0L }

    private companion object {
        const val NEAR_MS = 3_000L
    }
}
