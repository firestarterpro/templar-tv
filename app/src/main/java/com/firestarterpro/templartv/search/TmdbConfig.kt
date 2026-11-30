package com.firestarterpro.templartv.search

import android.content.Context

/** Stores the TMDB API Read Access Token on this device only (excluded from backups, never in git). */
class TmdbConfig(context: Context) {
    private val prefs = context.applicationContext.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)

    var token: String
        get() = prefs.getString(KEY_TOKEN, "").orEmpty().trim()
        set(v) { prefs.edit().putString(KEY_TOKEN, v.trim()).apply() }

    val isConfigured: Boolean get() = token.isNotEmpty()

    companion object {
        const val PREFS_NAME = "templar_tmdb"
        private const val KEY_TOKEN = "token"
    }
}
