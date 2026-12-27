package com.firestarterpro.templartv.search

import android.content.Intent
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.background
import androidx.compose.foundation.focusGroup
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.FocusDirection
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusProperties
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.input.key.Key
import androidx.compose.ui.input.key.KeyEventType
import androidx.compose.ui.input.key.key
import androidx.compose.ui.input.key.onPreviewKeyEvent
import androidx.compose.ui.input.key.type
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.text.TextRange
import androidx.compose.ui.text.input.TextFieldValue
import androidx.compose.ui.unit.dp
import androidx.tv.material3.Button
import androidx.tv.material3.MaterialTheme
import androidx.tv.material3.Text
import com.firestarterpro.templartv.FeatureFlags
import com.firestarterpro.templartv.Flag
import com.firestarterpro.templartv.data.TemplarData
import com.firestarterpro.templartv.data.settings.SettingKeys
import com.firestarterpro.templartv.domain.AppEntry
import com.firestarterpro.templartv.domain.ContentCard
import com.firestarterpro.templartv.jellyfin.JellyfinClient
import com.firestarterpro.templartv.jellyfin.JellyfinConfig
import com.firestarterpro.templartv.jellyfin.JellyfinPlayerActivity
import com.firestarterpro.templartv.observation.ProviderCatalog
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

