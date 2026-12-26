package com.firestarterpro.templartv.player

/** What is playing. Each kind keeps its own skip and hold settings. */
enum class PlayKind(val key: String, val label: String) {
    VIDEO("video", "Movies and shows"),
    RECORDING("recording", "Recordings"),
    MUSIC("music", "Music");

    companion object {
        /** Jellyfin's "Video" is anything in a home video library: antenna recordings and family videos. */
        fun of(jellyfinType: String): PlayKind = when (jellyfinType) {
            "Audio" -> MUSIC
            "Video" -> RECORDING
            else -> VIDEO
        }
    }
}

/**
 * How far one tap skips, and how fast holding the button moves.
 * [holdSecPerSec] is seconds of video for each second held; [faster] speeds that up during a long hold.
 */
data class SkipSettings(val backSec: Int, val forwardSec: Int, val holdSecPerSec: Int, val faster: Boolean) {

    companion object {
        val BACK = listOf(1, 5, 10, 15, 30, 60)
        val FORWARD = listOf(1, 5, 10, 15, 30, 60, 90)
        val HOLD = listOf(15, 30, 60, 120, 300)

        fun defaults(kind: PlayKind): SkipSettings = when (kind) {
            PlayKind.VIDEO -> SkipSettings(10, 10, 60, true)
            PlayKind.RECORDING -> SkipSettings(1, 1, 120, true)
            PlayKind.MUSIC -> SkipSettings(10, 10, 15, true)
        }

        /** Saved values as they were read. Anything missing or not on the list becomes that one default. */
        fun checked(kind: PlayKind, back: Any?, forward: Any?, hold: Any?, faster: Any?): SkipSettings {
            val default = defaults(kind)
            return SkipSettings(
                backSec = (back as? Int)?.takeIf { it in BACK } ?: default.backSec,
                forwardSec = (forward as? Int)?.takeIf { it in FORWARD } ?: default.forwardSec,
                holdSecPerSec = (hold as? Int)?.takeIf { it in HOLD } ?: default.holdSecPerSec,
                faster = faster as? Boolean ?: default.faster,
            )
        }
    }
}
