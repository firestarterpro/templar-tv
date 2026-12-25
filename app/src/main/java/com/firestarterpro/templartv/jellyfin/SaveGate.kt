package com.firestarterpro.templartv.jellyfin

import kotlin.math.abs

/**
 * Keeps "opened it and went straight back" from being saved as progress. After [open], nothing is
 * saved until the position is [MIN_MOVE_MS] away from where the video opened, or it was watched to the
 * end. From then on every position is saved, so a later rewind counts too.
 */
class SaveGate {
    private var index = -1
    private var openedAtMs = 0L
    private var moved = false

    /** Call when a video opens at [positionMs]: first start, next in the queue, or waking from sleep. */
    fun open(index: Int, positionMs: Long) {
        this.index = index
        openedAtMs = positionMs
        moved = false
    }

    /** Whether this position should be saved. Once it says yes, it keeps saying yes until the next [open]. */
    fun shouldSave(index: Int, positionMs: Long, runtimeMs: Long): Boolean {
        if (index != this.index) return false
        if (!moved) {
            val finishedNow = JellyfinSyncRules.isWatched(positionMs, runtimeMs) &&
                !JellyfinSyncRules.isWatched(openedAtMs, runtimeMs)
            moved = finishedNow || abs(positionMs - openedAtMs) >= MIN_MOVE_MS
        }
        return moved
    }

    companion object {
        const val MIN_MOVE_MS = 10_000L
    }
}
