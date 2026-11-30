package com.firestarterpro.templartv.backup

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.tv.material3.Button
import androidx.tv.material3.MaterialTheme
import androidx.tv.material3.Text
import com.firestarterpro.templartv.ui.theme.VistaTheme
import kotlinx.coroutines.launch
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/** Non-exported screen to export and restore Templar TV layout backups locally. */
class BackupActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            VistaTheme {
                BackupScreen()
            }
        }
    }
}

@Composable
private fun BackupScreen() {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var files by remember { mutableStateOf(BackupStore.listBackups(context)) }
    var status by remember { mutableStateOf("") }
    var confirmFile by remember { mutableStateOf<File?>(null) }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(Color(0xFF10131A))
            .padding(32.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp),
    ) {
        Text("Backup and restore", style = MaterialTheme.typography.headlineMedium, color = Color.White)
        Text(
            "Saves layout, shelves, favourites, shortcuts and feature flags locally. Watch history and keys are never included.",
            style = MaterialTheme.typography.bodyMedium,
            color = Color.White.copy(alpha = 0.75f),
        )
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Button(onClick = {
                scope.launch {
                    val res = BackupStore.exportToFile(context)
                    status = res.fold(
                        onSuccess = { "Exported ${it.name}" },
                        onFailure = { "Export failed: ${it.message}" },
                    )
                    files = BackupStore.listBackups(context)
                }
            }) {
                Text("Export now")
            }
        }
        if (status.isNotEmpty()) {
            Text(status, style = MaterialTheme.typography.bodyLarge, color = Color(0xFF9CD4FF))
        }
        Spacer(Modifier.height(4.dp))
        Text("Saved backups (${files.size})", style = MaterialTheme.typography.titleMedium, color = Color.White)
        LazyColumn(verticalArrangement = Arrangement.spacedBy(8.dp)) {
            items(files, key = { it.absolutePath }) { file ->
                val date = SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.US).format(Date(file.lastModified()))
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                ) {
                    Column {
                        Text(file.name, style = MaterialTheme.typography.bodyLarge, color = Color.White)
                        Text("$date · ${file.length()} bytes", style = MaterialTheme.typography.bodySmall, color = Color.White.copy(alpha = 0.65f))
                    }
                    Button(onClick = { confirmFile = file }) {
                        Text("Restore")
                    }
                }
            }
        }
    }

    confirmFile?.let { target ->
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
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                Text("Restore ${target.name}?", style = MaterialTheme.typography.headlineSmall, color = Color.White)
                Text(
                    "Current layout will be backed up automatically before merging this file.",
                    style = MaterialTheme.typography.bodyMedium,
                    color = Color.White.copy(alpha = 0.8f),
                )
                Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    Button(onClick = {
                        confirmFile = null
                        scope.launch {
                            val json = runCatching { target.readText(Charsets.UTF_8) }
                            status = json.fold(
                                onSuccess = { text ->
                                    BackupStore.restoreFromJson(context, text).fold(
                                        onSuccess = { "Restored ${target.name}" },
                                        onFailure = { "Restore failed: ${it.message}" },
                                    )
                                },
                                onFailure = { "Could not read file: ${it.message}" },
                            )
                            files = BackupStore.listBackups(context)
                        }
                    }) { Text("Restore") }
                    Button(onClick = { confirmFile = null }) { Text("Cancel") }
                }
            }
        }
    }
}
