package com.firestarterpro.templartv.player

import com.firestarterpro.templartv.jellyfin.ResumeQuestion

/** One line in the side panel. It either [opens] another page or does something, named by [id]. */
data class MenuRow(val id: String, val label: String, val value: String = "", val opens: String? = null, val checked: Boolean = false)

data class Track(val id: String, val label: String, val selected: Boolean)

enum class LoopMode(val label: String) { OFF("Off"), ONE("This one"), ALL("Whole queue") }

/** Everything the menu shows, collected by the player each time a page is drawn. */
data class MenuState(
    val kind: PlayKind,
    val skip: SkipSettings,
    val canSeek: Boolean = true,
    val speed: Float = 1f,
    val slowSpeed: Float = 0.5f,
    val replayBackSec: Int = InstantReplay.DEFAULT_BACK,
    val subtitles: List<Track> = emptyList(),
    val subtitleSize: SubtitleSize = SubtitleSize.NORMAL,
    val subtitleColour: SubtitleColour = SubtitleColour.WHITE,
    val subtitleBox: Boolean = false,
    val audio: List<Track> = emptyList(),
    val ab: AbState = AbState.OFF,
    val loop: LoopMode = LoopMode.OFF,
    val shuffle: Boolean = false,
    val autoplayNext: Boolean = true,
    val sleep: String = "Off",
    val chapters: List<Marker> = emptyList(),
    val bookmarksMs: List<Long> = emptyList(),
    val picture: Picture = Picture.FIT,
    val night: Boolean = false,
    val hasShow: Boolean = false,
    val remember: Boolean = false,
    val stats: Boolean = false,
    val queue: List<String> = emptyList(),
    val queueIndex: Int = 0,
)

/** The gear menu and the queue, as plain lists. */
object PlayerMenu {
    const val MAIN = "main"
    const val QUEUE = "queue"
    private val SPEEDS = listOf(0.1f, 0.25f, 0.5f, 0.75f, 1f, 1.25f, 1.5f, 1.75f, 2f)
    private val SLEEP_MINUTES = listOf(15, 30, 45, 60, 90, 120)

    fun title(page: String, state: MenuState): String = when (page) {
        MAIN -> "Settings"
        QUEUE -> "Queue"
        "speed" -> "Speed"
        "slow" -> "Slow-motion button"
        "replay" -> "Instant replay goes back"
        "subtitles" -> "Subtitles"
        "subtitles_size" -> "Subtitle size"
        "subtitles_colour" -> "Subtitle colour"
        "audio" -> "Sound track"
        "loop" -> "Repeat"
        "sleep" -> "Sleep timer"
        "chapters" -> "Chapters"
        "bookmarks" -> "Bookmarks"
        "picture" -> "Picture"
        "skip" -> "Skip and hold: ${state.kind.label}"
        "skip_back" -> "Skip back"
        "skip_forward" -> "Skip forward"
        "skip_hold" -> "Speed while holding"
        else -> ""
    }

    /** The page Back goes to, or null to close the panel. */
    fun parent(page: String): String? = when {
        page == MAIN || page == QUEUE -> null
        page.startsWith("skip_") -> "skip"
        page.startsWith("subtitles_") -> "subtitles"
        else -> MAIN
    }

