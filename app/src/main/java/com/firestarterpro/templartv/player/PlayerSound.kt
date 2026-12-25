package com.firestarterpro.templartv.player

import android.content.Context
import android.media.audiofx.DynamicsProcessing
import androidx.media3.common.Format
import androidx.media3.common.util.UnstableApi
import androidx.media3.exoplayer.DefaultRenderersFactory
import androidx.media3.exoplayer.audio.AudioSink
import androidx.media3.exoplayer.audio.DefaultAudioSink
import androidx.media3.exoplayer.mediacodec.MediaCodecSelector
import androidx.media3.exoplayer.mediacodec.MediaCodecUtil

/**
 * Dolby and DTS sound normally goes to the TV untouched, and then it can't be slowed down or evened
 * out. For slow motion and night mode the player is opened again with the sound decoded here.
 */
object PlayerSound {
    fun isUntouched(mime: String?): Boolean =
        mime != null && (mime.startsWith("audio/ac3") || mime.startsWith("audio/eac3") || mime.startsWith("audio/true-hd") || mime.startsWith("audio/vnd.dts"))

    fun needsDecoding(speed: Float, night: Boolean, mime: String?): Boolean = (speed != 1f || night) && isUntouched(mime)

    /** Decoding left a video with sound tracks but none it can play: go back to untouched sound. */
    fun leftSilent(decoded: Boolean, hasSoundTracks: Boolean, soundSelected: Boolean): Boolean = decoded && hasSoundTracks && !soundSelected

    /** Whether this device has a decoder of its own for [format]. Many TVs have none for DTS or TrueHD. */
    @UnstableApi
    fun canDecode(format: Format): Boolean = runCatching {
        MediaCodecUtil.getDecoderInfosSoftMatch(MediaCodecSelector.DEFAULT, format, false, false).isNotEmpty()
    }.getOrDefault(false)

    /** [decoded]: only plain sound leaves the app, so everything is decoded first. */
    @UnstableApi
    fun renderers(context: Context, decoded: Boolean): DefaultRenderersFactory = object : DefaultRenderersFactory(context) {
        override fun buildAudioSink(context: Context, enableFloatOutput: Boolean, enableAudioTrackPlaybackParams: Boolean): AudioSink? {
            if (!decoded) return super.buildAudioSink(context, enableFloatOutput, enableAudioTrackPlaybackParams)
            // Built without a context on purpose: it then assumes a device that takes plain sound only.
            @Suppress("DEPRECATION")
            return DefaultAudioSink.Builder().build()
        }
    }
}

/** Night mode: loud parts get quieter and quiet parts a little louder. */
class NightMode {
    private var effect: DynamicsProcessing? = null

    /** Returns false when this device can't do it. */
    fun apply(audioSession: Int, on: Boolean): Boolean {
        release()
        if (!on || audioSession == 0) return true
        return runCatching {
            val band = DynamicsProcessing.MbcBand(true, 20_000f, 5f, 150f, 4f, -32f, 6f, -90f, 1f, 0f, 8f)
            val config = DynamicsProcessing.Config.Builder(
                DynamicsProcessing.VARIANT_FAVOR_FREQUENCY_RESOLUTION, 2, false, 0, true, 1, false, 0, true,
            )
                .setMbcAllChannelsTo(DynamicsProcessing.Mbc(true, true, 1).apply { setBand(0, band) })
                .setLimiterAllChannelsTo(DynamicsProcessing.Limiter(true, true, 0, 1f, 60f, 10f, -2f, 0f))
                .build()
            effect = DynamicsProcessing(0, audioSession, config).apply { enabled = true }
        }.isSuccess
    }

    fun release() {
        runCatching { effect?.release() }
        effect = null
    }
}
