package com.firestarterpro.templartv.player

import android.annotation.SuppressLint
import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Typeface
import android.graphics.drawable.ColorDrawable
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.StateListDrawable
import android.os.Handler
import android.os.Looper
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.view.ViewGroup.LayoutParams.MATCH_PARENT
import android.view.ViewGroup.LayoutParams.WRAP_CONTENT
import android.widget.BaseAdapter
import android.widget.FrameLayout
import android.widget.ImageButton
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ListView
import android.widget.TextView
import com.firestarterpro.templartv.R
import com.firestarterpro.templartv.jellyfin.ResumeQuestion

enum class PlayerButton { SKIP_BREAK, SKIP_INTRO, PREVIOUS, BACK, PLAY, FORWARD, NEXT, REPLAY, AB, SLOW, QUEUE, SETTINGS }

/**
 * Everything drawn over the picture: title, time bar, buttons, the side panel and short messages.
 * It decides nothing about playback; it tells [host] what was pressed.
 */
@SuppressLint("ViewConstructor")
class PlayerOverlay(context: Context, private val host: Host) : FrameLayout(context) {

    interface Host {
        fun onButton(button: PlayerButton)
        fun onRow(id: String)
        fun menuState(): MenuState
    }

    private val clock = Handler(Looper.getMainLooper())

    private val title = text(22f, bold = true)
    private val position = text(18f)
    private val duration = text(18f)
    private val bar = TimeBar(context)
    private val buttonRow = LinearLayout(context).apply { gravity = Gravity.CENTER_VERTICAL }
    private val buttons = LinkedHashMap<PlayerButton, View>()
    private val bottom = LinearLayout(context)
    private val bubble = text(26f, bold = true)
    private val stats = text(15f)
    private val panel = LinearLayout(context)
    private val panelTitle = text(20f, bold = true)
    private val list = ListView(context)
    private var rows: List<MenuRow> = emptyList()
    private var openedFrom: PlayerButton? = null
    private var playing = false

    /** The panel page on screen, or null when the panel is closed. */
    var page: String? = null
        private set

    val layer: Layer
        get() = when {
            page != null -> Layer.PANEL
            bottom.visibility == VISIBLE && buttonRow.visibility == VISIBLE -> Layer.CONTROLS
            else -> Layer.HIDDEN
        }

    private val hideBottom = Runnable { hideControls() }
    private val hideBubble = Runnable { bubble.visibility = GONE }

    private val adapter = object : BaseAdapter() {
        override fun getCount() = rows.size
        override fun getItem(index: Int) = rows[index]
        override fun getItemId(index: Int) = index.toLong()
        override fun getView(index: Int, old: View?, parent: ViewGroup): View {
            val row = rows[index]
            val line = old as? LinearLayout ?: LinearLayout(context).apply {
                gravity = Gravity.CENTER_VERTICAL
                minimumHeight = dp(50)
                setPadding(dp(14), dp(8), dp(14), dp(8))
                addView(text(18f), LinearLayout.LayoutParams(0, WRAP_CONTENT, 1f))
                addView(text(16f).apply { alpha = 0.8f; setPadding(dp(12), 0, 0, 0) })
            }
            (line.getChildAt(0) as TextView).text = if (row.checked) "✓  ${row.label}" else row.label
            (line.getChildAt(1) as TextView).text = if (row.opens != null) "${row.value}  ›" else row.value
            return line
        }
    }

    init {
        buildBottom()
        buildPanel()
        bubble.background = rounded(0xCC000000.toInt(), 28)
        bubble.setPadding(dp(28), dp(14), dp(28), dp(14))
        bubble.gravity = Gravity.CENTER
        bubble.visibility = GONE
        addView(bubble, LayoutParams(WRAP_CONTENT, WRAP_CONTENT, Gravity.CENTER))
        stats.background = rounded(0xB3000000.toInt(), 8)
        stats.setPadding(dp(14), dp(10), dp(14), dp(10))
        stats.visibility = GONE
        addView(stats, LayoutParams(WRAP_CONTENT, WRAP_CONTENT, Gravity.TOP or Gravity.START).apply { setMargins(dp(40), dp(28), 0, 0) })
    }

    // ---- what the player tells the overlay ----

    fun setTitle(text: String) { title.text = text }

