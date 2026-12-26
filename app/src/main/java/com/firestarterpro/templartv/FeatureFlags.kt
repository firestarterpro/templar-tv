package com.firestarterpro.templartv

import android.content.Context
import android.content.SharedPreferences
import kotlinx.coroutines.channels.awaitClose
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.callbackFlow
import kotlinx.coroutines.flow.distinctUntilChanged

/**
 * Runtime feature flags for Templar TV.
 *
 * Every flag has a built-in default and can be flipped from Settings → Features without a rebuild.
 * Experimental features default off. Passive foundations default on only when they preserve current
 * behavior. Values live in a small SharedPreferences file so they can be read synchronously from
 * services (for example the accessibility service) as well as observed as a [Flow] from the UI.
 */
enum class Flag(
    val key: String,
    val defaultEnabled: Boolean,
    val label: String,
    val description: String,
    val experimental: Boolean = false,
) {
    WATCH_HISTORY("watch_history", true, "Watch history", "Remember what you watched, locally, for Jump back in."),
    MEDIA_SESSION_OBSERVATION("media_session_observation", true, "Playback observation", "Read what is playing from apps' media sessions."),
    PROVIDER_ROWS("provider_rows", true, "Provider rows", "Show rows for your streaming providers."),
    PREVIEW_AND_UPCOMING("preview_and_upcoming", true, "New and upcoming", "Show new, upcoming and leaving-soon sections."),
    GOOGLE_HOME_HANDOFF("google_home_handoff", true, "Google Home shortcut", "Keep a way to open Google Home from Templar TV."),
    DEBUG_METADATA_VALUES(
        "debug_metadata_values", false, "Log playing metadata (debug)",
        "While on, writes every field name AND value a streaming app publishes to the local log (adb logcat -s TemplarObserver), so the shelf parser can be tuned. Those values are what you are watching: turn it off afterwards.",
        experimental = true,
    ),
    DIAGNOSTICS("diagnostics", true, "Diagnostics", "Keep local diagnostics about Templar TV itself."),
    PROVIDER_RECENT_SHELVES("provider_recent_shelves", true, "Recently played shelves", "Keep a recently played shelf for each provider."),
    SHELF_EDITING("shelf_editing", true, "Edit shelves", "Add, move, pin, hide and remove shelf tiles."),
    FAVOURITE_SHOWS("favourite_shows", true, "Favourite shows", "Keep an ordered list of favourite shows."),
    ROW_MANAGER("row_manager", true, "Row manager", "Reorder, hide and rename home rows."),
    BIG_BOX_HOME(
        "big_box_home", true, "Big-box home",
        "Use the new home (shelves, favourites, edit and move modes). Off brings back the classic For you screen.",
    ),
    HOME_VIEW_COLUMNS("home_view_columns", true, "Home view: Columns (Beta)", "Each shelf as a column of posters, side by side."),
    HOME_VIEW_RAIL_GRID("home_view_rail_grid", true, "Home view: Rail + grid (Beta)", "Shelf names on the left, the chosen shelf as a poster grid."),
    HOME_VIEW_SPOTLIGHT("home_view_spotlight", true, "Home view: Spotlight (Beta)", "Full-screen artwork for the focused show with one strip below."),
    HOME_VIEW_WALL("home_view_wall", true, "Home view: Wall (Beta)", "One big poster grid with filter chips across the top."),
    HOME_VIEW_LIST("home_view_list", true, "Home view: List (Beta)", "Text-first list of everything, grouped by shelf."),
    KEYBOARD_SHORTCUTS("keyboard_shortcuts", true, "Keyboard shortcuts", "Use your own key shortcuts inside Templar TV."),
    GLOBAL_SHORTCUTS(
        "global_shortcuts", false, "Shortcuts over other apps",
        "Let modifier-key and function-key shortcuts work while another app is open. Needs the accessibility service on.",
        experimental = true,
    ),
    COMPANION_API(
        "companion_api", false, "Companion API",
        "Let a paired Templar Tablet on your home network organise favourites, shelves and rows, and open apps. Opens port 8780 on the LAN only.",
        experimental = true,
    ),
    COMPANION_HISTORY(
        "companion_history", false, "Share watch history with companion",
        "Let paired companion devices read your watch history (read-only). Needs Companion API on.",
        experimental = true,
    ),
    JELLYFIN("jellyfin", true, "Jellyfin", "Show personal media from your Jellyfin server."),
    LIBRARY_TABS(
        "library_tabs", true, "My Movies, My Shows, My Music tabs",
        "Browse and play your Jellyfin library inside Templar TV. Needs Jellyfin on. Off leaves only the Templar TV tab.",
    ),
    SPORTS_TAB(
        "sports_tab", true, "My Sports tab",
        "Recorded games from a Jellyfin library named Sports. Needs the library tabs on.",
    ),
    JELLYFIN_TILE_LIBRARY(
        "jellyfin_tile_library", true, "Jellyfin tile opens your library here",
        "OK on the Jellyfin tile goes to the library tab you used last, which plays with Templar's own controls. Hold OK on the tile and pick Open for the Jellyfin app. Off always opens the app.",
    ),
    JELLYFIN_WEB_SETUP(
        "jellyfin_web_setup", true, "Enter Jellyfin key from phone or PC",
        "While the Jellyfin setup screen is open, a small page on port 8781 (home network only, code shown on the TV) takes the server and key.",
    ),
    APP_MOVE_HIDE("app_move_hide", true, "Move and hide apps", "Move and Hide in the app hold-OK menu. Hidden apps come back from Row Manager."),
    JELLYFIN_SYNC("jellyfin_sync", true, "Jellyfin resume and watched sync", "Resume Jellyfin videos where you left off and send progress back to your server."),
    NEW_PLAYER_CONTROLS(
        "new_player_controls", true, "New player controls",
        "Skip and hold settings, gear menu, slow motion and A-B repeat. Off brings back the old player controls.",
    ),
    LAYOUT_BACKUP("layout_backup", true, "Backup and restore", "Save your layout, shelves, favourites and shortcuts to a file on the TV."),
    TYPE_TO_SEARCH("type_to_search", true, "Type to search", "Typing a letter on a Templar screen opens search."),
    UNIFIED_SEARCH("unified_search", true, "Unified search", "Search apps, shelves, favourites, history and your server together."),
    TMDB_CATALOG("tmdb_catalog", true, "TMDB catalog search", "Search The Movie Database once a key is saved. Search words are sent to TMDB."),
    PROVIDER_MODULE_PEACOCK("provider_module_peacock", true, "Peacock module", "Use measured Peacock links and title reading."),
    PROVIDER_MODULE_PRIME_VIDEO("provider_module_prime_video", true, "Prime Video module", "Use measured Prime Video links and title reading."),
    PROVIDER_MODULE_YOUTUBE("provider_module_youtube", true, "YouTube module", "Use measured YouTube links and title reading."),
    PROVIDER_MODULE_PARAMOUNT_PLUS("provider_module_paramount_plus", true, "Paramount+ module", "Use measured Paramount+ links and title reading."),
    OCR_OBSERVATION("ocr_observation", false, "Screen reading (OCR)", "Opt-in screen text matching for watch history.", experimental = true),
    FOCUSED_TILE_OBSERVATION("focused_tile_observation", false, "Focused tile observation", "Use the focused tile as watch evidence.", experimental = true),
    LOW_CONFIDENCE_REVIEW("low_confidence_review", false, "Review queue", "Send uncertain matches to a review row.", experimental = true),
    SETTINGS_KEY_CAPTURE(
        "settings_key_capture", false, "Capture Settings key",
        "Open Templar's quick menu from the remote's Settings key in any app. Off keeps Google's dashboard (and its Google Home panel) on that key. Needs the accessibility service on.",
        experimental = true,
    ),
    HOME_RETURN(
        "home_return", false, "Home opens Templar",
        "On Google TV Streamer the Home key can still open Google's launcher. When on, Templar brings itself back on top after a short Home press. Long-press Home (the Google Home dashboard) is left alone. Needs the accessibility service on and Templar set as Home app.",
        experimental = true,
    ),
    QUICK_MENU(
        "quick_menu", false, "Quick menu",
        "One left-side menu over any screen: Resume, Continue watching, Favourite shows, your apps, Change view, Rows, quick settings and Templar shortcuts, with Google Home, Google TV Home and Templar Home always at the bottom. Replaces the quick-settings panel while on. Menu or Settings key inside Templar.",
        experimental = true,
    ),
}

