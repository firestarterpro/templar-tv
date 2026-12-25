package com.firestarterpro.templartv.player

import com.firestarterpro.templartv.jellyfin.JellyfinSyncRules
import org.json.JSONObject

/** A named part of a video: a chapter, or the intro. */
data class Marker(val startMs: Long, val endMs: Long, val name: String)

/** What the player wants to know about one video. [showId] is empty for films and recordings. */
data class PlayerInfo(val showId: String = "", val chapters: List<Marker> = emptyList())

/** Reads chapters and intros from the server's answers. */
object Markers {
    fun info(item: JSONObject): PlayerInfo {
        val runtimeMs = item.optLong("RunTimeTicks", 0L) / JellyfinSyncRules.TICKS_PER_MS
        val array = item.optJSONArray("Chapters")
        val starts = (0 until (array?.length() ?: 0)).mapNotNull { array?.optJSONObject(it) }
            .map { it.optLong("StartPositionTicks", 0L) / JellyfinSyncRules.TICKS_PER_MS to it.optString("Name", "") }
            .sortedBy { it.first }
        val chapters = starts.mapIndexed { i, (start, name) ->
            Marker(start, starts.getOrNull(i + 1)?.first ?: maxOf(runtimeMs, start), name.ifBlank { "Chapter ${i + 1}" })
        }
        // A single chapter covers the whole video, which is no help.
        return PlayerInfo(item.optString("SeriesId", ""), chapters.takeIf { it.size > 1 }.orEmpty())
    }

    fun intro(answer: JSONObject): Marker? {
        val items = answer.optJSONArray("Items") ?: return null
        return (0 until items.length()).mapNotNull { items.optJSONObject(it) }
            .firstOrNull { it.optString("Type") == "Intro" }
            ?.let { Marker(it.optLong("StartTicks") / JellyfinSyncRules.TICKS_PER_MS, it.optLong("EndTicks") / JellyfinSyncRules.TICKS_PER_MS, "Intro") }
            ?.takeIf { it.endMs > it.startMs }
    }
}
