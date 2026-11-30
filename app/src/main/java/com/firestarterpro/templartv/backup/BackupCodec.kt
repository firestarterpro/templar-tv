package com.firestarterpro.templartv.backup

import com.firestarterpro.templartv.data.favourites.FavouriteShow
import com.firestarterpro.templartv.data.layout.RowKind
import com.firestarterpro.templartv.data.layout.RowLayoutEntry
import com.firestarterpro.templartv.data.layout.TileSize
import com.firestarterpro.templartv.data.profile.ProfileEntity
import com.firestarterpro.templartv.data.settings.ProfileSetting
import com.firestarterpro.templartv.data.shelf.ProgressKind
import com.firestarterpro.templartv.data.shelf.ShelfEntry
import com.firestarterpro.templartv.data.shelf.ShelfSource
import com.firestarterpro.templartv.data.shortcuts.ShortcutAction
import com.firestarterpro.templartv.data.shortcuts.ShortcutBinding
import com.firestarterpro.templartv.data.shortcuts.ShortcutScope
import org.json.JSONArray
import org.json.JSONObject

/** Encodes and decodes [TemplarBackup] as versioned JSON. */
object BackupCodec {

    fun encode(backup: TemplarBackup): String {
        val root = JSONObject()
        root.put("formatVersion", backup.formatVersion)
        root.put("appVersion", backup.appVersion)
        root.put("createdAt", backup.createdAt)
        root.put("profiles", JSONArray().apply { backup.profiles.forEach { put(encodeProfile(it)) } })
        root.put("profileSettings", JSONArray().apply { backup.profileSettings.forEach { put(encodeSetting(it)) } })
        root.put("shelfEntries", JSONArray().apply { backup.shelfEntries.forEach { put(encodeShelf(it)) } })
        root.put("favouriteShows", JSONArray().apply { backup.favouriteShows.forEach { put(encodeFavourite(it)) } })
        root.put("rowLayouts", JSONArray().apply { backup.rowLayouts.forEach { put(encodeRowLayout(it)) } })
        root.put("shortcutBindings", JSONArray().apply { backup.shortcutBindings.forEach { put(encodeShortcut(it)) } })
        root.put("featureFlags", JSONObject().apply { backup.featureFlags.forEach { (k, v) -> put(k, v) } })
        root.put("appLayoutOrder", JSONArray().apply { backup.appLayoutOrder.forEach { put(it) } })
        root.put("appLayoutHidden", JSONArray().apply { backup.appLayoutHidden.forEach { put(it) } })
        root.put("activeProfileId", backup.activeProfileId)
        root.put("favouriteApps", JSONArray().apply { backup.favouriteApps.forEach { put(it) } })
        root.put("themeMode", backup.themeMode)
        return root.toString(2)
    }

    fun decode(json: String): Result<TemplarBackup> = runCatching {
        val root = JSONObject(json)
        val version = root.reqInt("formatVersion")
        if (version > TemplarBackup.CURRENT_FORMAT_VERSION) {
            error("Backup format version $version is newer than this app supports (${TemplarBackup.CURRENT_FORMAT_VERSION}).")
        }
        if (version < 1) error("Invalid backup format version: $version")

        val appVersion = root.reqString("appVersion")
        val createdAt = root.reqLong("createdAt")
        val profiles = root.reqArray("profiles").mapObjects { decodeProfile(it) }
        val settings = root.reqArray("profileSettings").mapObjects { decodeSetting(it) }
        val shelves = root.reqArray("shelfEntries").mapObjects { decodeShelf(it) }
        val favourites = root.reqArray("favouriteShows").mapObjects { decodeFavourite(it) }
        val rowLayouts = root.reqArray("rowLayouts").mapObjects { decodeRowLayout(it) }
        val shortcuts = root.reqArray("shortcutBindings").mapObjects { decodeShortcut(it) }

        val flagsObj = root.reqObject("featureFlags")
        val flags = LinkedHashMap<String, Boolean>()
        val flagKeys = flagsObj.keys()
        while (flagKeys.hasNext()) {
            val k = flagKeys.next()
            flags[k] = flagsObj.reqBoolean(k)
        }

        val appOrder = root.reqArray("appLayoutOrder").mapStrings()
        val appHidden = root.reqArray("appLayoutHidden").mapStrings().toSet()
        val activeProfileId = root.reqString("activeProfileId")
        val favouriteApps = root.reqArray("favouriteApps").mapStrings().toSet()
        val themeMode = root.reqString("themeMode")

        TemplarBackup(
            formatVersion = version,
            appVersion = appVersion,
            createdAt = createdAt,
            profiles = profiles,
            profileSettings = settings,
            shelfEntries = shelves,
            favouriteShows = favourites,
            rowLayouts = rowLayouts,
            shortcutBindings = shortcuts,
            featureFlags = flags,
            appLayoutOrder = appOrder,
            appLayoutHidden = appHidden,
            activeProfileId = activeProfileId,
            favouriteApps = favouriteApps,
            themeMode = themeMode,
        )
    }

