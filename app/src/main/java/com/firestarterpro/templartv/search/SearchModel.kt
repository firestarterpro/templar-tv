package com.firestarterpro.templartv.search

import com.firestarterpro.templartv.jellyfin.JellyfinItem

enum class SearchSourceId { APP, PROVIDER_ROW, SHELF, FAVOURITE, HISTORY, JELLYFIN, TMDB }

enum class LinkKind { OPEN_TITLE, OPEN_APP, PLAY_IN_TEMPLAR, INFO_ONLY }

data class SearchResult(
    val title: String,
    val source: SearchSourceId,
    val link: LinkKind,
    val type: String = "",
    val year: Int = 0,
    val providerId: String = "",
    val artwork: String = "",
    val tmdbId: Long = 0,
    val rentOrBuy: Boolean = false,
    val ref: String = "",
)

/**
 * A Jellyfin result as something the player can open. A result carries no runtime or position; the
 * player gets both from the server before it starts.
 */
fun SearchResult.toJellyfinItem(): JellyfinItem =
    JellyfinItem(id = ref, title = title, subtitle = "", imageUrl = artwork, type = type)

interface SearchSource {
    suspend fun search(query: String): List<SearchResult>
}
