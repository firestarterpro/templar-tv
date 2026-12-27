package com.firestarterpro.templartv.jellyfin

/**
 * A recording can be watched while it is still being made. The player learns how long a file is only when
 * it opens it, so this follows the size on the server and says when to open it again for the new part.
 */
class GrowingRecording {
    /** The size when the player last opened the file. 0 until the server has said. */
    private var openedBytes = 0L
    private var lastBytes = 0L
    private var grewAtMs: Long? = null

    /** Call with every size the server reports. */
    fun sizeSeen(bytes: Long, nowMs: Long) {
        if (bytes <= 0L) return
        if (openedBytes == 0L) openedBytes = bytes
        if (lastBytes in 1 until bytes) grewAtMs = nowMs
        lastBytes = bytes
    }

    /** Still being written, or stopped so recently that it may only be a hiccup. */
    fun isGrowing(nowMs: Long): Boolean = grewAtMs?.let { nowMs - it < QUIET_MS } == true

    /**
     * Whether the player is close enough to the end it knows, and there is enough new to open again.
     * Opening again is a short hitch, and watching a few minutes behind is preferred to being right at live,
     * so someone who has caught up waits for a few minutes' worth and then plays them in one go.
     */
    fun shouldExtend(positionMs: Long, durationMs: Long, ended: Boolean, nowMs: Long): Boolean {
        if (durationMs <= 0L) return false
        val more = lastBytes - openedBytes
        if (more <= 0L) return false
        val enough = more >= openedBytes.toDouble() / durationMs * WORTH_MS
        if (!ended) return enough && durationMs - positionMs < NEAR_END_MS
        // At the very end, if nothing more has come for a while, take the last of it.
        return enough || grewAtMs?.let { nowMs - it >= SETTLED_MS } == true
    }

    /** The player has been told to open the file again. */
    fun extended() {
        openedBytes = lastBytes
    }

    companion object {
        /** Longer than the recorder's longest wait for the TV before it gives up (90 s). */
        const val QUIET_MS = 150_000L
        const val NEAR_END_MS = 20_000L
        const val WORTH_MS = 180_000L
        const val SETTLED_MS = 30_000L
        const val CHECK_EVERY_MS = 5_000L

        /** The whole size from a "Content-Range: bytes 0-0/12345" answer, or null. */
        fun totalBytes(contentRange: String?): Long? =
            contentRange?.substringAfterLast('/', "")?.trim()?.toLongOrNull()?.takeIf { it > 0L }
    }
}