    private fun encodeProfile(p: ProfileEntity) = JSONObject().apply {
        put("id", p.id)
        put("name", p.name)
        put("sortOrder", p.sortOrder)
        put("archived", p.archived)
        put("createdAt", p.createdAt)
    }

    private fun decodeProfile(o: JSONObject) = ProfileEntity(
        id = o.reqString("id"),
        name = o.reqString("name"),
        sortOrder = o.optInt("sortOrder", 0),
        archived = o.optBoolean("archived", false),
        createdAt = o.optLong("createdAt", 0L),
    )

    private fun encodeSetting(s: ProfileSetting) = JSONObject().apply {
        put("profileId", s.profileId)
        put("key", s.key)
        put("value", s.value)
    }

    private fun decodeSetting(o: JSONObject) = ProfileSetting(
        profileId = o.reqString("profileId"),
        key = o.reqString("key"),
        value = o.reqString("value"),
    )

    private fun encodeShelf(e: ShelfEntry) = JSONObject().apply {
        put("syncId", e.syncId)
        put("profileId", e.profileId)
        put("provider", e.provider)
        put("dedupeKey", e.dedupeKey)
        put("title", e.title)
        put("seriesTitle", e.seriesTitle)
        put("contentType", e.contentType)
        put("seasonNumber", e.seasonNumber)
        put("episodeNumber", e.episodeNumber)
        put("episodeTitle", e.episodeTitle)
        put("providerContentId", e.providerContentId)
        put("deepLink", e.deepLink)
        put("packageName", e.packageName)
        put("tmdbId", e.tmdbId)
        put("imdbId", e.imdbId)
        put("artworkRef", e.artworkRef)
        put("progressMs", e.progressMs)
        put("runtimeMs", e.runtimeMs)
        put("progressKind", e.progressKind.name)
        put("source", e.source.name)
        put("position", e.position)
        put("pinned", e.pinned)
        put("hidden", e.hidden)
        put("watched", e.watched)
        put("userConfirmed", e.userConfirmed)
        put("addedAt", e.addedAt)
        put("updatedAt", e.updatedAt)
        put("removedAt", e.removedAt ?: JSONObject.NULL)
    }

    private fun decodeShelf(o: JSONObject) = ShelfEntry(
        id = 0,
        syncId = o.reqString("syncId"),
        profileId = o.reqString("profileId"),
        provider = o.reqString("provider"),
        dedupeKey = o.reqString("dedupeKey"),
        title = o.reqString("title"),
        seriesTitle = o.optString("seriesTitle", ""),
        contentType = o.optString("contentType", ""),
        seasonNumber = o.optInt("seasonNumber", 0),
        episodeNumber = o.optInt("episodeNumber", 0),
        episodeTitle = o.optString("episodeTitle", ""),
        providerContentId = o.optString("providerContentId", ""),
        deepLink = o.optString("deepLink", ""),
        packageName = o.optString("packageName", ""),
        tmdbId = o.optLong("tmdbId", 0L),
        imdbId = o.optString("imdbId", ""),
        artworkRef = o.optString("artworkRef", ""),
        progressMs = o.optLong("progressMs", 0L),
        runtimeMs = o.optLong("runtimeMs", 0L),
        progressKind = ProgressKind.valueOf(o.reqString("progressKind")),
        source = ShelfSource.valueOf(o.reqString("source")),
        watchHistoryId = null,
        position = o.optInt("position", 0),
        pinned = o.optBoolean("pinned", false),
        hidden = o.optBoolean("hidden", false),
        watched = o.optBoolean("watched", false),
        userConfirmed = o.optBoolean("userConfirmed", false),
        addedAt = o.optLong("addedAt", 0L),
        updatedAt = o.optLong("updatedAt", 0L),
        removedAt = o.optNullableLong("removedAt"),
    )

    private fun encodeFavourite(f: FavouriteShow) = JSONObject().apply {
        put("syncId", f.syncId)
        put("profileId", f.profileId)
        put("dedupeKey", f.dedupeKey)
        put("title", f.title)
        put("tmdbId", f.tmdbId)
        put("imdbId", f.imdbId)
        put("tvdbId", f.tvdbId)
        put("preferredProvider", f.preferredProvider)
        put("artworkRef", f.artworkRef)
        put("position", f.position)
        put("addedAt", f.addedAt)
        put("updatedAt", f.updatedAt)
        put("removedAt", f.removedAt ?: JSONObject.NULL)
    }

