package com.firestarterpro.templartv.ui.home

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import android.widget.Toast
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.runtime.withFrameNanos
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.platform.LocalContext
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.tv.material3.MaterialTheme
import androidx.tv.material3.Text
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import com.firestarterpro.templartv.FeatureFlags
import com.firestarterpro.templartv.Flag
import com.firestarterpro.templartv.google.GoogleHomeHandoff
import com.firestarterpro.templartv.home.BigBoxHome
import com.firestarterpro.templartv.home.JellyfinTile
import com.firestarterpro.templartv.ui.VistaSignals
import com.firestarterpro.templartv.ui.components.AppContextMenu
import com.firestarterpro.templartv.jellyfin.JellyfinKind
import com.firestarterpro.templartv.ui.content.JellyfinScreen
import com.firestarterpro.templartv.ui.content.SearchScreen

@Composable
fun HomeScreen(
    onOpenQuickSettings: () -> Unit = {},
    viewModel: HomeViewModel = viewModel(),
) {
    val apps by viewModel.apps.collectAsStateWithLifecycle()
    val sections by viewModel.sections.collectAsStateWithLifecycle()
    val favouritesSet by viewModel.favourites.collectAsStateWithLifecycle()
    val movies by viewModel.movies.collectAsStateWithLifecycle()
    val shows by viewModel.shows.collectAsStateWithLifecycle()
    val continueWatching by viewModel.continueWatching.collectAsStateWithLifecycle()
    val allContent by viewModel.allContent.collectAsStateWithLifecycle()

    val context = LocalContext.current
    val flags by remember { FeatureFlags.observe(context) }.collectAsStateWithLifecycle(initialValue = emptyMap())
    var bigBoxFailed by remember { mutableStateOf(false) }
    val bigBox = (flags[Flag.BIG_BOX_HOME] ?: Flag.BIG_BOX_HOME.defaultEnabled) && !bigBoxFailed
    fun on(f: Flag) = flags[f] ?: f.defaultEnabled
    val libraryTabs = on(Flag.JELLYFIN) && on(Flag.LIBRARY_TABS)
    val visibleTabs = if (libraryTabs) VistaTab.entries.filter { it != VistaTab.SPORTS || on(Flag.SPORTS_TAB) } else listOf(VistaTab.FOR_YOU)
    val moveHide = bigBox && on(Flag.APP_MOVE_HIDE)
    val openGoogleHome = {
        if (!GoogleHomeHandoff.openGoogleHome(context)) {
            Toast.makeText(context, "Hold the Home button on your remote to open the Google Home panel.", Toast.LENGTH_LONG).show()
        }
    }

    var tab by remember { mutableStateOf(VistaTab.FOR_YOU) }
    var searchOpen by remember { mutableStateOf(false) }
    var searchInitialQuery by remember { mutableStateOf("") }
    LaunchedEffect(Unit) {
        com.firestarterpro.templartv.home.HomeActions.openSearch.collect { q ->
            searchInitialQuery = q
            searchOpen = true
        }
    }
    var menuApp by remember { mutableStateOf<com.firestarterpro.templartv.domain.AppEntry?>(null) }
    var moveAppRequest by remember { mutableStateOf<String?>(null) }
    val bigBoxVm: com.firestarterpro.templartv.home.BigBoxViewModel = viewModel()
    val onMoveApp: (com.firestarterpro.templartv.domain.AppEntry) -> Unit = { app -> moveAppRequest = app.packageName }
    val onHideApp: (com.firestarterpro.templartv.domain.AppEntry) -> Unit = { app -> bigBoxVm.hideApp(app.packageName) }
    val topBarFocus = remember { FocusRequester() }
    val contentFocus = remember { FocusRequester() }
    val resetSignal by VistaSignals.reset.collectAsStateWithLifecycle()

    LaunchedEffect(resetSignal) {
        if (resetSignal > 0) {
            tab = VistaTab.FOR_YOU
            searchOpen = false
        }
    }

    val scope = rememberCoroutineScope()
    // Moving along the bar selects every tab on the way, so only one that stays open counts as used.
    LaunchedEffect(tab) {
        delay(3_000)
        JellyfinTile.saveLastTab(context, tab)
    }
    val launchFromHome: (com.firestarterpro.templartv.domain.AppEntry) -> Unit = { app ->
        val library = JellyfinTile.target(app.packageName, on(Flag.JELLYFIN_TILE_LIBRARY), visibleTabs, JellyfinTile.lastTab(context))
        if (library == null) viewModel.launch(app) else scope.launch {
            // Focus goes to the bar before the tile disappears. Left alone it would land on the first tab and select it.
            runCatching { topBarFocus.requestFocus() }
            withFrameNanos { }
            tab = library
            withFrameNanos { }
            withFrameNanos { }
            runCatching { topBarFocus.requestFocus() }
        }
    }

    val favouriteApps = remember(apps, favouritesSet) { apps.filter { it.packageName in favouritesSet } }

    Box(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background)) {
        // A library tab that was just switched off falls back to Templar TV.
        val shownTab = if (tab in visibleTabs) tab else VistaTab.FOR_YOU
        when (shownTab) {
            VistaTab.FOR_YOU -> if (bigBox) {
                BigBoxHome(
                    apps = apps,
                    cards = allContent,
                    continueCards = continueWatching,
                    favouriteApps = favouritesSet,
                    onLaunchApp = launchFromHome,
                    onLaunchCard = viewModel::launchContent,
                    onAppLongPress = { menuApp = it },
                    moveAppRequest = moveAppRequest,
                    onMoveAppHandled = { moveAppRequest = null },
                    onOpenSearch = { searchOpen = true },
                    onFailed = { bigBoxFailed = true },
                    topBarFocus = topBarFocus,
                    contentFocus = contentFocus,
                    resetSignal = resetSignal,
                )
            } else if (sections.isEmpty()) Loading() else HomeTab(
                    sections = sections,
                    favourites = favouritesSet,
                    onLaunch = launchFromHome,
                    onLaunchContent = viewModel::launchContent,
                    onAppLongPress = { menuApp = it },
                    topBarFocus = topBarFocus,
                    contentFocus = contentFocus,
                    resetSignal = resetSignal,
                )

            VistaTab.MOVIES -> JellyfinScreen("My Movies", JellyfinKind.MOVIE, contentFocus)
            VistaTab.SHOWS -> JellyfinScreen("My Shows", JellyfinKind.SERIES, contentFocus)
            VistaTab.MUSIC -> JellyfinScreen("My Music", JellyfinKind.ALBUM, contentFocus)
            VistaTab.SPORTS -> JellyfinScreen("My Sports", JellyfinKind.SPORTS, contentFocus)
        }

        VistaTopBar(
            selected = shownTab,
            onSelect = { tab = it },
            tabs = visibleTabs,
            onOpenQuickSettings = onOpenQuickSettings,
            onOpenSearch = { searchOpen = true },
            onOpenGoogleHome = openGoogleHome,
            modifier = Modifier.align(Alignment.TopStart),
            barFocusRequester = topBarFocus,
            contentFocus = contentFocus,
        )

        val closeSearch: () -> Unit = {
            searchOpen = false
            searchInitialQuery = ""
            // Focus was inside Search, so hand it back to the top bar once Search is gone.
            scope.launch {
                withFrameNanos { }
                runCatching { topBarFocus.requestFocus() }
            }
        }
        if (searchOpen) {
            if (com.firestarterpro.templartv.FeatureFlags.isEnabled(context, com.firestarterpro.templartv.Flag.UNIFIED_SEARCH)) {
                com.firestarterpro.templartv.search.UnifiedSearchScreen(
                    apps = apps,
                    content = allContent,
                    initialQuery = searchInitialQuery,
                    onLaunchApp = viewModel::launch,
                    onLaunchContent = viewModel::launchContent,
                    onDismiss = closeSearch,
                )
            } else {
                SearchScreen(
                    apps = apps,
                    content = allContent,
                    onLaunchApp = viewModel::launch,
                    onLaunchContent = viewModel::launchContent,
                    onDismiss = closeSearch,
                )
            }
        }

        AppContextMenu(
            app = menuApp,
            isFavourite = menuApp?.packageName in favouritesSet,
            onDismiss = { menuApp = null },
            onOpen = viewModel::launch,
            onToggleFavourite = viewModel::toggleFavourite,
            onAppInfo = viewModel::openAppInfo,
            onUninstall = viewModel::uninstall,
            onMove = if (moveHide && tab == VistaTab.FOR_YOU) onMoveApp else null,
            onHide = if (moveHide && tab == VistaTab.FOR_YOU) onHideApp else null,
        )
    }
}

@Composable
private fun Loading() {
    Box(Modifier.fillMaxSize()) {
        Text(
            text = "Loading…",
            style = MaterialTheme.typography.titleMedium,
            color = MaterialTheme.colorScheme.onBackground,
            modifier = Modifier.align(Alignment.Center),
        )
    }
}
