package com.signary.nativeapp.ui.screens

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.provider.Settings
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.defaultMinSize
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import com.signary.nativeapp.BuildConfig
import com.signary.nativeapp.auth.AuthUiState
import com.signary.nativeapp.data.LanguageCode
import com.signary.nativeapp.data.LanguageLibraryEntry
import com.signary.nativeapp.data.LibraryInstallStatus
import com.signary.nativeapp.data.PresenterProfile
import com.signary.nativeapp.data.SignarySettings
import com.signary.nativeapp.recognition.RecognitionEngineMode
import com.signary.nativeapp.speech.SpeechEngineState
import com.signary.nativeapp.ui.components.SignaryCard
import com.signary.nativeapp.ui.components.StatusPill
import com.signary.nativeapp.ui.theme.SignaryColors

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun SettingsScreen(
    settings: SignarySettings,
    speechState: SpeechEngineState,
    authState: AuthUiState = AuthUiState(),
    languageLibraries: List<LanguageLibraryEntry> = emptyList(),
    historyCount: Int,
    datasetConsentCount: Int,
    datasetSampleCount: Int,
    onSetEngineMode: (RecognitionEngineMode) -> Unit,
    onSetPresenterProfile: (PresenterProfile) -> Unit,
    onSetSpeechEnabled: (Boolean) -> Unit,
    onSetSpeechRate: (Float) -> Unit,
    onSetVoiceName: (String?) -> Unit,
    onSetPreferFrontCamera: (Boolean) -> Unit,
    onSetShowLandmarkOverlay: (Boolean) -> Unit,
    onSetHapticOnRecognized: (Boolean) -> Unit,
    onSelectLanguage: (LanguageCode) -> Unit = {},
    onDownloadLibrary: (String) -> Unit = {},
    onPauseLibrary: (String) -> Unit = {},
    onResumeLibrary: (String) -> Unit = {},
    onCancelLibrary: (String) -> Unit = {},
    onRemoveLibrary: (String) -> Unit = {},
    onSetShowAdvancedOptions: (Boolean) -> Unit = {},
    onSetStaticDwellMs: (Int) -> Unit = {},
    onOpenPersonalShortcuts: () -> Unit = {},
    onTestSpeech: () -> Unit,
    onOpenDatasetStudio: () -> Unit,
    onOpenAccount: () -> Unit = {},
    onClearHistory: () -> Unit,
) {
    val context = LocalContext.current
    var cameraGranted by remember {
        mutableStateOf(
            ContextCompat.checkSelfPermission(context, Manifest.permission.CAMERA) ==
                PackageManager.PERMISSION_GRANTED
        )
    }
    val permissionLauncher = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.RequestPermission(),
    ) { granted ->
        cameraGranted = granted
    }
    var showClearDialog by remember { mutableStateOf(false) }
    var showVoiceDialog by remember { mutableStateOf(false) }

    if (showClearDialog) {
        AlertDialog(
            onDismissRequest = { showClearDialog = false },
            title = { Text("Clear local history?") },
            text = { Text("Removes all $historyCount stored history entries from local SQLite storage.") },
            confirmButton = {
                TextButton(onClick = {
                    showClearDialog = false
                    onClearHistory()
                }) {
                    Text("Clear", color = SignaryColors.Danger)
                }
            },
            dismissButton = {
                TextButton(onClick = { showClearDialog = false }) { Text("Cancel") }
            },
        )
    }

    if (showVoiceDialog) {
        AlertDialog(
            onDismissRequest = { showVoiceDialog = false },
            title = { Text("Select Speech Voice") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        RadioButton(
                            selected = settings.selectedVoiceName == null,
                            onClick = {
                                onSetVoiceName(null)
                                showVoiceDialog = false
                            },
                        )
                        Text("System Default Voice", style = MaterialTheme.typography.bodyMedium)
                    }
                    speechState.voices.forEach { v ->
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            RadioButton(
                                selected = settings.selectedVoiceName == v.name,
                                onClick = {
                                    onSetVoiceName(v.name)
                                    showVoiceDialog = false
                                },
                            )
                            Column {
                                Text(v.label, style = MaterialTheme.typography.bodySmall)
                                if (v.networkRequired) {
                                    Text(
                                        text = "May require network on some devices",
                                        style = MaterialTheme.typography.labelSmall,
                                        color = SignaryColors.Warn,
                                    )
                                }
                            }
                        }
                    }
                }
            },
            confirmButton = {
                TextButton(onClick = { showVoiceDialog = false }) { Text("Close") }
            },
        )
    }

    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        item {
            SignaryCard {
                Column(modifier = Modifier.padding(16.dp)) {
                    Text("LANGUAGE LIBRARIES (OFFLINE)", style = MaterialTheme.typography.labelMedium, color = SignaryColors.Brand600)
                    Spacer(Modifier.height(6.dp))
                    Text(
                        "ASL and ISL are managed as independent offline-capable packages without mandatory accounts.",
                        style = MaterialTheme.typography.bodySmall,
                    )
                    Spacer(Modifier.height(10.dp))
                    languageLibraries.forEachIndexed { idx, lib ->
                        if (idx > 0) HorizontalDivider(modifier = Modifier.padding(vertical = 10.dp), color = SignaryColors.Line)
                        val isActive = settings.selectedLanguageCode == lib.languageCode
                        val isInstalled = lib.status == LibraryInstallStatus.INSTALLED
                        Column {
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.SpaceBetween,
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                Column(modifier = Modifier.weight(1f)) {
                                    Text(lib.name, style = MaterialTheme.typography.titleSmall)
                                    Text(
                                        "v${lib.version} · ${lib.sizeBytes / 1_000_000L} MB · ${if (isInstalled) "Installed offline" else lib.status.name.lowercase()}",
                                        style = MaterialTheme.typography.bodySmall,
                                    )
                                }
                                if (isInstalled) {
                                    FilterChip(
                                        selected = isActive,
                                        onClick = { onSelectLanguage(lib.languageCode) },
                                        label = { Text(if (isActive) "Active" else "Use ${lib.languageCode.code.uppercase()}") },
                                    )
                                }
                            }
                            Spacer(Modifier.height(4.dp))
                            Text(lib.scopeDisclosure, style = MaterialTheme.typography.bodySmall)
                            if (!lib.errorMessage.isNullOrBlank()) {
                                Spacer(Modifier.height(4.dp))
                                Text(lib.errorMessage, style = MaterialTheme.typography.bodySmall, color = SignaryColors.Danger)
                            }
                            Spacer(Modifier.height(6.dp))
                            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                when (lib.status) {
                                    LibraryInstallStatus.NOT_INSTALLED, LibraryInstallStatus.ERROR -> {
                                        OutlinedButton(onClick = { onDownloadLibrary(lib.id) }, shape = RoundedCornerShape(50)) {
                                            Text("Download")
                                        }
                                    }
                                    LibraryInstallStatus.DOWNLOADING -> {
                                        OutlinedButton(onClick = { onPauseLibrary(lib.id) }, shape = RoundedCornerShape(50)) {
                                            Text("Pause (${lib.progressPercent}%)")
                                        }
                                        OutlinedButton(onClick = { onCancelLibrary(lib.id) }, shape = RoundedCornerShape(50)) {
                                            Text("Cancel")
                                        }
                                    }
                                    LibraryInstallStatus.PAUSED -> {
                                        OutlinedButton(onClick = { onResumeLibrary(lib.id) }, shape = RoundedCornerShape(50)) {
                                            Text("Resume (${lib.progressPercent}%)")
                                        }
                                        OutlinedButton(onClick = { onCancelLibrary(lib.id) }, shape = RoundedCornerShape(50)) {
                                            Text("Cancel")
                                        }
                                    }
                                    LibraryInstallStatus.INSTALLED -> {
                                        if (!lib.builtInStarter) {
                                            OutlinedButton(onClick = { onRemoveLibrary(lib.id) }, shape = RoundedCornerShape(50)) {
                                                Text("Remove")
                                            }
                                        }
                                    }
                                    LibraryInstallStatus.VERIFYING -> {
                                        Text("Verifying checksum…", style = MaterialTheme.typography.bodySmall)
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }

        item {
            SignaryCard {
                Column(modifier = Modifier.padding(16.dp)) {
                    Text("PRESENTER COMPANION", style = MaterialTheme.typography.labelMedium, color = SignaryColors.Brand600)
                    Spacer(Modifier.height(8.dp))
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        PresenterProfile.entries.forEach { profile ->
                            FilterChip(
                                selected = settings.presenterProfile == profile,
                                onClick = { onSetPresenterProfile(profile) },
                                label = { Text(profile.displayName) },
                                colors = FilterChipDefaults.filterChipColors(
                                    selectedContainerColor = SignaryColors.Brand100,
                                    selectedLabelColor = SignaryColors.Brand700,
                                ),
                            )
                        }
                    }
                }
            }
        }

        item {
            SignaryCard {
                Column(modifier = Modifier.padding(16.dp)) {
                    Text("SPEECH SYNTHESIS", style = MaterialTheme.typography.labelMedium, color = SignaryColors.Brand600)
                    Spacer(Modifier.height(8.dp))
                    SettingsToggleRow(
                        title = "Speak after confirmation",
                        subtitle = "Audio output speaks only after explicit human confirmation.",
                        checked = settings.speechEnabled,
                        onCheckedChange = onSetSpeechEnabled,
                    )
                    HorizontalDivider(modifier = Modifier.padding(vertical = 10.dp), color = SignaryColors.Line)
                    Text("Speech rate", style = MaterialTheme.typography.titleMedium)
                    Spacer(Modifier.height(6.dp))
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        listOf(0.75f to "0.75×", 1.0f to "1.0×", 1.25f to "1.25×").forEach { (rate, label) ->
                            val selected = kotlin.math.abs(settings.speechRate - rate) < 0.05f
                            FilterChip(
                                selected = selected,
                                onClick = { onSetSpeechRate(rate) },
                                label = { Text(label) },
                                colors = FilterChipDefaults.filterChipColors(
                                    selectedContainerColor = SignaryColors.Brand100,
                                    selectedLabelColor = SignaryColors.Brand700,
                                ),
                            )
                        }
                    }
                    Spacer(Modifier.height(10.dp))
                    Text(
                        text = speechState.engineSummary,
                        style = MaterialTheme.typography.bodySmall,
                        color = if (speechState.ready) SignaryColors.Success else SignaryColors.Warn,
                    )
                    if (!speechState.error.isNullOrBlank()) {
                        Spacer(Modifier.height(4.dp))
                        Text(speechState.error, style = MaterialTheme.typography.bodySmall, color = SignaryColors.Danger)
                    }
                    Spacer(Modifier.height(10.dp))
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        OutlinedButton(
                            onClick = onTestSpeech,
                            enabled = speechState.ready && settings.speechEnabled,
                            modifier = Modifier.defaultMinSize(minHeight = 46.dp),
                            shape = RoundedCornerShape(50),
                        ) {
                            Text("Test Speech")
                        }
                        if (speechState.voices.isNotEmpty()) {
                            OutlinedButton(
                                onClick = { showVoiceDialog = true },
                                modifier = Modifier.defaultMinSize(minHeight = 46.dp),
                                shape = RoundedCornerShape(50),
                            ) {
                                Text("Voice (${speechState.voices.size})")
                            }
                        }
                    }
                }
            }
        }

        item {
            SignaryCard {
                Column(modifier = Modifier.padding(16.dp)) {
                    Text("CAMERA & TRACKING", style = MaterialTheme.typography.labelMedium, color = SignaryColors.Brand600)
                    Spacer(Modifier.height(8.dp))
                    SettingsToggleRow(
                        title = "Prefer front camera",
                        subtitle = "Defaults to the selfie camera in Recognize and Practice.",
                        checked = settings.preferFrontCamera,
                        onCheckedChange = onSetPreferFrontCamera,
                    )
                    HorizontalDivider(modifier = Modifier.padding(vertical = 8.dp), color = SignaryColors.Line)
                    SettingsToggleRow(
                        title = "Show 21-point hand overlay",
                        subtitle = "Draws tracked finger joints on top of the live camera feed.",
                        checked = settings.showLandmarkOverlay,
                        onCheckedChange = onSetShowLandmarkOverlay,
                    )
                    HorizontalDivider(modifier = Modifier.padding(vertical = 8.dp), color = SignaryColors.Line)
                    SettingsToggleRow(
                        title = "Haptic confirmation cue",
                        subtitle = "Gentle vibration when a gesture holds steadily for review.",
                        checked = settings.hapticOnRecognized,
                        onCheckedChange = onSetHapticOnRecognized,
                    )
                    HorizontalDivider(modifier = Modifier.padding(vertical = 10.dp), color = SignaryColors.Line)
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Column(modifier = Modifier.weight(1f)) {
                            Text("Camera permission", style = MaterialTheme.typography.titleMedium)
                            Text(
                                text = if (cameraGranted) "Granted on this device" else "Not granted",
                                style = MaterialTheme.typography.bodySmall,
                            )
                        }
                        OutlinedButton(
                            onClick = {
                                if (!cameraGranted) {
                                    permissionLauncher.launch(Manifest.permission.CAMERA)
                                } else {
                                    context.startActivity(
                                        Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS).apply {
                                            data = Uri.fromParts("package", context.packageName, null)
                                        }
                                    )
                                }
                            },
                            modifier = Modifier.defaultMinSize(minHeight = 44.dp),
                            shape = RoundedCornerShape(50),
                        ) {
                            Text(if (cameraGranted) "App Settings" else "Grant")
                        }
                    }
                }
            }
        }

        item {
            SignaryCard {
                Column(modifier = Modifier.padding(16.dp)) {
                    Text("OFFLINE COMMUNICATION & STORAGE", style = MaterialTheme.typography.labelMedium, color = SignaryColors.Brand600)
                    Spacer(Modifier.height(8.dp))
                    StatusPill(
                        text = "OFFLINE READY · NO SERVER REQUIRED",
                        textColor = SignaryColors.Success,
                        backgroundColor = SignaryColors.SuccessSoft,
                    )
                    Spacer(Modifier.height(10.dp))
                    Text("Syne version: ${BuildConfig.VERSION_NAME}", style = MaterialTheme.typography.bodyMedium)
                    Text("Account & network: Optional sync only; local signing stays 100% offline", style = MaterialTheme.typography.bodySmall)
                    Spacer(Modifier.height(10.dp))
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Column(modifier = Modifier.weight(1f)) {
                            Text(
                                text = authState.user?.displayName ?: "Not signed in (Optional)",
                                style = MaterialTheme.typography.titleSmall,
                            )
                            Text(
                                text = authState.user?.email ?: "Optional account for cross-device sync",
                                style = MaterialTheme.typography.bodySmall,
                            )
                        }
                        OutlinedButton(onClick = onOpenAccount, shape = RoundedCornerShape(50)) {
                            Text(if (authState.isAuthenticated) "Profile & Sessions" else "Sign in / Account")
                        }
                    }
                    Spacer(Modifier.height(10.dp))
                    OutlinedButton(
                        onClick = { showClearDialog = true },
                        enabled = historyCount > 0,
                        modifier = Modifier.fillMaxWidth().defaultMinSize(minHeight = 46.dp),
                        shape = RoundedCornerShape(50),
                        colors = ButtonDefaults.outlinedButtonColors(contentColor = SignaryColors.Danger),
                    ) {
                        Text("Clear local history ($historyCount)", maxLines = 1)
                    }
                    HorizontalDivider(modifier = Modifier.padding(vertical = 12.dp), color = SignaryColors.Line)
                    SettingsToggleRow(
                        title = "Advanced engineering tools",
                        subtitle = "Show technical engine selection, bundle info, and dataset capture controls.",
                        checked = settings.showAdvancedOptions,
                        onCheckedChange = onSetShowAdvancedOptions,
                    )
                    if (settings.showAdvancedOptions) {
                        Spacer(Modifier.height(10.dp))
                        Text("Recognition engine mode", style = MaterialTheme.typography.titleMedium)
                        Spacer(Modifier.height(6.dp))
                        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            RecognitionEngineMode.entries.forEach { mode ->
                                FilterChip(
                                    selected = settings.engineMode == mode,
                                    onClick = { onSetEngineMode(mode) },
                                    label = { Text(mode.shortLabel) },
                                    colors = FilterChipDefaults.filterChipColors(
                                        selectedContainerColor = SignaryColors.Brand100,
                                        selectedLabelColor = SignaryColors.Brand700,
                                    ),
                                )
                            }
                        }
                        Spacer(Modifier.height(10.dp))
                        Text("Static sign dwell timing", style = MaterialTheme.typography.titleMedium)
                        Spacer(Modifier.height(6.dp))
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            listOf(1200 to "1.2s", 1600 to "1.6s (Default)", 2000 to "2.0s").forEach { (ms, label) ->
                                FilterChip(
                                    selected = settings.staticDwellMs == ms,
                                    onClick = { onSetStaticDwellMs(ms) },
                                    label = { Text(label) },
                                    colors = FilterChipDefaults.filterChipColors(
                                        selectedContainerColor = SignaryColors.Brand100,
                                        selectedLabelColor = SignaryColors.Brand700,
                                    ),
                                )
                            }
                        }
                        Spacer(Modifier.height(8.dp))
                        OutlinedButton(
                            onClick = onOpenPersonalShortcuts,
                            modifier = Modifier.fillMaxWidth().defaultMinSize(minHeight = 44.dp),
                            shape = RoundedCornerShape(50),
                        ) {
                            Text("Manage Personal Gestures", maxLines = 1)
                        }
                        Spacer(Modifier.height(6.dp))
                        Text("Engines: landmark_core (12 static) + landmark_mvp4 (G01–G04)", style = MaterialTheme.typography.bodySmall)
                        Text("Landmarker bundle: hand_landmarker.task (Apache-2.0)", style = MaterialTheme.typography.bodySmall)
                        Text("Dataset Studio: $datasetConsentCount consent(s), $datasetSampleCount landmark sequence(s)", style = MaterialTheme.typography.bodySmall)
                        Spacer(Modifier.height(8.dp))
                        OutlinedButton(
                            onClick = onOpenDatasetStudio,
                            modifier = Modifier.fillMaxWidth().defaultMinSize(minHeight = 46.dp),
                            shape = RoundedCornerShape(50),
                        ) {
                            Text("Open Dataset Studio", maxLines = 1)
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun SettingsToggleRow(
    title: String,
    subtitle: String,
    checked: Boolean,
    onCheckedChange: (Boolean) -> Unit,
) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Column(modifier = Modifier.weight(1f).padding(end = 12.dp)) {
            Text(title, style = MaterialTheme.typography.titleMedium)
            Text(subtitle, style = MaterialTheme.typography.bodySmall)
        }
        Switch(
            checked = checked,
            onCheckedChange = onCheckedChange,
            colors = SwitchDefaults.colors(
                checkedThumbColor = SignaryColors.PaperCard,
                checkedTrackColor = SignaryColors.Brand500,
            ),
        )
    }
}
