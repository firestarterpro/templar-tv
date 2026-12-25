package com.firestarterpro.templartv.player

import android.view.KeyEvent.KEYCODE_DPAD_RIGHT
import androidx.media3.common.Player
import com.firestarterpro.templartv.jellyfin.JellyfinSyncRules
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class PlayerRulesTest {

    @Test fun okAfterTheEndStartsOverAndAfterAnErrorRetries() {
        assertEquals(PlayStep.RESTART, PlayerRules.playStep(Player.STATE_ENDED, playWhenReady = true))
        assertEquals(PlayStep.RETRY, PlayerRules.playStep(Player.STATE_IDLE, playWhenReady = true))
        assertEquals(PlayStep.PAUSE, PlayerRules.playStep(Player.STATE_BUFFERING, playWhenReady = true))
        assertEquals(PlayStep.PLAY, PlayerRules.playStep(Player.STATE_READY, playWhenReady = false))
    }

    @Test fun repeatKeepsGoingWhenPlayNextIsOff() {
        assertTrue(PlayerRules.stopsAtEnd(sleepAtEnd = false, autoplayNext = false, loop = LoopMode.OFF, music = false))
        assertFalse(PlayerRules.stopsAtEnd(false, autoplayNext = false, loop = LoopMode.ONE, music = false))
        assertFalse(PlayerRules.stopsAtEnd(false, autoplayNext = false, loop = LoopMode.ALL, music = false))
        assertTrue("sleep wins", PlayerRules.stopsAtEnd(true, autoplayNext = true, loop = LoopMode.ALL, music = true))
    }

    @Test fun aSubtitleWithoutALanguageIsNotOff() {
        assertNull(PlayerRules.rememberedSubtitle(off = true, showing = false, language = null, before = "en"))
        assertEquals("und", PlayerRules.rememberedSubtitle(false, showing = true, language = null, before = "en"))
        assertEquals("es", PlayerRules.rememberedSubtitle(false, showing = true, language = "es", before = "en"))
        assertEquals("en", PlayerRules.rememberedSubtitle(false, showing = false, language = null, before = "en"))
    }

    @Test fun shuffleStartsHereAndStillPlaysEveryEarlierSong() {
        val order = PlayerRules.shuffleOrder(count = 8, current = 5, random = java.util.Random(1))
        assertEquals(5, order.first())
        assertEquals((0..7).toList(), order.sorted())
    }

    @Test fun aNewSlowSpeedAppliesWhileSlowMotionIsOnAndTheWayBackStays() {
        val slow = SlowMotion()
        val on = slow.toggle(1.25f, 0.5f)
        val retuned = slow.retuned(on, oldSlow = 0.5f, newSlow = 0.25f)
        assertEquals(0.25f, retuned, 0f)
        assertEquals(1.25f, slow.toggle(retuned, 0.25f), 0f)
        assertEquals("off stays as it is", 1.5f, slow.retuned(1.5f, 0.5f, 0.75f), 0f)
    }

    @Test fun holdingToTheEndIsNoticed() {
        val forward = HoldScrub(0L, 60_000L, true, SkipSettings.defaults(PlayKind.VIDEO))
        assertTrue(forward.reachedEnd(forward.targetAt(3_600_000L)))
        assertFalse(forward.reachedEnd(30_000L))
        assertFalse(HoldScrub(30_000L, 60_000L, false, SkipSettings.defaults(PlayKind.VIDEO)).reachedEnd(59_500L))
    }

    @Test fun aCancelledReleaseDropsTheHoldAndDoesNotSkip() {
        val keys = RemoteKeys()
        keys.down(KEYCODE_DPAD_RIGHT, 0, Layer.HIDDEN)
        assertNull(keys.up(KEYCODE_DPAD_RIGHT, Layer.HIDDEN, canceled = true))
        keys.down(KEYCODE_DPAD_RIGHT, 0, Layer.HIDDEN)
        keys.down(KEYCODE_DPAD_RIGHT, 1, Layer.HIDDEN)
        assertEquals(RemoteAction.HoldCancel, keys.up(KEYCODE_DPAD_RIGHT, Layer.HIDDEN, canceled = true))
        assertEquals("never ours", RemoteAction.PassOn, keys.up(KEYCODE_DPAD_RIGHT, Layer.HIDDEN, canceled = true))
    }

    @Test fun decodingThatLeavesNoSoundIsUndone() {
        assertTrue(PlayerSound.leftSilent(decoded = true, hasSoundTracks = true, soundSelected = false))
        assertFalse(PlayerSound.leftSilent(decoded = true, hasSoundTracks = false, soundSelected = false))
        assertFalse(PlayerSound.leftSilent(decoded = false, hasSoundTracks = true, soundSelected = false))
    }

    @Test fun aJumpThatIsStillLoadingIsNotSaved() {
        assertFalse(JellyfinSyncRules.savesOnStop(newControls = true, playWhenReady = true, buffering = true))
        assertTrue(JellyfinSyncRules.savesOnStop(newControls = true, playWhenReady = false, buffering = true))
        assertTrue("old player as before", JellyfinSyncRules.savesOnStop(newControls = false, playWhenReady = true, buffering = true))
    }
}
