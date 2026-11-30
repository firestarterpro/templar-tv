package com.firestarterpro.templartv.data.shortcuts

import com.firestarterpro.templartv.Flag
import com.firestarterpro.templartv.data.FlagGate
import kotlinx.coroutines.flow.Flow

/** Key chord bindings per profile. Needs [Flag.KEYBOARD_SHORTCUTS]; GLOBAL bindings also need [Flag.GLOBAL_SHORTCUTS]. */
class ShortcutRepository(
    private val dao: ShortcutDao,
    private val gate: FlagGate = FlagGate.AllOn,
    private val clock: () -> Long = System::currentTimeMillis,
) {
    fun observe(profileId: String): Flow<List<ShortcutBinding>> = dao.observe(profileId)

    /**
     * Binds [chord] to [action], replacing (or reviving) any binding for the same chord and scope.
     * Returns null when the chord is empty, reserved, not allowed in that scope, or a flag is off.
     */
    suspend fun bind(
        profileId: String, chord: String, scope: ShortcutScope, action: ShortcutAction, arg: String = "",
    ): Long? {
        if (!gate.isOn(Flag.KEYBOARD_SHORTCUTS)) return null
        if (scope == ShortcutScope.GLOBAL && !gate.isOn(Flag.GLOBAL_SHORTCUTS)) return null
        if (!Chords.isAllowed(chord, scope)) return null
        val canonical = Chords.canonical(chord) ?: return null
        val now = clock()
        val existing = dao.find(profileId, canonical, scope)
        return if (existing == null) {
            dao.insert(ShortcutBinding(profileId = profileId, chord = canonical, scope = scope, action = action, arg = arg, updatedAt = now))
        } else {
            dao.update(existing.copy(action = action, arg = arg, enabled = true, removedAt = null, updatedAt = now))
            existing.id
        }
    }

    suspend fun setEnabled(id: Long, enabled: Boolean): Boolean {
        if (!gate.isOn(Flag.KEYBOARD_SHORTCUTS)) return false
        dao.setEnabled(id, enabled, clock())
        return true
    }

    /** Unbinds a chord. The row stays so it can be restored by binding the chord again. */
    suspend fun unbind(id: Long): Boolean {
        if (!gate.isOn(Flag.KEYBOARD_SHORTCUTS)) return false
        dao.markRemoved(id, clock())
        return true
    }

    suspend fun changedSince(profileId: String, since: Long): List<ShortcutBinding> = dao.changedSince(profileId, since)

    /** Seeds default in-app shortcuts only when no row exists for that chord (so removed bindings stay removed). */
    suspend fun seedDefaults(profileId: String) {
        val now = clock()
        for ((chord, action) in DEFAULT_IN_APP) {
            if (dao.find(profileId, chord, ShortcutScope.IN_APP) == null) {
                dao.insert(
                    ShortcutBinding(
                        profileId = profileId,
                        chord = chord,
                        scope = ShortcutScope.IN_APP,
                        action = action,
                        updatedAt = now,
                    ),
                )
            }
        }
    }

    companion object {
        val DEFAULT_IN_APP = listOf(
            "F1" to ShortcutAction.SHORTCUT_SHEET,
            "F2" to ShortcutAction.QUICK_MENU,
            "F3" to ShortcutAction.VOICE_SEARCH,
            "F4" to ShortcutAction.OPEN_FAVOURITES,
            "CTRL+ALT+G" to ShortcutAction.GOOGLE_HOME_PANEL,
            "CTRL+DPAD_LEFT" to ShortcutAction.MOVE_TILE_BACK,
            "CTRL+DPAD_RIGHT" to ShortcutAction.MOVE_TILE_FORWARD,
        )
    }
}
