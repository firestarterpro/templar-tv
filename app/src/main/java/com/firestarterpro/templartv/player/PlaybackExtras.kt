package com.firestarterpro.templartv.player

import kotlin.math.abs
import kotlin.math.roundToInt

/** Playback speed from 0.25x to 2x in steps of 0.05, counted in whole steps so it never drifts. */
object Speeds {
    private const val PER_1X = 20
    private const val SLOWEST = 5
    private const val FASTEST = 40

    fun step(current: Float, up: Boolean): Float {
        val steps = (current * PER_1X).roundToInt() + if (up) 1 else -1
        return steps.coerceIn(SLOWEST, FASTEST).toFloat() / PER_1X
    }

    fun label(speed: Float): String {
        val hundredths = (speed * 100).roundToInt()
        if (hundredths == 100) return "Normal"
        val rest = (hundredths % 100).toString().padStart(2, '0').trimEnd('0')
        return "${hundredths / 100}${if (rest.isEmpty()) "" else ".$rest"}x"
    }
}

/** The slow-motion button: down to the slow speed, and back to whatever was used before. */
class SlowMotion {
    private var before = 1f

    /** The slow speed was changed: while slow motion is on, the speed changes with it. */
    fun retuned(current: Float, oldSlow: Float, newSlow: Float): Float = if (current == oldSlow) newSlow else current

    fun toggle(current: Float, slow: Float): Float {
        if (current == slow) return before.also { before = 1f }
        before = current
        return slow
    }
}

enum class AbState { OFF, A_SET, ON }

/** Repeats the part between two marks. One button: set A, set B, off. */
class AbRepeat {
    var state = AbState.OFF
        private set
    var aMs = 0L
        private set
    var bMs = 0L
        private set

    fun mark(positionMs: Long): AbState {
        when (state) {
            AbState.OFF -> { aMs = positionMs; state = AbState.A_SET }
            AbState.A_SET -> if (abs(positionMs - aMs) >= SHORTEST_MS) {
                val first = aMs
                aMs = minOf(first, positionMs)
                bMs = maxOf(first, positionMs)
                state = AbState.ON
            }
            AbState.ON -> clear()
        }
        return state
    }

    /** A, once playback has reached B; null otherwise. */
    fun jumpBackTo(positionMs: Long): Long? = if (state == AbState.ON && positionMs >= bMs) aMs else null

    fun clear() {
        state = AbState.OFF
        aMs = 0L
        bMs = 0L
    }

    private companion object { const val SHORTEST_MS = 1_000L }
}

/** Stops playback after some minutes, or when the current video ends. Goes off once. */
class SleepTimer {
    var stopAtMs: Long? = null
        private set
    var stopAtEnd = false
        private set

    fun set(minutes: Int, nowMs: Long) {
        cancel()
        stopAtMs = nowMs + minutes * 60_000L
    }

    fun atEndOfVideo() {
        cancel()
        stopAtEnd = true
    }

    fun cancel() {
        stopAtMs = null
        stopAtEnd = false
    }

    fun due(nowMs: Long): Boolean {
        val at = stopAtMs ?: return false
        return (nowMs >= at).also { if (it) cancel() }
    }

    fun dueAtEnd(): Boolean = stopAtEnd.also { if (it) cancel() }
}
