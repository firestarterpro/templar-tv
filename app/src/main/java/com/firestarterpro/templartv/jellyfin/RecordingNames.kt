package com.firestarterpro.templartv.jellyfin

import java.time.LocalDateTime
import java.time.format.DateTimeFormatter
import java.util.Locale

/**
 * Antenna recordings are saved as "2026-01-31-19-05-00-Game-Home-at-Away.ts", sometimes with a
 * 12-character checksum at the end. This turns that into a title and a start time for the tiles.
 */
object RecordingNames {
    data class Recording(val title: String, val start: LocalDateTime)

    private val PATTERN =
        Regex("""^(\d{4})-(\d{2})-(\d{2})[- ](\d{2})-(\d{2})-(\d{2})[- ](.+?)(?:-[0-9a-f]{12})?$""")
    private val GAME_PREFIX = Regex("""^game\s+""", RegexOption.IGNORE_CASE)
    private val SHOWN = DateTimeFormatter.ofPattern("EEE MMM d, h:mm a", Locale.US)

    /** Null when [name] is not in the recorder's format or holds an impossible date. */
    fun parse(name: String): Recording? {
        val m = PATTERN.matchEntire(name.trim()) ?: return null
        val (y, mo, d, h, mi, s) = m.destructured
        val start = runCatching {
            LocalDateTime.of(y.toInt(), mo.toInt(), d.toInt(), h.toInt(), mi.toInt(), s.toInt())
        }.getOrNull() ?: return null
        val words = m.groupValues[7].replace('-', ' ').replace(Regex("""\s+"""), " ").trim()
        return Recording(words.replace(GAME_PREFIX, "").ifEmpty { words }, start)
    }

    /**
     * Recordings first, newest at the top, with a readable title and start time. Their picture is
     * dropped: a frame grabbed from a game can show the score. Other items follow unchanged.
     */
    fun arrange(items: List<JellyfinItem>): List<JellyfinItem> {
        val parsed = items.map { it to if (it.type == "Video") parse(it.title) else null }
        val recordings = parsed.mapNotNull { (item, rec) -> rec?.let { item to it } }
            .sortedByDescending { (_, rec) -> rec.start }
            .map { (item, rec) -> item.copy(title = rec.title, subtitle = rec.start.format(SHOWN), imageUrl = "") }
        return recordings + parsed.filter { it.second == null }.map { it.first }
    }
}
