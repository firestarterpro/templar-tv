package com.firestarterpro.templartv.shortcuts

import android.view.KeyEvent
import androidx.room.Room
import androidx.test.core.app.ApplicationProvider
import com.firestarterpro.templartv.data.FlagGate
import com.firestarterpro.templartv.data.ProfileIds
import com.firestarterpro.templartv.data.TemplarDatabase
import com.firestarterpro.templartv.data.profile.ProfileEntity
import com.firestarterpro.templartv.data.shortcuts.Chords
import com.firestarterpro.templartv.data.shortcuts.ShortcutAction
import com.firestarterpro.templartv.data.shortcuts.ShortcutBinding
import com.firestarterpro.templartv.data.shortcuts.ShortcutRepository
import com.firestarterpro.templartv.data.shortcuts.ShortcutScope
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner

@RunWith(RobolectricTestRunner::class)
class ShortcutLogicTest {

    @Test
    fun escapeIsReserved() {
        assertFalse(Chords.isAllowed("ESCAPE", ShortcutScope.IN_APP))
        assertFalse(Chords.isAllowed("CTRL+ESCAPE", ShortcutScope.GLOBAL))
    }

    @Test
    fun keyChordConvertsKeysAndIgnoresBareModifiers() {
        val f4 = KeyEvent.keyCodeToString(KeyEvent.KEYCODE_F4).removePrefix("KEYCODE_")
        val g = KeyEvent.keyCodeToString(KeyEvent.KEYCODE_G).removePrefix("KEYCODE_")
        assertEquals(f4, KeyChord.chordFor(KeyEvent.KEYCODE_F4, ctrl = false, alt = false, shift = false, meta = false))
        assertEquals("CTRL+ALT+$g", KeyChord.chordFor(KeyEvent.KEYCODE_G, ctrl = true, alt = true, shift = false, meta = false))
        assertNull(KeyChord.chordFor(KeyEvent.KEYCODE_CTRL_LEFT, ctrl = true, alt = false, shift = false, meta = false))
    }

    @Test
    fun resolverHonorsScopeEnabledAndTextFieldProtection() {
        val bindings = listOf(
            ShortcutBinding(id = 1, profileId = ProfileIds.DEFAULT, chord = "A", scope = ShortcutScope.IN_APP, action = ShortcutAction.OPEN_FAVOURITES, enabled = true),
            ShortcutBinding(id = 2, profileId = ProfileIds.DEFAULT, chord = "F1", scope = ShortcutScope.IN_APP, action = ShortcutAction.SHORTCUT_SHEET, enabled = true),
            ShortcutBinding(id = 3, profileId = ProfileIds.DEFAULT, chord = "CTRL+ALT+G", scope = ShortcutScope.GLOBAL, action = ShortcutAction.GOOGLE_HOME_PANEL, enabled = true),
            ShortcutBinding(id = 4, profileId = ProfileIds.DEFAULT, chord = "F2", scope = ShortcutScope.IN_APP, action = ShortcutAction.QUICK_MENU, enabled = false),
        )
        assertNotNull(ShortcutResolver.resolve("A", ShortcutScope.IN_APP, bindings, textFieldFocused = false))
        assertNull("Plain letter must not fire when text field is focused", ShortcutResolver.resolve("A", ShortcutScope.IN_APP, bindings, textFieldFocused = true))
        assertNotNull("Function key still fires when text field is focused", ShortcutResolver.resolve("F1", ShortcutScope.IN_APP, bindings, textFieldFocused = true))
        assertNull("Disabled binding must not fire", ShortcutResolver.resolve("F2", ShortcutScope.IN_APP, bindings, textFieldFocused = false))
        assertNotNull("Global binding resolves in GLOBAL scope", ShortcutResolver.resolve("CTRL+ALT+G", ShortcutScope.GLOBAL, bindings, textFieldFocused = false))
        assertNull("Global binding does not resolve in IN_APP scope", ShortcutResolver.resolve("CTRL+ALT+G", ShortcutScope.IN_APP, bindings, textFieldFocused = false))
    }

    @Test
    fun seedDefaultsDoesNotReviveRemovedBinding() = runTest {
        val db = Room.inMemoryDatabaseBuilder(ApplicationProvider.getApplicationContext(), TemplarDatabase::class.java)
            .allowMainThreadQueries()
            .build()
        try {
            db.profileDao().insertIfMissing(ProfileEntity(ProfileIds.DEFAULT, "Default"))
            val repo = ShortcutRepository(db.shortcutDao(), FlagGate.AllOn)
            repo.seedDefaults(ProfileIds.DEFAULT)
            val initial = repo.observe(ProfileIds.DEFAULT).first()
            val f1 = initial.first { it.chord == "F1" }
            repo.unbind(f1.id)
            repo.seedDefaults(ProfileIds.DEFAULT)
            val after = repo.observe(ProfileIds.DEFAULT).first()
            assertNull("Removed F1 must stay removed", after.firstOrNull { it.chord == "F1" })
        } finally {
            db.close()
        }
    }
}
