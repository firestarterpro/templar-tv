package com.firestarterpro.templartv.backup

import android.content.Context
import androidx.room.withTransaction
import com.firestarterpro.templartv.FeatureFlags
import com.firestarterpro.templartv.Flag
import com.firestarterpro.templartv.data.TemplarData
import com.firestarterpro.templartv.data.TemplarDatabase
import com.firestarterpro.templartv.data.favourites.FavouritesRepository
import com.firestarterpro.templartv.data.layout.RowLayoutEntry
import com.firestarterpro.templartv.data.profile.ActiveProfileStore
import com.firestarterpro.templartv.data.system.SettingsRepository
import com.firestarterpro.templartv.domain.ThemeMode
import com.firestarterpro.templartv.home.AppLayoutStore
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.withContext
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/**
 * Reads and merges allow-listed layout, shelf, favourite, shortcut, and flag data to/from
 * `context.getExternalFilesDir("backups")`. Never touches watch history or secret preferences.
 */
object BackupStore {

    fun backupDir(context: Context): File? =
        context.getExternalFilesDir("backups")?.apply { mkdirs() }

    fun listBackups(context: Context): List<File> =
        backupDir(context)?.listFiles { f -> f.isFile && f.name.endsWith(".json") }
            ?.sortedByDescending { it.lastModified() }
            ?: emptyList()

    fun uniqueBackupFile(context: Context, suffix: String = "", nowMs: Long = System.currentTimeMillis()): File {
        val dir = backupDir(context) ?: error("Backup folder unavailable")
        val stamp = SimpleDateFormat("yyyyMMdd-HHmmss", Locale.US).format(Date(nowMs))
        val base = "templar-backup-$stamp$suffix"
        var candidate = File(dir, "$base.json")
        var n = 1
        while (candidate.exists()) {
            candidate = File(dir, "$base-$n.json")
            n++
        }
        return candidate
    }

    suspend fun snapshot(
        context: Context,
        db: TemplarDatabase = TemplarData.get(context).database,
        nowMs: Long = System.currentTimeMillis(),
    ): TemplarBackup = withContext(Dispatchers.IO) {
        val profiles = db.profileDao().all()
        val settings = profiles.flatMap { db.profileSettingDao().all(it.id) }
        val shelves = profiles.flatMap { db.shelfDao().changedSince(it.id, 0L) }
        val favourites = profiles.flatMap { db.favouriteShowDao().changedSince(it.id, 0L) }
        val rowLayouts = profiles.flatMap { db.rowLayoutDao().changedSince(it.id, 0L) }
        val shortcuts = profiles.flatMap { db.shortcutDao().changedSince(it.id, 0L) }

        val flagPrefs = context.applicationContext.getSharedPreferences("templar_feature_flags", Context.MODE_PRIVATE)
        val flags = LinkedHashMap<String, Boolean>()
        for (flag in Flag.entries) {
            if (flagPrefs.contains(flag.key)) {
                flags[flag.key] = flagPrefs.getBoolean(flag.key, flag.defaultEnabled)
            }
        }

        val appLayout = AppLayoutStore(context)
        val activeProfileId = TemplarData.get(context).profiles.activeProfileId.value
        val favApps = FavouritesRepository(context).favourites.first()
        val theme = SettingsRepository(context).themeMode.first().name
        val appVersion = runCatching {
            context.packageManager.getPackageInfo(context.packageName, 0).versionName ?: "unknown"
        }.getOrDefault("unknown")

        TemplarBackup(
            formatVersion = TemplarBackup.CURRENT_FORMAT_VERSION,
            appVersion = appVersion,
            createdAt = nowMs,
            profiles = profiles,
            profileSettings = settings,
            shelfEntries = shelves,
            favouriteShows = favourites,
            rowLayouts = rowLayouts,
            shortcutBindings = shortcuts,
            featureFlags = flags,
            appLayoutOrder = appLayout.order,
            appLayoutHidden = appLayout.hidden,
            activeProfileId = activeProfileId,
            favouriteApps = favApps,
            themeMode = theme,
        )
    }