    private fun decodeFavourite(o: JSONObject) = FavouriteShow(
        id = 0,
        syncId = o.reqString("syncId"),
        profileId = o.reqString("profileId"),
        dedupeKey = o.reqString("dedupeKey"),
        title = o.reqString("title"),
        tmdbId = o.optLong("tmdbId", 0L),
        imdbId = o.optString("imdbId", ""),
        tvdbId = o.optString("tvdbId", ""),
        preferredProvider = o.optString("preferredProvider", ""),
        artworkRef = o.optString("artworkRef", ""),
        position = o.optInt("position", 0),
        addedAt = o.optLong("addedAt", 0L),
        updatedAt = o.optLong("updatedAt", 0L),
        removedAt = o.optNullableLong("removedAt"),
    )

    private fun encodeRowLayout(r: RowLayoutEntry) = JSONObject().apply {
        put("profileId", r.profileId)
        put("rowId", r.rowId)
        put("kind", r.kind.name)
        put("provider", r.provider)
        put("titleOverride", r.titleOverride)
        put("position", r.position)
        put("visible", r.visible)
        put("tileSize", r.tileSize.name)
        put("optionsJson", r.optionsJson)
        put("updatedAt", r.updatedAt)
    }

    private fun decodeRowLayout(o: JSONObject) = RowLayoutEntry(
        profileId = o.reqString("profileId"),
        rowId = o.reqString("rowId"),
        kind = RowKind.valueOf(o.reqString("kind")),
        provider = o.optString("provider", ""),
        titleOverride = o.optString("titleOverride", ""),
        position = o.optInt("position", 0),
        visible = o.optBoolean("visible", true),
        tileSize = TileSize.valueOf(o.reqString("tileSize")),
        optionsJson = o.optString("optionsJson", ""),
        updatedAt = o.optLong("updatedAt", 0L),
    )

    private fun encodeShortcut(s: ShortcutBinding) = JSONObject().apply {
        put("syncId", s.syncId)
        put("profileId", s.profileId)
        put("chord", s.chord)
        put("scope", s.scope.name)
        put("action", s.action.name)
        put("arg", s.arg)
        put("enabled", s.enabled)
        put("updatedAt", s.updatedAt)
        put("removedAt", s.removedAt ?: JSONObject.NULL)
    }

    private fun decodeShortcut(o: JSONObject) = ShortcutBinding(
        id = 0,
        syncId = o.reqString("syncId"),
        profileId = o.reqString("profileId"),
        chord = o.reqString("chord"),
        scope = ShortcutScope.valueOf(o.reqString("scope")),
        action = ShortcutAction.valueOf(o.reqString("action")),
        arg = o.optString("arg", ""),
        enabled = o.optBoolean("enabled", true),
        updatedAt = o.optLong("updatedAt", 0L),
        removedAt = o.optNullableLong("removedAt"),
    )

    private fun JSONObject.reqString(key: String): String {
        if (!has(key) || isNull(key)) error("Missing required field: $key")
        val v = get(key)
        if (v !is String) error("Field $key must be a string")
        return v
    }

    private fun JSONObject.reqInt(key: String): Int {
        if (!has(key) || isNull(key)) error("Missing required field: $key")
        val v = get(key)
        if (v !is Number) error("Field $key must be an integer")
        return v.toInt()
    }

    private fun JSONObject.reqLong(key: String): Long {
        if (!has(key) || isNull(key)) error("Missing required field: $key")
        val v = get(key)
        if (v !is Number) error("Field $key must be a number")
        return v.toLong()
    }

    private fun JSONObject.reqBoolean(key: String): Boolean {
        if (!has(key) || isNull(key)) error("Missing required field: $key")
        val v = get(key)
        if (v !is Boolean) error("Field $key must be a boolean")
        return v
    }

    private fun JSONObject.reqArray(key: String): JSONArray {
        if (!has(key) || isNull(key)) error("Missing required field: $key")
        return getJSONArray(key)
    }

    private fun JSONObject.reqObject(key: String): JSONObject {
        if (!has(key) || isNull(key)) error("Missing required field: $key")
        return getJSONObject(key)
    }

    private fun JSONObject.optNullableLong(key: String): Long? =
        if (!has(key) || isNull(key)) null else getLong(key)

    private inline fun <T> JSONArray.mapObjects(block: (JSONObject) -> T): List<T> =
        (0 until length()).map { block(getJSONObject(it)) }

    private fun JSONArray.mapStrings(): List<String> =
        (0 until length()).map { getString(it) }
}
