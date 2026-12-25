package com.firestarterpro.templartv.player

import android.app.Activity
import android.app.AlertDialog
import android.graphics.Color
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.text.InputType
import android.view.KeyEvent
import android.widget.EditText
import androidx.media3.common.C
import androidx.media3.common.Format
import androidx.media3.common.PlaybackException
import androidx.media3.common.Player
import androidx.media3.common.TrackSelectionOverride
import androidx.media3.common.TrackSelectionParameters
import androidx.media3.common.Tracks
import androidx.media3.common.util.UnstableApi
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.ui.AspectRatioFrameLayout
import androidx.media3.ui.CaptionStyleCompat
import androidx.media3.ui.PlayerView
import androidx.media3.ui.SubtitleView
import java.util.Locale

/** The videos or songs the player was opened with, in order. */
class PlayQueue(val ids: List<String>, val titles: List<String>, val types: List<String>)

/**
 * Templar TV's own player controls: connects the remote, the overlay and the menu to the player.
 * Saving the position and the Resume question stay with the activity, which is the [Owner].
 */
@UnstableApi
class PlayerControls(
    private val activity: Activity,
    private val view: PlayerView,
    private val queue: PlayQueue,
    private val owner: Owner,
) : PlayerOverlay.Host {

    interface Owner {
        /** False for a file that can't jump, and until the file has been read. */
        fun canSeekNow(): Boolean

        /** Open the same spot again, because [decodedSound] changed. Must not save or ask anything. */
        fun reopen()
        fun leave()
        fun loadInfo(itemId: String, done: (PlayerInfo, Marker?) -> Unit)
    }

    val overlay = PlayerOverlay(activity, this)
    private val prefs = PlayerPrefs(activity)
    private val bookmarks = Bookmarks(activity)
    private val keys = RemoteKeys()
    private val ab = AbRepeat()
    private val slow = SlowMotion()
    private val sleep = SleepTimer()
    private val nightMode = NightMode()
    private val handler = Handler(Looper.getMainLooper())
    private var player: ExoPlayer? = null

    /** Whether Dolby and DTS sound is decoded here instead of going to the TV untouched. */
    var decodedSound = false
        private set

    // Kept while the TV sleeps and the player is closed.
    private var speed = 1f
    private var loop = LoopMode.OFF
    private var shuffle = false
    private var stats = false
    private var trackChoices: TrackSelectionParameters? = null

    private var index = -1
    private var info = PlayerInfo()
    private var intro: Marker? = null
    private var introOffered = false
    private var appliedShow = ""
    private var scrub: HoldScrub? = null
    private var scrubSince = 0L

    private val kind get() = PlayKind.of(queue.types.getOrNull(index).orEmpty())
    private val itemId get() = queue.ids.getOrNull(index).orEmpty()

    private val tick = object : Runnable {
        override fun run() {
            val p = player ?: return
            onTick(p)
            handler.postDelayed(this, if (scrub != null) SCRUB_TICK_MS else TICK_MS)
        }
    }

    private val listener = object : Player.Listener {
        override fun onIsPlayingChanged(isPlaying: Boolean) = overlay.setPlaying(isPlaying)
        override fun onTracksChanged(tracks: Tracks) = checkSound()
        override fun onAudioSessionIdChanged(audioSessionId: Int) { nightMode.apply(audioSessionId, prefs.night) }
        override fun onPlaybackStateChanged(playbackState: Int) {
            if (playbackState != Player.STATE_ENDED) return
            sleep.dueAtEnd()
            overlay.showControls()
        }
        override fun onPlayWhenReadyChanged(playWhenReady: Boolean, reason: Int) {
            if (reason != Player.PLAY_WHEN_READY_CHANGE_REASON_END_OF_MEDIA_ITEM) return
            sleep.dueAtEnd()
            updateStopAtEnd()
            overlay.showControls(PlayerButton.NEXT)
        }
        override fun onPlayerError(error: PlaybackException) {
            overlay.showControls()
            overlay.say("This won't play (${error.errorCodeName})", LONG_MESSAGE_MS)
        }
    }

    // ---- called by the activity ----

    /** Takes over [p], which is about to open queue entry [index]. */
    fun attach(p: ExoPlayer, index: Int) {
        player = p
        p.addListener(listener)
        p.setPlaybackSpeed(speed)
        trackChoices?.let { p.trackSelectionParameters = it }
        p.shuffleModeEnabled = shuffle
        p.repeatMode = repeatMode()
        view.resizeMode = resizeMode(prefs.picture)
        styleSubtitles()
        overlay.setPlaying(false)
        if (index != this.index) itemChanged(index) else updateStopAtEnd()
        handler.removeCallbacks(tick)
        handler.post(tick)
    }

    /** The queue moved to [index]: nothing held, marked or known about the old one counts any more. */
    fun itemChanged(index: Int) {
        this.index = index
        dropHold()
        ab.clear()
        info = PlayerInfo()
        intro = null
        introOffered = false
        overlay.setTitle(queue.titles.getOrNull(index).orEmpty())
        overlay.setSkipLabels(prefs.skip(kind))
        updateStopAtEnd()
        redraw()
        val id = itemId
        if (id.isEmpty() || kind == PlayKind.MUSIC) return
        owner.loadInfo(id) { loaded, foundIntro ->
            if (id != itemId) return@loadInfo
            info = loaded
            intro = foundIntro
            applyShowChoice()
            redraw()
        }
    }

    /** The player is about to be released. */
    fun detach() {
        handler.removeCallbacksAndMessages(null)
        dropHold()
        nightMode.release()
        player?.let {
            trackChoices = it.trackSelectionParameters
            it.removeListener(listener)
        }
        player = null
    }

    /** True when the button was handled here. */
    fun onKey(event: KeyEvent): Boolean {
        if (player == null) return false
        overlay.keepAwake()
        val action = when (event.action) {
            KeyEvent.ACTION_DOWN -> keys.down(event.keyCode, event.repeatCount, overlay.layer)
            KeyEvent.ACTION_UP -> keys.up(event.keyCode, overlay.layer)
            else -> RemoteAction.PassOn
        }
        if (action == RemoteAction.PassOn) return false
        if (action != null) perform(action)
        return true
    }

    // ---- remote ----

    private fun perform(action: RemoteAction) {
        val p = player ?: return
        when (action) {
            RemoteAction.TogglePlay -> togglePlay(p, fromRemote = true)
            RemoteAction.Play -> { p.play(); overlay.peek() }
            RemoteAction.Pause -> { p.pause(); overlay.showControls() }
            RemoteAction.SkipBack -> skip(p, forward = false)
            RemoteAction.SkipForward -> skip(p, forward = true)
            is RemoteAction.HoldStart -> startHold(p, action.forward)
            RemoteAction.HoldEnd -> endHold(p)
            RemoteAction.ShowControls -> overlay.showControls()
            RemoteAction.ShowQueue -> if (queue.ids.size > 1) overlay.openPage(PlayerMenu.QUEUE) else overlay.showControls()
            RemoteAction.HideLayer -> overlay.hideLayer()
            RemoteAction.Leave -> owner.leave()
            RemoteAction.Next -> next(p)
            RemoteAction.Previous -> previous(p)
            RemoteAction.PassOn -> Unit
        }
    }

    private fun togglePlay(p: ExoPlayer, fromRemote: Boolean) {
        if (p.playbackState == Player.STATE_ENDED) p.seekTo(p.currentMediaItemIndex, 0L)
        if (p.playWhenReady && p.playbackState != Player.STATE_ENDED) p.pause() else p.play()
        if (!fromRemote) return
        if (p.playWhenReady) overlay.peek() else overlay.showControls()
    }

    private fun skip(p: ExoPlayer, forward: Boolean) {
        val settings = prefs.skip(kind)
        val seconds = if (forward) settings.forwardSec else settings.backSec
        if (!canJump(p)) return
        val from = p.currentPosition
        val target = if (forward) (from + seconds * 1_000L).coerceAtMost(lastSpot(p, from)) else (from - seconds * 1_000L).coerceAtLeast(0L)
        p.seekTo(target)
        overlay.peek()
        overlay.say(if (forward) "+$seconds s" else "−$seconds s")
    }

    private fun startHold(p: ExoPlayer, forward: Boolean) {
        if (!canJump(p)) return keys.cancel()
        scrub = HoldScrub(p.currentPosition, p.duration, forward, prefs.skip(kind))
        scrubSince = SystemClock.uptimeMillis()
        handler.removeCallbacks(tick)
        handler.post(tick)
    }

    private fun endHold(p: ExoPlayer) {
        val held = scrub ?: return
        scrub = null
        p.seekTo(held.targetAt(SystemClock.uptimeMillis() - scrubSince))
        overlay.peek()
    }

    private fun dropHold() {
        keys.cancel()
        scrub = null
    }

    private fun canJump(p: ExoPlayer): Boolean {
        val can = owner.canSeekNow() && p.duration != C.TIME_UNSET && p.duration > 0
        if (!can) overlay.say("This file can't skip")
        return can
    }

    private fun lastSpot(p: ExoPlayer, from: Long) = (p.duration - HoldScrub.END_MARGIN_MS).coerceAtLeast(from)

    private fun next(p: ExoPlayer) = if (p.hasNextMediaItem()) p.seekToNextMediaItem() else overlay.say("This is the last one")

    private fun previous(p: ExoPlayer) = if (p.hasPreviousMediaItem()) p.seekToPreviousMediaItem() else p.seekTo(0L)

    // ---- every moment ----

    private fun onTick(p: ExoPlayer) {
        val length = p.duration.takeIf { it != C.TIME_UNSET } ?: 0L
        val held = scrub
        if (held != null) {
            val target = held.targetAt(SystemClock.uptimeMillis() - scrubSince)
            overlay.peek()
            overlay.setTime(target, length, p.bufferedPosition)
            overlay.say((if (held.forward) "»  " else "«  ") + com.firestarterpro.templartv.jellyfin.ResumeQuestion.clock(target))
            return
        }
        val position = p.currentPosition
        overlay.setTime(position, length, p.bufferedPosition)
        ab.jumpBackTo(position)?.let { p.seekTo(it) }
        if (sleep.due(SystemClock.elapsedRealtime())) {
            p.pause()
            overlay.showControls()
            overlay.say("Sleep timer: paused", LONG_MESSAGE_MS)
        }
        offerIntro(position)
        if (stats) overlay.setStats(statsText(p))
    }

    private fun inIntro(position: Long) = intro?.let { position >= it.startMs && position < it.endMs - 1_000L } == true

    /** Once per video the button comes up by itself, already chosen, so OK skips the intro. */
    private fun offerIntro(position: Long) {
        if (intro == null) return
        val inside = inIntro(position)
        overlay.setButtons(queue.ids.size > 1, ab.state, speed == prefs.slowSpeed, inside)
        if (!inside || introOffered || overlay.layer != Layer.HIDDEN) return
        introOffered = true
        overlay.showControls(PlayerButton.SKIP_INTRO)
    }

    // ---- overlay buttons and menu ----

    override fun onButton(button: PlayerButton) {
        val p = player ?: return
        when (button) {
            PlayerButton.SKIP_INTRO -> intro?.let { p.seekTo(it.endMs); overlay.hideAll() }
            PlayerButton.PREVIOUS -> previous(p)
            PlayerButton.BACK -> skip(p, forward = false)
            PlayerButton.PLAY -> togglePlay(p, fromRemote = false)
            PlayerButton.FORWARD -> skip(p, forward = true)
            PlayerButton.NEXT -> next(p)
            PlayerButton.AB -> markAb(p)
            PlayerButton.SLOW -> changeSpeed(slow.toggle(speed, prefs.slowSpeed))
            PlayerButton.QUEUE -> overlay.openPage(PlayerMenu.QUEUE, from = PlayerButton.QUEUE)
            PlayerButton.SETTINGS -> overlay.openPage(PlayerMenu.MAIN, from = PlayerButton.SETTINGS)
        }
    }

    override fun onRow(id: String) {
        val p = player ?: return
        val name = id.substringBefore('=')
        val value = id.substringAfter('=', "")
        when (name) {
            "slower" -> { changeSpeed(Speeds.step(speed, up = false)); rememberShow(p) }
            "faster_step" -> { changeSpeed(Speeds.step(speed, up = true)); rememberShow(p) }
            "speed" -> { value.toFloatOrNull()?.let(::changeSpeed); rememberShow(p) }
            "slow" -> value.toFloatOrNull()?.let { prefs.slowSpeed = it }
            "subtitle" -> { chooseSubtitles(p, value); rememberShow(p) }
            "size" -> { prefs.subtitleSize = SubtitleSize.valueOf(value); styleSubtitles() }
            "colour" -> { prefs.subtitleColour = SubtitleColour.valueOf(value); styleSubtitles() }
            "subtitle_box" -> { prefs.subtitleBox = !prefs.subtitleBox; styleSubtitles() }
            "audio" -> choose(p, C.TRACK_TYPE_AUDIO, value)
            "ab" -> markAb(p)
            "loop" -> { loop = LoopMode.valueOf(value); p.repeatMode = repeatMode() }
            "shuffle" -> { shuffle = !shuffle; p.shuffleModeEnabled = shuffle }
            "autoplay" -> { prefs.autoplayNext = !prefs.autoplayNext; updateStopAtEnd() }
            "sleep" -> setSleep(value)
            "jump" -> askForTime(p)
            "goto" -> value.toLongOrNull()?.let { goTo(p, it) }
            "bookmark" -> { bookmarks.add(itemId, p.currentPosition); overlay.say("Marked") }
            "unmark" -> value.toLongOrNull()?.let { bookmarks.remove(itemId, it) }
            "picture" -> { prefs.picture = Picture.valueOf(value); view.resizeMode = resizeMode(prefs.picture) }
            "back" -> value.toIntOrNull()?.let { s -> changeSkip { it.copy(backSec = s) } }
            "forward" -> value.toIntOrNull()?.let { s -> changeSkip { it.copy(forwardSec = s) } }
            "hold" -> value.toIntOrNull()?.let { s -> changeSkip { it.copy(holdSecPerSec = s) } }
            "faster" -> changeSkip { it.copy(faster = !it.faster) }
            "night" -> toggleNight(p)
            "remember" -> { prefs.remember = !prefs.remember; rememberShow(p) }
            "stats" -> { stats = !stats; if (!stats) overlay.setStats(null) }
            "play" -> value.toIntOrNull()?.let { overlay.hideAll(); p.seekToDefaultPosition(it); p.play() }
        }
        redraw()
        overlay.refreshPage()
    }

    override fun menuState(): MenuState {
        val p = player
        return MenuState(
            kind = kind, skip = prefs.skip(kind), canSeek = owner.canSeekNow(),
            speed = speed, slowSpeed = prefs.slowSpeed,
            subtitles = p?.let { tracks(it, C.TRACK_TYPE_TEXT) }.orEmpty(),
            subtitleSize = prefs.subtitleSize, subtitleColour = prefs.subtitleColour, subtitleBox = prefs.subtitleBox,
            audio = p?.let { tracks(it, C.TRACK_TYPE_AUDIO) }.orEmpty(),
            ab = ab.state, loop = loop, shuffle = shuffle, autoplayNext = prefs.autoplayNext, sleep = sleepLabel(),
            chapters = info.chapters, bookmarksMs = bookmarks.list(itemId),
            picture = prefs.picture, night = prefs.night,
            hasShow = info.showId.isNotEmpty(), remember = prefs.remember, stats = stats,
            queue = queue.titles, queueIndex = index,
        )
    }

    private fun redraw() {
        val p = player
        overlay.setButtons(queue.ids.size > 1, ab.state, speed == prefs.slowSpeed, p != null && inIntro(p.currentPosition))
        overlay.setMarks(info.chapters, ab)
    }

    private fun markAb(p: ExoPlayer) {
        if (ab.state == AbState.OFF && !canJump(p)) return
        val before = ab.state
        val now = ab.mark(p.currentPosition)
        overlay.say(
            when {
                now == AbState.ON -> "Repeating A to B"
                now == AbState.OFF -> "Repeat off"
                before == AbState.A_SET -> "Too close to A"
                else -> "A set. Press again for B"
            },
        )
        redraw()
    }

    private fun goTo(p: ExoPlayer, positionMs: Long) {
        if (!canJump(p)) return
        p.seekTo(positionMs.coerceIn(0L, lastSpot(p, 0L)))
        overlay.hideAll()
        overlay.peek()
    }

    private fun askForTime(p: ExoPlayer) {
        val field = EditText(activity).apply {
            inputType = InputType.TYPE_CLASS_NUMBER
            hint = "13005 is 1:30:05"
            setSingleLine()
        }
        AlertDialog.Builder(activity)
            .setTitle("Jump to a time")
            .setView(field)
            .setPositiveButton("Jump") { _, _ ->
                val time = TypedTime.parse(field.text.toString())
                // The TV may have slept while this was open.
                if (time == null || player !== p) overlay.say("That isn't a time") else goTo(p, time)
            }
            .setNegativeButton("Cancel", null)
            .show()
        field.requestFocus()
    }

    private fun changeSkip(change: (SkipSettings) -> SkipSettings) {
        prefs.saveSkip(kind, change(prefs.skip(kind)))
        overlay.setSkipLabels(prefs.skip(kind))
    }

    private fun repeatMode() = when (loop) {
        LoopMode.OFF -> Player.REPEAT_MODE_OFF
        LoopMode.ONE -> Player.REPEAT_MODE_ONE
        LoopMode.ALL -> Player.REPEAT_MODE_ALL
    }

    private fun resizeMode(picture: Picture) = when (picture) {
        Picture.FIT -> AspectRatioFrameLayout.RESIZE_MODE_FIT
        Picture.FILL -> AspectRatioFrameLayout.RESIZE_MODE_ZOOM
        Picture.STRETCH -> AspectRatioFrameLayout.RESIZE_MODE_FILL
    }

    // ---- sleep and the end of a video ----

    private fun setSleep(value: String) {
        when {
            value == "end" -> sleep.atEndOfVideo()
            (value.toIntOrNull() ?: 0) > 0 -> sleep.set(value.toInt(), SystemClock.elapsedRealtime())
            else -> sleep.cancel()
        }
        updateStopAtEnd()
    }

    private fun sleepLabel(): String {
        if (sleep.stopAtEnd) return "When this ends"
        val left = (sleep.stopAtMs ?: return "Off") - SystemClock.elapsedRealtime()
        return "${(left / 60_000L + 1).coerceAtLeast(1)} min left"
    }

    /** Albums always play on; the "next one by itself" setting is about videos. */
    private fun updateStopAtEnd() {
        player?.pauseAtEndOfMediaItems = sleep.stopAtEnd || (!prefs.autoplayNext && kind != PlayKind.MUSIC)
    }

    // ---- speed and sound ----

    private fun changeSpeed(to: Float) {
        speed = to
        player?.setPlaybackSpeed(to)
        overlay.say(Speeds.label(to))
        redraw()
        checkSound()
    }

    private fun toggleNight(p: ExoPlayer) {
        prefs.night = !prefs.night
        if (!nightMode.apply(p.audioSessionId, prefs.night)) {
            prefs.night = false
            overlay.say("Night mode doesn't work on this device", LONG_MESSAGE_MS)
        }
        checkSound()
    }

    /** Opens the player again when Dolby or DTS sound has to be decoded here, or no longer has to be. */
    private fun checkSound() {
        val mime = selectedFormat(C.TRACK_TYPE_AUDIO)?.sampleMimeType
        if (!PlayerSound.isUntouched(mime)) return
        val needed = PlayerSound.needsDecoding(speed, prefs.night, mime)
        if (needed == decodedSound) return
        // Opening a file again that can't jump would start it over from 0:00.
        if (!owner.canSeekNow() && (player?.currentPosition ?: 0L) > RESTART_OK_MS) {
            if (needed) overlay.say("The sound of this file can't be slowed down or evened out", LONG_MESSAGE_MS)
            return
        }
        decodedSound = needed
        // Not from inside a player callback: the player that is calling gets released.
        handler.post { if (player != null) owner.reopen() }
    }

    // ---- tracks ----

    private fun tracks(p: ExoPlayer, type: Int): List<Track> = p.currentTracks.groups.flatMapIndexed { g, group ->
        if (group.type != type) emptyList()
        else (0 until group.length).filter { group.isTrackSupported(it) }.map { t ->
            Track("$g:$t", trackName(group.getTrackFormat(t)), group.isTrackSelected(t))
        }
    }.let { all -> all.mapIndexed { i, track -> if (track.label.isEmpty()) track.copy(label = "Track ${i + 1}") else track } }

    private fun trackName(format: Format): String {
        val language = format.language?.takeIf { it != C.LANGUAGE_UNDETERMINED }?.let { Locale.forLanguageTag(it).displayLanguage }.orEmpty()
        val label = format.label.orEmpty()
        return when {
            label.isEmpty() -> language
            language.isEmpty() || label.contains(language, ignoreCase = true) -> label
            else -> "$language, $label"
        }
    }

    private fun selectedFormat(type: Int): Format? =
        player?.currentTracks?.groups?.firstOrNull { it.type == type && it.isSelected }
            ?.let { group -> (0 until group.length).firstOrNull { group.isTrackSelected(it) }?.let(group::getTrackFormat) }

    private fun choose(p: ExoPlayer, type: Int, id: String) {
        val (g, t) = id.split(':').mapNotNull { it.toIntOrNull() }.takeIf { it.size == 2 } ?: return
        val group = p.currentTracks.groups.getOrNull(g) ?: return
        p.trackSelectionParameters = p.trackSelectionParameters.buildUpon()
            .setTrackTypeDisabled(type, false)
            .setOverrideForType(TrackSelectionOverride(group.mediaTrackGroup, t))
            .build()
    }

    private fun chooseSubtitles(p: ExoPlayer, id: String) {
        if (id.isNotEmpty()) return choose(p, C.TRACK_TYPE_TEXT, id)
        p.trackSelectionParameters = p.trackSelectionParameters.buildUpon().setTrackTypeDisabled(C.TRACK_TYPE_TEXT, true).build()
    }

    private fun styleSubtitles() {
        val text = view.subtitleView ?: return
        val plain = prefs.subtitleColour == SubtitleColour.WHITE && !prefs.subtitleBox
        text.setApplyEmbeddedStyles(plain)
        text.setFractionalTextSize(SubtitleView.DEFAULT_TEXT_SIZE_FRACTION * prefs.subtitleSize.scale)
        text.setStyle(
            CaptionStyleCompat(
                prefs.subtitleColour.argb, if (prefs.subtitleBox) 0xCC000000.toInt() else Color.TRANSPARENT, Color.TRANSPARENT,
                CaptionStyleCompat.EDGE_TYPE_OUTLINE, Color.BLACK, null,
            ),
        )
    }

    // ---- remember for this show ----

    private fun rememberShow(p: ExoPlayer) {
        if (!prefs.remember || info.showId.isEmpty()) return
        val off = C.TRACK_TYPE_TEXT in p.trackSelectionParameters.disabledTrackTypes
        prefs.saveShow(info.showId, ShowChoice(speed, if (off) null else selectedFormat(C.TRACK_TYPE_TEXT)?.language))
    }

    private fun applyShowChoice() {
        val p = player ?: return
        if (!prefs.remember || info.showId.isEmpty() || info.showId == appliedShow) return
        appliedShow = info.showId
        val choice = prefs.show(info.showId) ?: return
        if (choice.speed != speed) changeSpeed(choice.speed)
        p.trackSelectionParameters = p.trackSelectionParameters.buildUpon()
            .setTrackTypeDisabled(C.TRACK_TYPE_TEXT, choice.subtitles == null)
            .setPreferredTextLanguage(choice.subtitles)
            .build()
    }

    private fun statsText(p: ExoPlayer): String {
        val video = selectedFormat(C.TRACK_TYPE_VIDEO)
        val audio = selectedFormat(C.TRACK_TYPE_AUDIO)
        return listOfNotNull(
            video?.let { "Picture  ${it.width}x${it.height}  ${it.sampleMimeType}" + if (it.frameRate > 0) "  ${it.frameRate} fps" else "" },
            audio?.let { "Sound  ${it.sampleMimeType}  ${it.channelCount} channels  ${if (decodedSound || !PlayerSound.isUntouched(it.sampleMimeType)) "decoded here" else "sent untouched if the TV takes it"}" },
            "Buffer  ${(p.bufferedPosition - p.currentPosition).coerceAtLeast(0L) / 1_000} s",
            p.videoDecoderCounters?.let { "Dropped frames  ${it.droppedBufferCount}" },
            "Speed  ${Speeds.label(speed)}",
        ).joinToString("\n")
    }

    private companion object {
        const val TICK_MS = 250L
        const val SCRUB_TICK_MS = 50L
        const val LONG_MESSAGE_MS = 4_000L
        const val RESTART_OK_MS = 10_000L
    }
}
