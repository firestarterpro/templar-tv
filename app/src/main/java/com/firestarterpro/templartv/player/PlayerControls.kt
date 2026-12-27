package com.firestarterpro.templartv.player

import android.app.Activity
import android.app.AlertDialog
import android.graphics.Color
import android.media.AudioManager
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.text.InputType
import android.view.InputDevice
import android.view.KeyEvent
import android.view.MotionEvent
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
import androidx.media3.exoplayer.source.ShuffleOrder.DefaultShuffleOrder
import androidx.media3.ui.AspectRatioFrameLayout
import androidx.media3.ui.CaptionStyleCompat
import androidx.media3.ui.PlayerView
import androidx.media3.ui.SubtitleView
import java.util.Locale
import kotlin.math.abs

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

        /** Open the video again after an error, without losing the saved spot. */
        fun retry()
        fun leave()
        fun loadInfo(itemId: String, done: (PlayerInfo, Marker?) -> Unit)

        /** [done] is only called when the server has a list of commercial breaks for this video. */
        fun loadBreaks(itemId: String, done: (List<Marker>) -> Unit)
    }

    val overlay = PlayerOverlay(activity, this)
    private val prefs = PlayerPrefs(activity)
    private val bookmarks = Bookmarks(activity)
    private val keys = RemoteKeys()
    private val dialpad = Dialpad()
    private var dialAskedAt = 0L
    private val furthest = FurthestSpot()
    private val audio = activity.getSystemService(AudioManager::class.java)
    private val ab = AbRepeat()
    private val slow = SlowMotion()
    private val sleep = SleepTimer()
    private val replay = InstantReplay()
    private val frames = FrameStepper()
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
    private var shuffleOrder: IntArray? = null

    private var index = -1
    private var info = PlayerInfo()
    private var intro: Marker? = null
    private var introOffered = false
    private var breaks = emptyList<Marker>()
    private var breaksAskedAt = 0L
    /** Start of the last break the button came up for by itself. */
    private var breakOffered = -1L
    private var appliedShow = ""
    private var scrub: HoldScrub? = null
    private var scrubSince = 0L
    /** Left and Right move one picture instead of the seconds in the settings. Not kept for the next video. */
    private var frameSteps = false
    /** A held button is running through single pictures: true forward, false back. */
    private var jog: Boolean? = null
    private var jogAskedAt = 0L
    private var speedBeforeReplay = 1f
    /** Dolby or DTS sound is switched off, because it can't be slowed down as it is. */
    private var soundMuted = false
    /** "Play next" off or the sleep timer paused us at the end of a video. */
    private var stoppedAtEnd = false
    /** Decoding this video's sound left it silent, so don't try again: it would go back and forth. */
    private var decodingFailed = false

    private val kind get() = PlayKind.of(queue.types.getOrNull(index).orEmpty())
    private val itemId get() = queue.ids.getOrNull(index).orEmpty()

    private val tick = object : Runnable {
        override fun run() {
            val p = player ?: return
            onTick(p)
            handler.postDelayed(this, if (scrub != null || jog != null) SCRUB_TICK_MS else TICK_MS)
        }
    }

    private val listener = object : Player.Listener {
        override fun onIsPlayingChanged(isPlaying: Boolean) = overlay.setPlaying(isPlaying)
        override fun onTracksChanged(tracks: Tracks) {
            if (tracks.groups.isEmpty()) return
            val sound = tracks.groups.filter { it.type == C.TRACK_TYPE_AUDIO }
            if (PlayerSound.leftSilent(decodedSound, sound.isNotEmpty(), sound.any { it.isSelected })) {
                decodingFailed = true
                switchDecoding(false)
                return
            }
            applyNight()
            checkSound()
            overlay.refreshPage()
        }
        override fun onAudioSessionIdChanged(audioSessionId: Int) { nightMode.apply(audioSessionId, prefs.night) }
        override fun onPlaybackStateChanged(playbackState: Int) {
            if (playbackState != Player.STATE_ENDED) return
            sleep.dueAtEnd()
            overlay.showControls()
        }
        override fun onPlayWhenReadyChanged(playWhenReady: Boolean, reason: Int) {
            stoppedAtEnd = reason == Player.PLAY_WHEN_READY_CHANGE_REASON_END_OF_MEDIA_ITEM
            if (!stoppedAtEnd) return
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
        frames.reset()
        p.setVideoFrameMetadataListener { timeUs, _, _, _ -> frames.onFrame(timeUs) }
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

    /** The player now has the whole queue. A play order can only be set from here on. */
    fun queueLoaded(p: ExoPlayer) {
        if (!shuffle) return
        val order = shuffleOrder?.takeIf { it.size == p.mediaItemCount } ?: newShuffleOrder(p)
        p.setShuffleOrder(DefaultShuffleOrder(order, SystemClock.uptimeMillis()))
    }

    private fun newShuffleOrder(p: ExoPlayer) =
        PlayerRules.shuffleOrder(p.mediaItemCount, p.currentMediaItemIndex, java.util.Random()).also { shuffleOrder = it }

    private fun toggleShuffle(p: ExoPlayer) {
        shuffle = !shuffle
        if (shuffle) {
            shuffleOrder = null
            queueLoaded(p)
        }
        p.shuffleModeEnabled = shuffle
    }

    /** The queue moved to [index]: nothing held, marked or known about the old one counts any more. */
    fun itemChanged(index: Int) {
        this.index = index
        dropHold()
        endReplay(quietly = true)
        ab.clear()
        frames.reset()
        furthest.reset()
        frameSteps = false
        info = PlayerInfo()
        intro = null
        introOffered = false
        breaks = emptyList()
        breakOffered = -1L
        stoppedAtEnd = false
        decodingFailed = false
        overlay.setTitle(queue.titles.getOrNull(index).orEmpty())
        overlay.setSkipLabels(prefs.skip(kind), frameSteps)
        updateStopAtEnd()
        redraw()
        // An open chapters or bookmarks page belongs to the video before.
        overlay.refreshPage()
        val id = itemId
        if (id.isEmpty() || kind == PlayKind.MUSIC) return
        refreshBreaks()
        owner.loadInfo(id) { loaded, foundIntro ->
            if (id != itemId) return@loadInfo
            info = loaded
            intro = foundIntro
            applyShowChoice()
            redraw()
            overlay.refreshPage()
        }
    }

    /** The list grows while a game is still being recorded. */
    fun refreshBreaks() {
        breaksAskedAt = SystemClock.uptimeMillis()
        val id = itemId
        // Only recordings have a list, and those are plain videos.
        if (id.isEmpty() || queue.types.getOrNull(index) != "Video") return
        owner.loadBreaks(id) { if (id == itemId) breaks = it }
    }

    /** The player is about to be released. */
    fun detach() {
        handler.removeCallbacksAndMessages(null)
        dropHold()
        endReplay(quietly = true)
        nightMode.release()
        player?.let {
            // The next player decides for itself whether this sound has to be off.
            if (soundMuted) muteSound(it, false)
            trackChoices = it.trackSelectionParameters
            it.removeListener(listener)
        }
        player = null
    }

    /** True when the button was handled here. */
    fun onKey(event: KeyEvent): Boolean {
        if (player == null) return false
        overlay.keepAwake()
        if (isDialpad(event.device)) return onDialpadKey(event)
        val action = when (event.action) {
            KeyEvent.ACTION_DOWN -> keys.down(event.keyCode, event.repeatCount, overlay.layer)
            KeyEvent.ACTION_UP -> keys.up(event.keyCode, overlay.layer, event.isCanceled)
            else -> RemoteAction.PassOn
        }
        if (action == RemoteAction.PassOn) return false
        if (action != null) perform(action)
        return true
    }

    /** True when it came from the Dialpad. Its pointer is hidden, so it can't point at anything either. */
    fun onMotion(event: MotionEvent): Boolean {
        val p = player ?: return false
        if (!isDialpad(event.device)) return false
        if (event.actionMasked != MotionEvent.ACTION_SCROLL) return true
        overlay.keepAwake()
        dialpad.roll(event.getAxisValue(MotionEvent.AXIS_VSCROLL), event.eventTime)?.let { louder ->
            val direction = if (louder) AudioManager.ADJUST_RAISE else AudioManager.ADJUST_LOWER
            audio?.adjustStreamVolume(AudioManager.STREAM_MUSIC, direction, AudioManager.FLAG_SHOW_UI)
        }
        val turned = event.getAxisValue(MotionEvent.AXIS_HSCROLL)
        if (turned != 0f) {
            dialpad.turn(turned)
            handler.removeCallbacks(dialTurn)
            dialTurn(p)
        }
        return true
    }

    // ---- Dialpad ----

    private fun isDialpad(device: InputDevice?) = device != null && Dialpad.isDialpad(device.vendorId, device.productId)

    private fun onDialpadKey(event: KeyEvent): Boolean {
        if (event.action == KeyEvent.ACTION_DOWN) {
            if (dialpad.down(event.keyCode, event.repeatCount)) {
                handler.removeCallbacks(dialpadHold)
                handler.postDelayed(dialpadHold, Dialpad.HOLD_MS)
            }
        } else if (event.action == KeyEvent.ACTION_UP) {
            dialpad.up(event.keyCode, event.isCanceled)?.let {
                handler.removeCallbacks(dialpadHold)
                val p = player
                if (it == RemoteAction.TogglePlay && p != null && overlay.isChosen(PlayerButton.SKIP_BREAK)) skipBreak(p)
                else perform(it)
            }
        }
        return true
    }

    private val dialpadHold = Runnable { dialpad.held()?.let { perform(it) } }

    private val dialTurn = Runnable { player?.let { dialTurn(it) } }

    /** Jumps by all clicks at once when the last jump is on screen, so a fast turn still shows pictures. */
    private fun dialTurn(p: ExoPlayer) {
        if (!dialpad.waiting) return
        val now = SystemClock.uptimeMillis()
        val waited = now - dialAskedAt
        val preset = dialpad.preset
        val byFrame = preset.frame && kind != PlayKind.MUSIC
        val busy = if (byFrame) !frames.settled else p.playbackState == Player.STATE_BUFFERING
        if (waited < DIAL_TICK_MS || (busy && waited < DIAL_WAIT_MS)) {
            handler.postDelayed(dialTurn, DIAL_TICK_MS)
            return
        }
        dialAskedAt = now
        val clicks = dialpad.takeClicks()
        furthest.saw(p.currentPosition)
        if (byFrame) return stepFrames(p, clicks)
        // Music has no pictures to step through.
        jumpBy(p, clicks * preset.seconds.coerceAtLeast(1))
    }

    // ---- remote ----

    private fun perform(action: RemoteAction) {
        val p = player ?: return
        when (action) {
            RemoteAction.TogglePlay -> togglePlay(p, fromRemote = true)
            RemoteAction.Play -> { start(p); overlay.peek() }
            RemoteAction.Pause -> { p.pause(); showPaused() }
            RemoteAction.SkipBack -> skip(p, forward = false)
            RemoteAction.SkipForward -> skip(p, forward = true)
            is RemoteAction.HoldStart -> startHold(p, action.forward)
            RemoteAction.HoldEnd -> endHold(p)
            RemoteAction.HoldCancel -> { scrub = null; jog = null; overlay.peek() }
            RemoteAction.ShowControls -> overlay.showControls()
            is RemoteAction.SkipBy -> jumpBy(p, action.seconds)
            is RemoteAction.StepFrame -> stepFrame(p, action.forward)
            RemoteAction.ChangeStep -> if (kind == PlayKind.MUSIC) showQueue() else changeStep()
            RemoteAction.Replay -> if (kind == PlayKind.MUSIC) showQueue() else startReplay(p)
            RemoteAction.ToggleSlow -> toggleSlow()
            is RemoteAction.SetSpeed -> changeSpeed(action.speed)
            RemoteAction.MarkAb -> markAb(p)
            RemoteAction.DialSpeed -> dialSpeed(p)
            RemoteAction.DialSlow -> dialSlow(p)
            RemoteAction.ReplayOrReturn -> if (kind == PlayKind.MUSIC) showQueue() else replayOrReturn(p)
            RemoteAction.HideLayer -> overlay.hideLayer()
            RemoteAction.Leave -> owner.leave()
            RemoteAction.Next -> next(p)
            RemoteAction.Previous -> previous(p)
            RemoteAction.PassOn -> Unit
        }
    }

    private fun togglePlay(p: ExoPlayer, fromRemote: Boolean) {
        if (PlayerRules.playStep(p.playbackState, p.playWhenReady) == PlayStep.PAUSE) p.pause() else start(p)
        if (!fromRemote) return
        if (p.playWhenReady) overlay.peek() else showPaused()
    }

    /** A paused video keeps the picture clear and the arrows stepping. Up brings the buttons. */
    private fun showPaused() {
        if (kind == PlayKind.MUSIC) return overlay.showControls()
        overlay.peek()
        overlay.say("Paused   ◀ ${stepLabel()} ▶")
    }

    private fun showQueue() {
        if (queue.ids.size > 1) overlay.openPage(PlayerMenu.QUEUE) else overlay.showControls()
    }

    private fun start(p: ExoPlayer) {
        frames.moved()
        when (PlayerRules.playStep(p.playbackState, p.playWhenReady)) {
            PlayStep.RETRY -> startAgainIfStopped(p)
            PlayStep.RESTART -> { p.seekTo(p.currentMediaItemIndex, 0L); p.play() }
            PlayStep.PLAY, PlayStep.PAUSE -> p.play()
        }
    }

    /** After an error nothing plays until the video is opened again. */
    private fun startAgainIfStopped(p: ExoPlayer) {
        if (p.playbackState != Player.STATE_IDLE) return
        owner.retry()
        p.play()
    }

    private fun skip(p: ExoPlayer, forward: Boolean) {
        if (frameSteps) return stepFrame(p, forward)
        val settings = prefs.skip(kind)
        jumpBy(p, if (forward) settings.forwardSec else -settings.backSec)
    }

    private fun jumpBy(p: ExoPlayer, seconds: Int) {
        if (!canJump(p)) return
        val from = p.currentPosition
        val target = (from + seconds * 1_000L).coerceIn(0L, lastSpot(p, from))
        frames.moved()
        p.seekTo(target)
        overlay.peek()
        overlay.say(if (seconds > 0) "+$seconds s" else "−${-seconds} s")
    }

    private fun stepLabel() = if (frameSteps) "1 frame" else ReplayStep(prefs.skip(kind).forwardSec, false).label

    /** The next step size, the same both ways. Seconds are kept for this kind of video. */
    private fun changeStep(next: ReplayStep = ReplayStep.after(prefs.skip(kind).forwardSec, frameSteps)) {
        if (next.frame) {
            frameSteps = true
            overlay.setSkipLabels(prefs.skip(kind), frame = true)
        } else {
            changeSkip { it.copy(backSec = next.seconds, forwardSec = next.seconds) }
        }
        overlay.peek()
        overlay.say("◀ ${next.label} ▶")
        overlay.refreshPage()
    }

    /** Pauses, and shows the picture before or after the one on screen. */
    private fun stepFrame(p: ExoPlayer, forward: Boolean) = stepFrames(p, if (forward) 1 else -1)

    private fun stepFrames(p: ExoPlayer, count: Int) {
        if (count == 0 || !canJump(p)) return
        p.pause()
        val forward = count > 0
        val steps = abs(count)
        val frameRate = selectedFormat(C.TRACK_TYPE_VIDEO)?.frameRate
        var target = 0L
        repeat(steps) { target = frames.step(forward, p.currentPosition, frameRate) }
        if (forward && target > lastSpot(p, 0L)) {
            frames.moved()
            jog = null
            return overlay.say("This is the end")
        }
        p.seekTo(target)
        overlay.peek()
        overlay.say("${if (forward) "+" else "−"}$steps ${if (steps == 1) "frame" else "frames"}   ${preciseClock(target)}")
    }

    /** Goes on to the next picture once the last one is on screen, so it runs as fast as this TV can. */
    private fun jogOn(p: ExoPlayer, forward: Boolean) {
        val now = SystemClock.uptimeMillis()
        if (!frames.settled && now - jogAskedAt < JOG_WAIT_MS) return
        jogAskedAt = now
        stepFrame(p, forward)
    }

    // ---- instant replay ----

    private fun startReplay(p: ExoPlayer) {
        if (!canJump(p)) return
        if (!replay.active) {
            speedBeforeReplay = speed
            ab.clear()
            // Dolby and DTS sound can't be slowed down without opening the video again, which would
            // interrupt the replay at both ends. It is muted instead.
            if (!decodedSound && PlayerSound.isUntouched(selectedFormat(C.TRACK_TYPE_AUDIO)?.sampleMimeType)) muteSound(p, true)
            speed = prefs.slowSpeed
            p.setPlaybackSpeed(speed)
        }
        frames.moved()
        p.seekTo(replay.start(p.currentPosition, prefs.replayBackSec * 1_000L))
        p.play()
        overlay.hideAll()
        overlay.peek()
        overlay.say("Replay   ${Speeds.label(speed)}")
        redraw()
    }

    /** Back to the speed and sound from before the replay. */
    private fun endReplay(quietly: Boolean = false) {
        if (!replay.active) return
        replay.end()
        speed = speedBeforeReplay
        player?.let {
            it.setPlaybackSpeed(speed)
            if (soundMuted && speed > QUIET_SPEED) muteSound(it, false)
        }
        if (quietly) return
        overlay.say(Speeds.label(speed))
        redraw()
    }

    private fun muteSound(p: ExoPlayer, mute: Boolean) {
        soundMuted = mute
        p.trackSelectionParameters = p.trackSelectionParameters.buildUpon().setTrackTypeDisabled(C.TRACK_TYPE_AUDIO, mute).build()
    }

    private fun toggleSlow() {
        if (replay.active) endReplay() else changeSpeed(slow.toggle(speed, prefs.slowSpeed))
    }

    private val slowNow get() = replay.active || speed < 1f

    private fun dialSpeed(p: ExoPlayer) {
        changeSpeed(if (slowNow) 1f else dialpad.preset.slow)
        start(p)
        overlay.peek()
    }

    private fun dialSlow(p: ExoPlayer) {
        val preset = dialpad.nextPreset(slowNow)
        changeSpeed(preset.slow)
        start(p)
        overlay.peek()
        val step = if (preset.frame && kind == PlayKind.MUSIC) "1 second" else preset.label
        overlay.say("${Speeds.label(preset.slow)}   Dial: $step")
    }

    private fun replayOrReturn(p: ExoPlayer) {
        if (!canJump(p)) return
        val back = furthest.returnFrom(p.currentPosition)
        if (back == null) {
            furthest.saw(p.currentPosition)
            return startReplay(p)
        }
        changeSpeed(1f)
        frames.moved()
        p.seekTo(back.coerceAtMost(lastSpot(p, 0L)))
        start(p)
        overlay.peek()
        overlay.say("Back to where you were")
    }

    private fun startHold(p: ExoPlayer, forward: Boolean) {
        if (!canJump(p)) return keys.cancel()
        if (frameSteps) {
            jog = forward
            handler.removeCallbacks(tick)
            handler.post(tick)
            return
        }
        scrub = HoldScrub(p.currentPosition, p.duration, forward, prefs.skip(kind))
        scrubSince = SystemClock.uptimeMillis()
        handler.removeCallbacks(tick)
        handler.post(tick)
    }

    private fun endHold(p: ExoPlayer) {
        jog = null
        val held = scrub ?: return
        scrub = null
        frames.moved()
        val target = held.targetAt(SystemClock.uptimeMillis() - scrubSince)
        if (held.reachedEnd(target)) {
            p.pause()
            p.seekTo(target)
            overlay.showControls()
        } else {
            p.seekTo(target)
            overlay.peek()
        }
    }

    private fun dropHold() {
        keys.cancel()
        dialpad.cancel()
        handler.removeCallbacks(dialpadHold)
        scrub = null
        jog = null
    }

    private fun canJump(p: ExoPlayer): Boolean {
        val can = owner.canSeekNow() && p.duration != C.TIME_UNSET && p.duration > 0
        if (!can) overlay.say("This file can't skip")
        return can
    }

    private fun lastSpot(p: ExoPlayer, from: Long) = (p.duration - HoldScrub.END_MARGIN_MS).coerceAtLeast(from)

    private fun next(p: ExoPlayer) {
        if (!p.hasNextMediaItem()) return overlay.say("This is the last one")
        val play = stoppedAtEnd
        p.seekToNextMediaItem()
        if (play) p.play()
        startAgainIfStopped(p)
    }

    private fun previous(p: ExoPlayer) {
        if (p.hasPreviousMediaItem()) p.seekToPreviousMediaItem() else p.seekTo(0L)
        startAgainIfStopped(p)
    }

    // ---- every moment ----

    private fun onTick(p: ExoPlayer) {
        val length = p.duration.takeIf { it != C.TIME_UNSET } ?: 0L
        jog?.let { jogOn(p, it) }
        val held = scrub
        if (held != null) {
            val target = held.targetAt(SystemClock.uptimeMillis() - scrubSince)
            overlay.peek()
            overlay.setTime(target, length, p.bufferedPosition)
            overlay.say((if (held.forward) "»  " else "«  ") + com.firestarterpro.templartv.jellyfin.ResumeQuestion.clock(target))
            return
        }
        val position = p.currentPosition
        if (p.isPlaying) furthest.saw(position)
        overlay.setTime(position, length, p.bufferedPosition)
        if (replay.isOver(position)) endReplay()
        ab.jumpBackTo(position)?.let { p.seekTo(it) }
        if (sleep.due(SystemClock.elapsedRealtime())) {
            p.pause()
            overlay.showControls()
            overlay.say("Sleep timer: paused", LONG_MESSAGE_MS)
        }
        offerIntro(position)
        offerBreakSkip(position)
        if (SystemClock.uptimeMillis() - breaksAskedAt >= BREAKS_EVERY_MS) refreshBreaks()
        if (stats) overlay.setStats(statsText(p))
    }

    private fun inIntro(position: Long) =
        owner.canSeekNow() && intro?.let { position >= it.startMs && position < it.endMs - 1_000L } == true

    /** Once per video the button comes up by itself, already chosen, so OK skips the intro. */
    private fun offerIntro(position: Long) {
        if (intro == null) return
        val inside = inIntro(position)
        overlay.setButtons(queue.ids.size > 1, ab.state, speed == prefs.slowSpeed, inside, breakAt(position) != null)
        if (!inside || introOffered || overlay.layer != Layer.HIDDEN) return
        introOffered = true
        overlay.showControls(PlayerButton.SKIP_INTRO)
    }

    private fun breakAt(position: Long) = if (owner.canSeekNow()) Breaks.at(breaks, position) else null

    /** Like the intro: once per break the button comes up by itself, so OK skips it. */
    private fun offerBreakSkip(position: Long) {
        if (breaks.isEmpty()) return
        val inside = breakAt(position)
        overlay.setButtons(queue.ids.size > 1, ab.state, speed == prefs.slowSpeed, inIntro(position), inside != null)
        if (inside == null || inside.startMs == breakOffered || overlay.layer != Layer.HIDDEN) return
        breakOffered = inside.startMs
        overlay.showControls(PlayerButton.SKIP_BREAK)
    }

    private fun skipBreak(p: ExoPlayer) {
        val inside = breakAt(p.currentPosition) ?: return
        if (!canJump(p)) return
        frames.moved()
        p.seekTo(inside.endMs.coerceAtMost(lastSpot(p, p.currentPosition)))
        overlay.hideAll()
        overlay.peek()
        overlay.say("Skipped commercials")
    }

    // ---- overlay buttons and menu ----

    override fun onButton(button: PlayerButton) {
        val p = player ?: return
        when (button) {
            PlayerButton.SKIP_BREAK -> skipBreak(p)
            PlayerButton.SKIP_INTRO -> intro?.let { p.seekTo(it.endMs); overlay.hideAll() }
            PlayerButton.PREVIOUS -> previous(p)
            PlayerButton.BACK -> skip(p, forward = false)
            PlayerButton.PLAY -> togglePlay(p, fromRemote = false)
            PlayerButton.FORWARD -> skip(p, forward = true)
            PlayerButton.NEXT -> next(p)
            PlayerButton.AB -> markAb(p)
            PlayerButton.REPLAY -> startReplay(p)
            PlayerButton.SLOW -> toggleSlow()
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
            "slow" -> value.toFloatOrNull()?.let {
                val to = slow.retuned(speed, prefs.slowSpeed, it)
                prefs.slowSpeed = it
                if (to != speed) changeSpeed(to)
            }
            "replay" -> value.toIntOrNull()?.let { prefs.replayBackSec = it }
            "subtitle" -> { chooseSubtitles(p, value); rememberShow(p, pickedSubtitle = value.takeIf { it.isNotEmpty() }) }
            "size" -> { prefs.subtitleSize = SubtitleSize.valueOf(value); styleSubtitles() }
            "colour" -> { prefs.subtitleColour = SubtitleColour.valueOf(value); styleSubtitles() }
            "subtitle_box" -> { prefs.subtitleBox = !prefs.subtitleBox; styleSubtitles() }
            "audio" -> { soundMuted = false; choose(p, C.TRACK_TYPE_AUDIO, value) }
            "ab" -> markAb(p)
            "loop" -> { loop = LoopMode.valueOf(value); p.repeatMode = repeatMode(); updateStopAtEnd() }
            "shuffle" -> toggleShuffle(p)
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
            "play" -> value.toIntOrNull()?.let {
                overlay.hideAll()
                // The row that is playing is only started: seeking would put it back to 0:00.
                if (it == p.currentMediaItemIndex) start(p) else { p.seekToDefaultPosition(it); p.play(); startAgainIfStopped(p) }
            }
        }
        redraw()
        overlay.refreshPage()
    }

    override fun menuState(): MenuState {
        val p = player
        return MenuState(
            kind = kind, skip = prefs.skip(kind), canSeek = owner.canSeekNow(),
            speed = speed, slowSpeed = prefs.slowSpeed, replayBackSec = prefs.replayBackSec,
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
        overlay.setButtons(
            queue.ids.size > 1, ab.state, speed == prefs.slowSpeed,
            p != null && inIntro(p.currentPosition), p != null && breakAt(p.currentPosition) != null,
        )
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
        val asked = itemId
        AlertDialog.Builder(activity)
            .setTitle("Jump to a time")
            .setView(field)
            .setPositiveButton("Jump") { _, _ ->
                val time = TypedTime.parse(field.text.toString())
                // The TV may have slept while this was open.
                when {
                    time == null || player !== p -> overlay.say("That isn't a time")
                    asked != itemId -> overlay.say("The video changed")
                    else -> goTo(p, time)
                }
            }
            .setNegativeButton("Cancel", null)
            .show()
        field.requestFocus()
    }

    private fun changeSkip(change: (SkipSettings) -> SkipSettings) {
        prefs.saveSkip(kind, change(prefs.skip(kind)))
        frameSteps = false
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
        player?.pauseAtEndOfMediaItems =
            PlayerRules.stopsAtEnd(sleep.stopAtEnd, prefs.autoplayNext, loop, kind == PlayKind.MUSIC)
    }

    // ---- speed and sound ----

    private fun changeSpeed(to: Float) {
        // A speed chosen during a replay stays: the replay just isn't one any more.
        endReplay(quietly = true)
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

    /**
     * Night mode for a new player: the audio session is set when it is built, so no callback announces it.
     * Only for sound that is decoded here.
     */
    private fun applyNight() {
        val p = player ?: return
        if (!prefs.night) return
        val mime = selectedFormat(C.TRACK_TYPE_AUDIO)?.sampleMimeType ?: return
        if (PlayerSound.isUntouched(mime) && !decodedSound) return
        if (nightMode.apply(p.audioSessionId, true)) return
        prefs.night = false
        overlay.say("Night mode doesn't work on this device", LONG_MESSAGE_MS)
    }

    /** Opens the player again when Dolby or DTS sound has to be decoded here, or no longer has to be. */
    private fun checkSound() {
        if (soundMuted) {
            if (speed > QUIET_SPEED && !replay.active) player?.let { muteSound(it, false) }
            return
        }
        val format = selectedFormat(C.TRACK_TYPE_AUDIO) ?: return
        val mime = format.sampleMimeType
        if (!PlayerSound.isUntouched(mime)) return
        val needed = PlayerSound.needsDecoding(speed, prefs.night, mime)
        if (needed == decodedSound) return
        // This slow, sound is only a rumble: not worth opening the video again.
        if (needed && speed <= QUIET_SPEED) {
            player?.let { muteSound(it, true) }
            return
        }
        if (needed && (decodingFailed || !PlayerSound.canDecode(format))) {
            overlay.say("This TV can't slow down or even out this kind of sound", LONG_MESSAGE_MS)
            return
        }
        // Opening a file again that can't jump would start it over from 0:00.
        if (!owner.canSeekNow() && (player?.currentPosition ?: 0L) > RESTART_OK_MS) {
            if (needed) overlay.say("The sound of this file can't be slowed down or evened out", LONG_MESSAGE_MS)
            return
        }
        switchDecoding(needed)
    }

    private fun switchDecoding(decoded: Boolean) {
        decodedSound = decoded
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
        // ASS subtitles bring their own size, which would override the chosen one.
        text.setApplyEmbeddedFontSizes(prefs.subtitleSize == SubtitleSize.NORMAL)
        text.setFractionalTextSize(SubtitleView.DEFAULT_TEXT_SIZE_FRACTION * prefs.subtitleSize.scale)
        text.setStyle(
            CaptionStyleCompat(
                prefs.subtitleColour.argb, if (prefs.subtitleBox) 0xCC000000.toInt() else Color.TRANSPARENT, Color.TRANSPARENT,
                CaptionStyleCompat.EDGE_TYPE_OUTLINE, Color.BLACK, null,
            ),
        )
    }

    // ---- remember for this show ----

    /** [pickedSubtitle] is the row just chosen: the player only reports it as selected a moment later. */
    private fun rememberShow(p: ExoPlayer, pickedSubtitle: String? = null) {
        if (!prefs.remember || info.showId.isEmpty()) return
        val off = C.TRACK_TYPE_TEXT in p.trackSelectionParameters.disabledTrackTypes
        val showing = pickedSubtitle?.let { trackAt(p, it) } ?: selectedFormat(C.TRACK_TYPE_TEXT)
        val language = PlayerRules.rememberedSubtitle(off, showing != null, showing?.language, prefs.show(info.showId)?.subtitles)
        prefs.saveShow(info.showId, ShowChoice(speed, language))
    }

    private fun trackAt(p: ExoPlayer, id: String): Format? {
        val (g, t) = id.split(':').mapNotNull { it.toIntOrNull() }.takeIf { it.size == 2 } ?: return null
        val group = p.currentTracks.groups.getOrNull(g) ?: return null
        return if (t in 0 until group.length) group.getTrackFormat(t) else null
    }

    private fun applyShowChoice() {
        val p = player ?: return
        if (!prefs.remember || info.showId.isEmpty() || info.showId == appliedShow) return
        appliedShow = info.showId
        val choice = prefs.show(info.showId) ?: return
        if (choice.speed != speed) changeSpeed(choice.speed)
        p.trackSelectionParameters = p.trackSelectionParameters.buildUpon()
            .setTrackTypeDisabled(C.TRACK_TYPE_TEXT, choice.subtitles == null)
            .setPreferredTextLanguage(choice.subtitles?.takeIf { it != C.LANGUAGE_UNDETERMINED })
            .setSelectUndeterminedTextLanguage(choice.subtitles == C.LANGUAGE_UNDETERMINED)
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
        const val BREAKS_EVERY_MS = 30_000L
        const val SCRUB_TICK_MS = 50L
        /** At this speed and below, Dolby and DTS sound is off instead of slowed. */
        const val QUIET_SPEED = 0.25f
        const val JOG_WAIT_MS = 1_000L
        const val DIAL_TICK_MS = 80L
        /** A jump that takes longer than this no longer holds the dial up. */
        const val DIAL_WAIT_MS = 500L
        const val LONG_MESSAGE_MS = 4_000L
        const val RESTART_OK_MS = 10_000L
    }
}
