package com.firestarterpro.templartv.jellyfin

import android.content.Context
import com.firestarterpro.templartv.player.Breaks
import com.firestarterpro.templartv.player.Marker
import com.firestarterpro.templartv.player.Markers
import com.firestarterpro.templartv.player.PlayerInfo
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL

/** Where the Jellyfin server is. Stored on this device only (never in git). */
class JellyfinConfig(context: Context) {
    private val prefs = context.applicationContext.getSharedPreferences("templar_jellyfin", Context.MODE_PRIVATE)

    var serverUrl: String
        get() = prefs.getString("url", "").orEmpty().trim().trimEnd('/')
        set(v) { prefs.edit().putString("url", v.trim().trimEnd('/')).apply() }

    var apiKey: String
        get() = prefs.getString("key", "").orEmpty().trim()
        set(v) { prefs.edit().putString("key", v.trim()).apply() }

    /** The Jellyfin user Templar browses as, once chosen. Empty until the first load. */
    var userId: String
        get() = prefs.getString("user", "").orEmpty()
        set(v) { prefs.edit().putString("user", v).apply() }

    /** Name of that user, so the TV can show whose watch progress it saves. */
    var userName: String
        get() = prefs.getString("user_name", "").orEmpty()
        set(v) { prefs.edit().putString("user_name", v).apply() }

    val isConfigured: Boolean get() = serverUrl.isNotEmpty() && apiKey.isNotEmpty()

    companion object {
        /** Shown as a hint only. The real address is typed on the TV and stays there (no home IPs in git). */
        const val URL_HINT = "http://<server address>:8096"
    }
}

data class JellyfinItem(
    val id: String,
    val title: String,
    val subtitle: String,
    val imageUrl: String,
    /** Jellyfin type: Movie, Series, Season, Episode, MusicAlbum, Audio, ... */
    val type: String = "",
    /** True for things that hold other things (series, seasons, albums). */
    val isFolder: Boolean = false,
    val positionMs: Long = 0L,
    val runtimeMs: Long = 0L,
    val played: Boolean = false,
)

/** [collectionType] is the Jellyfin library type that holds this kind of item. */
enum class JellyfinKind(val itemType: String, val collectionType: String) {
    MOVIE("Movie", "movies"), SERIES("Series", "tvshows"), ALBUM("MusicAlbum", "music"),

    /** Recorded games, from the home-video library named "Sports". */
    SPORTS("Video", "homevideos"),
}

data class JellyfinUser(val id: String, val isAdmin: Boolean, val disabled: Boolean, val name: String = "")
data class JellyfinLibrary(val id: String, val name: String, val collectionType: String)

/** Minimal read-only Jellyfin client: lists the libraries, browses into them, and gives stream URLs. */
object JellyfinClient {

    /**
     * Which user to browse as: the saved one if it still exists and is enabled, else the first
     * administrator, else the first enabled user.
     */
    fun pickUser(users: List<JellyfinUser>, saved: String): JellyfinUser? {
        val enabled = users.filter { !it.disabled }
        return enabled.firstOrNull { it.id == saved && saved.isNotEmpty() }
            ?: enabled.firstOrNull { it.isAdmin }
            ?: enabled.firstOrNull()
    }

    /** Libraries for a tab. Preview libraries (name contains "preview") are left out so items aren't listed twice. */
    fun pickLibraries(libraries: List<JellyfinLibrary>, kind: JellyfinKind): List<JellyfinLibrary> =
        libraries.filter {
            it.collectionType.equals(kind.collectionType, ignoreCase = true) &&
                !it.name.contains("preview", ignoreCase = true) &&
                // Family videos are the same library type, so Sports goes by its exact name.
                (kind != JellyfinKind.SPORTS || it.name.trim().equals("Sports", ignoreCase = true))
        }

    /** The home-video library named "Recorded Shows". It opens as one tile at the end of My Shows. */
    fun pickRecordedShows(libraries: List<JellyfinLibrary>): List<JellyfinLibrary> =
        libraries.filter {
            it.collectionType.equals("homevideos", ignoreCase = true) &&
                it.name.trim().equals("Recorded Shows", ignoreCase = true)
        }

