package com.firestarterpro.templartv.player

import android.content.Context

enum class Picture(val label: String) { FIT("Fit"), FILL("Fill the screen, cuts the edges"), STRETCH("Stretch") }

enum class SubtitleSize(val label: String, val scale: Float) {
    SMALL("Small", 0.75f), NORMAL("Normal", 1f), LARGE("Large", 1.35f), HUGE("Extra large", 1.75f)
}

enum class SubtitleColour(val label: String, val argb: Int) {
    WHITE("White", 0xFFFFFFFF.toInt()), YELLOW("Yellow", 0xFFFFE45C.toInt()), CYAN("Light blue", 0xFF8FE3FF.toInt())
}

/** What "Remember for this show" keeps. [subtitles] is a language, or null for off. */
data class ShowChoice(val speed: Float, val subtitles: String?)

/** Player settings, on this device only. A damaged value reads as its default. */
class PlayerPrefs(context: Context) {
    private val prefs = context.applicationContext.getSharedPreferences(FILE, Context.MODE_PRIVATE)
    private fun read(key: String): Any? = prefs.all[key]

    init {
        // Once: recordings now start with 1-second steps, also where the old 10 and 30 were saved.
        if (!prefs.contains(REPLAY_STEPS)) {
            prefs.edit().putBoolean(REPLAY_STEPS, true)
                .remove("${PlayKind.RECORDING.key}_back").remove("${PlayKind.RECORDING.key}_forward").apply()
        }
    }

    fun skip(kind: PlayKind): SkipSettings = SkipSettings.checked(
        kind, read("${kind.key}_back"), read("${kind.key}_forward"), read("${kind.key}_hold"), read("${kind.key}_faster"),
    )

    fun saveSkip(kind: PlayKind, settings: SkipSettings) {
        prefs.edit()
            .putInt("${kind.key}_back", settings.backSec)
            .putInt("${kind.key}_forward", settings.forwardSec)
            .putInt("${kind.key}_hold", settings.holdSecPerSec)
            .putBoolean("${kind.key}_faster", settings.faster)
            .apply()
    }

    var slowSpeed: Float
        get() = (read("slow") as? Float)?.takeIf { it in SLOW_SPEEDS } ?: 0.5f
        set(v) { prefs.edit().putFloat("slow", v).apply() }

    /** How many seconds instant replay goes back. */
    var replayBackSec: Int
        get() = (read("replay_back") as? Int)?.takeIf { it in InstantReplay.BACK } ?: InstantReplay.DEFAULT_BACK
        set(v) { prefs.edit().putInt("replay_back", v).apply() }

    var night: Boolean
        get() = read("night") as? Boolean ?: false
        set(v) { prefs.edit().putBoolean("night", v).apply() }

    var autoplayNext: Boolean
        get() = read("autoplay") as? Boolean ?: true
        set(v) { prefs.edit().putBoolean("autoplay", v).apply() }

    var remember: Boolean
        get() = read("remember") as? Boolean ?: false
        set(v) { prefs.edit().putBoolean("remember", v).apply() }

    var picture: Picture
        get() = Picture.entries.firstOrNull { it.name == read("picture") } ?: Picture.FIT
        set(v) { prefs.edit().putString("picture", v.name).apply() }

    var subtitleSize: SubtitleSize
        get() = SubtitleSize.entries.firstOrNull { it.name == read("subtitle_size") } ?: SubtitleSize.NORMAL
        set(v) { prefs.edit().putString("subtitle_size", v.name).apply() }

    var subtitleColour: SubtitleColour
        get() = SubtitleColour.entries.firstOrNull { it.name == read("subtitle_colour") } ?: SubtitleColour.WHITE
        set(v) { prefs.edit().putString("subtitle_colour", v.name).apply() }

    var subtitleBox: Boolean
        get() = read("subtitle_box") as? Boolean ?: false
        set(v) { prefs.edit().putBoolean("subtitle_box", v).apply() }

    fun show(showId: String): ShowChoice? {
        val saved = (read("show_$showId") as? String)?.split('|') ?: return null
        val speed = saved.getOrNull(0)?.toFloatOrNull()?.takeIf { it in 0.25f..2f } ?: return null
        return ShowChoice(speed, saved.getOrNull(1)?.takeIf { it.isNotEmpty() })
    }

    fun saveShow(showId: String, choice: ShowChoice) {
        prefs.edit().putString("show_$showId", "${choice.speed}|${choice.subtitles.orEmpty()}").apply()
    }

    companion object {
        const val FILE = "templar_player"
        private const val REPLAY_STEPS = "replay_steps"
        val SLOW_SPEEDS = listOf(0.25f, 0.5f, 0.75f)
    }
}

/** Your own marks in a video, on this device only. */
class Bookmarks(context: Context) {
    private val prefs = context.applicationContext.getSharedPreferences("templar_bookmarks", Context.MODE_PRIVATE)

    fun list(itemId: String): List<Long> =
        (prefs.all[itemId] as? String).orEmpty().split(',').mapNotNull { it.toLongOrNull() }.sorted()

    /** Kept to the whole second, so marking the same moment twice gives one mark. */
    fun add(itemId: String, positionMs: Long) = save(itemId, list(itemId) + positionMs / 1_000 * 1_000)

    fun remove(itemId: String, positionMs: Long) = save(itemId, list(itemId) - positionMs)

    private fun save(itemId: String, marks: List<Long>) {
        prefs.edit().putString(itemId, marks.distinct().sorted().joinToString(",")).apply()
    }
}
