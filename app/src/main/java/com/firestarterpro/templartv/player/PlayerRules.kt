package com.firestarterpro.templartv.player

import androidx.media3.common.C
import androidx.media3.common.Player

/** What OK or Play has to do. Decided before anything is moved. */
enum class PlayStep {
    /** Stopped by an error: the player has to open the video again first. */
    RETRY,

    /** The video is over: from 0:00 again. */
    RESTART,
    PLAY,
    PAUSE,
}

/** Small decisions of the player controls, kept apart so they can be tested. */
object PlayerRules {
    fun playStep(state: Int, playWhenReady: Boolean): PlayStep = when {
        state == Player.STATE_IDLE -> PlayStep.RETRY
        state == Player.STATE_ENDED -> PlayStep.RESTART
        playWhenReady -> PlayStep.PAUSE
        else -> PlayStep.PLAY
    }

    /** Whether the player stops when this item ends. Repeat wins over "play next" off; the sleep timer wins over both. */
    fun stopsAtEnd(sleepAtEnd: Boolean, autoplayNext: Boolean, loop: LoopMode, music: Boolean): Boolean =
        sleepAtEnd || (!autoplayNext && loop == LoopMode.OFF && !music)

    /**
     * The subtitle language to remember for a show: null is Off. A track without a language is kept as
     * "undetermined", not as Off. [showing] is false when nothing is on although subtitles aren't switched
     * off (this episode lacks the language), and then the earlier choice stays.
     */
    fun rememberedSubtitle(off: Boolean, showing: Boolean, language: String?, before: String?): String? = when {
        off -> null
        showing -> language?.takeIf { it.isNotEmpty() } ?: C.LANGUAGE_UNDETERMINED
        else -> before
    }

    /** Play order for shuffle: the current song first, then every other one, those before it included. */
    fun shuffleOrder(count: Int, current: Int, random: java.util.Random): IntArray {
        if (current !in 0 until count) return (0 until count).shuffled(random).toIntArray()
        return (listOf(current) + (0 until count).filter { it != current }.shuffled(random)).toIntArray()
    }
}
