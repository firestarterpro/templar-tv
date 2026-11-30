package com.firestarterpro.templartv.shortcuts

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.input.key.KeyEventType
import androidx.compose.ui.input.key.onPreviewKeyEvent
import androidx.compose.ui.input.key.type
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.tv.material3.Button
import androidx.tv.material3.MaterialTheme
import androidx.tv.material3.Text
import com.firestarterpro.templartv.data.TemplarData
import com.firestarterpro.templartv.data.shortcuts.Chords
import com.firestarterpro.templartv.data.shortcuts.ShortcutAction
import com.firestarterpro.templartv.data.shortcuts.ShortcutBinding
import com.firestarterpro.templartv.data.shortcuts.ShortcutScope
import com.firestarterpro.templartv.ui.theme.VistaTheme
import kotlinx.coroutines.launch

/** Non-exported shortcut editor: list, add by next key, choose action, replace conflict, remove, restore defaults. */
class ShortcutsActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            VistaTheme {
                ShortcutsScreen()
            }
        }
    }
}

@Composable
private fun ShortcutsScreen() {
    val context = LocalContext.current
    val data = remember { TemplarData.get(context) }
    val profileId by data.profiles.activeProfileId.collectAsState()
    val bindings by data.shortcuts.observe(profileId).collectAsState(initial = emptyList())
    val scope = rememberCoroutineScope()

    var capturing by remember { mutableStateOf(false) }
    var capturedChord by remember { mutableStateOf<String?>(null) }
    var pendingAction by remember { mutableStateOf<ShortcutAction?>(null) }
    var conflictBinding by remember { mutableStateOf<ShortcutBinding?>(null) }
    var status by remember { mutableStateOf("") }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(Color(0xFF10131A))
            .padding(32.dp)
            .onPreviewKeyEvent { event ->
                if (!capturing || event.type != KeyEventType.KeyDown) return@onPreviewKeyEvent false
                val native = event.nativeKeyEvent
                val chord = KeyChord.chordFor(
                    native.keyCode,
                    native.isCtrlPressed,
                    native.isAltPressed,
                    native.isShiftPressed,
                    native.isMetaPressed,
                ) ?: return@onPreviewKeyEvent true
                capturing = false
                if (!Chords.isAllowed(chord, ShortcutScope.IN_APP)) {
                    status = "$chord is reserved for the system or Gemini and cannot be bound."
                } else {
                    capturedChord = chord
                    status = ""
                }
                true
            },
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Text("Keyboard shortcuts", style = MaterialTheme.typography.headlineMedium, color = Color.White)
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Button(onClick = { capturing = true; status = "Press any key or chord..." }) {
                Text(if (capturing) "Waiting for key..." else "Add shortcut")
            }
            Button(onClick = {
                scope.launch {
                    data.shortcuts.seedDefaults(profileId)
                    status = "Default shortcuts restored."
                }
            }) {
                Text("Restore defaults")
            }
        }
        if (status.isNotEmpty()) {
            Text(status, style = MaterialTheme.typography.bodyLarge, color = Color(0xFF9CD4FF))
        }
        LazyColumn(verticalArrangement = Arrangement.spacedBy(8.dp)) {
            items(bindings, key = { it.id }) { binding ->
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                ) {
                    Column {
                        Text(binding.chord, style = MaterialTheme.typography.titleMedium, color = Color.White)
                        Text(
                            "${binding.action.name}${if (binding.arg.isNotEmpty()) " (${binding.arg})" else ""}",
                            style = MaterialTheme.typography.bodySmall,
                            color = Color.White.copy(alpha = 0.7f),
                        )
                    }
                    Button(onClick = {
                        scope.launch { data.shortcuts.unbind(binding.id) }
                    }) {
                        Text("Remove")
                    }
                }
            }
        }
    }

    capturedChord?.let { chord ->
        Box(
            modifier = Modifier
                .fillMaxSize()
                .background(Color.Black.copy(alpha = 0.78f))
                .padding(32.dp),
            contentAlignment = Alignment.Center,
        ) {
            Column(
                modifier = Modifier
                    .widthIn(max = 520.dp)
                    .background(Color(0xFF151923))
                    .padding(24.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                Text("Choose action for $chord", style = MaterialTheme.typography.headlineSmall, color = Color.White)
                LazyColumn(
                    modifier = Modifier.weight(1f, fill = false),
                    verticalArrangement = Arrangement.spacedBy(6.dp),
                ) {
                    items(ShortcutAction.entries) { action ->
                        Button(
                            onClick = {
                                val existing = bindings.firstOrNull {
                                    it.scope == ShortcutScope.IN_APP && Chords.canonical(it.chord) == chord
                                }
                                if (existing != null) {
                                    pendingAction = action
                                    conflictBinding = existing
                                } else {
                                    capturedChord = null
                                    scope.launch { data.shortcuts.bind(profileId, chord, ShortcutScope.IN_APP, action) }
                                }
                            },
                            modifier = Modifier.fillMaxWidth(),
                        ) {
                            Text(action.name)
                        }
                    }
                }
                Button(onClick = { capturedChord = null }) { Text("Cancel") }
            }
        }
    }

    val conflict = conflictBinding
    val action = pendingAction
    val chord = capturedChord
    if (conflict != null && action != null && chord != null) {
        Box(
            modifier = Modifier
                .fillMaxSize()
                .background(Color.Black.copy(alpha = 0.82f))
                .padding(32.dp),
            contentAlignment = Alignment.Center,
        ) {
            Column(
                modifier = Modifier
                    .widthIn(max = 480.dp)
                    .background(Color(0xFF151923))
                    .padding(24.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                Text("Replace $chord?", style = MaterialTheme.typography.headlineSmall, color = Color.White)
                Text("Already used for ${conflict.action.name}. Replace?", style = MaterialTheme.typography.bodyMedium, color = Color.White)
                Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    Button(onClick = {
                        conflictBinding = null
                        pendingAction = null
                        capturedChord = null
                        scope.launch { data.shortcuts.bind(profileId, chord, ShortcutScope.IN_APP, action) }
                    }) { Text("Replace") }
                    Button(onClick = { conflictBinding = null; pendingAction = null }) { Text("Cancel") }
                }
            }
        }
    }
}
