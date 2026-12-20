package com.signary.nativeapp.ui.screens

import android.Manifest
import android.content.pm.PackageManager
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.clickable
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
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowForward
import androidx.compose.material.icons.outlined.CameraAlt
import androidx.compose.material.icons.outlined.Dataset
import androidx.compose.material.icons.outlined.OfflineBolt
import androidx.compose.material.icons.outlined.RecordVoiceOver
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import com.signary.nativeapp.auth.AuthUiState
import com.signary.nativeapp.data.RecognitionHistoryRecord
import com.signary.nativeapp.data.SignarySettings
import com.signary.nativeapp.recognition.ConfirmationStatus
import com.signary.nativeapp.recognition.CoreLandmarkVocabulary
import com.signary.nativeapp.recognition.MvpFourVocabulary
import com.signary.nativeapp.recognition.ReferenceVocabulary19
import com.signary.nativeapp.speech.SpeechEngineState
import com.signary.nativeapp.ui.components.AssetGestureImage
import com.signary.nativeapp.ui.components.HandGlyphCanvas
import com.signary.nativeapp.ui.components.SignaryCard
import com.signary.nativeapp.ui.components.StatusPill
import com.signary.nativeapp.ui.theme.SignaryColors
import com.signary.nativeapp.vision.LandmarkerStatus
import java.text.DateFormat
import java.util.Date

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun HomeScreen(
    landmarkerStatus: LandmarkerStatus,
    speechState: SpeechEngineState,
    settings: SignarySettings,
    recentRecords: List<RecognitionHistoryRecord>,
    datasetSampleCount: Int,
    authState: AuthUiState = AuthUiState(),
    onStartRecognizing: () -> Unit,
    onOpenLearn: (String?) -> Unit,
    onOpenDatasetStudio: () -> Unit,
    onOpenHistory: () -> Unit,
    onOpenPersonalShortcuts: () -> Unit = {},
    personalShortcutCount: Int = 0,
    onOpenAccount: () -> Unit = {},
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
    val timeFormatter = remember { DateFormat.getDateTimeInstance(DateFormat.SHORT, DateFormat.SHORT) }

    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        item {
            SignaryCard(
                containerColor = SignaryColors.PaperCard,
                borderColor = SignaryColors.LineStrong,
            ) {
                Column(modifier = Modifier.padding(18.dp)) {
                    StatusPill(
                        text = "OFFLINE-FIRST · UNIFIED RECOGNITION",
                        textColor = SignaryColors.Success,
                        backgroundColor = SignaryColors.SuccessSoft,
                    )
                    Spacer(Modifier.height(12.dp))
                    Text(
                        text = "Communication, right on your device.",
                        style = MaterialTheme.typography.displaySmall,
                        color = SignaryColors.Ink,
                    )
                    Spacer(Modifier.height(8.dp))
                    Text(
                        text = "Offline sign-language communication, everyday learning, and confirmation controls on your device — no internet or account required.",
                        style = MaterialTheme.typography.bodyMedium,
                        color = SignaryColors.InkSoft,
                    )
                    Spacer(Modifier.height(16.dp))
                    Button(
                        onClick = onStartRecognizing,
                        modifier = Modifier
                            .fillMaxWidth()
                            .defaultMinSize(minHeight = 52.dp),
                        colors = ButtonDefaults.buttonColors(
                            containerColor = SignaryColors.Brand500,
                            contentColor = Color.White,
                        ),
                        shape = RoundedCornerShape(50),
                    ) {
                        Text("Start Recognizing", color = Color.White)
                        Spacer(Modifier.width(8.dp))
                        Icon(Icons.AutoMirrored.Filled.ArrowForward, contentDescription = null, tint = Color.White)
                    }
                    Spacer(Modifier.height(8.dp))
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        OutlinedButton(
                            onClick = { onOpenLearn(null) },
                            modifier = Modifier
                                .weight(1f)
                                .defaultMinSize(minHeight = 46.dp),
                            shape = RoundedCornerShape(50),
                        ) {
                            Text("Learn & Quiz", color = SignaryColors.Ink)
                        }
                        if (settings.showAdvancedOptions) {
                            OutlinedButton(
                                onClick = onOpenDatasetStudio,
                                modifier = Modifier
                                    .weight(1f)
                                    .defaultMinSize(minHeight = 46.dp),
                                shape = RoundedCornerShape(50),
                            ) {
                                Icon(Icons.Outlined.Dataset, contentDescription = null, modifier = Modifier.size(18.dp))
                                Spacer(Modifier.width(4.dp))
                                Text("Dataset ($datasetSampleCount)", color = SignaryColors.Ink)
                            }
                        } else {
                            OutlinedButton(
                                onClick = onOpenPersonalShortcuts,
                                modifier = Modifier
                                    .weight(1f)
                                    .defaultMinSize(minHeight = 46.dp),
                                shape = RoundedCornerShape(50),
                            ) {
                                Text("My Gestures ($personalShortcutCount)", color = SignaryColors.Ink)
                            }
                        }
                    }
                    if (!settings.showAdvancedOptions) {
                        Spacer(Modifier.height(6.dp))
                        OutlinedButton(
                            onClick = onOpenHistory,
                            modifier = Modifier
                                .fillMaxWidth()
                                .defaultMinSize(minHeight = 42.dp),
                            shape = RoundedCornerShape(50),
                        ) {
                            Text("Session History (${recentRecords.size})", color = SignaryColors.InkMuted)
                        }
                    }
                }
            }
        }

        item {
            SignaryCard {
                Row(
                    modifier = Modifier.fillMaxWidth().padding(16.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(12.dp),
                ) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text(
                            text = if (authState.isAuthenticated) "OPTIONAL ACCOUNT · SIGNED IN" else "OPTIONAL SYNE ACCOUNT",
                            style = MaterialTheme.typography.labelMedium,
                            color = SignaryColors.Brand600,
                        )
                        Text(
                            text = authState.user?.let { "${it.displayName} (${it.email})" }
                                ?: if (authState.sessionExpiredNotice) "Session expired — sign in again"
                                else "Sign in or create an account to sync profile across Windows and Android.",
                            style = MaterialTheme.typography.bodySmall,
                        )
                    }
                    OutlinedButton(onClick = onOpenAccount, shape = RoundedCornerShape(50)) {
                        Text(if (authState.isAuthenticated) "Profile" else "Account")
                    }
                }
            }
        }

        item {
            SignaryCard {
                Column(modifier = Modifier.padding(16.dp)) {
                    Text(
                        text = "SYSTEM READINESS",
                        style = MaterialTheme.typography.labelMedium,
                        color = SignaryColors.Brand600,
                    )
                    Spacer(Modifier.height(10.dp))
                    ReadinessRow(
                        icon = Icons.Outlined.OfflineBolt,
                        title = "Dual On-Device Engines",
                        detail = when (landmarkerStatus) {
                            is LandmarkerStatus.Ready ->
                                "Ready · ${settings.engineMode.shortLabel} · ${settings.presenterProfile.displayName} Presenter"
                            LandmarkerStatus.Initializing -> "Initializing local model…"
                            is LandmarkerStatus.Failed -> landmarkerStatus.reason
                        },
                        ok = landmarkerStatus is LandmarkerStatus.Ready,
                    )
                    Spacer(Modifier.height(10.dp))
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.SpaceBetween,
                    ) {
                        Row(
                            verticalAlignment = Alignment.CenterVertically,
                            modifier = Modifier.weight(1f),
                        ) {
                            Icon(
                                Icons.Outlined.CameraAlt,
                                contentDescription = null,
                                tint = if (cameraGranted) SignaryColors.Success else SignaryColors.Warn,
                                modifier = Modifier.size(20.dp),
                            )
                            Spacer(Modifier.width(10.dp))
                            Column {
                                Text("Camera Permission", style = MaterialTheme.typography.titleMedium)
                                Text(
                                    text = if (cameraGranted) "Granted for live recognition" else "Required to detect hands",
                                    style = MaterialTheme.typography.bodySmall,
                                )
                            }
                        }
                        if (!cameraGranted) {
                            OutlinedButton(
                                onClick = { permissionLauncher.launch(Manifest.permission.CAMERA) },
                                modifier = Modifier.defaultMinSize(minHeight = 44.dp),
                                shape = RoundedCornerShape(50),
                            ) {
                                Text("Grant", color = SignaryColors.Brand600)
                            }
                        } else {
                            StatusPill(
                                text = "GRANTED",
                                textColor = SignaryColors.Success,
                                backgroundColor = SignaryColors.SuccessSoft,
                            )
                        }
                    }
                    Spacer(Modifier.height(10.dp))
                    ReadinessRow(
                        icon = Icons.Outlined.RecordVoiceOver,
                        title = "Android Text-to-Speech (${settings.presenterProfile.displayName})",
                        detail = speechState.engineSummary,
                        ok = speechState.ready,
                    )
                }
            }
        }

        item {
            SignaryCard {
                Column(modifier = Modifier.padding(16.dp)) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Column(modifier = Modifier.weight(1f)) {
                            Text(
                                text = "CORE STATIC VOCABULARY (12 SIGNS)",
                                style = MaterialTheme.typography.labelMedium,
                                color = SignaryColors.Brand600,
                            )
                            Text(
                                text = "${CoreLandmarkVocabulary.specs.size} active classes + ${ReferenceVocabulary19.targets.size} roadmap reference targets",
                                style = MaterialTheme.typography.bodySmall,
                            )
                        }
                        Text(
                            text = "Practise",
                            style = MaterialTheme.typography.bodySmall,
                            color = SignaryColors.Brand600,
                            modifier = Modifier.clickable { onOpenLearn(null) }.padding(6.dp),
                        )
                    }
                    Spacer(Modifier.height(10.dp))
                    FlowRow(
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                        verticalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        CoreLandmarkVocabulary.specs.take(6).forEach { spec ->
                            SignaryCard(
                                modifier = Modifier
                                    .width(102.dp)
                                    .clickable { onOpenLearn(spec.id) },
                                containerColor = SignaryColors.Paper,
                            ) {
                                Column(
                                    modifier = Modifier.padding(8.dp),
                                    horizontalAlignment = Alignment.CenterHorizontally,
                                ) {
                                    HandGlyphCanvas(
                                        gestureId = spec.id,
                                        modifier = Modifier.size(56.dp),
                                    )
                                    Spacer(Modifier.height(4.dp))
                                    Text(
                                        text = spec.display,
                                        style = MaterialTheme.typography.labelMedium,
                                        color = SignaryColors.Ink,
                                        maxLines = 1,
                                    )
                                }
                            }
                        }
                    }
                }
            }
        }

        item {
            Column {
                Text(
                    text = "TWO-HAND MVP PROTOTYPE VOCABULARY (G01–G04)",
                    style = MaterialTheme.typography.labelMedium,
                    color = SignaryColors.Brand600,
                )
                Spacer(Modifier.height(4.dp))
                Text(
                    text = MvpFourVocabulary.PROTOTYPE_DISCLAIMER,
                    style = MaterialTheme.typography.bodySmall,
                )
                Spacer(Modifier.height(10.dp))
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    MvpFourVocabulary.specs.chunked(2).forEach { pair ->
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                        ) {
                            pair.forEach { spec ->
                                SignaryCard(
                                    modifier = Modifier
                                        .weight(1f)
                                        .clickable { onOpenLearn(spec.id.code) },
                                ) {
                                    Column(modifier = Modifier.padding(10.dp)) {
                                        AssetGestureImage(
                                            assetPath = spec.referenceAssetPath,
                                            contentDescription = "${spec.label} reference gesture",
                                            modifier = Modifier
                                                .fillMaxWidth()
                                                .height(84.dp)
                                                .clip(RoundedCornerShape(10.dp)),
                                        )
                                        Spacer(Modifier.height(8.dp))
                                        Text(
                                            text = "${spec.id.code} · ${if (spec.temporalRequired) "MOTION" else "STATIC"}",
                                            style = MaterialTheme.typography.labelSmall,
                                            color = SignaryColors.Brand600,
                                        )
                                        Text(
                                            text = spec.label,
                                            style = MaterialTheme.typography.titleMedium,
                                        )
                                        Text(
                                            text = spec.meaning,
                                            style = MaterialTheme.typography.bodySmall,
                                            maxLines = 2,
                                        )
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }

        item {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(
                    text = "RECENT ACTIVITY",
                    style = MaterialTheme.typography.labelMedium,
                    color = SignaryColors.Brand600,
                )
                Text(
                    text = "View all",
                    style = MaterialTheme.typography.bodySmall,
                    color = SignaryColors.Brand600,
                    modifier = Modifier
                        .clickable { onOpenHistory() }
                        .padding(horizontal = 6.dp, vertical = 4.dp),
                )
            }
        }

        if (recentRecords.isEmpty()) {
            item {
                SignaryCard {
                    Text(
                        text = "No confirmed gestures recorded yet. Open Recognize to begin offline recognition.",
                        style = MaterialTheme.typography.bodyMedium,
                        color = SignaryColors.InkMuted,
                        modifier = Modifier.padding(16.dp),
                    )
                }
            }
        } else {
            items(recentRecords.take(3), key = { it.id }) { item ->
                SignaryCard {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(14.dp),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Column(modifier = Modifier.weight(1f)) {
                            Text(
                                text = "${item.gestureLabel} (${item.gestureId})",
                                style = MaterialTheme.typography.titleMedium,
                            )
                            Text(
                                text = "${timeFormatter.format(Date(item.createdAtMs))} · ${item.engineMode}",
                                style = MaterialTheme.typography.bodySmall,
                            )
                        }
                        StatusPill(
                            text = if (item.confirmationStatus == ConfirmationStatus.CONFIRMED) {
                                if (item.spoken) "CONFIRMED · SPOKEN" else "CONFIRMED"
                            } else {
                                "REJECTED"
                            },
                            textColor = if (item.confirmationStatus == ConfirmationStatus.CONFIRMED) {
                                SignaryColors.Success
                            } else {
                                SignaryColors.Danger
                            },
                            backgroundColor = if (item.confirmationStatus == ConfirmationStatus.CONFIRMED) {
                                SignaryColors.SuccessSoft
                            } else {
                                SignaryColors.DangerSoft
                            },
                        )
                    }
                }
            }
        }
    }
}

@Composable
private fun ReadinessRow(
    icon: androidx.compose.ui.graphics.vector.ImageVector,
    title: String,
    detail: String,
    ok: Boolean,
) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Icon(
            imageVector = icon,
            contentDescription = null,
            tint = if (ok) SignaryColors.Success else SignaryColors.Warn,
            modifier = Modifier.size(20.dp),
        )
        Spacer(Modifier.width(10.dp))
        Column(modifier = Modifier.weight(1f)) {
            Text(title, style = MaterialTheme.typography.titleMedium)
            Text(detail, style = MaterialTheme.typography.bodySmall)
        }
    }
}
