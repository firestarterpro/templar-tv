package com.firestarterpro.templartv.search

import android.content.Context
import com.firestarterpro.templartv.data.Ordering
import com.firestarterpro.templartv.data.ProviderIds
import com.firestarterpro.templartv.data.TemplarData
import com.firestarterpro.templartv.domain.AppEntry
import com.firestarterpro.templartv.domain.ContentItem
import kotlinx.coroutines.flow.first

/** Offline local search across apps, provider rows, shelves, favourites, and recent watch history. */
class LocalSources(
    private val context: Context,
    private val apps: List<AppEntry>,
    private val content: List<ContentItem>,
) : SearchSource {

    override suspend fun search(query: String): List<SearchResult> {
        val norm = Ordering.normalizeKey(query)
        if (norm.isEmpty()) return emptyList()

        val out = ArrayList<SearchResult>()
        val data = TemplarData.get(context)
        val pid = data.profiles.activeProfileId.value

        for (app in apps) {
            if (Ordering.normalizeKey(app.label).contains(norm)) {
                out.add(
                    SearchResult(
                        title = app.label,
                        source = SearchSourceId.APP,
                        link = LinkKind.OPEN_APP,
                        type = "app",
                        providerId = app.packageName,
                        ref = app.packageName,
                    ),
                )
            }
        }

        for (item in content) {
            if (Ordering.normalizeKey(item.title).contains(norm)) {
                out.add(
                    SearchResult(
                        title = item.title,
                        source = SearchSourceId.PROVIDER_ROW,
                        link = LinkKind.OPEN_TITLE,
                        type = "provider_row",
                        providerId = item.packageName,
                        artwork = item.imageUrl ?: "",
                        ref = item.id.toString(),
                    ),
                )
            }
        }

        for (provider in ProviderIds.PRIORITY) {
            val entries = data.shelves.observeShelf(pid, provider, 100).first()
            for (e in entries) {
                if (Ordering.normalizeKey(e.title).contains(norm)) {
                    out.add(
                        SearchResult(
                            title = e.title,
                            source = SearchSourceId.SHELF,
                            link = if (e.deepLink.isNotEmpty()) LinkKind.OPEN_TITLE else LinkKind.OPEN_APP,
                            type = e.contentType,
                            providerId = e.provider,
                            artwork = e.artworkRef,
                            tmdbId = e.tmdbId,
                            ref = e.syncId,
                        ),
                    )
                }
            }
        }

        val favs = data.favourites.observe(pid).first()
        for (f in favs) {
            if (Ordering.normalizeKey(f.title).contains(norm)) {
                out.add(
                    SearchResult(
                        title = f.title,
                        source = SearchSourceId.FAVOURITE,
                        link = if (f.preferredProvider.isNotEmpty()) LinkKind.OPEN_APP else LinkKind.INFO_ONLY,
                        type = "show",
                        providerId = f.preferredProvider,
                        artwork = f.artworkRef,
                        tmdbId = f.tmdbId,
                        ref = f.syncId,
                    ),
                )
            }
        }

        val history = data.history.observeRecent(pid, 200).first()
        for (h in history) {
            if (Ordering.normalizeKey(h.title).contains(norm)) {
                out.add(
                    SearchResult(
                        title = h.title,
                        source = SearchSourceId.HISTORY,
                        link = if (h.provider.isNotEmpty()) LinkKind.OPEN_APP else LinkKind.INFO_ONLY,
                        type = h.contentType,
                        providerId = h.provider,
                        artwork = h.artworkRef,
                        tmdbId = h.tmdbId,
                        ref = h.id.toString(),
                    ),
                )
            }
        }

        return out
    }
}
