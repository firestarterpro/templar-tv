package com.firestarterpro.templartv.jellyfin

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** What happens between opening a video and the first frame. Titles and ids are invented. */
class ResumeQuestionTest {

    private fun movie(positionMs: Long, runtimeMs: Long = HOUR, played: Boolean = false) =
        JellyfinItem("m1", "Harbor Lights", "", "", "Movie", positionMs = positionMs, runtimeMs = runtimeMs, played = played)

    @Test fun halfWatchedVideoIsAskedAbout() {
        assertEquals(StartStep.Ask(HOUR / 2), ResumeQuestion.stepFor(movie(positionMs = HOUR / 2)))
    }

    @Test fun aThreeHourRecordingIsAskedAboutLikeAMovie() {
        // Recordings in a home-video library have the type "Video".
        val game = JellyfinItem("g1", "Harbor at Lakeside", "", "", "Video", positionMs = 2 * HOUR, runtimeMs = 3 * HOUR)
        assertTrue(ResumeQuestion.needsCheck(syncOn = true, type = game.type))
        assertEquals(StartStep.Ask(2 * HOUR), ResumeQuestion.stepFor(game))
        assertEquals("2:00:00", ResumeQuestion.clock(2 * HOUR))
    }

    @Test fun theServersPositionWinsOverTheOneTheListLoadedEarlier() {
        // Watched to half, back to the list (still showing 0), opened again.
        val list = QueueSpots(longArrayOf(HOUR), longArrayOf(0L))
        val checked = list.refreshed(listOf("m1"), mapOf("m1" to movie(positionMs = HOUR / 2)))
        assertEquals(HOUR / 2, checked.resumeMs[0])
    }

    @Test fun nothingSavedStartsWithoutAsking() {
        assertEquals(StartStep.FromBeginning, ResumeQuestion.stepFor(movie(positionMs = 0L)))
    }

    @Test fun finishedVideoStartsWithoutAsking() {
        assertEquals(StartStep.FromBeginning, ResumeQuestion.stepFor(movie(positionMs = HOUR / 2, played = true)))
        assertEquals(StartStep.FromBeginning, ResumeQuestion.stepFor(movie(positionMs = HOUR * 95 / 100)))
    }

    @Test fun noAnswerFromTheServerIsNotTheSameAsNothingSaved() {
        assertEquals(StartStep.Unknown, ResumeQuestion.stepFor(null))
    }

    @Test fun onlyVideosAreCheckedAndOnlyWithSyncOn() {
        assertTrue(ResumeQuestion.needsCheck(syncOn = true, type = "Movie"))
        assertTrue(ResumeQuestion.needsCheck(syncOn = true, type = "Episode"))
        assertFalse(ResumeQuestion.needsCheck(syncOn = true, type = "Audio"))
        assertFalse(ResumeQuestion.needsCheck(syncOn = false, type = "Movie"))
    }

    @Test fun clockReadsLikeAPlayer() {
        assertEquals("0:05", ResumeQuestion.clock(5_400L))
        assertEquals("45:12", ResumeQuestion.clock(45 * 60_000L + 12_000L))
        assertEquals("1:02:03", ResumeQuestion.clock(HOUR + 2 * 60_000L + 3_000L))
    }

    @Test fun serverRuntimeReplacesTheMissingOneSoWatchedWorks() {
        // What search hands over: no runtime, no position.
        val fromSearch = QueueSpots(runtimesMs = longArrayOf(0L), resumeMs = longArrayOf(0L))
        assertFalse(JellyfinSyncRules.isWatched(HOUR * 95 / 100, fromSearch.runtimesMs[0]))

        val checked = fromSearch.refreshed(listOf("m1"), mapOf("m1" to movie(positionMs = HOUR / 2)))
        assertEquals(HOUR / 2, checked.resumeMs[0])
        assertTrue(JellyfinSyncRules.isWatched(HOUR * 95 / 100, checked.runtimesMs[0]))
    }

    @Test fun entriesTheServerLeftOutKeepWhatTheyHad() {
        val spots = QueueSpots(longArrayOf(HOUR, HOUR), longArrayOf(1_000L, 2_000L))
        val checked = spots.refreshed(listOf("gone", "m1"), mapOf("m1" to movie(positionMs = HOUR / 4)))
        assertEquals(1_000L, checked.resumeMs[0])
        assertEquals(HOUR / 4, checked.resumeMs[1])
    }

    @Test fun goingBackInTheQueueUsesWhereItWasLeftNotTheOlderSpot() {
        val spots = QueueSpots(longArrayOf(HOUR, HOUR), longArrayOf(HOUR / 2, 0L))
        spots.leftAt(0, HOUR / 4)
        assertEquals(HOUR / 4, spots.resumeMs[0])
        spots.leftAt(0, HOUR)
        assertEquals("a finished one starts again", 0L, spots.resumeMs[0])
        spots.leftAt(7, 1_000L) // not in the queue: ignored
    }

    private companion object {
        const val HOUR = 60 * 60_000L
    }
}
