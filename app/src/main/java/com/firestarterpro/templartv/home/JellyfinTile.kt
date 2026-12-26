package com.firestarterpro.templartv.home

import android.content.Context
import com.firestarterpro.templartv.data.ProviderIds
import com.firestarterpro.templartv.ui.home.VistaTab

/** Sends the Jellyfin tile on Templar's home to a library tab instead of the Jellyfin app. */
object JellyfinTile {

    /** The tab to open for this tile, or null to open the app as usual. [tabs] are the tabs on screen. */
    fun target(packageName: String, enabled: Boolean, tabs: List<VistaTab>, last: String?): VistaTab? {
        if (!enabled || packageName !in ProviderCatalog.packages(ProviderIds.JELLYFIN)) return null
        val library = tabs.filter { it != VistaTab.FOR_YOU }
        return library.firstOrNull { it.name == last } ?: library.firstOrNull()
    }

    fun lastTab(context: Context): String? = prefs(context).getString(LAST_TAB, null)

    fun saveLastTab(context: Context, tab: VistaTab) {
        if (tab != VistaTab.FOR_YOU) prefs(context).edit().putString(LAST_TAB, tab.name).apply()
    }

    private const val LAST_TAB = "last_library_tab"

    private fun prefs(context: Context) =
        context.applicationContext.getSharedPreferences("templar_jellyfin_tile", Context.MODE_PRIVATE)
}
