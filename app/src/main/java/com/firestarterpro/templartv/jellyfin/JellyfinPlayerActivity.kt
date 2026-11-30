package com.firestarterpro.templartv.jellyfin

import android.app.Activity
import android.content.Context
import android.content.Intent
import android.os.Bundle
import androidx.media3.common.MediaItem
import androidx.media3.common.MediaMetadata
import androidx.media3.common.Player
import androidx.media3.common.util.UnstableApi
import androidx.media3.datasource.DefaultHttpDataSource
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.exoplayer.source.DefaultMediaSourceFactory
import kotlinx.coroutines.launch
import androidx.media3.ui.PlayerView

/**
 * Plays movies, episodes and songs from the personal Jellyfin server inside Templar TV, so the
 * Jellyfin app is not needed. Plays the original file (direct stream, no transcoding yet: a file whose
 * only audio is DTS or TrueHD probably plays silent). The key is sent as a header, never put in the URL.
 * After the TV sleeps it comes back on the same item and position, paused.
 */
@androidx.annotation.OptIn(UnstableApi::class)
class JellyfinPlayerActivity : Activity() {

    private var player: ExoPlayer? = null
    private lateinit var view: PlayerView

    /** Where to pick up after the activity was stopped (TV slept, Home pressed). Null on first start. */
    private var resumeAt: Resume? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        view = PlayerView(this).apply {
            useController = true
            controllerShowTimeoutMs = 4_000
        }
        setContentView(view)
        if (savedInstanceState != null && savedInstanceState.containsKey(STATE_INDEX)) {
            resumeAt = Resume(savedInstanceState.getInt(STATE_INDEX), savedInstanceState.getLong(STATE_POS))
        }
    }

    override fun onStart() {
        super.onStart()
        val config = JellyfinConfig(this)
        val urls = intent.getStringArrayExtra(EXTRA_URLS) ?: return finish()
        val titles = intent.getStringArrayExtra(EXTRA_TITLES) ?: arrayOf()
        val itemIds = intent.getStringArrayExtra(EXTRA_ITEM_IDS).orEmpty()
        val itemTypes = intent.getStringArrayExtra(EXTRA_ITEM_TYPES).orEmpty()
        val itemRuntimes = intent.getLongArrayExtra(EXTRA_ITEM_RUNTIMES) ?: LongArray(0)
        val itemPositions = intent.getLongArrayExtra(EXTRA_ITEM_POSITIONS) ?: LongArray(0)
        val startPositionMs = intent.getLongExtra(EXTRA_START_POS, 0L)
        val first = intent.getIntExtra(EXTRA_START, 0)
        val (index, resumePos, autoplay) = PlayerResume.startPoint(urls.size, first, resumeAt)
        val position = if (resumeAt == null) startPositionMs else resumePos
        val http = DefaultHttpDataSource.Factory()
            .setDefaultRequestProperties(mapOf("Authorization" to JellyfinClient.authHeader(config.apiKey)))
            .setAllowCrossProtocolRedirects(true)
        val p = ExoPlayer.Builder(this).setMediaSourceFactory(DefaultMediaSourceFactory(http)).build()
        player = p
        view.player = p
        // The screen stays on only while something is actually playing, not while paused.
        p.addListener(object : Player.Listener {
            override fun onIsPlayingChanged(isPlaying: Boolean) {
                view.keepScreenOn = isPlaying
                if (!isPlaying) {
                    reportSync(p.currentMediaItemIndex, p.currentPosition, "paused", itemIds, itemTypes, itemRuntimes, titles)
                }
            }
            override fun onPlaybackStateChanged(playbackState: Int) {
                if (playbackState == Player.STATE_ENDED) {
                    val idx = p.currentMediaItemIndex
                    val id = itemIds.getOrNull(idx).orEmpty()
                    val type = itemTypes.getOrNull(idx).orEmpty()
                    if (com.firestarterpro.templartv.FeatureFlags.isEnabled(this@JellyfinPlayerActivity, com.firestarterpro.templartv.Flag.JELLYFIN_SYNC) &&
                        id.isNotEmpty() && JellyfinSyncRules.isSyncableType(type)
                    ) {
                        val cfg = JellyfinConfig(this@JellyfinPlayerActivity)
                        syncScope.launch { JellyfinClient.setPlayed(cfg, id, true) }
                    }
                }
            }
            override fun onPositionDiscontinuity(
                oldPosition: Player.PositionInfo,
                newPosition: Player.PositionInfo,
                reason: Int,
            ) {
                if (oldPosition.mediaItemIndex != newPosition.mediaItemIndex) {
                    reportSync(oldPosition.mediaItemIndex, oldPosition.positionMs, "stopped", itemIds, itemTypes, itemRuntimes, titles)
                    val nextPos = itemPositions.getOrNull(newPosition.mediaItemIndex) ?: 0L
                    if (nextPos > 0L && com.firestarterpro.templartv.FeatureFlags.isEnabled(this@JellyfinPlayerActivity, com.firestarterpro.templartv.Flag.JELLYFIN_SYNC)) {
                        p.seekTo(newPosition.mediaItemIndex, nextPos)
                    }
                }
            }
        })
        p.setMediaItems(
            urls.mapIndexed { i, u ->
                MediaItem.Builder().setUri(u)
                    .setMediaMetadata(MediaMetadata.Builder().setTitle(titles.getOrNull(i).orEmpty()).build())
                    .build()
            },
            index,
            position,
        )
        p.playWhenReady = autoplay
        p.prepare()
        if (!autoplay) view.showController()
        view.requestFocus()
    }

    override fun onStop() {
        super.onStop()
        val p = player
        if (p != null) {
            val idx = p.currentMediaItemIndex
            val pos = p.currentPosition.coerceAtLeast(0L)
            resumeAt = Resume(idx, pos)
            val itemIds = intent.getStringArrayExtra(EXTRA_ITEM_IDS).orEmpty()
            val itemTypes = intent.getStringArrayExtra(EXTRA_ITEM_TYPES).orEmpty()
            val itemRuntimes = intent.getLongArrayExtra(EXTRA_ITEM_RUNTIMES) ?: LongArray(0)
            val titles = intent.getStringArrayExtra(EXTRA_TITLES).orEmpty()
            reportSync(idx, pos, "stopped", itemIds, itemTypes, itemRuntimes, titles)
        }
        view.keepScreenOn = false
        view.player = null
        player?.release()
        player = null
    }

    private fun reportSync(
        index: Int,
        positionMs: Long,
        state: String,
        itemIds: Array<out String>,
        itemTypes: Array<out String>,
        itemRuntimes: LongArray,
        titles: Array<out String>,
    ) {
        val id = itemIds.getOrNull(index).orEmpty()
        val type = itemTypes.getOrNull(index).orEmpty()
        if (id.isEmpty() || !JellyfinSyncRules.isSyncableType(type)) return
        val pos = positionMs.coerceAtLeast(0L)
        val runtime = itemRuntimes.getOrNull(index) ?: 0L
        val title = titles.getOrNull(index).orEmpty()
        if (com.firestarterpro.templartv.FeatureFlags.isEnabled(this, com.firestarterpro.templartv.Flag.JELLYFIN_SYNC)) {
            val cfg = JellyfinConfig(this)
            syncScope.launch {
                JellyfinClient.savePosition(cfg, id, pos)
                if (JellyfinSyncRules.isWatched(pos, runtime)) {
                    JellyfinClient.setPlayed(cfg, id, true)
                }
            }
        }
        val appCtx = applicationContext
        syncScope.launch {
            runCatching {
                val data = com.firestarterpro.templartv.data.TemplarData.get(appCtx)
                data.history.record(
                    com.firestarterpro.templartv.data.watchhistory.PlaybackObservation(
                        profileId = data.profiles.activeProfileId.value,
                        provider = com.firestarterpro.templartv.data.ProviderIds.JELLYFIN,
                        title = title,
                        source = com.firestarterpro.templartv.data.watchhistory.EvidenceSource.JELLYFIN_EVENT,
                        observedAt = System.currentTimeMillis(),
                        jellyfinItemRef = id,
                        contentType = type,
                        positionMs = pos,
                        runtimeMs = runtime,
                        playbackState = state,
                    ),
                )
            }
        }
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        val r = player?.let { Resume(it.currentMediaItemIndex, it.currentPosition.coerceAtLeast(0)) } ?: resumeAt
        if (r != null) {
            outState.putInt(STATE_INDEX, r.index)
            outState.putLong(STATE_POS, r.positionMs)
        }
    }

    companion object {
        private const val EXTRA_URLS = "urls"
        private const val EXTRA_TITLES = "titles"
        private const val EXTRA_ITEM_IDS = "item_ids"
        private const val EXTRA_ITEM_TYPES = "item_types"
        private const val EXTRA_ITEM_RUNTIMES = "item_runtimes"
        private const val EXTRA_ITEM_POSITIONS = "item_positions"
        private const val EXTRA_START = "start"
        private const val EXTRA_START_POS = "start_pos"
        private const val STATE_INDEX = "resume_index"
        private const val STATE_POS = "resume_pos"
        private val syncScope = kotlinx.coroutines.CoroutineScope(
            kotlinx.coroutines.SupervisorJob() + kotlinx.coroutines.Dispatchers.IO,
        )

        /** Plays [items] in order, starting at [start]. Folders are skipped. */
        fun play(
            context: Context,
            config: JellyfinConfig,
            items: List<JellyfinItem>,
            start: JellyfinItem,
            startPositionMs: Long = 0L,
        ) {
            val playable = items.filter { !it.isFolder }
            val startIndex = playable.indexOfFirst { it.id == start.id }.coerceAtLeast(0)
            val intent = Intent(context, JellyfinPlayerActivity::class.java)
                .putExtra(EXTRA_URLS, playable.map { JellyfinClient.streamUrl(config, it) }.toTypedArray())
                .putExtra(EXTRA_TITLES, playable.map { it.title }.toTypedArray())
                .putExtra(EXTRA_ITEM_IDS, playable.map { it.id }.toTypedArray())
                .putExtra(EXTRA_ITEM_TYPES, playable.map { it.type }.toTypedArray())
                .putExtra(EXTRA_ITEM_RUNTIMES, playable.map { it.runtimeMs }.toLongArray())
                .putExtra(EXTRA_ITEM_POSITIONS, playable.map { JellyfinSyncRules.resumeFrom(it) }.toLongArray())
                .putExtra(EXTRA_START, startIndex)
                .putExtra(EXTRA_START_POS, startPositionMs)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            context.startActivity(intent)
        }
    }
}
