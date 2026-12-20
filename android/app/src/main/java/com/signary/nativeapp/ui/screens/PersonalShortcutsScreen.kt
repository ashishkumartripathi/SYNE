package com.signary.nativeapp.ui.screens

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import com.signary.nativeapp.shortcuts.GestureSignatureDescriptor
import com.signary.nativeapp.shortcuts.PersonalShortcutRecord
import com.signary.nativeapp.shortcuts.ShortcutCollisionWarning
import com.signary.nativeapp.shortcuts.ShortcutPriority
import com.signary.nativeapp.ui.components.SignaryCard
import com.signary.nativeapp.ui.theme.SignaryColors

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun PersonalShortcutsScreen(
    shortcuts: List<PersonalShortcutRecord>,
    latestHandCount: Int,
    capturedSignature: GestureSignatureDescriptor?,
    collisions: List<ShortcutCollisionWarning>,
    feedbackMessage: String?,
    feedbackIsError: Boolean,
    onCaptureFromLiveCamera: () -> Unit,
    onSaveShortcut: (phrase: String, category: String, priority: ShortcutPriority) -> Unit,
    onUpdateShortcut: (id: String, phrase: String, priority: ShortcutPriority) -> Unit,
    onDeleteShortcut: (id: String) -> Unit,
    onTestSpeakPhrase: (String) -> Unit,
    onExportJson: () -> String,
    onImportJson: (String) -> Unit,
    onOpenCamera: () -> Unit,
) {
    val context = LocalContext.current
    var phrase by remember { mutableStateOf("") }
    var category by remember { mutableStateOf("Personal") }
    var priority by remember { mutableStateOf(ShortcutPriority.PERSONAL_FIRST) }
    var editingId by remember { mutableStateOf<String?>(null) }
    var editPhrase by remember { mutableStateOf("") }
    var editPriority by remember { mutableStateOf(ShortcutPriority.PERSONAL_FIRST) }
    var importJsonText by remember { mutableStateOf("") }
    var showBackupArea by remember { mutableStateOf(false) }

    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            SignaryCard {
                Column(modifier = Modifier.padding(16.dp)) {
                    Text(
                        "PERSONAL SHORTCUTS · ENCRYPTED VAULT",
                        style = MaterialTheme.typography.labelMedium,
                        color = SignaryColors.Brand600,
                    )
                    Spacer(Modifier.height(4.dp))
                    Text("My Gestures", style = MaterialTheme.typography.titleLarge)
                    Spacer(Modifier.height(4.dp))
                    Text(
                        "Bind your own gestures to complete everyday phrases, stored encrypted on this device and kept strictly separate from ASL and ISL dictionaries.",
                        style = MaterialTheme.typography.bodySmall,
                    )
                    Spacer(Modifier.height(10.dp))
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        OutlinedButton(onClick = onOpenCamera, shape = RoundedCornerShape(50)) {
                            Text("Open Camera")
                        }
                        OutlinedButton(
                            onClick = { showBackupArea = !showBackupArea },
                            shape = RoundedCornerShape(50),
                        ) {
                            Text(if (showBackupArea) "Hide Backup" else "Export / Import")
                        }
                    }
                }
            }
        }

        if (showBackupArea) {
            item {
                SignaryCard {
                    Column(modifier = Modifier.padding(16.dp)) {
                        Text("BACKUP & TRANSFER", style = MaterialTheme.typography.labelMedium, color = SignaryColors.Brand600)
                        Spacer(Modifier.height(6.dp))
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            OutlinedButton(
                                onClick = {
                                    val json = onExportJson()
                                    val cm = context.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
                                    cm.setPrimaryClip(ClipData.newPlainText("Syne Shortcuts JSON", json))
                                    importJsonText = json
                                },
                                shape = RoundedCornerShape(50),
                            ) {
                                Text("Copy Export JSON")
                            }
                        }
                        Spacer(Modifier.height(8.dp))
                        OutlinedTextField(
                            value = importJsonText,
                            onValueChange = { importJsonText = it },
                            label = { Text("Paste exported syne.personal_shortcuts.v1 JSON") },
                            minLines = 3,
                            maxLines = 5,
                            modifier = Modifier.fillMaxWidth(),
                        )
                        Spacer(Modifier.height(8.dp))
                        Button(
                            onClick = { onImportJson(importJsonText) },
                            enabled = importJsonText.isNotBlank(),
                            shape = RoundedCornerShape(50),
                        ) {
                            Text("Verify Checksum & Import")
                        }
                    }
                }
            }
        }

        item {
            SignaryCard {
                Column(modifier = Modifier.padding(16.dp)) {
                    Text("CREATE NEW SHORTCUT", style = MaterialTheme.typography.labelMedium, color = SignaryColors.Brand600)
                    Spacer(Modifier.height(8.dp))
                    OutlinedTextField(
                        value = phrase,
                        onValueChange = { phrase = it },
                        label = { Text("Phrase to speak or type") },
                        placeholder = { Text("e.g., Please give me a moment.") },
                        singleLine = true,
                        modifier = Modifier.fillMaxWidth(),
                    )
                    Spacer(Modifier.height(8.dp))
                    Text("Group", style = MaterialTheme.typography.labelSmall, color = SignaryColors.InkMuted)
                    Spacer(Modifier.height(4.dp))
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        listOf("Personal", "Introductions", "Assistance", "Work").forEach { grp ->
                            FilterChip(
                                selected = category == grp,
                                onClick = { category = grp },
                                label = { Text(grp) },
                                colors = FilterChipDefaults.filterChipColors(
                                    selectedContainerColor = SignaryColors.Brand100,
                                    selectedLabelColor = SignaryColors.Brand700,
                                ),
                            )
                        }
                    }
                    Spacer(Modifier.height(6.dp))
                    Text("Priority if similar to a standard sign", style = MaterialTheme.typography.labelSmall, color = SignaryColors.InkMuted)
                    Spacer(Modifier.height(4.dp))
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        ShortcutPriority.entries.forEach { p ->
                            FilterChip(
                                selected = priority == p,
                                onClick = { priority = p },
                                label = { Text(p.label) },
                                colors = FilterChipDefaults.filterChipColors(
                                    selectedContainerColor = SignaryColors.Brand100,
                                    selectedLabelColor = SignaryColors.Brand700,
                                ),
                            )
                        }
                    }
                    Spacer(Modifier.height(10.dp))
                    Row(
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        OutlinedButton(onClick = onCaptureFromLiveCamera, shape = RoundedCornerShape(50)) {
                            Text(if (capturedSignature != null) "Re-capture Gesture" else "Capture Live Hand")
                        }
                        Button(
                            onClick = {
                                onSaveShortcut(phrase, category, priority)
                                phrase = ""
                            },
                            enabled = phrase.isNotBlank() && capturedSignature != null,
                            shape = RoundedCornerShape(50),
                            colors = ButtonDefaults.buttonColors(containerColor = SignaryColors.Brand600),
                        ) {
                            Text("Save Shortcut")
                        }
                    }
                    Spacer(Modifier.height(6.dp))
                    Text(
                        text = if (capturedSignature != null) {
                            "Captured ${capturedSignature.handCount}-hand ${if (capturedSignature.isDynamic) "dynamic" else "pose"} signature ready to save."
                        } else if (latestHandCount > 0) {
                            "Live camera sees $latestHandCount hand(s) — tap Capture Live Hand."
                        } else {
                            "Open Camera in Recognize tab first, or tap Capture Live Hand while hand is visible."
                        },
                        style = MaterialTheme.typography.bodySmall,
                    )
                    collisions.forEach { warn ->
                        Spacer(Modifier.height(6.dp))
                        Text(warn.message, style = MaterialTheme.typography.bodySmall, color = SignaryColors.Warn)
                    }
                    if (!feedbackMessage.isNullOrBlank()) {
                        Spacer(Modifier.height(6.dp))
                        Text(
                            feedbackMessage,
                            style = MaterialTheme.typography.bodySmall,
                            color = if (feedbackIsError) SignaryColors.Danger else SignaryColors.Success,
                        )
                    }
                }
            }
        }

        items(shortcuts, key = { it.id }) { sc ->
            SignaryCard {
                Column(modifier = Modifier.padding(16.dp)) {
                    if (editingId == sc.id) {
                        OutlinedTextField(
                            value = editPhrase,
                            onValueChange = { editPhrase = it },
                            label = { Text("Phrase") },
                            modifier = Modifier.fillMaxWidth(),
                        )
                        Spacer(Modifier.height(6.dp))
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            ShortcutPriority.entries.forEach { p ->
                                FilterChip(
                                    selected = editPriority == p,
                                    onClick = { editPriority = p },
                                    label = { Text(p.label) },
                                )
                            }
                        }
                        Spacer(Modifier.height(6.dp))
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            Button(onClick = {
                                onUpdateShortcut(sc.id, editPhrase, editPriority)
                                editingId = null
                            }) {
                                Text("Save")
                            }
                            OutlinedButton(onClick = { editingId = null }) {
                                Text("Cancel")
                            }
                        }
                    } else {
                        Text(sc.phrase, style = MaterialTheme.typography.titleMedium)
                        Spacer(Modifier.height(2.dp))
                        Text(
                            "${sc.category} · ${sc.signature.handCount}-hand · ${sc.priority.label}",
                            style = MaterialTheme.typography.bodySmall,
                            color = SignaryColors.InkMuted,
                        )
                        Spacer(Modifier.height(8.dp))
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            OutlinedButton(onClick = { onTestSpeakPhrase(sc.phrase) }, shape = RoundedCornerShape(50)) {
                                Text("Speak")
                            }
                            OutlinedButton(
                                onClick = {
                                    editingId = sc.id
                                    editPhrase = sc.phrase
                                    editPriority = sc.priority
                                },
                                shape = RoundedCornerShape(50),
                            ) {
                                Text("Edit")
                            }
                            OutlinedButton(
                                onClick = { onDeleteShortcut(sc.id) },
                                shape = RoundedCornerShape(50),
                                colors = ButtonDefaults.outlinedButtonColors(contentColor = SignaryColors.Danger),
                            ) {
                                Text("Delete")
                            }
                        }
                    }
                }
            }
        }
    }
}
