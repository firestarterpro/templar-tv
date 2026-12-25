package com.firestarterpro.templartv.player

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class PlayerMenuTest {

    private val film = MenuState(kind = PlayKind.VIDEO, skip = SkipSettings.defaults(PlayKind.VIDEO))
    private val full = film.copy(
        queue = listOf("One", "Two"), hasShow = true,
        subtitles = listOf(Track("s1", "English", true)), audio = listOf(Track("a1", "English", true), Track("a2", "Spanish", false)),
        chapters = listOf(Marker(0L, 60_000L, "Start"), Marker(60_000L, 120_000L, "Middle")), bookmarksMs = listOf(65_000L),
    )

    private fun ids(page: String, state: MenuState) = PlayerMenu.page(page, state).map { it.id }

    @Test fun rowsWithNothingToOfferAreLeftOut() {
        val shown = ids(PlayerMenu.MAIN, film)
        for (id in listOf("subtitles", "audio", "chapters", "shuffle", "autoplay", "remember")) assertFalse(id, id in shown)
        val all = ids(PlayerMenu.MAIN, full)
        for (id in listOf("subtitles", "audio", "chapters", "shuffle", "autoplay", "remember")) assertTrue(id, id in all)
    }

    @Test fun musicHasNoPictureSetting() {
        assertTrue("picture" in ids(PlayerMenu.MAIN, film))
        assertFalse("picture" in ids(PlayerMenu.MAIN, film.copy(kind = PlayKind.MUSIC)))
    }

    @Test fun aFileThatCannotSkipHidesEverythingThatNeedsIt() {
        val shown = ids(PlayerMenu.MAIN, full.copy(canSeek = false))
        for (id in listOf("ab", "jump", "chapters", "bookmarks")) assertFalse(id, id in shown)
    }

    @Test fun everyRowThatOpensAPageOpensOneWithRowsAndATitle() {
        val seen = mutableSetOf(PlayerMenu.MAIN)
        val toVisit = ArrayDeque(seen)
        while (toVisit.isNotEmpty()) {
            val page = toVisit.removeFirst()
            val rows = PlayerMenu.page(page, full)
            assertTrue(page, rows.isNotEmpty())
            assertTrue(page, PlayerMenu.title(page, full).isNotBlank())
            assertEquals("no repeats on $page", rows.size, rows.map { it.id }.toSet().size)
            rows.mapNotNull { it.opens }.filter { seen.add(it) }.forEach { toVisit += it }
        }
        assertTrue("skip_hold" in seen)
    }

    @Test fun backGoesUpOnePageAndThenCloses() {
        assertEquals("skip", PlayerMenu.parent("skip_back"))
        assertEquals("subtitles", PlayerMenu.parent("subtitles_size"))
        assertEquals(PlayerMenu.MAIN, PlayerMenu.parent("skip"))
        assertNull(PlayerMenu.parent(PlayerMenu.MAIN))
        assertNull(PlayerMenu.parent(PlayerMenu.QUEUE))
    }

    @Test fun skipPageShowsTheSavedValues() {
        val state = film.copy(skip = SkipSettings(15, 90, 300, false))
        val rows = PlayerMenu.page("skip", state).associate { it.id to it.value }
        assertEquals("15 seconds", rows["skip_back"])
        assertEquals("90 seconds", rows["skip_forward"])
        assertEquals("5 min per second", rows["skip_hold"])
        assertEquals("Off", rows["faster"])
        assertEquals(listOf("back=15"), PlayerMenu.page("skip_back", state).filter { it.checked }.map { it.id })
    }

    @Test fun queueMarksWhatIsPlaying() {
        val rows = PlayerMenu.page(PlayerMenu.QUEUE, full.copy(queueIndex = 1))
        assertEquals(listOf("play=0", "play=1"), rows.map { it.id })
        assertEquals(listOf(false, true), rows.map { it.checked })
    }

    @Test fun speedPageMarksTheCurrentSpeedAndStillOffersSmallSteps() {
        val rows = PlayerMenu.page("speed", film.copy(speed = 1.25f))
        assertEquals(listOf("speed=1.25"), rows.filter { it.checked }.map { it.id })
        assertTrue(rows.map { it.id }.containsAll(listOf("slower", "faster_step")))
    }
}
