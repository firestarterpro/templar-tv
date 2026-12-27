package com.firestarterpro.templartv.jellyfin

import android.app.Activity
import android.app.AlertDialog
import android.content.Context
import android.content.Intent
import android.graphics.Color
import android.os.Bundle
import android.os.SystemClock
import android.view.KeyEvent
import android.view.Gravity
import android.view.MotionEvent
import android.view.PointerIcon
import android.view.View
import android.view.ViewGroup.LayoutParams.MATCH_PARENT
import android.widget.FrameLayout
import android.widget.TextView
import android.widget.Toast
import androidx.media3.common.C
import androidx.media3.common.MediaItem
import androidx.media3.common.MediaMetadata
import androidx.media3.common.Player
import androidx.media3.common.Timeline
import androidx.media3.common.util.UnstableApi
import androidx.media3.datasource.DefaultHttpDataSource
import androidx.media3.exoplayer.DefaultLoadControl
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.exoplayer.source.DefaultMediaSourceFactory
import androidx.media3.extractor.DefaultExtractorsFactory
import androidx.media3.extractor.ts.TsExtractor
import androidx.media3.ui.PlayerView
import com.firestarterpro.templartv.FeatureFlags
import com.firestarterpro.templartv.Flag
import com.firestarterpro.templartv.player.Marker
import com.firestarterpro.templartv.player.PlayQueue
import com.firestarterpro.templartv.player.PlayerControls
import com.firestarterpro.templartv.player.PlayerInfo
import com.firestarterpro.templartv.player.PlayerSound
import kotlinx.coroutines.Job
import kotlinx.coroutines.MainScope
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/**
 * Plays movies, episodes and songs from the personal Jellyfin server inside Templar TV, so the
 * Jellyfin app is not needed. Plays the original file (direct stream, no transcoding yet: a file whose
 * only audio is DTS or TrueHD probably plays silent). The key is sent as a header, never put in the URL.
 * A video with a saved position asks "Resume" or "Start over" first. The question is asked here, with
 * what the server says at that moment, so no caller can forget it or ask with an outdated position.
 * After the TV sleeps it comes back on the same item and position, paused.
 */
@androidx.annotation.OptIn(UnstableApi::class)
class JellyfinPlayerActivity : Activity(), PlayerControls.Owner {

    private var player: ExoPlayer? = null
    private lateinit var view: PlayerView
    private lateinit var status: TextView

    /** Where to pick up after the activity was stopped (TV slept, Home pressed). Null until something played. */
    private var resumeAt: Resume? = null

    private var urls: Array<out String> = emptyArray<String>()
    private var titles: Array<out String> = emptyArray<String>()
    private var itemIds: Array<out String> = emptyArray<String>()
    private var itemTypes: Array<out String> = emptyArray<String>()
    private var spots = QueueSpots(LongArray(0), LongArray(0))
    private val gate = SaveGate()
    private var toldCannotSeek = false

    /** Set while a video plays: it may be a recording that is still being made. */
    private var growing: GrowingRecording? = null
    private var following: Job? = null
    /** Videos the server has been asked to look at again because they had no commercial list. */
    private val askedForBreaks = HashSet<String>()
    /** It paused only because it reached the end the player knew of, so more of it plays on. */
    private var stoppedAtKnownEnd = false

    /** The new controls, or null while that switch is off and the player brings its own. */
    private var controls: PlayerControls? = null

