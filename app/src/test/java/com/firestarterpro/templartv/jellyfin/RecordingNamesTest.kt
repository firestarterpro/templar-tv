package com.firestarterpro.templartv.jellyfin

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test
import java.time.LocalDateTime

class RecordingNamesTest {

    private fun video(id: String, name: String) = JellyfinItem(id, name, "", "http://s/$id", "Video")

    @Test fun readsTitleAndStartTime() {
        val r = RecordingNames.parse("2026-01-31-19-05-00-Game-Home-at-Away")!!
        assertEquals("Home at Away", r.title)
        assertEquals(LocalDateTime.of(2026, 1, 31, 19, 5, 0), r.start)
    }

    @Test fun dropsTheChecksumSuffix() {
        assertEquals("Evening News", RecordingNames.parse("2026-01-31-19-05-00-Evening-News-0123456789ab")!!.title)
    }

    @Test fun keepsTheWordGameWhenItIsPartOfTheTitleOrAllOfIt() {
        assertEquals("Game", RecordingNames.parse("2026-01-31-19-05-00-Game")!!.title)
        assertEquals("Gameday Live", RecordingNames.parse("2026-01-31-19-05-00-Gameday-Live")!!.title)
    }

    @Test fun ignoresOtherNamesAndImpossibleDates() {
        assertNull(RecordingNames.parse("Family picnic"))
        assertNull(RecordingNames.parse("2026-13-40-19-05-00-Game-Test"))
    }

    @Test fun newestRecordingFirstWithoutPictures() {
        val out = RecordingNames.arrange(
            listOf(
                video("other", "Family picnic"),
                video("old", "2026-01-30-19-05-00-Game-One"),
                video("new", "2026-01-31-19-05-00-Game-Two"),
            ),
        )
        assertEquals(listOf("new", "old", "other"), out.map { it.id })
        assertEquals("Two", out[0].title)
        assertEquals("Sat Jan 31, 7:05 PM", out[0].subtitle)
        assertEquals("", out[0].imageUrl)
        assertEquals("http://s/other", out[2].imageUrl)
    }

    @Test fun leavesEpisodesAlone() {
        val ep = JellyfinItem("e", "2026-01-31-19-05-00-Game-Two", "Episode 1", "http://s/e", "Episode")
        assertEquals(listOf(ep), RecordingNames.arrange(listOf(ep)))
    }
}
