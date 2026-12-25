package com.firestarterpro.templartv.ui.content

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.background
import androidx.compose.foundation.focusable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.itemsIndexed
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusProperties
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.tv.material3.ClickableSurfaceDefaults
import androidx.tv.material3.MaterialTheme
import androidx.tv.material3.Surface
import androidx.tv.material3.Text
import coil.compose.AsyncImage
import com.firestarterpro.templartv.FeatureFlags
import com.firestarterpro.templartv.Flag
import com.firestarterpro.templartv.companion.CompanionController
import com.firestarterpro.templartv.jellyfin.JellyfinClient
import com.firestarterpro.templartv.jellyfin.JellyfinSetupServer
import com.firestarterpro.templartv.jellyfin.JellyfinConfig
import com.firestarterpro.templartv.jellyfin.JellyfinItem
import com.firestarterpro.templartv.jellyfin.JellyfinKind
import com.firestarterpro.templartv.jellyfin.JellyfinPlayerActivity
import com.firestarterpro.templartv.jellyfin.JellyfinSyncRules

private sealed interface JfState {
    object Loading : JfState
    object NeedsSetup : JfState
    data class Failed(val message: String) : JfState
    data class Ready(val items: List<JellyfinItem>) : JfState
}

/** One level of browsing: a series' seasons, a season's episodes or an album's tracks. */
private data class Level(val id: String, val title: String)

/**
 * My Movies, My Shows, My Music and My Sports: the personal Jellyfin library, browsed and played inside
 * Templar TV. Without a server key it shows a setup form (key stays on this device, never in git).
 */
