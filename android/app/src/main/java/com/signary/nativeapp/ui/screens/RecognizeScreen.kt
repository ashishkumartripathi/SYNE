package com.signary.nativeapp.ui.screens

import android.Manifest
import android.app.Activity
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.provider.Settings
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.camera.core.CameraSelector
import androidx.camera.core.ImageAnalysis
import androidx.camera.core.ImageProxy
import androidx.camera.core.Preview
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.camera.view.PreviewView
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.defaultMinSize
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.Undo
import androidx.compose.material.icons.automirrored.outlined.VolumeUp
import androidx.compose.material.icons.outlined.Cameraswitch
import androidx.compose.material.icons.outlined.ContentCopy
import androidx.compose.material.icons.outlined.Pause
import androidx.compose.material.icons.outlined.PlayArrow
import androidx.compose.material.icons.outlined.SpaceBar
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.core.app.ActivityCompat
import androidx.core.content.ContextCompat
import androidx.lifecycle.compose.LocalLifecycleOwner
import com.signary.nativeapp.data.PresenterProfile
import com.signary.nativeapp.data.SignarySettings
import com.signary.nativeapp.recognition.ActiveEnginePath
import com.signary.nativeapp.recognition.CoreLandmarkVocabulary
import com.signary.nativeapp.recognition.FiveLayerTranslationDraft
import com.signary.nativeapp.recognition.MvpFourVocabulary
import com.signary.nativeapp.recognition.RecognitionEngineMode
import com.signary.nativeapp.recognition.RecognitionUiPhase
import com.signary.nativeapp.recognition.TranscriptState
import com.signary.nativeapp.speech.SpeechEngineState
import com.signary.nativeapp.ui.RecognizeUiState
import com.signary.nativeapp.ui.components.ConfirmationGateCard
import com.signary.nativeapp.ui.components.HandGlyphCanvas
import com.signary.nativeapp.ui.components.HandLandmarkOverlay
import com.signary.nativeapp.ui.components.SignaryCard
import com.signary.nativeapp.ui.components.SpeechWaveform
import com.signary.nativeapp.ui.components.StatusPill
import com.signary.nativeapp.ui.theme.SignaryColors
import com.signary.nativeapp.vision.LandmarkerStatus
import java.util.concurrent.ExecutorService

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun RecognizeScreen(
    uiState: RecognizeUiState,
    settings: SignarySettings,
    speechState: SpeechEngineState,
    transcriptState: TranscriptState,
    sentenceDraft: FiveLayerTranslationDraft? = null,
    analysisExecutor: ExecutorService,
    onAnalyzeFrame: (ImageProxy, Boolean) -> Unit,
    onCameraStatus: (Boolean, String?) -> Unit,
    onSelectEngineMode: (RecognitionEngineMode) -> Unit,
    onSelectPresenter: (PresenterProfile) -> Unit,
    onToggleCameraLens: (Boolean) -> Unit,
    onTogglePause: (Boolean) -> Unit,
    onConfirmPending: () -> Unit,
    onRejectPending: () -> Unit,
    onRetryPending: () -> Unit,
    onReplayLast: () -> Unit,
    onClearPracticeTarget: () -> Unit,
    onAppendSpace: () -> Unit,
    onUndoTranscript: () -> Unit,
    onClearTranscript: () -> Unit,
    onEditTranscript: (String) -> Unit,
    onSpeakTranscript: () -> Unit,
    onUndoSentenceToken: () -> Unit = {},
    onClearSentenceDraft: () -> Unit = {},
    onUseSentenceDraft: () -> Unit = {},
    onSpeakSentenceDraft: () -> Unit = {},
    onOpenPersonalShortcuts: () -> Unit = {},
) {
    val context = LocalContext.current
    val lifecycleOwner = LocalLifecycleOwner.current
    val haptic = LocalHapticFeedback.current

    var hasPermission by remember {
        mutableStateOf(
            ContextCompat.checkSelfPermission(context, Manifest.permission.CAMERA) ==
                PackageManager.PERMISSION_GRANTED
        )
    }
    var permanentlyDenied by remember { mutableStateOf(false) }

    val launcher = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.RequestPermission(),
    ) { granted ->
        hasPermission = granted
        if (!granted && context is Activity) {
            permanentlyDenied = !ActivityCompat.shouldShowRequestPermissionRationale(
                context,
                Manifest.permission.CAMERA,
            )
        }
    }

    LaunchedEffect(Unit) {
        val currentlyGranted = ContextCompat.checkSelfPermission(context, Manifest.permission.CAMERA) ==
            PackageManager.PERMISSION_GRANTED
        hasPermission = currentlyGranted
        if (!currentlyGranted) {
            launcher.launch(Manifest.permission.CAMERA)
        }
    }

    val pendingId = uiState.pendingConfirmation?.gestureId
    LaunchedEffect(pendingId) {
        if (pendingId != null && settings.hapticOnRecognized) {
            haptic.performHapticFeedback(HapticFeedbackType.LongPress)
        }
    }

    var hasFrontCam by remember { mutableStateOf(true) }
    var hasBackCam by remember { mutableStateOf(true) }
    var copiedFeedback by remember { mutableStateOf(false) }

    BoxWithConstraints(modifier = Modifier.fillMaxSize()) {
        val isWideLayout = maxWidth >= 640.dp

        val cameraPane: @Composable (Modifier) -> Unit = { mod ->
            Column(modifier = mod, verticalArrangement = Arrangement.spacedBy(10.dp)) {
                if (settings.showAdvancedOptions) {
                    // Engine Mode Selector (Advanced only)
                    SignaryCard {
                        Column(modifier = Modifier.padding(horizontal = 14.dp, vertical = 10.dp)) {
                            Text(
                                text = "RECOGNITION MODE",
                                style = MaterialTheme.typography.labelSmall,
                                color = SignaryColors.Brand600,
                            )
                            FlowRow(
                                horizontalArrangement = Arrangement.spacedBy(6.dp),
                            ) {
                                RecognitionEngineMode.entries.forEach { mode ->
                                    FilterChip(
                                        selected = settings.engineMode == mode,
                                        onClick = { onSelectEngineMode(mode) },
                                        label = { Text(mode.shortLabel) },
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

                if (uiState.practiceTargetId != null) {
                    val mvpMatch = MvpFourVocabulary.specs.firstOrNull { it.id.code == uiState.practiceTargetId }
                    val coreMatch = CoreLandmarkVocabulary.byId[uiState.practiceTargetId]
                    val targetTitle = mvpMatch?.let { "${it.id.code} · ${it.label}" }
                        ?: coreMatch?.let { "${it.display} (${it.label})" }
                        ?: uiState.practiceTargetId
                    SignaryCard(
                        containerColor = SignaryColors.Brand50,
                        borderColor = SignaryColors.Brand300,
                    ) {
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(horizontal = 14.dp, vertical = 10.dp),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Column(modifier = Modifier.weight(1f)) {
                                Text(
                                    text = "PRACTICE TARGET",
                                    style = MaterialTheme.typography.labelSmall,
                                    color = SignaryColors.Brand700,
                                )
                                Text(
                                    text = targetTitle,
                                    style = MaterialTheme.typography.titleMedium,
                                    color = SignaryColors.Ink,
                                )
                            }
                            OutlinedButton(
                                onClick = onClearPracticeTarget,
                                shape = RoundedCornerShape(50),
                                contentPadding = PaddingValues(horizontal = 12.dp, vertical = 4.dp),
                            ) {
                                Text("Exit", color = SignaryColors.Brand600)
                            }
                        }
                    }
                }

                SignaryCard(modifier = Modifier.fillMaxWidth()) {
                    Box(
                        modifier = Modifier
                            .fillMaxWidth()
                            .aspectRatio(if (isWideLayout) 4f / 3f else 3f / 3.2f)
                            .clip(RoundedCornerShape(18.dp))
                            .background(SignaryColors.Ink),
                        contentAlignment = Alignment.Center,
                    ) {
                        if (!hasPermission) {
                            CameraPermissionRecoveryBox(
                                permanentlyDenied = permanentlyDenied,
                                onRequestPermission = { launcher.launch(Manifest.permission.CAMERA) },
                                onOpenSettings = {
                                    context.startActivity(
                                        Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS).apply {
                                            data = Uri.fromParts("package", context.packageName, null)
                                        }
                                    )
                                },
                            )
                        } else {
                            val previewView = remember(context) {
                                PreviewView(context).apply {
                                    implementationMode = PreviewView.ImplementationMode.COMPATIBLE
                                    scaleType = PreviewView.ScaleType.FILL_CENTER
                                }
                            }

                            DisposableEffect(lifecycleOwner, settings.preferFrontCamera, hasPermission) {
                                val providerFuture = ProcessCameraProvider.getInstance(context)
                                val mainExecutor = ContextCompat.getMainExecutor(context)
                                var boundProvider: ProcessCameraProvider? = null

                                providerFuture.addListener(
                                    {
                                        runCatching {
                                            val provider = providerFuture.get()
                                            boundProvider = provider
                                            hasFrontCam = provider.hasCamera(CameraSelector.DEFAULT_FRONT_CAMERA)
                                            hasBackCam = provider.hasCamera(CameraSelector.DEFAULT_BACK_CAMERA)

                                            val useFront = when {
                                                settings.preferFrontCamera && hasFrontCam -> true
                                                !settings.preferFrontCamera && hasBackCam -> false
                                                hasFrontCam -> true
                                                hasBackCam -> false
                                                else -> error("No camera lens available on device")
                                            }
                                            val selector = if (useFront) {
                                                CameraSelector.DEFAULT_FRONT_CAMERA
                                            } else {
                                                CameraSelector.DEFAULT_BACK_CAMERA
                                            }

                                            val preview = Preview.Builder().build().apply {
                                                surfaceProvider = previewView.surfaceProvider
                                            }
                                            val analysis = ImageAnalysis.Builder()
                                                .setBackpressureStrategy(ImageAnalysis.STRATEGY_KEEP_ONLY_LATEST)
                                                .build().apply {
                                                    setAnalyzer(analysisExecutor) { imageProxy ->
                                                        onAnalyzeFrame(imageProxy, useFront)
                                                    }
                                                }

                                            provider.unbindAll()
                                            provider.bindToLifecycle(lifecycleOwner, selector, preview, analysis)
                                            onCameraStatus(true, null)
                                        }.onFailure { err ->
                                            onCameraStatus(false, err.message ?: "Camera unavailable")
                                        }
                                    },
                                    mainExecutor,
                                )

                                onDispose {
                                    runCatching { boundProvider?.unbindAll() }
                                    onCameraStatus(false, null)
                                }
                            }

                            AndroidView(
                                factory = { previewView },
                                modifier = Modifier.fillMaxSize(),
                            )

                            if (settings.showLandmarkOverlay && uiState.result.trackedHands.isNotEmpty()) {
                                HandLandmarkOverlay(
                                    trackedHands = uiState.result.trackedHands,
                                    mirrorX = settings.preferFrontCamera && hasFrontCam,
                                )
                            }

                            Row(
                                modifier = Modifier
                                    .align(Alignment.TopStart)
                                    .fillMaxWidth()
                                    .padding(10.dp),
                                horizontalArrangement = Arrangement.SpaceBetween,
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                val badgeText = when {
                                    uiState.cameraPaused -> "PAUSED"
                                    uiState.cameraActive -> "LIVE · ${uiState.result.handCount} HAND(S)"
                                    else -> "STARTING CAMERA"
                                }
                                StatusPill(
                                    text = badgeText,
                                    textColor = Color.White,
                                    backgroundColor = SignaryColors.Ink.copy(alpha = 0.72f),
                                    dotColor = if (uiState.cameraPaused) SignaryColors.Warn else SignaryColors.Signal,
                                )
                                if (uiState.result.inferenceTimeMs > 0L) {
                                    StatusPill(
                                        text = "${uiState.result.inferenceTimeMs} MS",
                                        textColor = Color.White,
                                        backgroundColor = SignaryColors.Ink.copy(alpha = 0.72f),
                                        dotColor = SignaryColors.Success,
                                    )
                                }
                            }
                        }
                    }
                }

                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    OutlinedButton(
                        onClick = { onToggleCameraLens(!settings.preferFrontCamera) },
                        enabled = hasPermission && hasFrontCam && hasBackCam,
                        modifier = Modifier
                            .weight(1f)
                            .defaultMinSize(minHeight = 46.dp),
                        shape = RoundedCornerShape(50),
                    ) {
                        Icon(Icons.Outlined.Cameraswitch, contentDescription = null)
                        Spacer(Modifier.width(6.dp))
                        Text(if (settings.preferFrontCamera) "Front Camera" else "Rear Camera")
                    }
                    OutlinedButton(
                        onClick = { onTogglePause(!uiState.cameraPaused) },
                        enabled = hasPermission,
                        modifier = Modifier
                            .weight(1f)
                            .defaultMinSize(minHeight = 46.dp),
                        shape = RoundedCornerShape(50),
                    ) {
                        Icon(
                            if (uiState.cameraPaused) Icons.Outlined.PlayArrow else Icons.Outlined.Pause,
                            contentDescription = null,
                        )
                        Spacer(Modifier.width(6.dp))
                        Text(if (uiState.cameraPaused) "Resume" else "Pause")
                    }
                }
            }
        }

        val infoPane: @Composable (Modifier) -> Unit = { mod ->
            Column(modifier = mod, verticalArrangement = Arrangement.spacedBy(12.dp)) {
                if (uiState.landmarkerStatus is LandmarkerStatus.Failed) {
                    SignaryCard(
                        containerColor = SignaryColors.DangerSoft,
                        borderColor = SignaryColors.Danger,
                    ) {
                        Text(
                            text = uiState.landmarkerStatus.reason,
                            style = MaterialTheme.typography.bodyMedium,
                            color = SignaryColors.Danger,
                            modifier = Modifier.padding(14.dp),
                        )
                    }
                }
                if (!uiState.cameraError.isNullOrBlank()) {
                    SignaryCard(
                        containerColor = SignaryColors.DangerSoft,
                        borderColor = SignaryColors.Danger,
                    ) {
                        Text(
                            text = uiState.cameraError,
                            style = MaterialTheme.typography.bodyMedium,
                            color = SignaryColors.Danger,
                            modifier = Modifier.padding(14.dp),
                        )
                    }
                }

                val res = uiState.result
                val (pillBg, pillFg) = when (res.uiPhase) {
                    RecognitionUiPhase.RECOGNIZED -> SignaryColors.SuccessSoft to SignaryColors.Success
                    RecognitionUiPhase.AMBIGUOUS -> SignaryColors.WarnSoft to SignaryColors.Warn
                    RecognitionUiPhase.REJECTED -> SignaryColors.DangerSoft to SignaryColors.Danger
                    RecognitionUiPhase.TWO_HANDS_EVALUATING -> SignaryColors.Brand50 to SignaryColors.Brand600
                    RecognitionUiPhase.ONE_HAND -> SignaryColors.WarnSoft to SignaryColors.Warn
                    RecognitionUiPhase.NO_HAND -> SignaryColors.PaperDeep to SignaryColors.InkMuted
                }

                SignaryCard {
                    Column(modifier = Modifier.padding(16.dp)) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Text(
                                text = res.enginePath.badge,
                                style = MaterialTheme.typography.labelMedium,
                                color = SignaryColors.InkMuted,
                            )
                            StatusPill(
                                text = res.uiPhase.displayTitle,
                                textColor = pillFg,
                                backgroundColor = pillBg,
                            )
                        }
                        Spacer(Modifier.height(10.dp))
                        Text(
                            text = res.titleLabel ?: res.statusHeadline,
                            style = MaterialTheme.typography.headlineSmall,
                            color = SignaryColors.Ink,
                        )
                        if (!res.meaning.isNullOrBlank()) {
                            Text(
                                text = res.meaning,
                                style = MaterialTheme.typography.bodySmall,
                                color = SignaryColors.InkSoft,
                            )
                        }
                        if (settings.showAdvancedOptions) {
                            Spacer(Modifier.height(6.dp))
                            val confPct = (res.confidence * 100).toInt()
                            val rawPct = (res.rawScore * 100).toInt()
                            Text(
                                text = "Heuristic score: $confPct% (raw $rawPct%) · Margin: +${(res.margin * 100).toInt()} pts · Frames: ${uiState.framesProcessed}",
                                style = MaterialTheme.typography.bodySmall,
                                color = SignaryColors.InkMuted,
                            )
                        }
                        if (!res.rejectionReason.isNullOrBlank() && res.gestureId == null) {
                            Spacer(Modifier.height(4.dp))
                            Text(
                                text = "Reason: ${humanRejectionLabel(res.rejectionReason)}",
                                style = MaterialTheme.typography.labelSmall,
                                color = pillFg,
                            )
                        }
                    }
                }

                if (uiState.pendingConfirmation != null) {
                    ConfirmationGateCard(
                        pending = uiState.pendingConfirmation,
                        speechEnabled = settings.speechEnabled,
                        onConfirmAndSpeak = onConfirmPending,
                        onReject = onRejectPending,
                        onRetry = onRetryPending,
                    )
                }

                // Presenter Companion + Visual Sign Preview + Speech Gate
                SignaryCard {
                    Column(modifier = Modifier.padding(16.dp)) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Text(
                                text = "PRESENTER & SPEECH",
                                style = MaterialTheme.typography.labelMedium,
                                color = SignaryColors.Brand600,
                            )
                            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                                PresenterProfile.entries.forEach { profile ->
                                    FilterChip(
                                        selected = settings.presenterProfile == profile,
                                        onClick = { onSelectPresenter(profile) },
                                        label = { Text(profile.displayName) },
                                        colors = FilterChipDefaults.filterChipColors(
                                            selectedContainerColor = SignaryColors.Brand100,
                                            selectedLabelColor = SignaryColors.Brand700,
                                        ),
                                    )
                                }
                            }
                        }
                        Spacer(Modifier.height(8.dp))
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.spacedBy(12.dp),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            val activeGlyphId = uiState.pendingConfirmation?.gestureId
                                ?: res.gestureId
                                ?: uiState.practiceTargetId
                            HandGlyphCanvas(
                                gestureId = activeGlyphId,
                                modifier = Modifier.size(64.dp),
                            )
                            Column(modifier = Modifier.weight(1f)) {
                                SpeechWaveform(
                                    speaking = speechState.speaking,
                                    modifier = Modifier.fillMaxWidth(),
                                )
                                Spacer(Modifier.height(4.dp))
                                Text(
                                    text = if (!speechState.ready) {
                                        speechState.engineSummary
                                    } else if (uiState.lastConfirmedPhrase != null) {
                                        "Last confirmed (${settings.presenterProfile.displayName}): \"${uiState.lastConfirmedPhrase}\""
                                    } else {
                                        "Human gate active — confirm prediction before speaking."
                                    },
                                    style = MaterialTheme.typography.bodySmall,
                                )
                                Text(
                                    text = "Voice pitch ${settings.presenterProfile.voicePitch}× · Native 3D GLB mesh pending Filament bridge",
                                    style = MaterialTheme.typography.labelSmall,
                                    color = SignaryColors.InkMuted,
                                )
                            }
                        }
                        if (uiState.lastConfirmedPhrase != null) {
                            Spacer(Modifier.height(8.dp))
                            OutlinedButton(
                                onClick = onReplayLast,
                                enabled = speechState.ready && settings.speechEnabled,
                                shape = RoundedCornerShape(50),
                            ) {
                                Icon(Icons.AutoMirrored.Outlined.VolumeUp, contentDescription = null)
                                Spacer(Modifier.width(6.dp))
                                Text("Replay Confirmed Phrase")
                            }
                        }
                    }
                }

                if (sentenceDraft != null && sentenceDraft.sentenceDraft.isNotEmpty()) {
                    SignaryCard(
                        containerColor = SignaryColors.Brand50,
                        borderColor = SignaryColors.Brand300,
                    ) {
                        Column(modifier = Modifier.padding(16.dp)) {
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.SpaceBetween,
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                Text(
                                    text = "${sentenceDraft.language.code.uppercase()} SEQUENCE DRAFT · " +
                                        if (sentenceDraft.attribution == "structured_linguistic_draft") {
                                            "REVIEW BEFORE SPEAK"
                                        } else {
                                            "DIRECT SIGNS"
                                        },
                                    style = MaterialTheme.typography.labelMedium,
                                    color = SignaryColors.Brand700,
                                )
                                OutlinedButton(onClick = onOpenPersonalShortcuts, shape = RoundedCornerShape(50)) {
                                    Text("My Gestures")
                                }
                            }
                            Spacer(Modifier.height(6.dp))
                            Text(
                                text = "Direct signs: ${sentenceDraft.rawTokenSummary}",
                                style = MaterialTheme.typography.bodySmall,
                                color = SignaryColors.InkMuted,
                            )
                            Spacer(Modifier.height(4.dp))
                            Text(
                                text = sentenceDraft.sentenceDraft,
                                style = MaterialTheme.typography.titleMedium,
                            )
                            Spacer(Modifier.height(10.dp))
                            FlowRow(
                                horizontalArrangement = Arrangement.spacedBy(8.dp),
                                verticalArrangement = Arrangement.spacedBy(8.dp),
                            ) {
                                OutlinedButton(onClick = onUseSentenceDraft, shape = RoundedCornerShape(50)) {
                                    Text("Use in Composer")
                                }
                                OutlinedButton(onClick = onUndoSentenceToken, shape = RoundedCornerShape(50)) {
                                    Text("Undo Sign")
                                }
                                OutlinedButton(onClick = onClearSentenceDraft, shape = RoundedCornerShape(50)) {
                                    Text("Reset")
                                }
                                Button(
                                    onClick = onSpeakSentenceDraft,
                                    enabled = speechState.ready && settings.speechEnabled,
                                    shape = RoundedCornerShape(50),
                                    colors = ButtonDefaults.buttonColors(containerColor = SignaryColors.Brand600),
                                ) {
                                    Text("Speak Sentence", color = Color.White)
                                }
                            }
                        }
                    }
                }

                // Transcript Composer Card
                SignaryCard {
                    Column(modifier = Modifier.padding(16.dp)) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Text(
                                text = "TRANSCRIPT COMPOSER",
                                style = MaterialTheme.typography.labelMedium,
                                color = SignaryColors.Brand600,
                            )
                            Text(
                                text = "${transcriptState.text.length} / ${TranscriptState.MAX_LENGTH}",
                                style = MaterialTheme.typography.labelSmall,
                                color = SignaryColors.InkMuted,
                            )
                        }
                        Spacer(Modifier.height(8.dp))
                        OutlinedTextField(
                            value = transcriptState.text,
                            onValueChange = onEditTranscript,
                            placeholder = { Text("Confirmed signs append here (L-Sign inserts Space)…") },
                            minLines = 2,
                            maxLines = 4,
                            modifier = Modifier.fillMaxWidth(),
                        )
                        Spacer(Modifier.height(10.dp))
                        FlowRow(
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                            verticalArrangement = Arrangement.spacedBy(8.dp),
                        ) {
                            OutlinedButton(onClick = onAppendSpace, shape = RoundedCornerShape(50)) {
                                Icon(Icons.Outlined.SpaceBar, contentDescription = null, modifier = Modifier.size(16.dp))
                                Spacer(Modifier.width(4.dp))
                                Text("Space")
                            }
                            OutlinedButton(
                                onClick = onUndoTranscript,
                                enabled = transcriptState.text.isNotEmpty(),
                                shape = RoundedCornerShape(50),
                            ) {
                                Icon(Icons.AutoMirrored.Outlined.Undo, contentDescription = null, modifier = Modifier.size(16.dp))
                                Spacer(Modifier.width(4.dp))
                                Text("Undo")
                            }
                            OutlinedButton(
                                onClick = {
                                    val cm = context.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
                                    cm.setPrimaryClip(ClipData.newPlainText("Syne Transcript", transcriptState.text))
                                    copiedFeedback = true
                                },
                                enabled = transcriptState.text.isNotEmpty(),
                                shape = RoundedCornerShape(50),
                            ) {
                                Icon(Icons.Outlined.ContentCopy, contentDescription = null, modifier = Modifier.size(16.dp))
                                Spacer(Modifier.width(4.dp))
                                Text(if (copiedFeedback) "Copied" else "Copy")
                            }
                            OutlinedButton(
                                onClick = {
                                    copiedFeedback = false
                                    onClearTranscript()
                                },
                                enabled = transcriptState.text.isNotEmpty(),
                                shape = RoundedCornerShape(50),
                            ) {
                                Text("Clear", color = SignaryColors.Danger)
                            }
                            Button(
                                onClick = onSpeakTranscript,
                                enabled = transcriptState.text.isNotBlank() && speechState.ready && settings.speechEnabled,
                                colors = ButtonDefaults.buttonColors(containerColor = SignaryColors.Brand500),
                                shape = RoundedCornerShape(50),
                            ) {
                                Icon(Icons.AutoMirrored.Outlined.VolumeUp, contentDescription = null, tint = Color.White, modifier = Modifier.size(16.dp))
                                Spacer(Modifier.width(4.dp))
                                Text("Speak All", color = Color.White)
                            }
                        }
                    }
                }
            }
        }

        if (isWideLayout) {
            Row(
                modifier = Modifier
                    .fillMaxSize()
                    .padding(16.dp),
                horizontalArrangement = Arrangement.spacedBy(16.dp),
            ) {
                Column(
                    modifier = Modifier
                        .weight(1.02f)
                        .fillMaxHeight()
                        .verticalScroll(rememberScrollState()),
                ) {
                    cameraPane(Modifier.fillMaxWidth())
                }
                Column(
                    modifier = Modifier
                        .weight(0.98f)
                        .fillMaxHeight()
                        .verticalScroll(rememberScrollState()),
                ) {
                    infoPane(Modifier.fillMaxWidth())
                }
            }
        } else {
            Column(
                modifier = Modifier
                    .fillMaxSize()
                    .verticalScroll(rememberScrollState())
                    .padding(16.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                cameraPane(Modifier.fillMaxWidth())
                infoPane(Modifier.fillMaxWidth())
            }
        }
    }
}

