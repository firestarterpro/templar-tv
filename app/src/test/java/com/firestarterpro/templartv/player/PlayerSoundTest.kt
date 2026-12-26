package com.firestarterpro.templartv.player

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class PlayerSoundTest {
    @Test fun dolbyAndDtsNeedDecodingForSlowMotionAndNightMode() {
        for (mime in listOf("audio/ac3", "audio/eac3", "audio/eac3-joc", "audio/true-hd", "audio/vnd.dts", "audio/vnd.dts.hd")) {
            assertTrue(mime, PlayerSound.needsDecoding(0.5f, night = false, mime = mime))
            assertTrue(mime, PlayerSound.needsDecoding(1f, night = true, mime = mime))
            assertFalse(mime, PlayerSound.needsDecoding(1f, night = false, mime = mime))
        }
    }

    @Test fun ordinarySoundNeverNeedsIt() {
        for (mime in listOf("audio/mp4a-latm", "audio/mpeg", "audio/flac", null)) {
            assertFalse("$mime", PlayerSound.needsDecoding(0.5f, night = true, mime = mime))
        }
    }
}
