package com.firestarterpro.templartv.search

import com.firestarterpro.templartv.data.ProviderIds
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder

/** Minimal TMDB v3 client using Bearer token auth (never in URLs). */
object TmdbClient {

    const val ATTRIBUTION = "Metadata & artwork by TMDB. Streaming availability by JustWatch."

    /** Maps a TMDB US watch-provider name to a Templar [ProviderIds] id, excluding channel add-ons. */
    fun mapProviderName(name: String): String? {
        val n = name.trim().lowercase()
        if (n.contains("channel") || n.contains("bundle")) return null
        return when {
            n == "peacock" || n == "peacock premium" || n == "peacock premium plus" -> ProviderIds.PEACOCK
            n == "paramount plus" || n == "paramount+" || n == "paramount plus essential" || n == "paramount+ with showtime" -> ProviderIds.PARAMOUNT_PLUS
            n == "amazon prime video" || n == "prime video" -> ProviderIds.PRIME_VIDEO
            n == "youtube" || n == "youtube tv" -> ProviderIds.YOUTUBE
            n == "max" || n == "hbo max" -> ProviderIds.MAX
            n == "netflix" -> ProviderIds.NETFLIX
            n == "hulu" -> ProviderIds.HULU
            else -> null
        }
    }

    internal fun parseSearchMulti(json: String): List<SearchResult> {
        val results = JSONObject(json).optJSONArray("results") ?: return emptyList()
        val out = ArrayList<SearchResult>()
        for (i in 0 until results.length()) {
            val o = results.getJSONObject(i)
            val mediaType = o.optString("media_type", "")
            if (mediaType != "movie" && mediaType != "tv") continue
            val id = o.optLong("id", 0L)
            val title = if (mediaType == "movie") o.optString("title", "") else o.optString("name", "")
            if (title.isBlank() || id <= 0L) continue
            val dateStr = if (mediaType == "movie") o.optString("release_date", "") else o.optString("first_air_date", "")
            val year = dateStr.take(4).toIntOrNull() ?: 0
            val poster = o.optString("poster_path", "").takeIf { it.isNotEmpty() && it != "null" }
                ?.let { "https://image.tmdb.org/t/p/w342$it" }
                .orEmpty()
            out.add(
                SearchResult(
                    title = title,
                    source = SearchSourceId.TMDB,
                    link = LinkKind.INFO_ONLY,
                    type = mediaType,
                    year = year,
                    artwork = poster,
                    tmdbId = id,
                    ref = "$mediaType:$id",
                ),
            )
        }
        return out
    }

    internal data class WatchAvailability(
        val includedProviderId: String? = null,
        val rentOrBuyProviderId: String? = null,
        val rentOrBuyOnly: Boolean = false,
    )

    internal fun parseWatchProvidersUs(json: String, subscribed: Set<String>): WatchAvailability {
        val us = JSONObject(json).optJSONObject("results")?.optJSONObject("US") ?: return WatchAvailability()
        val flatrate = us.optJSONArray("flatrate")
        val includedIds = mutableListOf<String>()
        if (flatrate != null) {
            for (i in 0 until flatrate.length()) {
                val mapped = mapProviderName(flatrate.getJSONObject(i).optString("provider_name", ""))
                if (mapped != null) includedIds.add(mapped)
            }
        }
        val bestIncluded = includedIds.firstOrNull { it in subscribed } ?: includedIds.firstOrNull()
        if (bestIncluded != null) {
            return WatchAvailability(includedProviderId = bestIncluded, rentOrBuyOnly = false)
        }
        val rentOrBuyIds = mutableListOf<String>()
        for (key in listOf("rent", "buy")) {
            val arr = us.optJSONArray(key) ?: continue
            for (i in 0 until arr.length()) {
                val mapped = mapProviderName(arr.getJSONObject(i).optString("provider_name", ""))
                if (mapped != null) rentOrBuyIds.add(mapped)
            }
        }
        val bestRent = rentOrBuyIds.firstOrNull()
        return if (bestRent != null) {
            WatchAvailability(rentOrBuyProviderId = bestRent, rentOrBuyOnly = true)
        } else {
            WatchAvailability()
        }
    }

    suspend fun search(
        token: String,
        query: String,
        subscribed: Set<String>,
    ): Result<List<SearchResult>> = withContext(Dispatchers.IO) {
        runCatching {
            val encoded = URLEncoder.encode(query.trim(), "UTF-8")
            val raw = get("https://api.themoviedb.org/3/search/multi?query=$encoded&include_adult=false", token)
            val base = parseSearchMulti(raw).take(10)
            base.map { item ->
                val avail = runCatching {
                    val wp = get("https://api.themoviedb.org/3/${item.type}/${item.tmdbId}/watch/providers", token)
                    parseWatchProvidersUs(wp, subscribed)
                }.getOrDefault(WatchAvailability())
                val pid = avail.includedProviderId ?: avail.rentOrBuyProviderId ?: ""
                item.copy(
                    providerId = pid,
                    rentOrBuy = avail.rentOrBuyOnly,
                    link = if (pid.isNotEmpty()) LinkKind.OPEN_APP else LinkKind.INFO_ONLY,
                )
            }
        }
    }

    private fun get(url: String, token: String): String {
        val c = URL(url).openConnection() as HttpURLConnection
        try {
            c.connectTimeout = 6_000
            c.readTimeout = 12_000
            c.setRequestProperty("Authorization", "Bearer $token")
            c.setRequestProperty("Accept", "application/json")
            val code = c.responseCode
            if (code == 401 || code == 403) error("TMDB rejected the token (HTTP $code)")
            if (code !in 200..299) error("TMDB answered HTTP $code")
            return c.inputStream.bufferedReader().use { it.readText() }
        } finally {
            c.disconnect()
        }
    }
}