@Composable
fun UnifiedSearchScreen(
    apps: List<AppEntry>,
    content: List<ContentCard>,
    initialQuery: String = "",
    onLaunchApp: (AppEntry) -> Unit,
    onLaunchContent: (ContentCard) -> Unit,
    onDismiss: () -> Unit,
) {
    val context = LocalContext.current
    val focusManager = LocalFocusManager.current
    val scope = rememberCoroutineScope()

    // The cursor starts after typed-to-open text, so the next key is appended.
    var field by remember(initialQuery) { mutableStateOf(TextFieldValue(initialQuery, TextRange(initialQuery.length))) }
    val query = field.text
    var results by remember { mutableStateOf<List<SearchResult>>(emptyList()) }
    var note by remember { mutableStateOf("") }
    var showTmdbSetup by remember { mutableStateOf(false) }

    // Search is drawn over the home screen: it has to take focus, keep it, and take Back.
    val fieldFocus = remember { FocusRequester() }
    BackHandler { onDismiss() }
    LaunchedEffect(Unit) { runCatching { fieldFocus.requestFocus() } }

    LaunchedEffect(query) {
        if (query.isBlank()) {
            results = emptyList()
            note = ""
            return@LaunchedEffect
        }
        delay(300)
        val data = TemplarData.get(context)
        val pid = data.profiles.activeProfileId.value
        val subsRaw = data.profiles.setting(pid, SettingKeys.SUBSCRIPTIONS) ?: SettingKeys.defaults[SettingKeys.SUBSCRIPTIONS].orEmpty()
        val subscribed = SearchRanker.parseSubscriptions(subsRaw)

        val local = LocalSources(context, apps, content).search(query)
        val jfConfig = JellyfinConfig(context)
        val jfItems = if (jfConfig.isConfigured && FeatureFlags.isEnabled(context, Flag.JELLYFIN)) {
            JellyfinClient.search(jfConfig, query).getOrDefault(emptyList()).map { item ->
                val link = if (item.type == "Movie" || item.type == "Episode" || item.type == "Video") {
                    LinkKind.PLAY_IN_TEMPLAR
                } else {
                    LinkKind.INFO_ONLY
                }
                SearchResult(
                    title = item.title,
                    source = SearchSourceId.JELLYFIN,
                    link = link,
                    type = item.type,
                    providerId = "jellyfin",
                    artwork = item.imageUrl,
                    ref = item.id,
                )
            }
        } else {
            emptyList()
        }

        val tmdbConfig = TmdbConfig(context)
        val tmdbItems = if (tmdbConfig.isConfigured && FeatureFlags.isEnabled(context, Flag.TMDB_CATALOG)) {
            TmdbClient.search(tmdbConfig.token, query, subscribed).fold(
                onSuccess = { note = ""; it },
                onFailure = { note = "TMDB: ${it.message}"; emptyList() },
            )
        } else {
            emptyList()
        }

        results = SearchRanker.rank(query, local + jfItems + tmdbItems, subscribed)
    }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(Color(0xFF0E1117))
            .padding(28.dp)
            .focusProperties { exit = { FocusRequester.Cancel } }
            .focusGroup(),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            Text("Search", style = MaterialTheme.typography.headlineMedium, color = Color.White)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(onClick = { showTmdbSetup = !showTmdbSetup }) {
                    Text(if (TmdbConfig(context).isConfigured) "TMDB key" else "Add TMDB key")
                }
                Button(onClick = onDismiss) { Text("Close") }
            }
        }

        if (showTmdbSetup) {
            TmdbSetupBanner(onSaved = { showTmdbSetup = false })
        }

        BasicTextField(
            value = field,
            onValueChange = { field = it },
            singleLine = true,
            textStyle = MaterialTheme.typography.titleMedium.copy(color = Color.White),
            modifier = Modifier
                .fillMaxWidth()
                .focusRequester(fieldFocus)
                .background(Color(0xFF1A202C))
                .padding(14.dp)
                .onPreviewKeyEvent { ev ->
                    val direction = when (ev.key) {
                        Key.DirectionDown -> FocusDirection.Down
                        Key.DirectionUp -> FocusDirection.Up
                        else -> null
                    }
                    if (ev.type == KeyEventType.KeyDown && direction != null) {
                        focusManager.moveFocus(direction)
                        true
                    } else {
                        false
                    }
                },
        )

        if (note.isNotEmpty()) {
            Text(note, style = MaterialTheme.typography.bodySmall, color = Color(0xFFFFB74D))
        }

        LazyColumn(
            modifier = Modifier.weight(1f),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            items(results) { r ->
                val actionLabel = when (r.link) {
                    LinkKind.OPEN_TITLE -> "Opens the title"
                    LinkKind.OPEN_APP -> "Opens ${ProviderCatalog.displayName(r.providerId).ifEmpty { r.providerId }}"
                    LinkKind.PLAY_IN_TEMPLAR -> "Plays here"
                    LinkKind.INFO_ONLY -> if (r.source == SearchSourceId.JELLYFIN) "Info only · Open it from My Shows or My Music" else "Info only"
                }
                val rentSuffix = if (r.rentOrBuy) " · Rent/Buy" else ""
                Button(
                    onClick = {
                        when (r.source) {
                            SearchSourceId.APP -> { apps.firstOrNull { it.packageName == r.ref }?.let(onLaunchApp) }
                            SearchSourceId.PROVIDER_ROW -> { content.firstOrNull { it.id.toString() == r.ref }?.let(onLaunchContent) }
                            SearchSourceId.JELLYFIN -> {
                                if (r.link == LinkKind.PLAY_IN_TEMPLAR) {
                                    val cfg = JellyfinConfig(context)
                                    val jfItem = r.toJellyfinItem()
                                    JellyfinPlayerActivity.play(context, cfg, listOf(jfItem), jfItem)
                                }
                            }
                            else -> {
                                val pkg = ProviderCatalog.packagesFor(r.providerId).firstOrNull { p ->
                                    context.packageManager.getLeanbackLaunchIntentForPackage(p) != null
                                }
                                if (pkg != null) {
                                    val intent = context.packageManager.getLeanbackLaunchIntentForPackage(pkg)
                                        ?.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                                    if (intent != null) runCatching { context.startActivity(intent) }
                                }
                            }
                        }
                    },
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Column(modifier = Modifier.fillMaxWidth()) {
                        Text(r.title, style = MaterialTheme.typography.titleMedium)
                        Text("${r.source.name} · $actionLabel$rentSuffix", style = MaterialTheme.typography.bodySmall)
                    }
                }
            }
        }

        if (TmdbConfig(context).isConfigured) {
            Text(TmdbClient.ATTRIBUTION, style = MaterialTheme.typography.bodySmall, color = Color.White.copy(alpha = 0.6f))
        }
    }
}

@Composable
private fun TmdbSetupBanner(onSaved: () -> Unit) {
    val context = LocalContext.current
    val server = remember { TmdbSetupServer(context) { onSaved() } }
    DisposableEffect(Unit) {
        server.start()
        onDispose { server.stop() }
    }
    Text(
        "Open ${server.localUrl()} on your phone or PC and enter code ${server.code} to save your TMDB Read Access Token.",
        style = MaterialTheme.typography.bodyMedium,
        color = Color(0xFF9CD4FF),
    )
}
