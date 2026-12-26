package com.firestarterpro.templartv.jellyfin

import kotlin.math.abs

/**
 * Keeps "opened it and went straight back" from being saved as progress. After [open], nothing is
 * saved until the position is [MIN_MOVE_MS] away from where the video opened, or it was watched to the
 * end. From then on every position is saved, so a later rewind counts too.
 *
 * Some files can't seek. "Resume" then plays from 0:00 without the viewer choosing that, so the old
 * spot is kept until playback has passed it.
 */
class SaveGate {
    private var index = -1
    var openedAtMs = 0L
        private set
    private var moved = false

    /** Call when a video opens at [positionMs]: first start, next in the queue, or waking from sleep. */
    fun open(index: Int, positionMs: Long) {
        this.index = index
        openedAtMs = positionMs
        moved = false
    }

    /** Whether this position should be saved. Once it says yes, it keeps saying yes until the next [open]. */
    fun shouldSave(index: Int, positionMs: Long, runtimeMs: Long, canSeek: Boolean = true): Boolean {
        if (index != this.index) return false
        if (!moved) {
            val finishedNow = JellyfinSyncRules.isWatched(positionMs, runtimeMs) &&
                !JellyfinSyncRules.isWatched(openedAtMs, runtimeMs)
            val change = positionMs - openedAtMs
            moved = finishedNow || (if (canSeek) abs(change) else change) >= MIN_MOVE_MS
        }
        return moved
    }

    /**
     * Where to open the video again after the TV slept at [positionMs]. A file that can't seek plays from
     * 0:00 again, so an older spot that playback hasn't passed yet stays the one to protect.
     */
    fun pickUpAt(positionMs: Long, canSeek: Boolean): Long =
        if (canSeek || moved) positionMs else maxOf(positionMs, openedAtMs)

    companion object {
        const val MIN_MOVE_MS = 10_000L
    }
}
