package com.firestarterpro.templartv.google

import android.content.Context
import android.content.Intent
import com.firestarterpro.templartv.service.HomeGuard

/** Opens Google's launcher on purpose and tells Home return to leave it there. */
object GoogleTvHome {
    fun open(context: Context): Boolean {
        HomeGuard.allowGoogleLauncherFor()
        val home = Intent(Intent.ACTION_MAIN)
            .addCategory(Intent.CATEGORY_HOME)
            .setPackage(HomeGuard.GOOGLE_LAUNCHER_PACKAGE)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        val intent = home.takeIf { it.resolveActivity(context.packageManager) != null }
            ?: runCatching { context.packageManager.getLaunchIntentForPackage(HomeGuard.GOOGLE_LAUNCHER_PACKAGE) }.getOrNull()
                ?.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            ?: return false
        return runCatching { context.startActivity(intent) }.isSuccess
    }
}
