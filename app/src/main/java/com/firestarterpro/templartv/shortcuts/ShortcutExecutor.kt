package com.firestarterpro.templartv.shortcuts

import android.content.Context
import android.content.Intent
import android.media.AudioManager
import android.os.SystemClock
import android.view.KeyEvent
import android.widget.Toast
import com.firestarterpro.templartv.FeatureFlags
import com.firestarterpro.templartv.Flag
import com.firestarterpro.templartv.MainActivity
import com.firestarterpro.templartv.data.layout.DefaultRows
import com.firestarterpro.templartv.data.shortcuts.ShortcutAction
import com.firestarterpro.templartv.data.shortcuts.ShortcutBinding
import com.firestarterpro.templartv.google.GoogleHomeHandoff
import com.firestarterpro.templartv.google.GoogleTvHome
import com.firestarterpro.templartv.home.HomeActions
import com.firestarterpro.templartv.quickmenu.QuickMenuController

/** Executes a resolved [ShortcutBinding]. Never consumes Home and never records audio. */
object ShortcutExecutor {

    fun execute(context: Context, binding: ShortcutBinding): Boolean {
        return when (binding.action) {
            ShortcutAction.OPEN_APP -> {
                if (binding.arg.isBlank()) return false
                val intent = context.packageManager.getLeanbackLaunchIntentForPackage(binding.arg)
                    ?: context.packageManager.getLaunchIntentForPackage(binding.arg)
                    ?: return false
                intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                runCatching { context.startActivity(intent) }.isSuccess
            }
            ShortcutAction.OPEN_SHELF -> {
                val rowId = if (binding.arg.isNotBlank()) binding.arg else DefaultRows.CONTINUE_WATCHING
                HomeActions.focusRow(rowId)
                true
            }
            ShortcutAction.OPEN_FAVOURITES -> {
                HomeActions.focusRow(DefaultRows.FAVOURITE_SHOWS)
                true
            }
            ShortcutAction.QUICK_MENU -> {
                QuickMenuController.openOrLegacy(context)
                true
            }
            ShortcutAction.GOOGLE_HOME_PANEL -> {
                if (!GoogleHomeHandoff.openGoogleHome(context)) {
                    Toast.makeText(
                        context,
                        "Hold the Home button on your remote to open the Google Home panel.",
                        Toast.LENGTH_LONG,
                    ).show()
                }
                true
            }
            ShortcutAction.GOOGLE_TV_HOME -> GoogleTvHome.open(context)
            ShortcutAction.PLAY_PAUSE -> {
                val audio = context.getSystemService(Context.AUDIO_SERVICE) as? AudioManager ?: return false
                val now = SystemClock.uptimeMillis()
                audio.dispatchMediaKeyEvent(KeyEvent(now, now, KeyEvent.ACTION_DOWN, KeyEvent.KEYCODE_MEDIA_PLAY_PAUSE, 0))
                audio.dispatchMediaKeyEvent(KeyEvent(now, now, KeyEvent.ACTION_UP, KeyEvent.KEYCODE_MEDIA_PLAY_PAUSE, 0))
                true
            }
            ShortcutAction.BACK_TO_TEMPLAR -> {
                val intent = Intent(context, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                runCatching { context.startActivity(intent) }.isSuccess
            }
            ShortcutAction.TOGGLE_FEATURE -> {
                val flag = Flag.entries.firstOrNull { it.key == binding.arg } ?: return false
                if (flag == Flag.GOOGLE_HOME_HANDOFF) return false
                FeatureFlags.set(context, flag, !FeatureFlags.isEnabled(context, flag))
                true
            }
            ShortcutAction.VOICE_SEARCH -> {
                val intent = Intent(Intent.ACTION_ASSIST).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                val resolved = intent.resolveActivity(context.packageManager) != null &&
                    runCatching { context.startActivity(intent) }.isSuccess
                if (!resolved) {
                    Toast.makeText(context, "Use the Assistant button", Toast.LENGTH_SHORT).show()
                }
                true
            }
            ShortcutAction.MOVE_TILE_BACK -> {
                HomeActions.moveTile(-1)
                true
            }
            ShortcutAction.MOVE_TILE_FORWARD -> {
                HomeActions.moveTile(1)
                true
            }
            ShortcutAction.SHORTCUT_SHEET -> {
                HomeActions.openShortcutSheet()
                true
            }
        }
    }
}
