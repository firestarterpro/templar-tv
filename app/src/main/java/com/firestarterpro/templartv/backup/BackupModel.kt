package com.firestarterpro.templartv.backup

import com.firestarterpro.templartv.data.favourites.FavouriteShow
import com.firestarterpro.templartv.data.layout.RowLayoutEntry
import com.firestarterpro.templartv.data.profile.ProfileEntity
import com.firestarterpro.templartv.data.settings.ProfileSetting
import com.firestarterpro.templartv.data.shelf.ShelfEntry
import com.firestarterpro.templartv.data.shortcuts.ShortcutBinding

/**
 * Explicit allow-list snapshot of Templar TV layout, shelves, favourites, shortcuts, and flags.
 * Never includes watch history, credentials, keys, or server addresses.
 */
data class TemplarBackup(
    val formatVersion: Int = CURRENT_FORMAT_VERSION,
    val appVersion: String,
    val createdAt: Long,
    val profiles: List<ProfileEntity>,
    val profileSettings: List<ProfileSetting>,
    val shelfEntries: List<ShelfEntry>,
    val favouriteShows: List<FavouriteShow>,
    val rowLayouts: List<RowLayoutEntry>,
    val shortcutBindings: List<ShortcutBinding>,
    val featureFlags: Map<String, Boolean>,
    val appLayoutOrder: List<String>,
    val appLayoutHidden: Set<String>,
    val activeProfileId: String,
    val favouriteApps: Set<String>,
    val themeMode: String,
) {
    companion object {
        const val CURRENT_FORMAT_VERSION = 1
    }
}
