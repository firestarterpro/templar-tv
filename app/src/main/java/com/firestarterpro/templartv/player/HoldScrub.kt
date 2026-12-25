package com.firestarterpro.templartv.player

/** Where a held Left or Right button has moved to. Nothing is played from there until it is let go. */
class HoldScrub(
    private val startMs: Long,
    private val durationMs: Long,
    val forward: Boolean,
    private val settings: SkipSettings,
) {
    fun targetAt(heldMs: Long): Long {
        val held = heldMs.coerceAtLeast(0L)
        // Normal speed for 2 seconds, double until 5, then four times.
        val weighted = if (!settings.faster) held
        else held + (held - DOUBLE_AFTER_MS).coerceAtLeast(0L) + 2 * (held - FOUR_TIMES_AFTER_MS).coerceAtLeast(0L)
        val moved = weighted * settings.holdSecPerSec
        if (!forward) return (startMs - moved).coerceAtLeast(0L)
        // Stop just before the end, so letting go never starts the next video.
        val last = (durationMs - END_MARGIN_MS).coerceAtLeast(startMs)
        return (startMs + moved).coerceAtMost(last)
    }

    /** A hold that got this far must not play on: the next video would start by itself. */
    fun reachedEnd(targetMs: Long): Boolean = forward && targetMs >= durationMs - END_MARGIN_MS

    companion object {
        const val DOUBLE_AFTER_MS = 2_000L
        const val FOUR_TIMES_AFTER_MS = 5_000L
        const val END_MARGIN_MS = 1_000L
    }
}
