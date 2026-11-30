package com.firestarterpro.templartv.search

import com.firestarterpro.templartv.data.Ordering

/** Pure ranking and deduplication for unified search results. */
object SearchRanker {

    fun parseSubscriptions(raw: String): Set<String> =
        raw.split(',').map { it.trim() }.filter { it.isNotEmpty() }.toSet()

    fun rank(query: String, results: List<SearchResult>, subscribed: Set<String>): List<SearchResult> {
        val normQuery = Ordering.normalizeKey(query)
        val sorted = results.sortedWith(
            compareBy<SearchResult>(
                { it.rentOrBuy },
                { matchTier(Ordering.normalizeKey(it.title), normQuery) },
                { providerTier(it, subscribed) },
                { it.title.lowercase() },
            ),
        )
        val seenTmdb = HashSet<Long>()
        val seenTitleType = HashSet<String>()
        val out = ArrayList<SearchResult>(sorted.size)
        for (r in sorted) {
            if (r.tmdbId > 0L) {
                if (!seenTmdb.add(r.tmdbId)) continue
            } else {
                val key = Ordering.normalizeKey(r.title) + "|" + r.type.lowercase()
                if (!seenTitleType.add(key)) continue
            }
            out.add(r)
        }
        return out
    }

    private fun matchTier(normTitle: String, normQuery: String): Int = when {
        normQuery.isEmpty() -> 3
        normTitle == normQuery -> 0
        normTitle.startsWith(normQuery) -> 1
        normTitle.contains(normQuery) -> 2
        else -> 3
    }

    private fun providerTier(r: SearchResult, subscribed: Set<String>): Int = when {
        r.providerId in subscribed -> 0
        r.source == SearchSourceId.JELLYFIN -> 1
        else -> 2
    }
}
