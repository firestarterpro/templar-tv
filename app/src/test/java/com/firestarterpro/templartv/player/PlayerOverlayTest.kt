package com.firestarterpro.templartv.player

import android.app.Activity
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner

/** Which layer is on screen, and what Back does to it. */
@RunWith(RobolectricTestRunner::class)
class PlayerOverlayTest : PlayerOverlay.Host {

    private lateinit var overlay: PlayerOverlay
    private val pressed = mutableListOf<PlayerButton>()
    private val rows = mutableListOf<String>()

    override fun onButton(button: PlayerButton) { pressed += button }
    override fun onRow(id: String) { rows += id }
    override fun menuState() = MenuState(PlayKind.VIDEO, SkipSettings.defaults(PlayKind.VIDEO), queue = listOf("One", "Two"))

    @Before fun start() {
        val activity = Robolectric.buildActivity(Activity::class.java).setup().get()
        overlay = PlayerOverlay(activity, this)
        activity.setContentView(overlay)
    }

    @Test fun startsWithNothingOverThePicture() = assertEquals(Layer.HIDDEN, overlay.layer)

    @Test fun aQuickLookAtTheTimeIsNotALayer() {
        overlay.peek()
        assertEquals(Layer.HIDDEN, overlay.layer)
    }

    @Test fun backWalksOutOfThePagesThenTheButtons() {
        overlay.showControls()
        overlay.openPage(PlayerMenu.MAIN, from = PlayerButton.SETTINGS)
        overlay.openPage("skip")
        overlay.openPage("skip_back")
        assertEquals("skip_back", overlay.page)
        overlay.hideLayer(); assertEquals("skip", overlay.page)
        overlay.hideLayer(); assertEquals(PlayerMenu.MAIN, overlay.page)
        overlay.hideLayer(); assertEquals(Layer.CONTROLS, overlay.layer)
        overlay.hideLayer(); assertEquals(Layer.HIDDEN, overlay.layer)
    }

    @Test fun theQueueOpenedFromThePictureGoesBackToThePicture() {
        overlay.openPage(PlayerMenu.QUEUE)
        assertEquals(Layer.PANEL, overlay.layer)
        overlay.hideLayer()
        assertEquals(Layer.HIDDEN, overlay.layer)
    }

    @Test fun aRowOpensItsPageOrTellsThePlayer() {
        overlay.openPage(PlayerMenu.MAIN)
        overlay.press(MenuRow("skip", "", opens = "skip"))
        assertEquals("skip", overlay.page)
        assertTrue(rows.isEmpty())
        overlay.press(MenuRow("faster", ""))
        assertEquals(listOf("faster"), rows)
        assertEquals("stays open", "skip", overlay.page)
    }
}
