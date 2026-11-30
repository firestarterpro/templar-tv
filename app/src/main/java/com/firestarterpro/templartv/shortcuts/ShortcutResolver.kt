package com.firestarterpro.templartv.shortcuts

import com.firestarterpro.templartv.data.shortcuts.Chords
import com.firestarterpro.templartv.data.shortcuts.ShortcutBinding
import com.firestarterpro.templartv.data.shortcuts.ShortcutScope

/** Pure resolver for keyboard shortcuts. */
object ShortcutResolver {

    private val FUNCTION_KEY = Regex("F([1-9]|1[0-2])")
    private val PROTECTING_MODS = setOf("CTRL", "ALT", "META")

    fun resolve(
        chord: String,
        scope: ShortcutScope,
        bindings: List<ShortcutBinding>,
        textFieldFocused: Boolean,
    ): ShortcutBinding? {
        val canonical = Chords.canonical(chord) ?: return null
        if (textFieldFocused) {
            val parts = canonical.split('+')
            val key = parts.last()
            val hasProtectingMod = parts.dropLast(1).any { it in PROTECTING_MODS }
            if (!hasProtectingMod && !FUNCTION_KEY.matches(key)) return null
        }
        return bindings.firstOrNull {
            it.enabled && it.removedAt == null && it.scope == scope && Chords.canonical(it.chord) == canonical
        }
    }
}