object FeatureFlags {

    private const val PREFS = "templar_feature_flags"

    private fun prefs(context: Context): SharedPreferences =
        context.applicationContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    fun isEnabled(context: Context, flag: Flag): Boolean =
        runCatching { prefs(context).getBoolean(flag.key, flag.defaultEnabled) }.getOrDefault(flag.defaultEnabled)

    fun set(context: Context, flag: Flag, enabled: Boolean) {
        prefs(context).edit().putBoolean(flag.key, enabled).apply()
    }

    /** Back to the built-in default (removes the stored override). */
    fun reset(context: Context, flag: Flag) {
        prefs(context).edit().remove(flag.key).apply()
    }

    /** Emits the current state of every flag now, and again whenever any flag changes. */
    fun observe(context: Context): Flow<Map<Flag, Boolean>> = callbackFlow {
        val p = prefs(context)
        fun snapshot() = Flag.entries.associateWith { isEnabled(context, it) }
        val listener = SharedPreferences.OnSharedPreferenceChangeListener { _, _ -> trySend(snapshot()) }
        p.registerOnSharedPreferenceChangeListener(listener)
        trySend(snapshot())
        awaitClose { p.unregisterOnSharedPreferenceChangeListener(listener) }
    }.distinctUntilChanged()

    /** Registers a callback for flag changes. Keep the returned listener and pass it to [unregister]. */
    fun register(context: Context, onChange: () -> Unit): SharedPreferences.OnSharedPreferenceChangeListener {
        val listener = SharedPreferences.OnSharedPreferenceChangeListener { _, _ -> onChange() }
        prefs(context).registerOnSharedPreferenceChangeListener(listener)
        return listener
    }

    fun unregister(context: Context, listener: SharedPreferences.OnSharedPreferenceChangeListener) {
        prefs(context).unregisterOnSharedPreferenceChangeListener(listener)
    }
}