    private val uiScope = MainScope()
    private var checking: Job? = null
    private var prompt: AlertDialog? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val newControls = FeatureFlags.isEnabled(this, Flag.NEW_PLAYER_CONTROLS)
        view = PlayerView(this).apply {
            useController = !newControls
            controllerShowTimeoutMs = 4_000
            // Hidden until something plays, so the remote doesn't bring up empty controls.
            visibility = View.INVISIBLE
        }
        status = TextView(this).apply {
            setTextColor(Color.WHITE)
            textSize = 20f
            gravity = Gravity.CENTER
            visibility = View.GONE
        }
        urls = intent.getStringArrayExtra(EXTRA_URLS).orEmpty()
        titles = intent.getStringArrayExtra(EXTRA_TITLES).orEmpty()
        itemIds = intent.getStringArrayExtra(EXTRA_ITEM_IDS).orEmpty()
        itemTypes = intent.getStringArrayExtra(EXTRA_ITEM_TYPES).orEmpty()
        if (newControls) controls = PlayerControls(this, view, PlayQueue(itemIds.toList(), titles.toList(), itemTypes.toList()), this)
        setContentView(
            FrameLayout(this).apply {
                setBackgroundColor(Color.BLACK)
                addView(view, FrameLayout.LayoutParams(MATCH_PARENT, MATCH_PARENT))
                // The Dialpad counts as a mouse: no arrow over the picture.
                if (newControls) pointerIcon = PointerIcon.getSystemIcon(context, PointerIcon.TYPE_NULL)
                controls?.let { addView(it.overlay, FrameLayout.LayoutParams(MATCH_PARENT, MATCH_PARENT)) }
                addView(status, FrameLayout.LayoutParams(MATCH_PARENT, MATCH_PARENT))
            },
        )
        spots = QueueSpots(
            runtimesMs = savedInstanceState?.getLongArray(STATE_RUNTIMES) ?: intent.getLongArrayExtra(EXTRA_ITEM_RUNTIMES) ?: LongArray(0),
            resumeMs = savedInstanceState?.getLongArray(STATE_SPOTS) ?: intent.getLongArrayExtra(EXTRA_ITEM_POSITIONS) ?: LongArray(0),
        )
        if (savedInstanceState != null && savedInstanceState.containsKey(STATE_INDEX)) {
            resumeAt = Resume(savedInstanceState.getInt(STATE_INDEX), savedInstanceState.getLong(STATE_POS))
        }
    }

    override fun onStart() {
        super.onStart()
        if (urls.isEmpty()) return finish()
        val (index, position, autoplay) = PlayerResume.startPoint(urls.size, intent.getIntExtra(EXTRA_START, 0), resumeAt)
        if (resumeAt == null) checkThenStart(index) else startPlayer(index, position, autoplay)
    }

    private fun syncOn(): Boolean = FeatureFlags.isEnabled(this, Flag.JELLYFIN_SYNC)

    /** First start: ask the server for the saved position, ask the viewer if there is one, then play. */
    private fun checkThenStart(index: Int) {
        if (!ResumeQuestion.needsCheck(syncOn(), itemTypes.getOrNull(index).orEmpty())) {
            startPlayer(index, 0L, autoplay = true)
            return
        }
        status.text = "Checking where you left off…"
        status.visibility = View.VISIBLE
        checking = uiScope.launch {
            val config = JellyfinConfig(this@JellyfinPlayerActivity)
            val ids = itemIds.toList()
            val videoIds = ids.filterIndexed { i, _ -> JellyfinSyncRules.isSyncableType(itemTypes.getOrNull(i).orEmpty()) }
            val fresh = JellyfinClient.savedStates(config, videoIds).getOrNull().orEmpty()
            if (isFinishing) return@launch
            spots = spots.refreshed(ids, fresh)
            status.visibility = View.GONE
            when (val step = ResumeQuestion.stepFor(fresh[ids.getOrNull(index).orEmpty()])) {
                StartStep.FromBeginning -> startPlayer(index, 0L, autoplay = true)
                is StartStep.Ask -> ask(
                    index = index,
                    message = "You stopped at ${ResumeQuestion.clock(step.savedMs)}.\n\n${JellyfinSyncRules.savedAs(config.userName)}",
                    focused = "Resume", onFocused = { startPlayer(index, step.savedMs, autoplay = true) },
                    other = "Start over", onOther = { startPlayer(index, 0L, autoplay = true) },
                )
                StartStep.Unknown -> ask(
                    index = index,
                    message = "Couldn't check where you left off. Starting now replaces a saved position, if there is one.",
                    focused = "Try again", onFocused = { checkThenStart(index) },
                    other = "Start from the beginning", onOther = { startPlayer(index, 0L, autoplay = true) },
                )
            }
        }
    }

    /** Two choices, [focused] first. Back closes the player; nothing has played, so nothing is saved. */
    private fun ask(index: Int, message: String, focused: String, onFocused: () -> Unit, other: String, onOther: () -> Unit) {
        val dialog = AlertDialog.Builder(this)
            .setTitle(titles.getOrNull(index).orEmpty())
            .setMessage(message.trim())
            .setPositiveButton(focused) { _, _ -> onFocused() }
            .setNegativeButton(other) { _, _ -> onOther() }
            .setOnCancelListener { finish() }
            .create()
        dialog.setCanceledOnTouchOutside(false)
        dialog.setOnShowListener { dialog.getButton(AlertDialog.BUTTON_POSITIVE)?.requestFocus() }
        prompt = dialog
        dialog.show()
    }

    private fun startPlayer(index: Int, position: Long, autoplay: Boolean) {
        view.visibility = View.VISIBLE
        gate.open(index, position)
        openPlayer(index, position, autoplay)
        if (!autoplay) controls?.overlay?.showControls() ?: view.showController()
    }

    private fun openPlayer(index: Int, position: Long, autoplay: Boolean) {
        val config = JellyfinConfig(this)
        val http = DefaultHttpDataSource.Factory()
            .setDefaultRequestProperties(mapOf("Authorization" to JellyfinClient.authHeader(config.apiKey)))
            .setAllowCrossProtocolRedirects(true)
        val extractors = DefaultExtractorsFactory().setTsExtractorTimestampSearchBytes(TS_SEARCH_BYTES)
        val p = ExoPlayer.Builder(this, PlayerSound.renderers(this, decoded = controls?.decodedSound == true)).setMediaSourceFactory(DefaultMediaSourceFactory(http, extractors))
            // Keeps what was just played, so small steps back don't load it again. It counts towards the same memory limit.
            .setLoadControl(DefaultLoadControl.Builder().setBackBuffer(BACK_BUFFER_MS, true).build())
            .build()
        player = p
        view.player = p
        // The screen stays on only while something is actually playing, not while paused.
        p.addListener(object : Player.Listener {
            override fun onIsPlayingChanged(isPlaying: Boolean) {
                view.keepScreenOn = isPlaying
                if (!isPlaying && JellyfinSyncRules.savesOnStop(controls != null, p.playWhenReady, p.playbackState == Player.STATE_BUFFERING)) {
                    reportSync(p.currentMediaItemIndex, p.currentPosition, "paused")
                }
            }
            override fun onPlaybackStateChanged(playbackState: Int) {
                if (playbackState == Player.STATE_READY && gate.openedAtMs > 0L && !toldCannotSeek && !canSeek(p.currentMediaItemIndex)) {
                    toldCannotSeek = true
                    Toast.makeText(
                        this@JellyfinPlayerActivity,
                        "This file can't skip ahead, so it starts from the beginning. Your saved spot is kept.",
                        Toast.LENGTH_LONG,
                    ).show()
                }
                if (playbackState == Player.STATE_ENDED) ended(p)
            }
            override fun onPlayWhenReadyChanged(playWhenReady: Boolean, reason: Int) {
                stoppedAtKnownEnd = reason == Player.PLAY_WHEN_READY_CHANGE_REASON_END_OF_MEDIA_ITEM
            }
            override fun onPositionDiscontinuity(
                oldPosition: Player.PositionInfo,
                newPosition: Player.PositionInfo,
                reason: Int,
            ) {
                val old = oldPosition.mediaItemIndex
                val next = newPosition.mediaItemIndex
                // With "repeat this one" a video ends without ever reaching STATE_ENDED.
                if (old == next && reason == Player.DISCONTINUITY_REASON_AUTO_TRANSITION) markFinished(old)
                if (old != next) {
                    // Not saved means the older spot still counts, here as on the server.
                    if (reportSync(old, oldPosition.positionMs, "stopped")) spots.leftAt(old, oldPosition.positionMs)
                    val nextPos = if (syncOn()) spots.resumeMs.getOrNull(next) ?: 0L else 0L
                    gate.open(next, if (nextPos > 0L) nextPos else newPosition.positionMs)
                    if (nextPos > 0L) p.seekTo(next, nextPos)
                    controls?.itemChanged(next)
                }
            }
        })
        controls?.attach(p, index)
        p.setMediaItems(
            urls.mapIndexed { i, u ->
                MediaItem.Builder().setUri(u)
                    .setMediaMetadata(MediaMetadata.Builder().setTitle(titles.getOrNull(i).orEmpty()).build())
                    .build()
            },
            index,
            position,
        )
        controls?.queueLoaded(p)
        p.playWhenReady = autoplay
        p.prepare()
        if (controls == null) view.requestFocus()
        follow(p)
    }

    // ---- a recording that is still being made ----

    /** Watches the size of the video that is playing, and opens it again when the end comes near. */
    private fun follow(p: ExoPlayer) {
        following?.cancel()
        growing = null
        if (itemTypes.getOrNull(p.currentMediaItemIndex) != "Video") return
        val index = p.currentMediaItemIndex
        val url = urls.getOrNull(index) ?: return
        val tail = GrowingRecording()
        growing = tail
        following = uiScope.launch {
            val config = JellyfinConfig(this@JellyfinPlayerActivity)
            while (player === p && p.currentMediaItemIndex == index) {
                JellyfinClient.streamBytes(config, url)?.let { tail.sizeSeen(it, SystemClock.elapsedRealtime()) }
                extendIfNear(p, tail)
                delay(GrowingRecording.CHECK_EVERY_MS)
            }
        }
    }

    /** A new source for the same file, in the same player, so the new length is read. */
    private fun extendIfNear(p: ExoPlayer, tail: GrowingRecording) {
        if (player !== p || p.duration == C.TIME_UNSET) return
        val ended = p.playbackState == Player.STATE_ENDED
        if (!tail.shouldExtend(p.currentPosition, p.duration, ended, SystemClock.elapsedRealtime())) return
        val item = p.currentMediaItem ?: return
        val position = p.currentPosition.coerceAtLeast(0L)
        val playOn = p.playWhenReady || stoppedAtKnownEnd
        tail.extended()
        controls?.refreshBreaks()
        p.setMediaItem(item, position)
        p.playWhenReady = playOn
        p.prepare()
    }

    /** The end of what the player knew. For a recording that is still going, that isn't the end. */
    private fun ended(p: ExoPlayer) {
        val tail = growing ?: return markFinished(p.currentMediaItemIndex)
        val index = p.currentMediaItemIndex
        val url = urls.getOrNull(index) ?: return
        uiScope.launch {
            JellyfinClient.streamBytes(JellyfinConfig(this@JellyfinPlayerActivity), url)
                ?.let { tail.sizeSeen(it, SystemClock.elapsedRealtime()) }
            if (player !== p || p.playbackState != Player.STATE_ENDED) return@launch
            if (!tail.isGrowing(SystemClock.elapsedRealtime())) return@launch markFinished(index)
            Toast.makeText(this@JellyfinPlayerActivity, "Caught up with the recording. It plays on in a few minutes.", Toast.LENGTH_LONG).show()
            extendIfNear(p, tail)
        }
    }

    override fun onStop() {
        super.onStop()
        // Stopped while checking or asking: nothing played yet, so the next start asks again.
        checking?.cancel()
        prompt?.dismiss()
        prompt = null
        val p = player
        if (p != null) {
            val idx = p.currentMediaItemIndex
            val pos = p.currentPosition.coerceAtLeast(0L)
            // Kept here too, so going back to it in the queue after waking doesn't use an older spot.
            if (reportSync(idx, pos, "stopped")) spots.leftAt(idx, pos)
            resumeAt = Resume(idx, gate.pickUpAt(pos, canSeek(idx)))
        }
        following?.cancel()
        controls?.detach()
        view.keepScreenOn = false
        view.player = null
        player?.release()
        player = null
    }

    override fun onDestroy() {
        uiScope.cancel()
        super.onDestroy()
    }

    override fun dispatchKeyEvent(event: KeyEvent): Boolean = controls?.onKey(event) == true || super.dispatchKeyEvent(event)

    override fun dispatchGenericMotionEvent(event: MotionEvent): Boolean =
        controls?.onMotion(event) == true || super.dispatchGenericMotionEvent(event)

    override fun canSeekNow(): Boolean = player?.let { canSeek(it.currentMediaItemIndex) } == true

    override fun leave() = finish()

    /** The same spot in a new player. Not a new start: the gate stays as it is and nothing is saved or asked. */
    override fun reopen() {
        val old = player ?: return
        val index = old.currentMediaItemIndex
        val position = old.currentPosition.coerceAtLeast(0L)
        val playing = old.playWhenReady
        controls?.detach()
        player = null
        old.release()
        openPlayer(index, position, playing)
    }

    override fun retry() {
        val p = player ?: return
        val index = p.currentMediaItemIndex
        gate.open(index, gate.pickUpAt(p.currentPosition.coerceAtLeast(0L), canSeek(index)))
        p.prepare()
    }

    override fun loadInfo(itemId: String, done: (PlayerInfo, Marker?) -> Unit) {
        val config = JellyfinConfig(this)
        uiScope.launch {
            val info = JellyfinClient.playerInfo(config, itemId).getOrNull() ?: PlayerInfo()
            val intro = JellyfinClient.intro(config, itemId).getOrNull()
            done(info, intro)
        }
    }

    override fun loadBreaks(itemId: String, done: (List<Marker>) -> Unit) {
        val config = JellyfinConfig(this)
        uiScope.launch {
            // A failed request keeps what was known.
            JellyfinClient.breaks(config, itemId).onSuccess {
                if (it != null) done(it) else if (askedForBreaks.add(itemId)) JellyfinClient.refreshItem(config, itemId)
            }
        }
    }

    /** Whether the player can jump inside this queue entry. False until the file has been read. */
    private fun canSeek(index: Int): Boolean {
        val timeline = player?.currentTimeline ?: return false
        return index in 0 until timeline.windowCount && timeline.getWindow(index, Timeline.Window()).isSeekable
    }

    /** Played to the end: watched, whatever the position says. */
    private fun markFinished(index: Int) {
        val id = itemIds.getOrNull(index).orEmpty()
        if (!syncOn() || id.isEmpty() || !JellyfinSyncRules.isSyncableType(itemTypes.getOrNull(index).orEmpty())) return
        val cfg = JellyfinConfig(this)
        syncScope.launch { JellyfinClient.setPlayed(cfg, id, true) }
    }

    /**
     * Saves to the server and the local history, unless the video was only opened and left again
     * ([SaveGate]). Returns whether it was saved.
     */
    private fun reportSync(index: Int, positionMs: Long, state: String): Boolean {
        val id = itemIds.getOrNull(index).orEmpty()
        val type = itemTypes.getOrNull(index).orEmpty()
        if (id.isEmpty() || !JellyfinSyncRules.isSyncableType(type)) return false
        val pos = positionMs.coerceAtLeast(0L)
        // The player's own length is newer than the server's, which may date from the middle of a recording.
        val measured = player?.takeIf { it.currentMediaItemIndex == index }?.duration?.takeIf { it != C.TIME_UNSET && it > 0L }
        val runtime = if (type == "Video" && measured != null) measured else spots.runtimesMs.getOrNull(index) ?: 0L
        val stillRecording = growing?.isGrowing(SystemClock.elapsedRealtime()) == true
        if (!gate.shouldSave(index, pos, runtime, canSeek(index))) return false
        val title = titles.getOrNull(index).orEmpty()
        if (syncOn()) {
            val cfg = JellyfinConfig(this)
            syncScope.launch {
                JellyfinClient.savePosition(cfg, id, pos)
                if (!stillRecording && JellyfinSyncRules.isWatched(pos, runtime)) {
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
        return true
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        val r = player?.let { Resume(it.currentMediaItemIndex, it.currentPosition.coerceAtLeast(0)) } ?: resumeAt
        if (r != null) {
            outState.putInt(STATE_INDEX, r.index)
            outState.putLong(STATE_POS, r.positionMs)
            // The checked values: a search result's own runtime and position are unknown.
            outState.putLongArray(STATE_RUNTIMES, spots.runtimesMs)
            outState.putLongArray(STATE_SPOTS, spots.resumeMs)
        }
    }

    companion object {
        /**
         * How far to look for a time mark in a .ts recording, about 1 MB. Antenna recordings have marks
         * up to 390 KB apart. With the default 110 KB the player can miss the first one, and then it
         * knows no length, cannot skip, and "Resume" starts from the beginning.
         */
        private const val TS_SEARCH_BYTES = 5_600 * TsExtractor.TS_PACKET_SIZE

        private const val BACK_BUFFER_MS = 5_000

        private const val EXTRA_URLS = "urls"
        private const val EXTRA_TITLES = "titles"
        private const val EXTRA_ITEM_IDS = "item_ids"
        private const val EXTRA_ITEM_TYPES = "item_types"
        private const val EXTRA_ITEM_RUNTIMES = "item_runtimes"
        private const val EXTRA_ITEM_POSITIONS = "item_positions"
        private const val EXTRA_START = "start"
        private const val STATE_INDEX = "resume_index"
        private const val STATE_POS = "resume_pos"
        private const val STATE_RUNTIMES = "runtimes"
        private const val STATE_SPOTS = "spots"
        private val syncScope = kotlinx.coroutines.CoroutineScope(
            kotlinx.coroutines.SupervisorJob() + kotlinx.coroutines.Dispatchers.IO,
        )

        /**
         * Plays [items] in order, starting at [start]. Folders are skipped. There is no start position to
         * pass: the player looks up the saved one and asks.
         */
        fun play(
            context: Context,
            config: JellyfinConfig,
            items: List<JellyfinItem>,
            start: JellyfinItem,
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
                // The player has a task of its own. A video left there with Home would come back instead of
                // this one, so that task is emptied first; its position was saved when it was left.
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TASK)
            context.startActivity(intent)
        }
    }
}