    fun page(page: String, state: MenuState): List<MenuRow> = when (page) {
        MAIN -> main(state)
        QUEUE -> state.queue.mapIndexed { i, title -> MenuRow("play=$i", title, checked = i == state.queueIndex) }
        "speed" -> listOf(MenuRow("slower", "A little slower"), MenuRow("faster_step", "A little faster")) +
            SPEEDS.map { MenuRow("speed=$it", Speeds.label(it), checked = it == state.speed) }
        "slow" -> PlayerPrefs.SLOW_SPEEDS.map { MenuRow("slow=$it", Speeds.label(it), checked = it == state.slowSpeed) }
        "replay" -> InstantReplay.BACK.map { MenuRow("replay=$it", seconds(it), checked = it == state.replayBackSec) }
        "subtitles" -> listOf(MenuRow("subtitle=", "Off", checked = state.subtitles.none { it.selected })) +
            state.subtitles.map { MenuRow("subtitle=${it.id}", it.label, checked = it.selected) } +
            MenuRow("subtitles_size", "Size", state.subtitleSize.label, opens = "subtitles_size") +
            MenuRow("subtitles_colour", "Colour", state.subtitleColour.label, opens = "subtitles_colour") +
            MenuRow("subtitle_box", "Dark box behind the text", onOff(state.subtitleBox))
        "subtitles_size" -> SubtitleSize.entries.map { MenuRow("size=${it.name}", it.label, checked = it == state.subtitleSize) }
        "subtitles_colour" -> SubtitleColour.entries.map { MenuRow("colour=${it.name}", it.label, checked = it == state.subtitleColour) }
        "audio" -> state.audio.map { MenuRow("audio=${it.id}", it.label, checked = it.selected) }
        "loop" -> LoopMode.entries.filter { it != LoopMode.ALL || state.queue.size > 1 }
            .map { MenuRow("loop=${it.name}", it.label, checked = it == state.loop) }
        "sleep" -> listOf(MenuRow("sleep=0", "Off", checked = state.sleep == "Off")) +
            SLEEP_MINUTES.map { MenuRow("sleep=$it", "$it minutes") } + MenuRow("sleep=end", "When this ends")
        "chapters" -> state.chapters.map { MenuRow("goto=${it.startMs}", it.name, ResumeQuestion.clock(it.startMs)) }
            .distinctBy { it.id }
        "bookmarks" -> listOf(MenuRow("bookmark", "Mark this spot")) +
            state.bookmarksMs.map { MenuRow("goto=$it", ResumeQuestion.clock(it)) } +
            state.bookmarksMs.map { MenuRow("unmark=$it", "Remove ${ResumeQuestion.clock(it)}") }
        "picture" -> Picture.entries.map { MenuRow("picture=${it.name}", it.label, checked = it == state.picture) }
        "skip" -> listOf(
            MenuRow("skip_back", "Skip back", seconds(state.skip.backSec), opens = "skip_back"),
            MenuRow("skip_forward", "Skip forward", seconds(state.skip.forwardSec), opens = "skip_forward"),
            MenuRow("skip_hold", "Speed while holding", perSecond(state.skip.holdSecPerSec), opens = "skip_hold"),
            MenuRow("faster", "Go faster the longer I hold", onOff(state.skip.faster)),
        )
        "skip_back" -> SkipSettings.BACK.map { MenuRow("back=$it", seconds(it), checked = it == state.skip.backSec) }
        "skip_forward" -> SkipSettings.FORWARD.map { MenuRow("forward=$it", seconds(it), checked = it == state.skip.forwardSec) }
        "skip_hold" -> SkipSettings.HOLD.map { MenuRow("hold=$it", perSecond(it), checked = it == state.skip.holdSecPerSec) }
        else -> emptyList()
    }

    private fun main(s: MenuState): List<MenuRow> = buildList {
        val many = s.queue.size > 1
        add(MenuRow("speed", "Speed", Speeds.label(s.speed), opens = "speed"))
        add(MenuRow("slow", "Slow-motion button", Speeds.label(s.slowSpeed), opens = "slow"))
        if (s.canSeek && s.kind != PlayKind.MUSIC) add(MenuRow("replay", "Instant replay goes back", seconds(s.replayBackSec), opens = "replay"))
        if (s.subtitles.isNotEmpty()) add(MenuRow("subtitles", "Subtitles", s.subtitles.firstOrNull { it.selected }?.label ?: "Off", opens = "subtitles"))
        if (s.audio.size > 1) add(MenuRow("audio", "Sound track", s.audio.firstOrNull { it.selected }?.label.orEmpty(), opens = "audio"))
        if (s.canSeek) add(MenuRow("ab", "A-B repeat", when (s.ab) { AbState.OFF -> "Off"; AbState.A_SET -> "A set, press for B"; AbState.ON -> "On" }))
        add(MenuRow("skip", "Skip and hold", "${s.skip.backSec} s back, ${s.skip.forwardSec} s forward", opens = "skip"))
        if (s.canSeek) add(MenuRow("jump", "Jump to a time"))
        if (s.canSeek && s.chapters.isNotEmpty()) add(MenuRow("chapters", "Chapters", "${s.chapters.size}", opens = "chapters"))
        if (s.canSeek) add(MenuRow("bookmarks", "Bookmarks", if (s.bookmarksMs.isEmpty()) "" else "${s.bookmarksMs.size}", opens = "bookmarks"))
        if (s.kind != PlayKind.MUSIC) add(MenuRow("picture", "Picture", s.picture.label, opens = "picture"))
        add(MenuRow("loop", "Repeat", s.loop.label, opens = "loop"))
        if (many) add(MenuRow("shuffle", "Shuffle", onOff(s.shuffle)))
        if (many && s.kind != PlayKind.MUSIC) add(MenuRow("autoplay", "Play the next one by itself", onOff(s.autoplayNext)))
        add(MenuRow("sleep", "Sleep timer", s.sleep, opens = "sleep"))
        add(MenuRow("night", "Night mode: quieter loud parts", onOff(s.night)))
        if (s.hasShow) add(MenuRow("remember", "Remember speed and subtitles for each show", onOff(s.remember)))
        add(MenuRow("stats", "Stats for nerds", onOff(s.stats)))
    }

    private fun onOff(on: Boolean) = if (on) "On" else "Off"
    private fun seconds(s: Int) = if (s == 1) "1 second" else "$s seconds"
    private fun perSecond(s: Int) = if (s >= 60) "${s / 60} min per second" else "$s s per second"
}
