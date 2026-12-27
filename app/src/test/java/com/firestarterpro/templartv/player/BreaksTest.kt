package com.firestarterpro.templartv.player

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner

@RunWith(RobolectricTestRunner::class)
class BreaksTest {

    @Test fun readsEachCueAndDropsThePlaceholder() {
        val srt = "1\n00:12:00,500 --> 00:14:30,000\nCommercials\n\n2\n01:02:03,000 --> 01:05:00,250\nCommercials\n\n" +
            "3\n99:59:58,000 --> 99:59:59,000\n-\n"
        assertEquals(
            listOf(Marker(720_500, 870_000, "Commercials"), Marker(3_723_000, 3_900_250, "Commercials")),
            Breaks.parse(srt),
        )
    }

    @Test fun findsTheBreakUnlessItIsAlmostOver() {
        val breaks = listOf(Marker(10_000, 70_000, "Commercials"))
        assertEquals(breaks[0], Breaks.at(breaks, 10_000))
        assertNull(Breaks.at(breaks, 9_999))
        assertNull(Breaks.at(breaks, 68_000))
    }

    @Test fun findsOnlyTheOutsideCommercialsTrack() {
        fun item(streams: String) = JSONObject("""{"MediaSources":[{"Id":"abc","MediaStreams":[$streams]}]}""")
        val captions = """{"Type":"Subtitle","IsExternal":false,"Title":"CC","Index":2}"""
        val list = """{"Type":"Subtitle","IsExternal":true,"Path":"/x/Game.commercials.srt","Index":3}"""
        assertEquals(Breaks.Track("abc", 3), Breaks.track(item("$captions,$list")))
        assertNull(Breaks.track(item(captions)))
        assertNull(Breaks.track(JSONObject()))
    }
}
