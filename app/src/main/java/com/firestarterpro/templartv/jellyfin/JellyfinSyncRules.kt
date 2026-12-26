package com.firestarterpro.templartv.jellyfin

/** Pure sync rules for Jellyfin video playback. */
object JellyfinSyncRules {
    const val TICKS_PER_MS = 10_000L
    const val PROGRESS_EVERY_MS = 10_000L
    const val WATCHED_AT = 0.90

    fun isSyncableType(type: String): Boolean =
        type == "Movie" || type == "Episode" || type == "Video"

    fun msToTicks(ms: Long): Long = ms.coerceAtLeast(0L) * TICKS_PER_MS

    fun isWatched(positionMs: Long, runtimeMs: Long): Boolean =
        runtimeMs > 0L && positionMs >= runtimeMs * WATCHED_AT

    /**
     * Whether "stopped playing" is a moment to save. With the new controls a jump counts as stopped while it
     * loads, although the viewer is still watching; saving then would mark a video watched after one jump.
     */
    fun savesOnStop(newControls: Boolean, playWhenReady: Boolean, buffering: Boolean): Boolean =
        !(newControls && playWhenReady && buffering)

    /** Where to offer resuming from; 0 means start from the beginning. */
    fun resumeFrom(item: JellyfinItem): Long =
        if (item.played || item.positionMs <= 0L || isWatched(item.positionMs, item.runtimeMs)) 0L else item.positionMs

    /** Says whose watch progress this TV saves. Empty until the server has told us the name. */
    fun savedAs(userName: String): String =
        if (userName.isBlank()) "" else "Watch progress is saved as Jellyfin user: $userName"
}
