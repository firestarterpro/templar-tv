package com.firestarterpro.templartv.player

import org.junit.Assert.assertEquals
import org.junit.Test

class SkipSettingsTest {

    @Test fun kindComesFromTheJellyfinType() {
        assertEquals(PlayKind.MUSIC, PlayKind.of("Audio"))
        assertEquals(PlayKind.RECORDING, PlayKind.of("Video"))
        assertEquals(PlayKind.VIDEO, PlayKind.of("Movie"))
        assertEquals(PlayKind.VIDEO, PlayKind.of("Episode"))
    }

    @Test fun aRecordedGameStartsWithBiggerJumpsThanASong() {
        assertEquals(SkipSettings(10, 10, 60, true), SkipSettings.defaults(PlayKind.VIDEO))
        assertEquals(SkipSettings(10, 30, 120, true), SkipSettings.defaults(PlayKind.RECORDING))
        assertEquals(SkipSettings(10, 10, 15, true), SkipSettings.defaults(PlayKind.MUSIC))
    }

    @Test fun aDamagedValueFallsBackAloneNotTheWholeSet() {
        val read = SkipSettings.checked(PlayKind.VIDEO, back = 7, forward = 90, hold = "fast", faster = false)
        assertEquals(SkipSettings(10, 90, 60, false), read)
    }

    @Test fun nothingSavedMeansTheDefaults() {
        assertEquals(SkipSettings.defaults(PlayKind.MUSIC), SkipSettings.checked(PlayKind.MUSIC, null, null, null, null))
    }
}