@Composable
fun JellyfinScreen(
    title: String,
    kind: JellyfinKind,
    contentFocus: FocusRequester,
    modifier: Modifier = Modifier,
) {
    val context = LocalContext.current
    val config = remember { JellyfinConfig(context) }
    var state by remember { mutableStateOf<JfState>(if (config.isConfigured) JfState.Loading else JfState.NeedsSetup) }
    var editing by remember { mutableStateOf(false) }
    var reload by remember { mutableStateOf(0) }
    var stack by remember { mutableStateOf(listOf<Level>()) }
    // Whose watch progress this TV saves. Music is not synced, so it says nothing there.
    val syncs = remember { kind != JellyfinKind.ALBUM && FeatureFlags.isEnabled(context, Flag.JELLYFIN_SYNC) }
    var savedAs by remember { mutableStateOf(JellyfinSyncRules.savedAs(config.userName)) }

    // Opening a show or album swaps the whole grid. If the focused tile just vanished, Android
    // moves focus to the first tab ("Templar TV"), and tabs select on focus, so the tab changed.
    // The title holds focus while the next level loads, then hands it to the first tile.
    val holder = remember { FocusRequester() }
    var holding by remember { mutableStateOf(false) }
    var pending by remember { mutableStateOf<List<Level>?>(null) }
    fun go(next: List<Level>) {
        holding = true
        pending = next
    }
    // Runs after the title became focusable: take focus first, then change level.
    LaunchedEffect(pending) {
        val next = pending ?: return@LaunchedEffect
        kotlinx.coroutines.yield()
        runCatching { holder.requestFocus() }
        stack = next
        pending = null
    }

    BackHandler(enabled = stack.isNotEmpty() && !editing) { go(stack.dropLast(1)) }

    LaunchedEffect(reload, stack) {
        if (!config.isConfigured) { state = JfState.NeedsSetup; return@LaunchedEffect }
        state = JfState.Loading
        val level = stack.lastOrNull()
        val result = if (level == null) JellyfinClient.list(config, kind) else JellyfinClient.children(config, level.id)
        state = result.fold(
            onSuccess = { JfState.Ready(it) },
            onFailure = { JfState.Failed(it.message ?: "Couldn't reach Jellyfin") },
        )
        savedAs = JellyfinSyncRules.savedAs(config.userName)
        // After moving between levels, put focus on the first tile (never on first open of the tab:
        // that would pull focus off the tabs).
        if (holding) {
            kotlinx.coroutines.delay(50)
            runCatching { contentFocus.requestFocus() }
            holding = false
        }
    }

    Column(modifier.fillMaxSize().padding(top = 96.dp)) {
        Text(
            text = (listOf(title) + stack.map { it.title }).joinToString("  ›  "),
            style = MaterialTheme.typography.headlineMedium,
            fontWeight = FontWeight.Bold,
            color = MaterialTheme.colorScheme.onBackground,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
            modifier = Modifier
                .padding(start = 48.dp, end = 48.dp, bottom = 8.dp)
                .focusRequester(holder)
                .focusProperties { canFocus = holding }
                .focusable(),
        )
        if (syncs && savedAs.isNotEmpty()) {
            Text(
                savedAs,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onBackground.copy(alpha = 0.6f),
                modifier = Modifier.padding(start = 48.dp, end = 48.dp, bottom = 4.dp),
            )
        }
        val s = state
        when {
            editing || s is JfState.NeedsSetup -> SetupForm(config, contentFocus, onDone = { editing = false; reload++ }, onCancel = if (s is JfState.NeedsSetup) null else ({ editing = false }))
            s is JfState.Loading -> Centered("Loading…")
            s is JfState.Failed -> Column(Modifier.fillMaxSize().padding(48.dp), verticalArrangement = Arrangement.spacedBy(16.dp)) {
                Text(s.message, style = MaterialTheme.typography.titleMedium, color = MaterialTheme.colorScheme.onBackground)
                Button("Try again", Modifier.focusRequester(contentFocus)) { reload++ }
                Button("Server settings") { editing = true }
            }
            s is JfState.Ready -> {
                if (s.items.isEmpty()) {
                    Column(Modifier.fillMaxSize().padding(48.dp), verticalArrangement = Arrangement.spacedBy(16.dp)) {
                        Text(
                            if (kind == JellyfinKind.SPORTS && stack.isEmpty()) "Nothing here yet. Recorded games show up from a Jellyfin library named Sports."
                            else "Nothing here yet.",
                            style = MaterialTheme.typography.titleMedium,
                            color = MaterialTheme.colorScheme.onBackground,
                        )
                        Button("Server settings", Modifier.focusRequester(contentFocus)) { editing = true }
                    }
                } else {
                    val firstType = s.items.first().type
                    val ratio = when (firstType) {
                        "Episode", "Video" -> 16f / 9f
                        "MusicAlbum", "Audio" -> 1f
                        else -> 2f / 3f
                    }
                    val minCell = if (firstType == "Episode" || firstType == "Video") 260.dp else 168.dp
                    LazyVerticalGrid(
                        columns = GridCells.Adaptive(minSize = minCell),
                        contentPadding = PaddingValues(start = 48.dp, end = 48.dp, top = 12.dp, bottom = 40.dp),
                        horizontalArrangement = Arrangement.spacedBy(20.dp),
                        verticalArrangement = Arrangement.spacedBy(20.dp),
                    ) {
                        itemsIndexed(s.items, key = { _, it -> it.id }) { index, item ->
                            PosterTile(
                                item, ratio,
                                Modifier.then(if (index == 0) Modifier.focusRequester(contentFocus) else Modifier),
                            ) {
                                if (item.isFolder) go(stack + Level(item.id, item.title))
                                // A recording plays on its own; it never rolls into the next one.
                                else JellyfinPlayerActivity.play(context, config, if (stack.isEmpty() || item.type == "Video") listOf(item) else s.items, item)
                            }
                        }
                        if (stack.isEmpty()) item(key = "settings") {
                            Button("Server settings") { editing = true }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun PosterTile(item: JellyfinItem, ratio: Float, modifier: Modifier, onClick: () -> Unit) {
    Column(modifier, verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Surface(
            onClick = onClick,
            modifier = Modifier.fillMaxWidth().aspectRatio(ratio),
            shape = ClickableSurfaceDefaults.shape(RoundedCornerShape(10.dp)),
            colors = ClickableSurfaceDefaults.colors(containerColor = MaterialTheme.colorScheme.surfaceVariant),
        ) {
            val ctx = LocalContext.current
            val key = remember { JellyfinConfig(ctx).apiKey }
            if (item.imageUrl.isEmpty()) {
                // Recordings have no picture on purpose, so the tile itself carries the title.
                Box(Modifier.fillMaxSize().padding(12.dp), contentAlignment = Alignment.Center) {
                    Text(
                        item.title,
                        maxLines = 3,
                        overflow = TextOverflow.Ellipsis,
                        textAlign = TextAlign.Center,
                        style = MaterialTheme.typography.titleMedium,
                    )
                }
            } else AsyncImage(
                model = remember(item.imageUrl) {
                    coil.request.ImageRequest.Builder(ctx).data(item.imageUrl)
                        .addHeader("Authorization", JellyfinClient.authHeader(key)).build()
                },
                contentDescription = item.title,
                contentScale = ContentScale.Crop,
                modifier = Modifier.fillMaxSize(),
            )
        }
        Text(item.title, maxLines = 1, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onBackground)
        if (item.subtitle.isNotEmpty()) {
            Text(item.subtitle, maxLines = 1, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onBackground.copy(alpha = 0.6f))
        }
    }
}

@Composable
private fun SetupForm(config: JellyfinConfig, contentFocus: FocusRequester, onDone: () -> Unit, onCancel: (() -> Unit)?) {
    var url by remember { mutableStateOf(config.serverUrl) }
    var key by remember { mutableStateOf(config.apiKey) }
    // Easier than the remote: a small web page on the LAN, open only while this form shows.
    val server = remember {
        JellyfinSetupServer(config.serverUrl, onSave = { u, k ->
            config.serverUrl = u
            config.apiKey = k
            android.os.Handler(android.os.Looper.getMainLooper()).post { onDone() }
        })
    }
    val ctx = LocalContext.current
    val webSetup = remember { FeatureFlags.isEnabled(ctx, Flag.JELLYFIN_WEB_SETUP) }
    DisposableEffect(server, webSetup) {
        if (webSetup) server.start()
        onDispose { server.stop() }
    }
    val ip = remember { if (webSetup) CompanionController.lanAddresses().firstOrNull() else null }
    Column(Modifier.fillMaxSize().padding(horizontal = 48.dp, vertical = 16.dp).width(960.dp), verticalArrangement = Arrangement.spacedBy(14.dp)) {
        Text(
            "Connect to your Jellyfin server. The key is saved on this TV only.",
            style = MaterialTheme.typography.titleMedium,
            color = MaterialTheme.colorScheme.onBackground,
        )
        val savedAs = remember { if (FeatureFlags.isEnabled(ctx, Flag.JELLYFIN_SYNC)) JellyfinSyncRules.savedAs(config.userName) else "" }
        if (savedAs.isNotEmpty()) {
            Text(
                "$savedAs. Templar picked this user automatically.",
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onBackground.copy(alpha = 0.7f),
            )
        }
        if (ip != null) {
            Text(
                "Easiest: on your phone or PC, open  http://$ip:${JellyfinSetupServer.PORT}  and enter code  ${server.code}",
                style = MaterialTheme.typography.titleLarge,
                color = MaterialTheme.colorScheme.primary,
            )
            Text("Or type them here with the remote:", style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onBackground.copy(alpha = 0.7f))
        }
        Field("Server address, for example ${JellyfinConfig.URL_HINT}", url, { url = it }, Modifier.focusRequester(contentFocus))
        Field("API key (Jellyfin dashboard > API Keys)", key, { key = it }, secret = true)
        Button("Save and load") {
            config.serverUrl = url
            config.apiKey = key
            onDone()
        }
        if (onCancel != null) Button("Cancel") { onCancel() }
    }
}

@Composable
private fun Field(label: String, value: String, onChange: (String) -> Unit, modifier: Modifier = Modifier, secret: Boolean = false) {
    Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Text(label, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onBackground.copy(alpha = 0.7f))
        Box(
            Modifier
                .width(640.dp)
                .background(MaterialTheme.colorScheme.surfaceVariant, RoundedCornerShape(10.dp))
                .padding(horizontal = 16.dp, vertical = 12.dp),
        ) {
            BasicTextField(
                value = value,
                onValueChange = onChange,
                singleLine = true,
                // The key is masked on screen so it isn't shown to the room.
                visualTransformation = if (secret) PasswordVisualTransformation() else VisualTransformation.None,
                textStyle = TextStyle(fontSize = 20.sp, color = MaterialTheme.colorScheme.onSurface),
                cursorBrush = SolidColor(MaterialTheme.colorScheme.primary),
                modifier = modifier.fillMaxWidth(),
            )
        }
    }
}

@Composable
private fun Button(label: String, modifier: Modifier = Modifier, onClick: () -> Unit) {
    Surface(
        onClick = onClick,
        modifier = modifier.width(320.dp),
        shape = ClickableSurfaceDefaults.shape(RoundedCornerShape(12.dp)),
        colors = ClickableSurfaceDefaults.colors(
            containerColor = MaterialTheme.colorScheme.surfaceVariant,
            focusedContainerColor = MaterialTheme.colorScheme.primary,
            contentColor = MaterialTheme.colorScheme.onSurface,
            focusedContentColor = MaterialTheme.colorScheme.onPrimary,
        ),
    ) {
        Text(label, style = MaterialTheme.typography.titleMedium, modifier = Modifier.padding(horizontal = 20.dp, vertical = 14.dp))
    }
}

@Composable
private fun Centered(text: String) {
    Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
        Text(text, style = MaterialTheme.typography.titleMedium, color = MaterialTheme.colorScheme.onBackground.copy(alpha = 0.6f))
    }
}
