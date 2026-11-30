package com.firestarterpro.templartv.jellyfin

import com.firestarterpro.templartv.jellyfin.JellyfinClient.toItem
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class JellyfinSyncRulesTest {

    @Test
    fun msToTicksConvertsCorrectly() {
        assertEquals(0L, JellyfinSyncRules.msToTicks(-5))
        assertEquals(600_000_000L, JellyfinSyncRules.msToTicks(60_000L))
    }

    @Test
    fun resumeFromRespectsPlayedZero89And90Percent() {
        val played = JellyfinItem("1", "A", "", "", "Movie", positionMs = 50_000L, runtimeMs = 100_000L, played = true)
        val zero = JellyfinItem("2", "B", "", "", "Movie", positionMs = 0L, runtimeMs = 100_000L, played = false)
        val at89 = JellyfinItem("3", "C", "", "", "Movie", positionMs = 89_000L, runtimeMs = 100_000L, played = false)
        val at90 = JellyfinItem("4", "D", "", "", "Movie", positionMs = 90_000L, runtimeMs = 100_000L, played = false)

        assertEquals(0L, JellyfinSyncRules.resumeFrom(played))
        assertEquals(0L, JellyfinSyncRules.resumeFrom(zero))
        assertEquals(89_000L, JellyfinSyncRules.resumeFrom(at89))
        assertEquals(0L, JellyfinSyncRules.resumeFrom(at90))
    }

    @Test
    fun toItemParsesUserDataAndHandlesMissingUserData() {
        val withData = JSONObject(
            """
            {"Id":"abc","Name":"Skyline","Type":"Movie","RunTimeTicks":1000000000,
             "UserData":{"PlaybackPositionTicks":250000000,"Played":true}}
            """.trimIndent(),
        ).toItem("http://jf")
        assertEquals(100_000L, withData.runtimeMs)
        assertEquals(25_000L, withData.positionMs)
        assertTrue(withData.played)

        val withoutData = JSONObject("""{"Id":"def","Name":"Harbor","Type":"Movie"}""").toItem("http://jf")
        assertEquals(0L, withoutData.runtimeMs)
        assertEquals(0L, withoutData.positionMs)
        assertFalse(withoutData.played)
    }
}
