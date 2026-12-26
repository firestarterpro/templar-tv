package com.firestarterpro.templartv.jellyfin

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class GrowingRecordingTest {
    private val mb = 1024L * 1024
    private val hour = 3_600_000L

    // An hour of video in 3600 MB, so three minutes are 180 MB.
    private fun grown(by: Long) = GrowingRecording().apply {
        sizeSeen(3_600 * mb, 0)
        sizeSeen(3_600 * mb + by, 5_000)
    }

    @Test fun aFileThatStaysTheSameIsNeverExtended() {
        val g = grown(0)
        assertFalse(g.isGrowing(5_000))
        assertFalse(g.shouldExtend(hour, hour, ended = true, nowMs = hour))
    }

    @Test fun growingIsForgottenAfterAQuietSpell() {
        val g = grown(mb)
        assertTrue(g.isGrowing(5_000 + GrowingRecording.QUIET_MS - 1))
        assertFalse(g.isGrowing(5_000 + GrowingRecording.QUIET_MS))
    }

    @Test fun extendsOnlyNearTheKnownEnd() {
        val g = grown(200 * mb)
        assertFalse(g.shouldExtend(0, hour, ended = false, nowMs = 5_000))
        assertTrue(g.shouldExtend(hour - 10_000, hour, ended = false, nowMs = 5_000))
        // The player can run a little past the length it measured.
        assertTrue(g.shouldExtend(hour + 3_000, hour, ended = false, nowMs = 5_000))
    }

    @Test fun caughtUpItWaitsForAFewMinutesUnlessTheRecordingStopped() {
        val g = grown(10 * mb)
        assertFalse(g.shouldExtend(hour, hour, ended = false, nowMs = 5_000))
        assertFalse(g.shouldExtend(hour, hour, ended = true, nowMs = 6_000))
        assertTrue(g.shouldExtend(hour, hour, ended = true, nowMs = 5_000 + GrowingRecording.SETTLED_MS))
    }

    @Test fun onceExtendedItNeedsNewBytesAgain() {
        val g = grown(200 * mb)
        g.extended()
        assertFalse(g.shouldExtend(hour, hour, ended = true, nowMs = hour))
        g.sizeSeen(4_100 * mb, 10_000)
        assertTrue(g.shouldExtend(hour, hour, ended = true, nowMs = 10_000))
    }

    @Test fun readsTheSizeFromTheRangeAnswer() {
        assertEquals(12345L, GrowingRecording.totalBytes("bytes 0-0/12345"))
        assertNull(GrowingRecording.totalBytes("bytes 0-0/*"))
        assertNull(GrowingRecording.totalBytes(null))
    }

    @Test fun aRecordingResumesEvenPastTheLengthTheServerMeasured() {
        val item = JellyfinItem("1", "Game", "", "", "Video", positionMs = hour, runtimeMs = 60_000)
        assertEquals(hour, JellyfinSyncRules.resumeFrom(item))
        assertEquals(0L, JellyfinSyncRules.resumeFrom(item.copy(played = true)))
        assertEquals(0L, JellyfinSyncRules.resumeFrom(item.copy(type = "Movie")))
    }
}
