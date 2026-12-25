package com.firestarterpro.templartv.search

import android.content.Context
import androidx.test.core.app.ApplicationProvider
import com.firestarterpro.templartv.jellyfin.JellyfinClient
import com.firestarterpro.templartv.jellyfin.JellyfinConfig
import com.firestarterpro.templartv.jellyfin.JellyfinSyncRules
import com.firestarterpro.templartv.jellyfin.QueueSpots
import com.firestarterpro.templartv.jellyfin.ResumeQuestion
import com.firestarterpro.templartv.jellyfin.StartStep
import kotlinx.coroutines.runBlocking
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import java.net.InetAddress
import java.net.ServerSocket
import java.net.Socket
import java.util.Collections

/**
 * A video opened from search: the result knows neither runtime nor position, so the server is asked.
 * Runs against a small stand-in server on loopback. All names and ids are invented.
 */
@RunWith(RobolectricTestRunner::class)
class SearchResumeTest {

    private lateinit var config: JellyfinConfig
    private lateinit var server: ServerSocket
    private val requests: MutableList<String> = Collections.synchronizedList(mutableListOf())
    @Volatile private var itemsAnswer = ""

    private val picked = SearchResult(
        title = "Harbor Lights", source = SearchSourceId.JELLYFIN, link = LinkKind.PLAY_IN_TEMPLAR,
        type = "Movie", providerId = "jellyfin", artwork = "art", ref = "m1",
    )

    @Before fun start() {
        server = ServerSocket(0, 50, InetAddress.getByName("127.0.0.1"))
        Thread {
            while (true) {
                val client = try { server.accept() } catch (_: Exception) { break }
                runCatching { client.use { answer(it) } }
            }
        }.apply { isDaemon = true; start() }
        config = JellyfinConfig(ApplicationProvider.getApplicationContext<Context>()).apply {
            serverUrl = "http://127.0.0.1:${server.localPort}"
            apiKey = "test"
            userId = ""
            userName = ""
        }
    }

    @After fun stop() = server.close()

    private fun answer(client: Socket) {
        val input = client.getInputStream().bufferedReader()
        val path = input.readLine().orEmpty().split(' ').getOrElse(1) { "" }
        while (!input.readLine().isNullOrEmpty()) { /* skip the headers */ }
        requests.add(path)
        val body = when {
            path == "/Users" -> """[{"Id":"u9","Name":"Guest","Policy":{}},{"Id":"u1","Name":"Robin","Policy":{"IsAdministrator":true}}]"""
            path.startsWith("/Users/u1/Items?") -> itemsAnswer
            else -> ""
        }
        val status = if (body.isEmpty()) "404 Not Found" else "200 OK"
        val bytes = body.toByteArray()
        client.getOutputStream().apply {
            write("HTTP/1.1 $status\r\nContent-Type: application/json\r\nContent-Length: ${bytes.size}\r\nConnection: close\r\n\r\n".toByteArray())
            write(bytes)
            flush()
        }
    }

    @Test fun halfWatchedSearchResultIsAskedAboutAndKnowsItsRuntime() = runBlocking {
        itemsAnswer = """
            {"Items":[{"Id":"m1","Name":"Harbor Lights","Type":"Movie","RunTimeTicks":36000000000,
             "UserData":{"PlaybackPositionTicks":18000000000,"Played":false}}],"TotalRecordCount":1}
        """.trimIndent()
        val item = picked.toJellyfinItem()
        assertTrue(ResumeQuestion.needsCheck(syncOn = true, type = item.type))

        val fresh = JellyfinClient.savedStates(config, listOf(item.id)).getOrThrow()

        assertEquals(StartStep.Ask(1_800_000L), ResumeQuestion.stepFor(fresh[item.id]))
        val spots = QueueSpots(longArrayOf(item.runtimeMs), longArrayOf(item.positionMs)).refreshed(listOf(item.id), fresh)
        assertTrue(JellyfinSyncRules.isWatched(3_500_000L, spots.runtimesMs[0]))
        assertTrue(requests.toString(), requests.any { it.startsWith("/Users/u1/Items?Ids=m1&") })
        assertEquals("the name shown on the TV is the user the position belongs to", "Robin", config.userName)
    }

    @Test fun searchResultTheServerCannotAnswerForIsNotTreatedAsUnwatched() = runBlocking {
        itemsAnswer = "" // 404
        val failed = JellyfinClient.savedStates(config, listOf("m1"))
        assertTrue(failed.isFailure)
        assertEquals(StartStep.Unknown, ResumeQuestion.stepFor(failed.getOrNull()?.get("m1")))

        itemsAnswer = """{"Items":[],"TotalRecordCount":0}"""
        val empty = JellyfinClient.savedStates(config, listOf("m1")).getOrThrow()
        assertEquals(StartStep.Unknown, ResumeQuestion.stepFor(empty["m1"]))
    }
}