    /** Drops repeats of the same title (and artist or year), keeping the first. */
    fun dedupe(items: List<JellyfinItem>): List<JellyfinItem> =
        items.distinctBy { it.type + "|" + it.title.trim().lowercase() + "|" + it.subtitle.trim().lowercase() }

    private fun userId(config: JellyfinConfig): String {
        val base = config.serverUrl
        val key = config.apiKey
        val arr = JSONArray(get("$base/Users", key))
        val users = (0 until arr.length()).map { arr.getJSONObject(it) }.map {
            val policy = it.optJSONObject("Policy")
            JellyfinUser(
                it.getString("Id"),
                policy?.optBoolean("IsAdministrator", false) == true,
                policy?.optBoolean("IsDisabled", false) == true,
                it.optString("Name", ""),
            )
        }
        val user = pickUser(users, config.userId) ?: error("No Jellyfin user found")
        if (user.id != config.userId) config.userId = user.id
        if (user.name != config.userName) config.userName = user.name
        return user.id
    }

    /** Top level of a tab: every movie, series, album or recorded game, from the real (non-preview) libraries. */
    suspend fun list(config: JellyfinConfig, kind: JellyfinKind): Result<List<JellyfinItem>> = withContext(Dispatchers.IO) {
        runCatching {
            val base = config.serverUrl
            val key = config.apiKey
            val uid = userId(config)
            val views = JSONObject(get("$base/Users/$uid/Views", key)).getJSONArray("Items")
            val all = (0 until views.length()).map { views.getJSONObject(it) }.map {
                JellyfinLibrary(it.getString("Id"), it.optString("Name", ""), it.optString("CollectionType", ""))
            }
            val libs = pickLibraries(all, kind)
            val q = "IncludeItemTypes=${kind.itemType}&Recursive=true&SortBy=SortName"
            if (kind == JellyfinKind.SPORTS) {
                // A game still being recorded may not be listed yet, so the server is asked to look. It does that
                // in its own time; a failure only means waiting for the server's own check.
                libs.forEach { runCatching { request("POST", "$base/Items/${it.id}/Refresh?Recursive=true", key, null) } }
                // No server-wide fallback here: without a Sports library that would list family videos.
                val games = libs.flatMap { fetch(config, uid, "$q&ParentId=${it.id}") }
                return@runCatching RecordingNames.arrange(games).map { it.copy(imageUrl = "") }
            }
            val items = if (libs.isEmpty()) fetch(config, uid, q)
            else libs.flatMap { fetch(config, uid, "$q&ParentId=${it.id}") }.sortedBy { it.title.lowercase() }
            val recorded = if (kind == JellyfinKind.SERIES) pickRecordedShows(all) else emptyList()
            dedupe(items) + recorded.map {
                JellyfinItem(id = it.id, title = it.name, subtitle = "", imageUrl = "", type = "CollectionFolder", isFolder = true)
            }
        }
    }

    /** What is inside a series (seasons), a season (episodes), an album (tracks) or a recordings library. */
    suspend fun children(config: JellyfinConfig, parentId: String): Result<List<JellyfinItem>> = withContext(Dispatchers.IO) {
        runCatching {
            RecordingNames.arrange(fetch(config, userId(config), "ParentId=$parentId&SortBy=ParentIndexNumber,IndexNumber,SortName"))
        }
    }

    /** Searches movies, series, and albums on the configured Jellyfin server. */
    suspend fun search(config: JellyfinConfig, query: String): Result<List<JellyfinItem>> = withContext(Dispatchers.IO) {
        runCatching {
            if (!config.isConfigured || query.isBlank()) return@runCatching emptyList()
            val uid = userId(config)
            val encoded = java.net.URLEncoder.encode(query.trim(), "UTF-8")
            val page = JSONObject(
                get(
                    "${config.serverUrl}/Items?userId=$uid&SearchTerm=$encoded&Recursive=true&IncludeItemTypes=Movie,Series,MusicAlbum&Limit=30&Fields=ProductionYear",
                    config.apiKey,
                ),
            )
            val items = page.getJSONArray("Items")
            (0 until items.length()).map { items.getJSONObject(it).toItem(config.serverUrl) }
        }
    }