    suspend fun exportToFile(
        context: Context,
        db: TemplarDatabase = TemplarData.get(context).database,
        suffix: String = "",
    ): Result<File> = withContext(Dispatchers.IO) {
        runCatching {
            val snap = snapshot(context, db)
            val json = BackupCodec.encode(snap)
            val file = uniqueBackupFile(context, suffix = suffix)
            file.writeText(json, Charsets.UTF_8)
            file
        }
    }

    suspend fun restoreFromJson(
        context: Context,
        json: String,
        db: TemplarDatabase = TemplarData.get(context).database,
        autoBackupBeforeRestore: Boolean = true,
    ): Result<Unit> = withContext(Dispatchers.IO) {
        runCatching {
            val backup = BackupCodec.decode(json).getOrThrow()
            if (autoBackupBeforeRestore) {
                exportToFile(context, db, suffix = "-before-restore").getOrThrow()
            }

            db.withTransaction {
                val profileDao = db.profileDao()
                for (p in backup.profiles) {
                    val existing = profileDao.get(p.id)
                    if (existing == null) {
                        profileDao.insertIfMissing(p)
                    } else {
                        profileDao.rename(p.id, p.name)
                        profileDao.setArchived(p.id, p.archived)
                    }
                }

                val settingDao = db.profileSettingDao()
                for (s in backup.profileSettings) {
                    settingDao.put(s)
                }

                val shelfDao = db.shelfDao()
                for (e in backup.shelfEntries) {
                    val clean = e.copy(id = 0, watchHistoryId = null)
                    val existing = shelfDao.getBySync(clean.syncId)
                        ?: shelfDao.findByKey(clean.profileId, clean.provider, clean.dedupeKey)
                    if (existing != null) {
                        shelfDao.update(clean.copy(id = existing.id))
                    } else {
                        shelfDao.insert(clean)
                    }
                }

                val favDao = db.favouriteShowDao()
                for (f in backup.favouriteShows) {
                    val clean = f.copy(id = 0)
                    val existing = favDao.getBySync(clean.syncId)
                        ?: favDao.findByKey(clean.profileId, clean.dedupeKey)
                    if (existing != null) {
                        favDao.update(clean.copy(id = existing.id))
                    } else {
                        favDao.insert(clean)
                    }
                }

                val rowDao = db.rowLayoutDao()
                if (backup.rowLayouts.isNotEmpty()) {
                    upsertRows(rowDao, backup.rowLayouts)
                }

                val shortcutDao = db.shortcutDao()
                for (s in backup.shortcutBindings) {
                    val clean = s.copy(id = 0)
                    val existing = shortcutDao.getBySync(clean.syncId)
                        ?: shortcutDao.find(clean.profileId, clean.chord, clean.scope)
                    if (existing != null) {
                        shortcutDao.update(clean.copy(id = existing.id))
                    } else {
                        shortcutDao.insert(clean)
                    }
                }
            }

            // Preferences & DataStore after DB transaction succeeds.
            for (flag in Flag.entries) {
                val value = backup.featureFlags[flag.key]
                if (value != null) {
                    FeatureFlags.set(context, flag, value)
                }
            }
            val appLayout = AppLayoutStore(context)
            appLayout.setOrder(backup.appLayoutOrder)
            appLayout.setHidden(backup.appLayoutHidden)
            ActiveProfileStore(context).set(backup.activeProfileId)
            FavouritesRepository(context).setAll(backup.favouriteApps)
            runCatching { ThemeMode.valueOf(backup.themeMode) }.getOrNull()?.let {
                SettingsRepository(context).setThemeMode(it)
            }
            Unit
        }
    }

    private suspend fun upsertRows(
        rowDao: com.firestarterpro.templartv.data.layout.RowLayoutDao,
        rows: List<RowLayoutEntry>,
    ) {
        for (r in rows) {
            rowDao.put(r)
        }
    }
}
