package com.firestarterpro.templartv.player

import android.content.Context
import androidx.test.core.app.ApplicationProvider
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner

/** Settings and bookmarks on the TV, and what the server says about chapters and intros. Names are invented. */
@RunWith(RobolectricTestRunner::class)
class PlayerStorageTest {

    private val context: Context = ApplicationProvider.getApplicationContext()
    private val prefs = PlayerPrefs(context)

    @Test fun eachKindKeepsItsOwnSkipSettings() {
        prefs.saveSkip(PlayKind.RECORDING, SkipSettings(5, 60, 300, false))
        assertEquals(SkipSettings(5, 60, 300, false), PlayerPrefs(context).skip(PlayKind.RECORDING))
        assertEquals(SkipSettings.defaults(PlayKind.VIDEO), prefs.skip(PlayKind.VIDEO))
    }

    @Test fun damagedSettingsDoNotStopThePlayer() {
        context.getSharedPreferences(PlayerPrefs.FILE, Context.MODE_PRIVATE).edit()
            .putString("video_back", "ten").putInt("picture", 3).putString("slow", "x").putString("night", "yes").commit()
        assertEquals(10, prefs.skip(PlayKind.VIDEO).backSec)
        assertEquals(Picture.FIT, prefs.picture)
        assertEquals(0.5f, prefs.slowSpeed, 0f)
        assertEquals(false, prefs.night)
    }

    @Test fun aShowKeepsItsSpeedAndSubtitles() {
        assertNull(prefs.show("s1"))
        prefs.saveShow("s1", ShowChoice(1.5f, "en"))
        prefs.saveShow("s2", ShowChoice(1f, null))
        assertEquals(ShowChoice(1.5f, "en"), prefs.show("s1"))
        assertEquals(ShowChoice(1f, null), prefs.show("s2"))
    }

    @Test fun bookmarksAreSortedWithoutRepeatsAndPerVideo() {
        val marks = Bookmarks(context)
        marks.add("m1", 90_000L); marks.add("m1", 30_000L); marks.add("m1", 90_400L)
        assertEquals("the same second counts once", listOf(30_000L, 90_000L), marks.list("m1"))
        assertTrue(marks.list("m2").isEmpty())
        marks.remove("m1", 30_000L)
        assertEquals(listOf(90_000L), marks.list("m1"))
    }

    @Test fun chaptersEndWhereTheNextOneStarts() {
        val info = Markers.info(JSONObject("""{"SeriesId":"s1","RunTimeTicks":1200000000,"Chapters":[
            {"StartPositionTicks":0,"Name":"Opening"},{"StartPositionTicks":600000000,"Name":""}]}"""))
        assertEquals("s1", info.showId)
        assertEquals(listOf(Marker(0L, 60_000L, "Opening"), Marker(60_000L, 120_000L, "Chapter 2")), info.chapters)
    }

    @Test fun oneChapterIsNoChapters() {
        assertTrue(Markers.info(JSONObject("""{"Chapters":[{"StartPositionTicks":0,"Name":"All"}]}""")).chapters.isEmpty())
        assertTrue(Markers.info(JSONObject("{}")).chapters.isEmpty())
    }

    @Test fun introOnlyWhenTheServerKnowsOne() {
        assertNull(Markers.intro(JSONObject("""{"Items":[]}""")))
        assertNull(Markers.intro(JSONObject("""{"Items":[{"Type":"Outro","StartTicks":0,"EndTicks":900000000}]}""")))
        assertEquals(
            Marker(5_000L, 65_000L, "Intro"),
            Markers.intro(JSONObject("""{"Items":[{"Type":"Intro","StartTicks":50000000,"EndTicks":650000000}]}""")),
        )
    }
}