    /**
     * What the server has saved right now (position, runtime, watched) for these items, by item id.
     * An id the server doesn't return is missing from the map.
     */
    suspend fun savedStates(config: JellyfinConfig, ids: List<String>): Result<Map<String, JellyfinItem>> = withContext(Dispatchers.IO) {
        runCatching {
            val uid = userId(config)
            ids.filter { it.isNotEmpty() }.distinct().chunked(IDS_PER_REQUEST)
                .flatMap { fetch(config, uid, "Ids=${it.joinToString(",")}") }
                .associateBy { it.id }
        }
    }

    /** How big the file behind a stream is right now, or null when the server doesn't say. */
    suspend fun streamBytes(config: JellyfinConfig, url: String): Long? = withContext(Dispatchers.IO) {
        runCatching {
            val c = URL(url).openConnection() as HttpURLConnection
            try {
                c.connectTimeout = 6_000
                c.readTimeout = 15_000
                c.setRequestProperty("Authorization", authHeader(config.apiKey))
                c.setRequestProperty("Range", "bytes=0-0")
                // Never read the body unless the range was honoured: that would be the whole file.
                if (c.responseCode == 206) GrowingRecording.totalBytes(c.getHeaderField("Content-Range")) else null
            } finally {
                c.disconnect()
            }
        }.getOrNull()
    }

    /** Chapters of a video, and which show it belongs to. */
    suspend fun playerInfo(config: JellyfinConfig, itemId: String): Result<PlayerInfo> = withContext(Dispatchers.IO) {
        runCatching { Markers.info(JSONObject(get("${config.serverUrl}/Items/$itemId?userId=${userId(config)}", config.apiKey))) }
    }

    /** The commercial breaks listed for a recording, or null when the server has no list for it. */
    suspend fun breaks(config: JellyfinConfig, itemId: String): Result<List<Marker>?> = withContext(Dispatchers.IO) {
        runCatching {
            val base = config.serverUrl
            val item = JSONObject(get("$base/Items/$itemId?userId=${userId(config)}", config.apiKey))
            val track = Breaks.track(item) ?: return@runCatching null
            Breaks.parse(get("$base/Videos/$itemId/${track.sourceId}/Subtitles/${track.index}/Stream.srt", config.apiKey))
        }
    }

    /** Asks the server to look at one item again, so a file added beside it gets listed. */
    suspend fun refreshItem(config: JellyfinConfig, itemId: String): Result<Unit> = withContext(Dispatchers.IO) {
        runCatching {
            request("POST", "${config.serverUrl}/Items/$itemId/Refresh", config.apiKey, null)
            Unit
        }
    }

    /** Where the intro is, or null when the server doesn't know. */
    suspend fun intro(config: JellyfinConfig, itemId: String): Result<Marker?> = withContext(Dispatchers.IO) {
        runCatching { Markers.intro(JSONObject(get("${config.serverUrl}/MediaSegments/$itemId?includeSegmentTypes=Intro", config.apiKey))) }
    }

    /** Reads every page (500 at a time), so big libraries are not cut off. */
    private fun fetch(config: JellyfinConfig, uid: String, q: String): List<JellyfinItem> {
        val base = config.serverUrl
        val out = ArrayList<JellyfinItem>()
        var start = 0
        while (true) {
            val page = JSONObject(get("$base/Users/$uid/Items?$q&StartIndex=$start&Limit=$PAGE&Fields=ProductionYear", config.apiKey))
            val items = page.getJSONArray("Items")
            (0 until items.length()).mapTo(out) { items.getJSONObject(it).toItem(base) }
            start += items.length()
            if (!morePages(items.length(), start, page.optInt("TotalRecordCount", -1))) break
        }
        return out
    }

    private const val PAGE = 500
    private const val MAX_ITEMS = 50_000
    /** Keeps the request address short enough for any server. */
    private const val IDS_PER_REQUEST = 50

    /** Keep reading while the last page was full and the total (when known) isn't reached yet. */
    fun morePages(pageSize: Int, readSoFar: Int, total: Int): Boolean =
        pageSize >= PAGE && readSoFar < MAX_ITEMS && (total < 0 || readSoFar < total)

