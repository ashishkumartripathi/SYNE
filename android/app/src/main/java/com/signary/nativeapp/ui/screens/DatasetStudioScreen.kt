package com.signary.nativeapp.ui.screens

import android.Manifest
import android.content.pm.PackageManager
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.camera.core.CameraSelector
import androidx.camera.core.ImageAnalysis
import androidx.camera.core.ImageProxy
import androidx.camera.core.Preview
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.camera.view.PreviewView
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.defaultMinSize
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.outlined.DeleteForever
import androidx.compose.material.icons.outlined.Lock
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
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
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.core.content.ContextCompat
import androidx.lifecycle.compose.LocalLifecycleOwner
import com.signary.nativeapp.data.ConsentPurpose
import com.signary.nativeapp.data.DatasetSplitRole
import com.signary.nativeapp.data.LocalLandmarkSampleRecord
import com.signary.nativeapp.data.ParticipantConsentRecord
import com.signary.nativeapp.data.SignarySettings
import com.signary.nativeapp.recognition.CoreLandmarkVocabulary
import com.signary.nativeapp.recognition.MvpFourVocabulary
import com.signary.nativeapp.recognition.ReferenceVocabulary19
import com.signary.nativeapp.ui.DatasetUiMessage
import com.signary.nativeapp.ui.RecognizeUiState
import com.signary.nativeapp.ui.components.HandLandmarkOverlay
import com.signary.nativeapp.ui.components.SignaryCard
import com.signary.nativeapp.ui.components.StatusPill
import com.signary.nativeapp.ui.theme.SignaryColors
import java.text.DateFormat
import java.util.Date
import java.util.concurrent.ExecutorService

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun DatasetStudioScreen(
    uiState: RecognizeUiState,
    settings: SignarySettings,
    consents: List<ParticipantConsentRecord>,
    samples: List<LocalLandmarkSampleRecord>,
    statusMessage: DatasetUiMessage?,
    analysisExecutor: ExecutorService,
    onAnalyzeFrame: (ImageProxy, Boolean) -> Unit,
    onGrantConsent: (String, DatasetSplitRole, ConsentPurpose) -> Unit,
    onCaptureLiveSample: (String, String, String) -> Unit,
    onWithdrawParticipant: (String) -> Unit,
    onPurgeAll: () -> Unit,
    onBack: () -> Unit,
) {
    val context = LocalContext.current
    val lifecycleOwner = LocalLifecycleOwner.current
    val timeFormatter = remember { DateFormat.getDateTimeInstance(DateFormat.SHORT, DateFormat.SHORT) }

    var hasCameraPermission by remember {
        mutableStateOf(
            ContextCompat.checkSelfPermission(context, Manifest.permission.CAMERA) ==
                PackageManager.PERMISSION_GRANTED
        )
    }
    val permissionLauncher = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.RequestPermission(),
    ) { granted ->
        hasCameraPermission = granted
    }

    var participantInput by remember { mutableStateOf("signer_01") }
    var selectedSplit by remember { mutableStateOf(DatasetSplitRole.TRAIN) }
    var selectedPurpose by remember { mutableStateOf(ConsentPurpose.LANDMARK_TRAINING) }
    val allTargets = remember {
        (CoreLandmarkVocabulary.specs.map { it.id to "${it.id} (${it.display})" } +
            MvpFourVocabulary.specs.map { it.id.code to "${it.id.code} (${it.label})" } +
            ReferenceVocabulary19.targets.filter { it.shippedAliasId == null }.map { it.id to "${it.id} (${it.targetLabel})" })
            .distinctBy { it.first }
    }
    var selectedTargetLabel by remember { mutableStateOf("open_palm") }
    var lightingCondition by remember { mutableStateOf("indoor_neutral") }
    var cameraEnabled by remember { mutableStateOf(false) }
    var confirmPurge by remember { mutableStateOf(false) }

    if (confirmPurge) {
        AlertDialog(
            onDismissRequest = { confirmPurge = false },
            title = { Text("Purge all local dataset files?") },
            text = { Text("This erases every offline consent record (${consents.size}) and every stored landmark sequence (${samples.size}).") },
            confirmButton = {
                TextButton(onClick = {
                    confirmPurge = false
                    onPurgeAll()
                }) {
                    Text("Purge all", color = SignaryColors.Danger)
                }
            },
            dismissButton = {
                TextButton(onClick = { confirmPurge = false }) { Text("Cancel") }
            },
        )
    }

    LaunchedEffect(consents) {
        val firstActive = consents.firstOrNull { !it.withdrawn }
        if (firstActive != null && participantInput.isBlank()) {
            participantInput = firstActive.participantId
        }
    }

    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        item {
            Row(verticalAlignment = Alignment.CenterVertically) {
                OutlinedButton(
                    onClick = onBack,
                    shape = RoundedCornerShape(50),
                    contentPadding = PaddingValues(horizontal = 12.dp, vertical = 6.dp),
                ) {
                    Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = "Back")
                    Spacer(Modifier.width(6.dp))
                    Text("Back")
                }
                Spacer(Modifier.width(12.dp))
                Column {
                    Text("Dataset Studio", style = MaterialTheme.typography.titleLarge)
                    Text("Consent-gated offline landmark collection", style = MaterialTheme.typography.bodySmall)
                }
            }
        }

        item {
            SignaryCard(containerColor = SignaryColors.Brand50, borderColor = SignaryColors.Brand300) {
                Column(modifier = Modifier.padding(16.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Icon(Icons.Outlined.Lock, contentDescription = null, tint = SignaryColors.Brand700)
                        Spacer(Modifier.width(8.dp))
                        Text(
                            text = "STRICT PRIVACY BOUNDARY",
                            style = MaterialTheme.typography.labelMedium,
                            color = SignaryColors.Brand700,
                        )
                    }
                    Spacer(Modifier.height(6.dp))
                    Text(
                        text = "• Camera permission NEVER grants dataset consent.\n" +
                            "• Only 21-point hand coordinates & pseudonymous split metadata are written locally.\n" +
                            "• Zero raw images or video frames are saved, and split locking prevents train/val/test leakage.",
                        style = MaterialTheme.typography.bodySmall,
                        color = SignaryColors.InkSoft,
                    )
                }
            }
        }

        if (statusMessage != null) {
            item {
                SignaryCard(
                    containerColor = if (statusMessage.isError) SignaryColors.DangerSoft else SignaryColors.SuccessSoft,
                    borderColor = if (statusMessage.isError) SignaryColors.Danger else SignaryColors.Success,
                ) {
                    Text(
                        text = statusMessage.message,
                        style = MaterialTheme.typography.bodyMedium,
                        color = if (statusMessage.isError) SignaryColors.Danger else SignaryColors.Success,
                        modifier = Modifier.padding(14.dp),
                    )
                }
            }
        }

        item {
            SignaryCard {
                Column(modifier = Modifier.padding(16.dp)) {
                    Text("1. PARTICIPANT CONSENT LEDGER", style = MaterialTheme.typography.labelMedium, color = SignaryColors.Brand600)
                    Spacer(Modifier.height(8.dp))
                    OutlinedTextField(
                        value = participantInput,
                        onValueChange = { participantInput = it },
                        label = { Text("Pseudonymous Participant ID (e.g. signer_01)") },
                        singleLine = true,
                        modifier = Modifier.fillMaxWidth(),
                    )
                    Spacer(Modifier.height(8.dp))
                    Text("Split Role (locked per participant)", style = MaterialTheme.typography.labelSmall, color = SignaryColors.InkMuted)
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        DatasetSplitRole.entries.forEach { role ->
                            FilterChip(
                                selected = selectedSplit == role,
                                onClick = { selectedSplit = role },
                                label = { Text(role.label) },
                                colors = FilterChipDefaults.filterChipColors(
                                    selectedContainerColor = SignaryColors.Brand100,
                                    selectedLabelColor = SignaryColors.Brand700,
                                ),
                            )
                        }
                    }
                    Spacer(Modifier.height(6.dp))
                    Text("Collection Purpose", style = MaterialTheme.typography.labelSmall, color = SignaryColors.InkMuted)
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        ConsentPurpose.entries.forEach { p ->
                            FilterChip(
                                selected = selectedPurpose == p,
                                onClick = { selectedPurpose = p },
                                label = { Text(p.label) },
                                colors = FilterChipDefaults.filterChipColors(
                                    selectedContainerColor = SignaryColors.Brand100,
                                    selectedLabelColor = SignaryColors.Brand700,
                                ),
                            )
                        }
                    }
                    Spacer(Modifier.height(10.dp))
                    Button(
                        onClick = { onGrantConsent(participantInput, selectedSplit, selectedPurpose) },
                        modifier = Modifier.fillMaxWidth().defaultMinSize(minHeight = 48.dp),
                        colors = ButtonDefaults.buttonColors(containerColor = SignaryColors.Brand500),
                        shape = RoundedCornerShape(50),
                    ) {
                        Text("Grant Explicit Offline Consent", color = Color.White)
                    }
                }
            }
        }

        item {
            SignaryCard {
                Column(modifier = Modifier.padding(16.dp)) {
                    Text("2. CAPTURE LANDMARK SAMPLE", style = MaterialTheme.typography.labelMedium, color = SignaryColors.Brand600)
                    Spacer(Modifier.height(6.dp))
                    Text(
                        text = "Turn on the local landmark sensor, hold the target pose, and capture 21-point landmarks into local JSONL storage.",
                        style = MaterialTheme.typography.bodySmall,
                    )
                    Spacer(Modifier.height(10.dp))
                    Text("Target Class", style = MaterialTheme.typography.labelSmall, color = SignaryColors.InkMuted)
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        allTargets.forEach { (id, label) ->
                            FilterChip(
                                selected = selectedTargetLabel == id,
                                onClick = { selectedTargetLabel = id },
                                label = { Text(id, maxLines = 1) },
                                colors = FilterChipDefaults.filterChipColors(
                                    selectedContainerColor = SignaryColors.Brand100,
                                    selectedLabelColor = SignaryColors.Brand700,
                                ),
                            )
                        }
                    }
                    Spacer(Modifier.height(6.dp))
                    Text("Lighting Condition", style = MaterialTheme.typography.labelSmall, color = SignaryColors.InkMuted)
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        listOf("indoor_neutral", "bright_front", "dim_room").forEach { light ->
                            FilterChip(
                                selected = lightingCondition == light,
                                onClick = { lightingCondition = light },
                                label = { Text(light.replace('_', ' ')) },
                                colors = FilterChipDefaults.filterChipColors(
                                    selectedContainerColor = SignaryColors.Brand100,
                                    selectedLabelColor = SignaryColors.Brand700,
                                ),
                            )
                        }
                    }
                    Spacer(Modifier.height(10.dp))
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        OutlinedButton(
                            onClick = {
                                if (!hasCameraPermission) {
                                    permissionLauncher.launch(Manifest.permission.CAMERA)
                                } else {
                                    cameraEnabled = !cameraEnabled
                                }
                            },
                            modifier = Modifier.weight(1f).defaultMinSize(minHeight = 46.dp),
                            shape = RoundedCornerShape(50),
                        ) {
                            Text(
                                when {
                                    !hasCameraPermission -> "Allow Camera"
                                    cameraEnabled -> "Stop Sensor"
                                    else -> "Start Sensor"
                                }
                            )
                        }
                        Button(
                            onClick = {
                                onCaptureLiveSample(participantInput, selectedTargetLabel, lightingCondition)
                            },
                            modifier = Modifier.weight(1.2f).defaultMinSize(minHeight = 46.dp),
                            colors = ButtonDefaults.buttonColors(containerColor = SignaryColors.Brand500),
                            shape = RoundedCornerShape(50),
                        ) {
                            Text("Capture Landmarks", color = Color.White)
                        }
                    }

                    if (cameraEnabled && hasCameraPermission) {
                        Spacer(Modifier.height(12.dp))
                        val previewView = remember(context) {
                            PreviewView(context).apply {
                                implementationMode = PreviewView.ImplementationMode.COMPATIBLE
                                scaleType = PreviewView.ScaleType.FILL_CENTER
                            }
                        }
                        DisposableEffect(lifecycleOwner, settings.preferFrontCamera) {
                            val providerFuture = ProcessCameraProvider.getInstance(context)
                            val mainExecutor = ContextCompat.getMainExecutor(context)
                            var boundProvider: ProcessCameraProvider? = null
                            providerFuture.addListener(
                                {
                                    runCatching {
                                        val provider = providerFuture.get()
                                        boundProvider = provider
                                        val hasFront = provider.hasCamera(CameraSelector.DEFAULT_FRONT_CAMERA)
                                        val useFront = settings.preferFrontCamera && hasFront
                                        val selector = if (useFront) CameraSelector.DEFAULT_FRONT_CAMERA else CameraSelector.DEFAULT_BACK_CAMERA
                                        val preview = Preview.Builder().build().apply {
                                            surfaceProvider = previewView.surfaceProvider
                                        }
                                        val analysis = ImageAnalysis.Builder()
                                            .setBackpressureStrategy(ImageAnalysis.STRATEGY_KEEP_ONLY_LATEST)
                                            .build().apply {
                                                setAnalyzer(analysisExecutor) { proxy -> onAnalyzeFrame(proxy, useFront) }
                                            }
                                        provider.unbindAll()
                                        provider.bindToLifecycle(lifecycleOwner, selector, preview, analysis)
                                    }
                                },
                                mainExecutor,
                            )
                            onDispose {
                                runCatching { boundProvider?.unbindAll() }
                            }
                        }

                        Box(
                            modifier = Modifier
                                .fillMaxWidth()
                                .aspectRatio(4f / 3f)
                                .clip(RoundedCornerShape(14.dp))
                                .background(SignaryColors.Ink),
                        ) {
                            AndroidView(factory = { previewView }, modifier = Modifier.fillMaxSize())
                            if (uiState.result.trackedHands.isNotEmpty()) {
                                HandLandmarkOverlay(
                                    trackedHands = uiState.result.trackedHands,
                                    mirrorX = settings.preferFrontCamera,
                                )
                            }
                            StatusPill(
                                text = "TRACKED: ${uiState.liveDetectedHandCount} HAND(S) · NO VIDEO SAVED",
                                textColor = Color.White,
                                backgroundColor = SignaryColors.Ink.copy(alpha = 0.72f),
                                dotColor = SignaryColors.Success,
                                modifier = Modifier.align(Alignment.TopStart).padding(10.dp),
                            )
                        }
                    }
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
                        Text(
                            text = "ENROLLED PARTICIPANTS (${consents.size})",
                            style = MaterialTheme.typography.labelMedium,
                            color = SignaryColors.Brand600,
                        )
                        if (consents.isNotEmpty() || samples.isNotEmpty()) {
                            OutlinedButton(
                                onClick = { confirmPurge = true },
                                border = BorderStroke(1.dp, SignaryColors.LineStrong),
                                shape = RoundedCornerShape(50),
                            ) {
                                Text("Purge All", color = SignaryColors.Danger)
                            }
                        }
                    }
                    Spacer(Modifier.height(8.dp))
                    if (consents.isEmpty()) {
                        Text(
                            text = "No participants have granted offline consent yet.",
                            style = MaterialTheme.typography.bodySmall,
                        )
                    } else {
                        consents.forEachIndexed { idx, rec ->
                            if (idx > 0) HorizontalDivider(modifier = Modifier.padding(vertical = 8.dp), color = SignaryColors.Line)
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.SpaceBetween,
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                Column(modifier = Modifier.weight(1f)) {
                                    Text("${rec.participantId} · ${rec.splitRole.label}", style = MaterialTheme.typography.titleMedium)
                                    Text(
                                        text = if (rec.withdrawn) "Withdrawn" else "Active (${rec.purpose.label}) · ${timeFormatter.format(Date(rec.grantedAtMs))}",
                                        style = MaterialTheme.typography.bodySmall,
                                    )
                                }
                                if (!rec.withdrawn) {
                                    IconButton(onClick = { onWithdrawParticipant(rec.participantId) }) {
                                        Icon(
                                            Icons.Outlined.DeleteForever,
                                            contentDescription = "Withdraw & erase",
                                            tint = SignaryColors.Danger,
                                        )
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }

        if (samples.isNotEmpty()) {
            item {
                Text(
                    text = "STORED LANDMARK SEQUENCES (${samples.size})",
                    style = MaterialTheme.typography.labelMedium,
                    color = SignaryColors.Brand600,
                )
            }
            items(samples.take(20), key = { it.sampleId }) { sample ->
                SignaryCard {
                    Column(modifier = Modifier.padding(14.dp)) {
                        Text(
                            text = "${sample.targetLabel} · ${sample.handCount} hand(s)",
                            style = MaterialTheme.typography.titleMedium,
                        )
                        Text(
                            text = "Participant ${sample.participantId} (${sample.splitRole.label}) · ${sample.lightingCondition}",
                            style = MaterialTheme.typography.bodySmall,
                        )
                    }
                }
            }
        }
    }
}
