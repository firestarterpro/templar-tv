package com.firestarterpro.templartv.jellyfin

/** What to do when a video is opened, before anything plays. */
sealed interface StartStep {
    /** The server says nothing is saved (or it was finished), so there is nothing to ask. */
    data object FromBeginning : StartStep

    /** There is a saved spot: ask "Resume" or "Start over". */
    data class Ask(val savedMs: Long) : StartStep

    /** The server gave no answer. Never treated as "nothing saved": playing would replace the saved spot. */
    data object Unknown : StartStep
}

/** Pure rules for asking "Resume" or "Start over". */
object ResumeQuestion {
    /** Music, and videos while sync is off, start at the beginning without a check, as before. */
    fun needsCheck(syncOn: Boolean, type: String): Boolean = syncOn && JellyfinSyncRules.isSyncableType(type)

    /** [fresh] is the item as the server has it now, or null when the server didn't answer for it. */
    fun stepFor(fresh: JellyfinItem?): StartStep {
        if (fresh == null) return StartStep.Unknown
        val savedMs = JellyfinSyncRules.resumeFrom(fresh)
        return if (savedMs > 0L) StartStep.Ask(savedMs) else StartStep.FromBeginning
    }

    /** 45:12 or 1:02:03. */
    fun clock(ms: Long): String {
        val total = ms.coerceAtLeast(0L) / 1_000
        val h = total / 3_600
        val m = total % 3_600 / 60
        val s = (total % 60).toString().padStart(2, '0')
        return if (h > 0) "$h:${m.toString().padStart(2, '0')}:$s" else "$m:$s"
    }
}

/** Runtime and resume spot of every queue entry, in queue order. 0 means unknown runtime, or start at the beginning. */
class QueueSpots(val runtimesMs: LongArray, val resumeMs: LongArray) {

    /** The same queue with what the server says now. Entries it didn't return keep what they had. */
    fun refreshed(ids: List<String>, fresh: Map<String, JellyfinItem>) = QueueSpots(
        runtimesMs = LongArray(ids.size) { i -> fresh[ids[i]]?.runtimeMs ?: runtimesMs.getOrElse(i) { 0L } },
        resumeMs = LongArray(ids.size) { i ->
            fresh[ids[i]]?.let { JellyfinSyncRules.resumeFrom(it) } ?: resumeMs.getOrElse(i) { 0L }
        },
    )

    /** Remembers where an entry was left, so going back to it in the queue doesn't use an older spot. */
    fun leftAt(index: Int, positionMs: Long) {
        if (index !in resumeMs.indices) return
        val finished = JellyfinSyncRules.isWatched(positionMs, runtimesMs.getOrElse(index) { 0L })
        resumeMs[index] = if (finished) 0L else positionMs.coerceAtLeast(0L)
    }
}
