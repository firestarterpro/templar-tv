package com.firestarterpro.templartv.backup

import android.content.Context
import androidx.room.Room
import androidx.test.core.app.ApplicationProvider
import com.firestarterpro.templartv.FeatureFlags
import com.firestarterpro.templartv.Flag
import com.firestarterpro.templartv.data.ProfileIds
import com.firestarterpro.templartv.data.ProviderIds
import com.firestarterpro.templartv.data.TemplarDatabase
import com.firestarterpro.templartv.data.favourites.FavouriteShow
import com.firestarterpro.templartv.data.layout.RowKind
import com.firestarterpro.templartv.data.layout.RowLayoutEntry
import com.firestarterpro.templartv.data.profile.ProfileEntity
import com.firestarterpro.templartv.data.settings.ProfileSetting
import com.firestarterpro.templartv.data.shelf.ShelfEntry
import com.firestarterpro.templartv.data.shelf.ShelfSource
import com.firestarterpro.templartv.data.shortcuts.ShortcutAction
import com.firestarterpro.templartv.data.shortcuts.ShortcutBinding
import com.firestarterpro.templartv.data.shortcuts.ShortcutScope
import kotlinx.coroutines.test.runTest
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner

@RunWith(RobolectricTestRunner::class)
class BackupTest {

    private lateinit var context: Context
    private lateinit var db: TemplarDatabase

    @Before
    fun setUp() {
        context = ApplicationProvider.getApplicationContext()
        db = Room.inMemoryDatabaseBuilder(context, TemplarDatabase::class.java)
            .allowMainThreadQueries()
            .build()
    }

    @After
    fun tearDown() {
        db.close()
    }

    @Test
    fun roundTripAndRemovedRowsPreserved() = runTest {
        db.profileDao().insertIfMissing(ProfileEntity(ProfileIds.DEFAULT, "Default", sortOrder = 0, createdAt = 1L))
        db.profileSettingDao().put(ProfileSetting(ProfileIds.DEFAULT, "home_view", "spotlight"))
        db.shelfDao().insert(
            ShelfEntry(
                syncId = "shelf-1",
                profileId = ProfileIds.DEFAULT,
                provider = ProviderIds.PEACOCK,
                dedupeKey = "skyline_drift",
                title = "Skyline Drift",
                source = ShelfSource.MANUAL,
                removedAt = 999L,
            ),
        )
        db.favouriteShowDao().insert(
            FavouriteShow(
                syncId = "fav-1",
                profileId = ProfileIds.DEFAULT,
                dedupeKey = "harbor_lights",
                title = "Harbor Lights",
            ),
        )
        db.rowLayoutDao().put(
            RowLayoutEntry(
                profileId = ProfileIds.DEFAULT,
                rowId = "row_peacock",
                kind = RowKind.PROVIDER_SHELF,
                provider = ProviderIds.PEACOCK,
                position = 3,
            ),
        )
        db.shortcutDao().insert(
            ShortcutBinding(
                syncId = "sc-1",
                profileId = ProfileIds.DEFAULT,
                chord = "F1",
                scope = ShortcutScope.IN_APP,
                action = ShortcutAction.QUICK_MENU,
            ),
        )
        FeatureFlags.set(context, Flag.LAYOUT_BACKUP, false)

        val snap = BackupStore.snapshot(context, db, nowMs = 12345L)
        val json = BackupCodec.encode(snap)

        // Mutate DB and flags, then restore.
        db.profileSettingDao().put(ProfileSetting(ProfileIds.DEFAULT, "home_view", "rows"))
        db.shelfDao().insert(
            ShelfEntry(
                syncId = "shelf-extra",
                profileId = ProfileIds.DEFAULT,
                provider = ProviderIds.PEACOCK,
                dedupeKey = "extra_show",
                title = "Extra Show",
                source = ShelfSource.MANUAL,
            ),
        )
        FeatureFlags.set(context, Flag.LAYOUT_BACKUP, true)

        val res = BackupStore.restoreFromJson(context, json, db, autoBackupBeforeRestore = false)
        assertTrue(res.isSuccess)

        assertEquals("spotlight", db.profileSettingDao().get(ProfileIds.DEFAULT, "home_view"))
        assertEquals(999L, db.shelfDao().getBySync("shelf-1")?.removedAt)
        assertNull(db.shelfDao().getBySync("shelf-1")?.watchHistoryId)
        assertNotNull("TV-only row must stay", db.shelfDao().getBySync("shelf-extra"))
        assertFalse(FeatureFlags.isEnabled(context, Flag.LAYOUT_BACKUP))
    }

    @Test
    fun malformedJsonAndNewerVersionRejectedWithoutChanges() = runTest {
        db.profileDao().insertIfMissing(ProfileEntity(ProfileIds.DEFAULT, "Default"))
        db.profileSettingDao().put(ProfileSetting(ProfileIds.DEFAULT, "home_view", "columns"))

        val bad = BackupStore.restoreFromJson(context, "{not-valid-json", db, autoBackupBeforeRestore = false)
        assertTrue(bad.isFailure)
        assertEquals("columns", db.profileSettingDao().get(ProfileIds.DEFAULT, "home_view"))

        val futureJson = BackupCodec.encode(BackupStore.snapshot(context, db, nowMs = 1L))
            .replace("\"formatVersion\": 1", "\"formatVersion\": 99")
        val future = BackupStore.restoreFromJson(context, futureJson, db, autoBackupBeforeRestore = false)
        assertTrue(future.isFailure)
        assertEquals("columns", db.profileSettingDao().get(ProfileIds.DEFAULT, "home_view"))
    }

    @Test
    fun secretPrefsNeverAppearInBackupOutput() = runTest {
        context.getSharedPreferences("templar_jellyfin", Context.MODE_PRIVATE).edit()
            .putString("key", "SECRET_JF_KEY_12345").putString("url", "http://192.168.99.99:8096").apply()
        context.getSharedPreferences("templar_tmdb", Context.MODE_PRIVATE).edit()
            .putString("token", "SECRET_TMDB_TOKEN_67890").apply()
        context.getSharedPreferences("templar_companion", Context.MODE_PRIVATE).edit()
            .putString("pairing_hash", "SECRET_PAIR_HASH_ABCDE").apply()

        val json = BackupCodec.encode(BackupStore.snapshot(context, db, nowMs = 1L))
        assertFalse(json.contains("SECRET_JF_KEY_12345"))
        assertFalse(json.contains("192.168.99.99"))
        assertFalse(json.contains("SECRET_TMDB_TOKEN_67890"))
        assertFalse(json.contains("SECRET_PAIR_HASH_ABCDE"))
    }
}
