package com.firestarterpro.templartv.home

import com.firestarterpro.templartv.ui.home.VistaTab
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class JellyfinTileTest {
    private val jellyfin = "org.jellyfin.androidtv"
    private val all = VistaTab.entries.toList()

    @Test fun opensTheLastLibraryTab() {
        assertEquals(VistaTab.SPORTS, JellyfinTile.target(jellyfin, true, all, "SPORTS"))
    }

    @Test fun startsAtMoviesAndSkipsATabThatIsOff() {
        assertEquals(VistaTab.MOVIES, JellyfinTile.target(jellyfin, true, all, null))
        assertEquals(VistaTab.MOVIES, JellyfinTile.target(jellyfin, true, all - VistaTab.SPORTS, "SPORTS"))
    }

    @Test fun otherwiseTheAppOpens() {
        assertNull(JellyfinTile.target("com.netflix.ninja", true, all, "SPORTS"))
        assertNull(JellyfinTile.target(jellyfin, false, all, "SPORTS"))
        assertNull(JellyfinTile.target(jellyfin, true, listOf(VistaTab.FOR_YOU), "SPORTS"))
    }
}
