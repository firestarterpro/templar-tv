package com.firestarterpro.templartv.player

import java.util.Locale

/** The steps that one button walks through: 1 second, 5, 15, and then single frames. */
data class ReplayStep(val seconds: Int, val frame: Boolean) {
    val label: String get() = if (frame) "1 frame" else if (seconds == 1) "1 second" else "$seconds seconds"

    companion object {
        val LADDER = listOf(1, 5, 15)

        /** The next bigger step. After the biggest come single frames, and then 1 second again. */
        fun after(seconds: Int, frame: Boolean): ReplayStep {
            if (frame) return ReplayStep(LADDER.first(), false)
            val bigger = LADDER.firstOrNull { it > seconds } ?: return ReplayStep(seconds, true)
            return ReplayStep(bigger, false)
        }

        /** One size up or down, from a single frame to the biggest, without starting over at the ends. */
        fun next(seconds: Int, frame: Boolean, bigger: Boolean, frames: Boolean): ReplayStep = when {
            bigger -> if (frame) ReplayStep(LADDER.first(), false) else ReplayStep(LADDER.firstOrNull { it > seconds } ?: seconds, false)
            frame -> ReplayStep(seconds, true)
            else -> LADDER.lastOrNull { it < seconds }?.let { ReplayStep(it, false) } ?: ReplayStep(seconds, frames)
        }
    }
}

/**
 * Finds the spot to jump to for the next or the previous picture.
 *
 * The player shows the first picture at or after the spot it jumps to, and it only takes whole
 * milliseconds. So the target is half a picture early, where rounding can't skip one.
 * Pictures arrive on the playback thread and steps come from the remote, hence the locks.
 */
class FrameStepper {
    private val gaps = ArrayDeque<Long>()
    private var shownUs: Long? = null
    private var expectedUs: Long? = null

    /** A picture is shown. The length of one is measured, because recordings often don't state it. */
    @Synchronized fun onFrame(timeUs: Long) {
        val gap = shownUs?.let { timeUs - it }
        if (gap != null && gap in SHORTEST_US..LONGEST_US) {
            gaps.addLast(gap)
            if (gaps.size > MEASURED) gaps.removeFirst()
        }
        shownUs = timeUs
        // An earlier step may still arrive after a newer one was asked for.
        if (expectedUs?.let { kotlin.math.abs(timeUs - it) < frameUs(null) } == true) expectedUs = null
    }

    /** Where to jump to, in milliseconds. [positionMs] counts only while no picture was shown yet. */
    @Synchronized fun step(forward: Boolean, positionMs: Long, frameRate: Float?): Long {
        val frame = frameUs(frameRate)
        val from = expectedUs ?: shownUs ?: (positionMs * 1_000L)
        val to = (from + if (forward) frame else -frame).coerceAtLeast(0L)
        expectedUs = to
        return ((to - frame / 2) / 1_000L).coerceAtLeast(0L)
    }

    /** The last step is on screen, so a held button may take the next one. */
    @get:Synchronized val settled: Boolean get() = expectedUs == null

    /** Playback or a jump moved on: steps count from the picture on screen again. */
    @Synchronized fun moved() { expectedUs = null }

    /** Another video. */
    @Synchronized fun reset() {
        gaps.clear()
        shownUs = null
        expectedUs = null
    }

    /** The shortest gap seen lately: a dropped picture makes a gap longer, never shorter. */
    private fun frameUs(frameRate: Float?): Long =
        gaps.minOrNull() ?: frameRate?.takeIf { it in 10f..120f }?.let { (1_000_000 / it).toLong() } ?: USUAL_US

    private companion object {
        const val SHORTEST_US = 8_000L
        const val LONGEST_US = 101_000L
        const val USUAL_US = 33_367L
        const val MEASURED = 12
    }
}

/** Instant replay: back a few seconds, slow, and normal again where the button was pressed. */
class InstantReplay {
    private var startMs = 0L
    private var untilMs = 0L
    var active = false
        private set

    /** Where to play from. Pressed again during a replay, it is the same replay from its start. */
    fun start(positionMs: Long, backMs: Long): Long {
        if (!active) {
            startMs = (positionMs - backMs).coerceAtLeast(0L)
            untilMs = positionMs
            active = true
        }
        return startMs
    }

    fun isOver(positionMs: Long): Boolean = active && positionMs >= untilMs

    fun end() { active = false }

    companion object {
        /** Seconds to go back. A play in most sports fits in 8. */
        val BACK = listOf(5, 8, 10, 15, 30)
        const val DEFAULT_BACK = 8
    }
}

/** 1:02:03.45, for steps smaller than a second. */
fun preciseClock(ms: Long): String {
    val at = ms.coerceAtLeast(0L)
    return com.firestarterpro.templartv.jellyfin.ResumeQuestion.clock(at) + String.format(Locale.US, ".%02d", at % 1_000 / 10)
}