    fun setPlaying(isPlaying: Boolean) {
        playing = isPlaying
        (buttons[PlayerButton.PLAY] as ImageButton).apply {
            setImageResource(if (isPlaying) R.drawable.ic_player_pause else R.drawable.ic_player_play)
            contentDescription = if (isPlaying) "Pause" else "Play"
        }
        if (layer == Layer.CONTROLS) restartHiding()
    }

    fun setSkipLabels(settings: SkipSettings, frame: Boolean = false) {
        (buttons[PlayerButton.BACK] as TextView).text = if (frame) "−1 f" else "−${settings.backSec} s"
        (buttons[PlayerButton.FORWARD] as TextView).text = if (frame) "+1 f" else "+${settings.forwardSec} s"
    }

    fun setButtons(hasQueue: Boolean, ab: AbState, slow: Boolean, skipIntro: Boolean, skipBreak: Boolean = false) {
        for (b in listOf(PlayerButton.PREVIOUS, PlayerButton.NEXT, PlayerButton.QUEUE)) buttons.getValue(b).visibility = if (hasQueue) VISIBLE else GONE
        (buttons[PlayerButton.AB] as TextView).text = when (ab) { AbState.OFF -> "A-B"; AbState.A_SET -> "A set"; AbState.ON -> "A-B on" }
        (buttons[PlayerButton.SLOW] as TextView).text = if (slow) "Slow on" else "Slow"
        // The row has no room for both.
        buttons.getValue(PlayerButton.REPLAY).visibility = if (skipIntro || skipBreak) GONE else VISIBLE
        offer(PlayerButton.SKIP_INTRO, skipIntro)
        offer(PlayerButton.SKIP_BREAK, skipBreak)
    }

    private fun offer(id: PlayerButton, show: Boolean) {
        val button = buttons.getValue(id)
        val hadFocus = button.hasFocus()
        button.visibility = if (show) VISIBLE else GONE
        if (!show && hadFocus) buttons.getValue(PlayerButton.PLAY).requestFocus()
    }

    /** Whether the controls are up with [id] picked. */
    fun isChosen(id: PlayerButton) = layer == Layer.CONTROLS && buttons.getValue(id).hasFocus()

    /** [durationMs] is 0 while the length isn't known. */
    fun setTime(positionMs: Long, durationMs: Long, bufferedMs: Long) {
        if (bottom.visibility != VISIBLE) return
        position.text = ResumeQuestion.clock(positionMs)
        duration.text = if (durationMs > 0) ResumeQuestion.clock(durationMs) else "--:--"
        bar.set(positionMs, durationMs, bufferedMs)
    }

    fun setMarks(chapters: List<Marker>, ab: AbRepeat) {
        bar.marks = chapters.map { it.startMs }.filter { it > 0 }
        bar.ab = when (ab.state) { AbState.OFF -> emptyList(); AbState.A_SET -> listOf(ab.aMs); AbState.ON -> listOf(ab.aMs, ab.bMs) }
        bar.invalidate()
    }

    fun setStats(text: String?) {
        stats.visibility = if (text == null) GONE else VISIBLE
        if (text != null) stats.text = text
    }

    /** A short message in the middle of the picture. */
    fun say(text: String, forMs: Long = 1_200L) {
        bubble.text = text
        bubble.visibility = VISIBLE
        clock.removeCallbacks(hideBubble)
        clock.postDelayed(hideBubble, forMs)
    }

    // ---- layers ----

    /** The time bar for a moment, without buttons, so the remote keeps skipping. */
    fun peek() {
        if (layer != Layer.HIDDEN) return
        buttonRow.visibility = GONE
        bottom.visibility = VISIBLE
        clock.removeCallbacks(hideBottom)
        clock.postDelayed(hideBottom, PEEK_MS)
    }

    fun showControls(focus: PlayerButton = PlayerButton.PLAY) {
        closePanel()
        bottom.visibility = VISIBLE
        buttonRow.visibility = VISIBLE
        val target = buttons.getValue(focus).takeIf { it.visibility == VISIBLE } ?: buttons.getValue(PlayerButton.PLAY)
        target.requestFocus()
        restartHiding()
    }

    /** Any button press while the controls are up keeps them up. */
    fun keepAwake() { if (layer == Layer.CONTROLS) restartHiding() }

