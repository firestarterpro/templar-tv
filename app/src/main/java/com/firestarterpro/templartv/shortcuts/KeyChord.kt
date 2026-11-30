package com.firestarterpro.templartv.shortcuts

import android.view.KeyEvent
import com.firestarterpro.templartv.data.shortcuts.Chords

/** Converts an Android [KeyEvent] keyCode + modifier state to a canonical chord string, or null for bare modifiers. */
object KeyChord {

    private val MODIFIER_KEYCODES = setOf(
        KeyEvent.KEYCODE_CTRL_LEFT,
        KeyEvent.KEYCODE_CTRL_RIGHT,
        KeyEvent.KEYCODE_ALT_LEFT,
        KeyEvent.KEYCODE_ALT_RIGHT,
        KeyEvent.KEYCODE_SHIFT_LEFT,
        KeyEvent.KEYCODE_SHIFT_RIGHT,
        KeyEvent.KEYCODE_META_LEFT,
        KeyEvent.KEYCODE_META_RIGHT,
        KeyEvent.KEYCODE_CAPS_LOCK,
        KeyEvent.KEYCODE_NUM_LOCK,
        KeyEvent.KEYCODE_SCROLL_LOCK,
        KeyEvent.KEYCODE_FUNCTION,
    )

    fun chordFor(keyCode: Int, ctrl: Boolean, alt: Boolean, shift: Boolean, meta: Boolean): String? {
        if (keyCode in MODIFIER_KEYCODES || keyCode == KeyEvent.KEYCODE_UNKNOWN) return null
        val keyName = KeyEvent.keyCodeToString(keyCode).removePrefix("KEYCODE_")
        if (keyName.isBlank()) return null
        val parts = buildList {
            if (ctrl) add("CTRL")
            if (alt) add("ALT")
            if (shift) add("SHIFT")
            if (meta) add("META")
            add(keyName)
        }
        return Chords.canonical(parts.joinToString("+"))
    }
}
