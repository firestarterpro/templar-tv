package com.firestarterpro.templartv.search

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class UnifiedSearchTest {

    @Test
    fun rankingAndDedupeOrdersSubscribedAndDropsRentBuyLast() {
        val subscribed = setOf("paramount_plus", "prime_video", "peacock", "youtube")
        val input = listOf(
            SearchResult("Skyline", SearchSourceId.TMDB, LinkKind.OPEN_APP, type = "movie", providerId = "peacock", tmdbId = 100, rentOrBuy = true),
            SearchResult("Skyline", SearchSourceId.TMDB, LinkKind.OPEN_APP, type = "movie", providerId = "max", tmdbId = 200, rentOrBuy = false),
            SearchResult("Skyline", SearchSourceId.TMDB, LinkKind.OPEN_APP, type = "movie", providerId = "peacock", tmdbId = 200, rentOrBuy = false),
            SearchResult("Skyline Drift", SearchSourceId.JELLYFIN, LinkKind.PLAY_IN_TEMPLAR, type = "Movie", providerId = "jellyfin"),
        )
        val ranked = SearchRanker.rank("skyline", input, subscribed)
        assertEquals(3, ranked.size)
        assertEquals("peacock", ranked[0].providerId)
        assertFalse(ranked[0].rentOrBuy)
        assertEquals(SearchSourceId.JELLYFIN, ranked[1].source)
        assertTrue(ranked[2].rentOrBuy)
    }

    @Test
    fun subscriptionParsing() {
        assertEquals(
            setOf("paramount_plus", "prime_video", "peacock", "youtube"),
            SearchRanker.parseSubscriptions("paramount_plus,prime_video,peacock,youtube"),
        )
    }

    @Test
    fun tmdbProviderMappingExcludesChannelAddOns() {
        assertEquals("peacock", TmdbClient.mapProviderName("Peacock"))
        assertEquals("paramount_plus", TmdbClient.mapProviderName("Paramount Plus"))
        assertEquals("prime_video", TmdbClient.mapProviderName("Amazon Prime Video"))
        assertEquals("youtube", TmdbClient.mapProviderName("YouTube"))
        assertNull(TmdbClient.mapProviderName("Paramount+ Amazon Channel"))
        assertNull(TmdbClient.mapProviderName("Peacock Apple TV Channel"))
    }

    @Test
    fun tmdbSearchMultiAndWatchProvidersParsing() {
        val multiJson = """
            {"results":[
              {"id":42,"media_type":"movie","title":"Harbor Lights","release_date":"2024-05-01","poster_path":"/p.jpg"},
              {"id":99,"media_type":"person","name":"Someone"}
            ]}
        """.trimIndent()
        val parsed = TmdbClient.parseSearchMulti(multiJson)
        assertEquals(1, parsed.size)
        assertEquals("Harbor Lights", parsed[0].title)
        assertEquals(2024, parsed[0].year)
        assertEquals("https://image.tmdb.org/t/p/w342/p.jpg", parsed[0].artwork)

        val wpJson = """
            {"results":{"US":{
              "flatrate":[{"provider_name":"Peacock Amazon Channel"},{"provider_name":"Peacock"}],
              "rent":[{"provider_name":"YouTube"}]
            }}}
        """.trimIndent()
        val avail = TmdbClient.parseWatchProvidersUs(wpJson, setOf("peacock"))
        assertEquals("peacock", avail.includedProviderId)
        assertFalse(avail.rentOrBuyOnly)
    }
}