    fun openPage(id: String, from: PlayerButton? = openedFrom.takeIf { page != null }) {
        val back = page
        openedFrom = from
        page = id
        clock.removeCallbacks(hideBottom)
        bottom.visibility = GONE
        panel.visibility = VISIBLE
        fill()
        val start = rows.indexOfFirst { it.opens != null && it.opens == back }.takeIf { it >= 0 } ?: rows.indexOfFirst { it.checked }
        list.setSelection(start.coerceAtLeast(0))
        list.requestFocus()
    }

    /** Draws the open page again after a setting changed, on the same row. */
    fun refreshPage() {
        if (page == null) return
        val at = list.selectedItemPosition
        fill()
        if (rows.isEmpty()) hideLayer() else list.setSelection(at.coerceIn(0, rows.size - 1))
    }

    /** One step back: to the page above, then the buttons (or straight to the picture), then nothing. */
    fun hideLayer() {
        val open = page
        if (open == null) return hideControls()
        val up = PlayerMenu.parent(open)
        val from = openedFrom
        when {
            up != null -> openPage(up)
            from != null -> showControls(from)
            else -> hideControls()
        }
    }

    fun hideAll() {
        hideControls()
        bubble.visibility = GONE
    }

    fun press(row: MenuRow) {
        if (row.opens != null) openPage(row.opens) else host.onRow(row.id)
    }

    override fun onDetachedFromWindow() {
        super.onDetachedFromWindow()
        clock.removeCallbacksAndMessages(null)
    }

    private fun hideControls() {
        closePanel()
        clock.removeCallbacks(hideBottom)
        bottom.visibility = GONE
        buttonRow.visibility = GONE
    }

    private fun closePanel() {
        page = null
        openedFrom = null
        panel.visibility = GONE
    }

    /** The controls stay while paused, and go away by themselves while playing. */
    private fun restartHiding() {
        clock.removeCallbacks(hideBottom)
        if (playing) clock.postDelayed(hideBottom, CONTROLS_MS)
    }

    private fun fill() {
        val state = host.menuState()
        val id = page ?: return
        panelTitle.text = PlayerMenu.title(id, state)
        rows = PlayerMenu.page(id, state)
        adapter.notifyDataSetChanged()
    }

    // ---- drawing ----