    internal fun JSONObject.toItem(base: String): JellyfinItem {
        val id = getString("Id")
        val type = optString("Type", "")
        val index = optInt("IndexNumber", 0)
        val sub = when (type) {
            "Movie", "Series" -> optInt("ProductionYear", 0).takeIf { it > 0 }?.toString().orEmpty()
            "MusicAlbum" -> optString("AlbumArtist", "")
            "Episode" -> if (index > 0) "Episode $index" else ""
            "Audio" -> optJSONArray("Artists")?.optString(0).orEmpty()
            else -> ""
        }
        val title = optString("Name", id).let { if (type == "Audio" && index > 0) "$index. $it" else it }
        val runtimeMs = optLong("RunTimeTicks", 0L) / JellyfinSyncRules.TICKS_PER_MS
        val userData = optJSONObject("UserData")
        val positionMs = (userData?.optLong("PlaybackPositionTicks", 0L) ?: 0L) / JellyfinSyncRules.TICKS_PER_MS
        val played = userData?.optBoolean("Played", false) ?: false
        return JellyfinItem(
            id = id,
            title = title,
            subtitle = sub,
            imageUrl = "$base/Items/$id/Images/Primary?maxWidth=420",
            type = type,
            isFolder = optBoolean("IsFolder", false),
            positionMs = positionMs,
            runtimeMs = runtimeMs,
            played = played,
        )
    }

    /** Direct stream of the original file. Needs [authHeader] on the request. */
    fun streamUrl(config: JellyfinConfig, item: JellyfinItem): String = streamUrl(config.serverUrl, item)

    suspend fun savePosition(config: JellyfinConfig, itemId: String, positionMs: Long): Result<Unit> = withContext(Dispatchers.IO) {
        runCatching {
            val uid = userId(config)
            val body = JSONObject().put("PlaybackPositionTicks", JellyfinSyncRules.msToTicks(positionMs))
            request("POST", "${config.serverUrl}/UserItems/$itemId/UserData?userId=$uid", config.apiKey, body)
            Unit
        }
    }

    suspend fun setPlayed(config: JellyfinConfig, itemId: String, played: Boolean): Result<Unit> = withContext(Dispatchers.IO) {
        runCatching {
            val uid = userId(config)
            val method = if (played) "POST" else "DELETE"
            request(method, "${config.serverUrl}/UserPlayedItems/$itemId?userId=$uid", config.apiKey, null)
            Unit
        }
    }

    private fun request(method: String, url: String, key: String, body: JSONObject?): String {
        val c = URL(url).openConnection() as HttpURLConnection
        try {
            c.requestMethod = method
            c.connectTimeout = 6_000
            c.readTimeout = 15_000
            c.setRequestProperty("Authorization", authHeader(key))
            c.setRequestProperty("X-Emby-Token", key)
            c.setRequestProperty("Accept", "application/json")
            if (body != null) {
                c.setRequestProperty("Content-Type", "application/json")
                c.doOutput = true
                c.outputStream.use { it.write(body.toString().toByteArray(Charsets.UTF_8)) }
            }
            val code = c.responseCode
            if (code == 401 || code == 403) error("Jellyfin rejected the key (HTTP $code)")
            if (code !in 200..299) error("Jellyfin answered HTTP $code")
            return c.inputStream.bufferedReader().use { it.readText() }
        } finally {
            c.disconnect()
        }
    }

    fun streamUrl(base: String, item: JellyfinItem): String =
        if (item.type == "Audio") "$base/Audio/${item.id}/stream?static=true"
        else "$base/Videos/${item.id}/stream?static=true"

    /** Newer Jellyfin (10.11+) can refuse the legacy X-Emby-Token / api_key forms; this one always works. */
    fun authHeader(key: String): String =
        "MediaBrowser Client=\"Templar TV\", Device=\"Google TV Streamer\", DeviceId=\"templar-tv\", Version=\"0.1.0\", Token=\"$key\""

    private fun get(url: String, key: String): String {
        val c = URL(url).openConnection() as HttpURLConnection
        try {
            c.connectTimeout = 6_000
            c.readTimeout = 15_000
            c.setRequestProperty("Authorization", authHeader(key))
            c.setRequestProperty("X-Emby-Token", key)
            c.setRequestProperty("Accept", "application/json")
            val code = c.responseCode
            if (code == 401 || code == 403) error("Jellyfin rejected the key (HTTP $code)")
            if (code !in 200..299) error("Jellyfin answered HTTP $code")
            return c.inputStream.bufferedReader().use { it.readText() }
        } finally {
            c.disconnect()
        }
    }
}
