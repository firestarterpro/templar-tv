package com.firestarterpro.templartv.player

import android.view.KeyEvent
import kotlin.math.abs
import kotlin.math.ln
import kotlin.math.pow
import kotlin.math.roundToInt

/**
 * A Logitech MX Dialpad paired straight to the TV. Android sees it as a mouse: the big dial scrolls
 * sideways, the roller scrolls up and down, and the four buttons arrive as only two keys, in
 * diagonal pairs. So each pair does one thing when tapped and another when held.
 *
 * How far a click of the dial moves depends on how fast it is spun: see [DialSpin].
 */
class Dialpad {
    private var rolledAt: Long? = null
    private var pressed: Int? = null
    private var chosen = 0

    /** The slow speed that button 1 switches to. */
    val slowSpeed: Float get() = SLOW_SPEEDS[chosen]

    /** Button 1 held. The first time starts slow motion as it is set; while slow, moves on to the next speed. */
    fun nextSlowSpeed(slow: Boolean): Float {
        if (slow) chosen = (chosen + 1) % SLOW_SPEEDS.size
        return slowSpeed
    }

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
        pressed = null
    }

    companion object {
        val SLOW_SPEEDS = listOf(0.25f, 0.5f, 0.75f)
        const val HOLD_MS = 500L
        private const val ROLL_PAUSE_MS = 180L

        /** Top left and bottom right are Back; top right and bottom left are Forward. */
        private val BUTTONS = setOf(KeyEvent.KEYCODE_BACK, KeyEvent.KEYCODE_FORWARD)

        fun isDialpad(vendorId: Int, productId: Int) = vendorId == 0x046D && productId == 0xBC00
    }
}

/** Where the dial wants to go: whole pictures, or milliseconds once it is spun faster. */
sealed interface DialMove {
    data class Frames(val count: Int) : DialMove
    /** [coarse] is a second a click or more, or slowing down from that: not looking for one picture. */
    data class Jump(val ms: Long, val coarse: Boolean) : DialMove
}

/**
 * The big dial. A slow turn is one picture a click, a quicker one goes up to a second a click, and
 * from there the clicks keep growing until one hard spin goes through about the whole video.
 *
 * Measured on the Dialpad (2026-12-26): slow clicks are 1.0 each; a casual turn is 20 to 90 a second;
 * a hard spin is 200 to 700 a second for half a second. Android already multiplies fast turns, up to
 * 4 times, and that is part of these numbers.
 */
class DialSpin {
    private class Turned(val atMs: Long, val amount: Float)

    private val lately = ArrayDeque<Turned>()
    private var forward = true
    private var lastAt: Long? = null
    private var lastRate = 0f
    private var frames = 0
    private var ms = 0.0
    private var coarse = false
    private var lastCoarseAt: Long? = null

    val waiting: Boolean get() = frames != 0 || ms != 0.0

    /** Only whole pictures are waiting. */
    val byFrame: Boolean get() = ms == 0.0

    /** False when this turn starts a new spin. */
    fun goesOn(nowMs: Long): Boolean = lastAt?.let { nowMs - it < SPIN_PAUSE_MS } == true

    /** The dial turned by [scroll]. With [pictures] false (music) the smallest step is a second. */
    fun turn(scroll: Float, nowMs: Long, durationMs: Long, pictures: Boolean) {
        if (scroll == 0f) return
        val last = lastAt
        if (last != null && (scroll > 0) != forward) {
            // Letting go after a hard spin makes the dial rock back a little.
            if (lastRate > SECOND_RATE && nowMs - last < ROCK_BACK_MS) return
            // The other way: what is still waiting no longer counts.
            clear()
        }
        forward = scroll > 0
        lastAt = nowMs
        while (lately.isNotEmpty() && nowMs - lately.first().atMs >= WINDOW_MS) lately.removeFirst()
        lately.addLast(Turned(nowMs, abs(scroll)))
        lastRate = lately.map { it.amount }.sum() * 1_000f / WINDOW_MS

        val sign = if (forward) 1 else -1
        // Every spin ends slowly. That is not yet looking for one picture.
        val slowingDown = lastCoarseAt?.let { nowMs - it < SLOWING_MS } == true
        if (pictures && lastRate <= FRAME_RATE && ms == 0.0 && !slowingDown) {
            frames += sign * abs(scroll).roundToInt().coerceAtLeast(1)
            return
        }
        val step = stepMs(lastRate, durationMs).coerceAtLeast(if (pictures) FRAME_MS else SECOND_MS)
        // Pictures that were still waiting go along.
        ms += frames * FRAME_MS + sign * step * abs(scroll)
        frames = 0
        if (step >= SECOND_MS) lastCoarseAt = nowMs
        coarse = step >= SECOND_MS || slowingDown
    }

    /** Everything since the last time, or null. */
    fun take(): DialMove? = when {
        ms != 0.0 -> DialMove.Jump(ms.toLong(), coarse)
        frames != 0 -> DialMove.Frames(frames)
        else -> null
    }.also { frames = 0; ms = 0.0 }

    fun clear() {
        lately.clear()
        lastAt = null
        lastRate = 0f
        frames = 0
        ms = 0.0
        coarse = false
        lastCoarseAt = null
    }

    companion object {
        /** Up to this many clicks a second, a click is one picture. */
        const val FRAME_RATE = 15f
        /** Here a click is one second. */
        const val SECOND_RATE = 60f
        /** From here on a click is the biggest step: a hundredth of the video. */
        const val TOP_RATE = 600f
        private const val TOP_PART = 100.0
        private const val FRAME_MS = 33.0
        private const val SECOND_MS = 1_000.0
        private const val WINDOW_MS = 200L
        private const val ROCK_BACK_MS = 150L
        private const val SPIN_PAUSE_MS = 600L
        private const val SLOWING_MS = 1_000L

        /** How far one click goes at [rate] clicks a second. Grows evenly, without jumps between the ranges. */
        fun stepMs(rate: Float, durationMs: Long): Double {
            val top = (durationMs / TOP_PART).coerceAtLeast(SECOND_MS)
            return when {
                rate <= FRAME_RATE -> FRAME_MS
                rate <= SECOND_RATE -> grow(FRAME_MS, SECOND_MS, share(rate, FRAME_RATE, SECOND_RATE))
                rate < TOP_RATE -> grow(SECOND_MS, top, share(rate, SECOND_RATE, TOP_RATE))
                else -> top
            }
        }

        private fun share(rate: Float, from: Float, to: Float) = ln(rate / from) / ln(to / from)
        private fun grow(from: Double, to: Double, share: Float) = from * (to / from).pow(share.toDouble())
    }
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