    private fun buildBottom() {
        bottom.orientation = LinearLayout.VERTICAL
        bottom.setPadding(dp(48), dp(60), dp(48), dp(30))
        bottom.background = GradientDrawable(GradientDrawable.Orientation.BOTTOM_TOP, intArrayOf(0xE6000000.toInt(), Color.TRANSPARENT))
        bottom.visibility = GONE
        title.maxLines = 1
        bottom.addView(title)
        val time = LinearLayout(context).apply { gravity = Gravity.CENTER_VERTICAL }
        time.addView(position)
        time.addView(bar, LinearLayout.LayoutParams(0, dp(24), 1f).apply { setMargins(dp(16), 0, dp(16), 0) })
        time.addView(duration)
        bottom.addView(time, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT).apply { topMargin = dp(8) })
        fun add(id: PlayerButton, view: View) {
            view.isFocusable = true
            view.background = buttonBackground()
            view.setOnClickListener { host.onButton(id) }
            buttons[id] = view
            buttonRow.addView(view, LinearLayout.LayoutParams(WRAP_CONTENT, dp(48)).apply { marginEnd = dp(8) })
        }
        fun words(text: String) = text(17f).apply {
            this.text = text
            gravity = Gravity.CENTER
            minWidth = dp(60)
            setPadding(dp(12), 0, dp(12), 0)
        }
        fun icon(drawable: Int, name: String) = ImageButton(context).apply {
            setImageResource(drawable)
            contentDescription = name
            scaleType = ImageView.ScaleType.FIT_CENTER
            setPadding(dp(18), dp(9), dp(18), dp(9))
        }
        add(PlayerButton.SKIP_BREAK, words("Skip commercials").apply { visibility = GONE })
        add(PlayerButton.SKIP_INTRO, words("Skip intro").apply { visibility = GONE })
        add(PlayerButton.PREVIOUS, icon(R.drawable.ic_player_previous, "Previous"))
        add(PlayerButton.BACK, words("−10 s"))
        add(PlayerButton.PLAY, icon(R.drawable.ic_player_play, "Play"))
        add(PlayerButton.FORWARD, words("+10 s"))
        add(PlayerButton.NEXT, icon(R.drawable.ic_player_next, "Next"))
        add(PlayerButton.REPLAY, words("Replay"))
        add(PlayerButton.AB, words("A-B"))
        add(PlayerButton.SLOW, words("Slow"))
        add(PlayerButton.QUEUE, words("Queue"))
        add(PlayerButton.SETTINGS, icon(R.drawable.ic_settings, "Settings"))
        buttonRow.visibility = GONE
        bottom.addView(buttonRow, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT).apply { topMargin = dp(12) })
        addView(bottom, LayoutParams(MATCH_PARENT, WRAP_CONTENT, Gravity.BOTTOM))
    }

    private fun buildPanel() {
        panel.orientation = LinearLayout.VERTICAL
        panel.setBackgroundColor(0xF0141824.toInt())
        panel.setPadding(dp(20), dp(28), dp(20), dp(20))
        panel.visibility = GONE
        panelTitle.setPadding(dp(14), 0, dp(14), dp(14))
        panel.addView(panelTitle)
        list.adapter = adapter
        list.divider = null
        list.isVerticalScrollBarEnabled = false
        list.selector = StateListDrawable().apply {
            addState(intArrayOf(android.R.attr.state_focused), rounded(ACCENT, 10))
            addState(intArrayOf(), ColorDrawable(Color.TRANSPARENT))
        }
        list.setOnItemClickListener { _, _, index, _ -> rows.getOrNull(index)?.let(::press) }
        panel.addView(list, LinearLayout.LayoutParams(MATCH_PARENT, 0, 1f))
        addView(panel, LayoutParams(dp(420), MATCH_PARENT, Gravity.END))
    }

    private fun buttonBackground() = StateListDrawable().apply {
        addState(intArrayOf(android.R.attr.state_focused), rounded(ACCENT, 24))
        addState(intArrayOf(), rounded(0x33FFFFFF, 24))
    }

    private fun rounded(color: Int, radius: Int) = GradientDrawable().apply { setColor(color); cornerRadius = dp(radius).toFloat() }

    private fun text(size: Float, bold: Boolean = false) = TextView(context).apply {
        textSize = size
        setTextColor(Color.WHITE)
        if (bold) typeface = Typeface.DEFAULT_BOLD
    }

    private fun dp(value: Int): Int = (value * resources.displayMetrics.density).toInt()

    private companion object {
        const val CONTROLS_MS = 5_000L
        const val PEEK_MS = 2_000L
        /** Darker than the launcher's accent, so white text on it stays readable. */
        const val ACCENT = 0xFF2F62D9.toInt()
    }
}

/** Played, buffered, chapter starts (dark gaps) and the A-B marks (yellow). */
private class TimeBar(context: Context) : View(context) {
    private var position = 0L
    private var duration = 0L
    private var buffered = 0L
    var marks: List<Long> = emptyList()
    var ab: List<Long> = emptyList()
    private val paint = Paint(Paint.ANTI_ALIAS_FLAG)
    private val density = resources.displayMetrics.density

    fun set(positionMs: Long, durationMs: Long, bufferedMs: Long) {
        position = positionMs
        duration = durationMs
        buffered = bufferedMs
        invalidate()
    }

    override fun onDraw(canvas: Canvas) {
        val middle = height / 2f
        val half = 3 * density
        fun x(ms: Long) = if (duration <= 0) 0f else (ms.toFloat() / duration).coerceIn(0f, 1f) * width
        fun line(to: Float, color: Int) {
            paint.color = color
            canvas.drawRoundRect(0f, middle - half, to, middle + half, half, half, paint)
        }
        line(width.toFloat(), 0x55FFFFFF)
        line(x(buffered), 0x66FFFFFF)
        line(x(position), 0xFF6E9BFF.toInt())
        paint.color = 0xFF10131C.toInt()
        for (mark in marks) canvas.drawRect(x(mark) - density, middle - half, x(mark) + density, middle + half, paint)
        paint.color = 0xFFFFE45C.toInt()
        for (mark in ab) canvas.drawRect(x(mark) - 1.5f * density, middle - 9 * density, x(mark) + 1.5f * density, middle + 9 * density, paint)
        paint.color = Color.WHITE
        canvas.drawCircle(x(position).coerceIn(8 * density, (width - 8 * density).coerceAtLeast(8 * density)), middle, 8 * density, paint)
    }
}