@Composable
private fun CameraPermissionRecoveryBox(
    permanentlyDenied: Boolean,
    onRequestPermission: () -> Unit,
    onOpenSettings: () -> Unit,
) {
    Column(
        modifier = Modifier
            .fillMaxSize()
            .padding(24.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.Center,
    ) {
        Text(
            text = "Camera Access Required",
            style = MaterialTheme.typography.titleLarge,
            color = Color.White,
        )
        Spacer(Modifier.height(8.dp))
        Text(
            text = if (permanentlyDenied) {
                "Camera permission was denied. Enable Camera access in Android App Settings to recognize gestures offline."
            } else {
                "Syne uses your camera exclusively on-device. No frames leave this phone."
            },
            style = MaterialTheme.typography.bodyMedium,
            color = SignaryColors.PaperDeep,
        )
        Spacer(Modifier.height(16.dp))
        Button(
            onClick = if (permanentlyDenied) onOpenSettings else onRequestPermission,
            modifier = Modifier.defaultMinSize(minHeight = 48.dp),
            colors = ButtonDefaults.buttonColors(containerColor = SignaryColors.Brand500),
            shape = RoundedCornerShape(50),
        ) {
            Text(if (permanentlyDenied) "Open App Settings" else "Grant Camera Permission", color = Color.White)
        }
    }
}

private fun humanRejectionLabel(reason: String?): String = when (reason) {
    null -> "no match"
    "single_hand_only" -> "single hand only in MVP4 mode"
    "hand_too_small" -> "move hands closer"
    "low_hand_confidence" -> "low hand clarity"
    "ambiguous_score" -> "ambiguous margin — hold steadier"
    "unknown_hand_shape" -> "pose not matched to 12 static classes"
    "clapping_requires_temporal_sequence" -> "needs clapping motion"
    "clapping_requires_open_palms" -> "open both palms"
    "requires_repeated_clap_cycles" -> "repeat clap motion"
    "non_index_fingers_not_curled" -> "curl non-index fingers"
    "index_fingers_not_crossed" -> "cross both index fingers"
    "thumbs_not_pointing_upward" -> "point both thumbs up"
    "fingers_not_flexed" -> "curl four fingers"
    "triangle_requires_open_hands" -> "open fingers for triangle"
    "triangle_apex_or_base_open" -> "touch tips & thumb base"
    "hands_not_forming_triangle" -> "form clear triangle"
    else -> reason.replace('_', ' ')
}
