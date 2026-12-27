package com.firestarterpro.templartv.player

import org.json.JSONObject

/**
 * Commercial breaks of a recording. The recording machine writes them beside the video as a file ending in
 * ".commercials.srt", one cue per break, which the server lists as an outside subtitle. It is only read
 * here to offer a button: it is never shown, and nothing is skipped by itself.
 */
object Breaks {
    /** Where the server keeps the list for one video. */
    data class Track(val sourceId: String, val index: Int)

    fun track(item: JSONObject): Track? {
        val source = item.optJSONArray("MediaSources")?.optJSONObject(0) ?: return null
        val streams = source.optJSONArray("MediaStreams") ?: return null
        val found = (0 until streams.length()).mapNotNull { streams.optJSONObject(it) }.firstOrNull { s ->
            s.optString("Type") == "Subtitle" && s.optBoolean("IsExternal") &&
                listOf("Path", "Title", "DisplayTitle").any { s.optString(it).contains("commercials", ignoreCase = true) }
        } ?: return null
        val id = source.optString("Id")
        val index = found.optInt("Index", -1)
        return if (id.isEmpty() || index < 0) null else Track(id, index)
    }

    private val CUE = Regex("""(\d+):(\d\d):(\d\d)[,.](\d{3})\s*-->\s*(\d+):(\d\d):(\d\d)[,.](\d{3})""")

    /** The cue the writer puts in while it has no break yet. */
    private const val PLACEHOLDER_MS = (99L * 3600 + 59 * 60 + 58) * 1000

    fun parse(srt: String): List<Marker> = CUE.findAll(srt).mapNotNull { m ->
        fun ms(at: Int) = (m.groupValues[at].toLong() * 3600 + m.groupValues[at + 1].toLong() * 60 +
            m.groupValues[at + 2].toLong()) * 1000 + m.groupValues[at + 3].toLong()
        val start = ms(1)
        val end = ms(5)
        if (start >= PLACEHOLDER_MS || end <= start) null else Marker(start, end, "Commercials")
    }.sortedBy { it.startMs }.toList()

    /** The break playing at [positionMs], unless there is hardly any of it left. */
    fun at(breaks: List<Marker>, positionMs: Long): Marker? =
        breaks.firstOrNull { positionMs >= it.startMs && positionMs < it.endMs - WORTH_SKIPPING_MS }

    private const val WORTH_SKIPPING_MS = 3_000L
}
