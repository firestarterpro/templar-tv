package com.firestarterpro.templartv.jellyfin

import android.app.Application
import android.content.Intent
import androidx.test.core.app.ApplicationProvider
import org.junit.Assert.assertEquals
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf

@RunWith(RobolectricTestRunner::class)
class PlayerTaskTest {
    /** Without this, Android brings back the video that was left with Home and ignores the one picked. */
    @Test fun aPickedVideoReplacesTheOneLeftOpen() {
        val app = ApplicationProvider.getApplicationContext<Application>()
        val item = JellyfinItem(id = "a", title = "A", subtitle = "", imageUrl = "", type = "Movie")
        JellyfinPlayerActivity.play(app, JellyfinConfig(app), listOf(item), item)
        val wanted = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TASK
        assertEquals(wanted, shadowOf(app).nextStartedActivity.flags and wanted)
    }
}
