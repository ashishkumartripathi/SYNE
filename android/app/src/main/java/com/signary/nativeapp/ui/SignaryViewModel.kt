package com.signary.nativeapp.ui

import android.app.Application
import android.graphics.BitmapFactory
import android.os.SystemClock
import androidx.camera.core.ImageProxy
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.signary.nativeapp.SignaryApplication
import com.signary.nativeapp.auth.AuthUiState
import com.signary.nativeapp.data.ConsentPurpose
import com.signary.nativeapp.data.DatasetConsentException
import com.signary.nativeapp.data.DatasetSplitRole
import com.signary.nativeapp.data.LanguageCode
import com.signary.nativeapp.data.LanguageLibraryEntry
import com.signary.nativeapp.data.LanguageLibraryManager
import com.signary.nativeapp.data.LocalLandmarkSampleRecord
import com.signary.nativeapp.data.ParticipantConsentRecord
import com.signary.nativeapp.data.PresenterProfile
import com.signary.nativeapp.data.RecognitionHistoryRecord
import com.signary.nativeapp.data.SignarySettings
import com.signary.nativeapp.recognition.ActiveEnginePath
import com.signary.nativeapp.recognition.ConfirmationStatus
import com.signary.nativeapp.recognition.ContractStatus
import com.signary.nativeapp.recognition.DetectedHandObservation
import com.signary.nativeapp.recognition.FiveLayerTranslationDraft
import com.signary.nativeapp.recognition.HolisticModalityAudit
import com.signary.nativeapp.recognition.HolisticObservation
import com.signary.nativeapp.recognition.LinguisticSentenceComposer
import com.signary.nativeapp.recognition.MvpGestureId
import com.signary.nativeapp.recognition.MvpGestureSpec
import com.signary.nativeapp.recognition.PendingConfirmation
import com.signary.nativeapp.recognition.RecognitionEngineMode
import com.signary.nativeapp.recognition.RecognitionSessionCoordinator
import com.signary.nativeapp.recognition.RecognitionUiPhase
import com.signary.nativeapp.recognition.SignedTokenEvent
import com.signary.nativeapp.recognition.SignedTokenKind
import com.signary.nativeapp.recognition.TokenOrigin
import com.signary.nativeapp.recognition.TranscriptComposer
import com.signary.nativeapp.recognition.TranscriptState
import com.signary.nativeapp.recognition.UnifiedRecognitionPipeline
import com.signary.nativeapp.recognition.UnifiedRecognitionResult
import com.signary.nativeapp.shortcuts.GestureSignatureDescriptor
import com.signary.nativeapp.shortcuts.PersonalShortcutMath
import com.signary.nativeapp.shortcuts.PersonalShortcutRecord
import com.signary.nativeapp.shortcuts.ShortcutCollisionWarning
import com.signary.nativeapp.shortcuts.ShortcutPriority
import com.signary.nativeapp.speech.SpeechEngineState
import com.signary.nativeapp.vision.LandmarkerStatus
import com.signary.nativeapp.vision.MediaPipeHandLandmarkerClient
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.launch
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicBoolean
import kotlin.math.max

data class RecognizeUiState(
    val landmarkerStatus: LandmarkerStatus = LandmarkerStatus.Initializing,
    val cameraActive: Boolean = false,
    val cameraPaused: Boolean = false,
    val cameraError: String? = null,
    val framesProcessed: Long = 0L,
    val result: UnifiedRecognitionResult = UnifiedRecognitionResult(
        enginePath = ActiveEnginePath.NONE,
        contractStatus = ContractStatus.NO_HAND,
        uiPhase = RecognitionUiPhase.NO_HAND,
        statusHeadline = "Show one or both hands in frame",
        handCount = 0,
        gestureId = null,
        displayLabel = null,
        titleLabel = null,
        meaning = null,
        spokenPhrase = null,
        textToken = null,
        isSpaceControl = false,
        isTwoHandGesture = false,
        temporalRequired = false,
        confidence = 0f,
        rawScore = 0f,
        margin = 0f,
        rejectionReason = "no_hand_detected",
        scoreSemanticsKind = "uncalibrated_heuristic_softmax",
        trackedHands = emptyList(),
        inferenceTimeMs = 0L,
    ),
    val pendingConfirmation: PendingConfirmation? = null,
    val lastConfirmedPhrase: String? = null,
    val practiceTargetId: String? = null,
    val liveDetectedHandCount: Int = 0,
    val dwellProgress: Float = 0f,
    val activeOrigin: TokenOrigin? = null,
    val holisticAudit: HolisticModalityAudit = HolisticModalityAudit(),
)

data class PracticeSampleCheckResult(
    val gestureId: MvpGestureId,
    val running: Boolean = false,
    val result: UnifiedRecognitionResult? = null,
    val error: String? = null,
)

data class DatasetUiMessage(
    val isError: Boolean = false,
    val message: String,
)

class SignaryViewModel(application: Application) : AndroidViewModel(application) {
    private val app = application as SignaryApplication
    private val settingsRepo = app.settingsRepository
    private val historyRepo = app.historyRepository
    private val datasetRepo = app.datasetRepository
    private val speech = app.speechController
    private val landmarker = app.landmarkerClient
    private val holisticLandmarker = app.holisticLandmarkerClient
    private val authRepo = app.authRepository
    private val shortcutRepo = app.shortcutRepository
    private val coordinator = RecognitionSessionCoordinator(defaultStaticDwellMs = 1600.0)
    private val libraryManager = LanguageLibraryManager()

    val analysisExecutor: ExecutorService = Executors.newSingleThreadExecutor { r ->
        Thread(r, "SignaryVisionThread").apply { priority = Thread.NORM_PRIORITY }
    }

    private val processingBusy = AtomicBoolean(false)
    @Volatile
    private var lastAnalyzedElapsedMs: Long = 0L
    @Volatile
    private var lastFrameTimestampMs: Double = 0.0
    @Volatile
    private var latestDetectedHands: List<DetectedHandObservation> = emptyList()

    val settings: StateFlow<SignarySettings> = settingsRepo.settings.stateIn(
        scope = viewModelScope,
        started = SharingStarted.Eagerly,
        initialValue = SignarySettings(),
    )

    val historyRecords: StateFlow<List<RecognitionHistoryRecord>> = historyRepo.records
    val datasetConsents: StateFlow<List<ParticipantConsentRecord>> = datasetRepo.consents
    val datasetSamples: StateFlow<List<LocalLandmarkSampleRecord>> = datasetRepo.samples
    val speechState: StateFlow<SpeechEngineState> = speech.state
    val authState: StateFlow<AuthUiState> = authRepo.state
    val personalShortcuts: StateFlow<List<PersonalShortcutRecord>> = shortcutRepo.shortcuts

    private val _signedTokenEvents = MutableStateFlow<List<SignedTokenEvent>>(emptyList())
    private val _sentenceDraft = MutableStateFlow(
        LinguisticSentenceComposer.translate(emptyList(), LanguageCode.ASL),
    )
    val sentenceDraft: StateFlow<FiveLayerTranslationDraft> = _sentenceDraft.asStateFlow()

    private val _capturedShortcutSignature = MutableStateFlow<GestureSignatureDescriptor?>(null)
    val capturedShortcutSignature: StateFlow<GestureSignatureDescriptor?> = _capturedShortcutSignature.asStateFlow()

    private val _shortcutCollisions = MutableStateFlow<List<ShortcutCollisionWarning>>(emptyList())
    val shortcutCollisions: StateFlow<List<ShortcutCollisionWarning>> = _shortcutCollisions.asStateFlow()

    private val _shortcutFeedback = MutableStateFlow<Pair<String, Boolean>?>(null)
    val shortcutFeedback: StateFlow<Pair<String, Boolean>?> = _shortcutFeedback.asStateFlow()

    private val _recognizeState = MutableStateFlow(RecognizeUiState())
    val recognizeState: StateFlow<RecognizeUiState> = _recognizeState.asStateFlow()

    private val _transcriptState = MutableStateFlow(TranscriptState())
    val transcriptState: StateFlow<TranscriptState> = _transcriptState.asStateFlow()

    private val _practiceChecks = MutableStateFlow<Map<MvpGestureId, PracticeSampleCheckResult>>(emptyMap())
    val practiceChecks: StateFlow<Map<MvpGestureId, PracticeSampleCheckResult>> = _practiceChecks.asStateFlow()

    private val _datasetMessage = MutableStateFlow<DatasetUiMessage?>(null)
    val datasetMessage: StateFlow<DatasetUiMessage?> = _datasetMessage.asStateFlow()

    private val _languageLibraries = MutableStateFlow(libraryManager.list())
    val languageLibraries: StateFlow<List<LanguageLibraryEntry>> = _languageLibraries.asStateFlow()

    init {
        analysisExecutor.execute {
            val status = landmarker.initialize()
            val (poseOk, faceOk) = holisticLandmarker.initialize()
            _recognizeState.value = _recognizeState.value.copy(
                landmarkerStatus = status,
                holisticAudit = _recognizeState.value.holisticAudit.copy(
                    poseModelReady = poseOk,
                    faceModelReady = faceOk,
                ),
            )
        }
        viewModelScope.launch {
            authRepo.initialize()
        }
        viewModelScope.launch {
            shortcutRepo.initialize()
        }
        viewModelScope.launch {
            settingsRepo.settings.collect { cfg ->
                libraryManager.restoreInstalled(cfg.installedLibraryIds)
                _languageLibraries.value = libraryManager.list()
                _sentenceDraft.value = LinguisticSentenceComposer.translate(
                    _signedTokenEvents.value,
                    cfg.selectedLanguageCode,
                )
            }
        }
    }

    fun setPracticeTarget(gestureId: String?) {
        coordinator.reset()
        _recognizeState.value = _recognizeState.value.copy(
            practiceTargetId = gestureId,
            pendingConfirmation = null,
        )
    }

    fun setCameraPaused(paused: Boolean) {
        if (paused) {
            coordinator.reset()
            latestDetectedHands = emptyList()
        }
        _recognizeState.value = _recognizeState.value.copy(
            cameraPaused = paused,
            pendingConfirmation = if (paused) null else _recognizeState.value.pendingConfirmation,
            liveDetectedHandCount = if (paused) 0 else _recognizeState.value.liveDetectedHandCount,
        )
    }

    fun onCameraStarted(active: Boolean, error: String? = null) {
        _recognizeState.value = _recognizeState.value.copy(
            cameraActive = active,
            cameraError = error,
        )
    }

    fun analyzeCameraFrame(imageProxy: ImageProxy, isFrontCamera: Boolean) {
        val currentState = _recognizeState.value
        if (currentState.cameraPaused) {
            imageProxy.close()
            return
        }
        val nowElapsed = SystemClock.elapsedRealtime()
        if ((nowElapsed - lastAnalyzedElapsedMs) < 150L || !processingBusy.compareAndSet(false, true)) {
            imageProxy.close()
            return
        }
        lastAnalyzedElapsedMs = nowElapsed

        try {
            val tStart = SystemClock.elapsedRealtime()
            val rawBitmap = imageProxy.toBitmap()
            val rotation = imageProxy.imageInfo.rotationDegrees
            val upright = MediaPipeHandLandmarkerClient.rotateBitmap(rawBitmap, rotation)
            if (upright !== rawBitmap) {
                rawBitmap.recycle()
            }
            val aspectRatio = upright.width.toDouble() / max(1, upright.height).toDouble()
            val status = landmarker.status
            if (status !is LandmarkerStatus.Ready) {
                val initStatus = landmarker.initialize()
                _recognizeState.value = _recognizeState.value.copy(landmarkerStatus = initStatus)
                upright.recycle()
                return
            }

            val tsMs = max(lastFrameTimestampMs + 1.0, SystemClock.elapsedRealtime().toDouble())
            lastFrameTimestampMs = tsMs

            val tHand0 = SystemClock.elapsedRealtime()
            val hands = landmarker.detect(upright, swapHandedness = true)
            val handLatencyMs = max(1L, SystemClock.elapsedRealtime() - tHand0)

            val holisticObs: HolisticObservation = holisticLandmarker.detectPoseAndFace(
                uprightBitmap = upright,
                timestampMs = tsMs,
                handsObserved = hands.isNotEmpty(),
                handsLatencyMs = handLatencyMs,
            )
            upright.recycle()
            latestDetectedHands = hands

            val inferenceMs = max(1L, SystemClock.elapsedRealtime() - tStart)
            val cfg = settings.value
            val step = coordinator.processObservation(
                hands = hands,
                mode = cfg.engineMode,
                timestampMs = tsMs,
                aspectRatio = aspectRatio,
                mirrored = isFrontCamera,
                inferenceTimeMs = inferenceMs,
                staticDwellMsOverride = cfg.staticDwellMs.toDouble(),
                personalShortcuts = shortcutRepo.shortcuts.value,
            )

            _recognizeState.value = _recognizeState.value.copy(
                landmarkerStatus = status,
                framesProcessed = _recognizeState.value.framesProcessed + 1L,
                result = step.result,
                pendingConfirmation = step.pendingConfirmation,
                liveDetectedHandCount = hands.size,
                dwellProgress = step.dwellProgress,
                activeOrigin = step.origin,
                holisticAudit = holisticObs.audit,
            )
        } catch (t: Throwable) {
            _recognizeState.value = _recognizeState.value.copy(
                cameraError = "Frame processing error: ${t.message ?: t::class.java.simpleName}",
            )
        } finally {
            imageProxy.close()
            processingBusy.set(false)
        }
    }

    fun confirmPendingGesture(speakPhrase: Boolean = true) {
        val nowMs = max(lastFrameTimestampMs + 1.0, SystemClock.elapsedRealtime().toDouble())
        val confirmed = coordinator.confirmPending(nowMs) ?: return
        val cfg = settings.value
        val spokenOk = if (speakPhrase && cfg.speechEnabled) {
            speech.speakConfirmed(
                phrase = confirmed.spokenPhrase,
                rate = effectiveRate(cfg),
                pitch = cfg.presenterProfile.voicePitch,
                voiceName = cfg.selectedVoiceName,
            )
        } else {
            false
        }
        _transcriptState.value = TranscriptComposer.commitConfirmed(
            state = _transcriptState.value,
            textToken = confirmed.textToken,
            isSpaceControl = confirmed.isSpaceControl,
            label = confirmed.displayLabel,
        )
        val kind = when {
            confirmed.gestureId.startsWith("shortcut_") -> SignedTokenKind.SHORTCUT
            confirmed.isSpaceControl -> SignedTokenKind.CONTROL
            else -> SignedTokenKind.WORD
        }
        val nextEvents = _signedTokenEvents.value + SignedTokenEvent(
            tokenId = "tok_${System.currentTimeMillis()}",
            gloss = confirmed.displayLabel,
            displayText = confirmed.textToken,
            kind = kind,
            origin = confirmed.origin,
            confidence = confirmed.confidence,
            timestampMs = System.currentTimeMillis(),
            language = cfg.selectedLanguageCode,
        )
        _signedTokenEvents.value = nextEvents
        _sentenceDraft.value = LinguisticSentenceComposer.translate(
            nextEvents,
            cfg.selectedLanguageCode,
            poseStatus = "recognized",
        )
        val practiceActive = _recognizeState.value.practiceTargetId != null
        _recognizeState.value = _recognizeState.value.copy(
            pendingConfirmation = null,
            lastConfirmedPhrase = confirmed.spokenPhrase,
        )
        viewModelScope.launch {
            historyRepo.insert(
                gestureId = confirmed.gestureId,
                gestureLabel = confirmed.titleLabel,
                spokenPhrase = confirmed.spokenPhrase,
                engineMode = confirmed.enginePath,
                confidence = confirmed.confidence,
                margin = confirmed.margin,
                confirmationStatus = ConfirmationStatus.CONFIRMED,
                spoken = spokenOk,
                practiceMode = practiceActive,
            )
        }
    }

    fun rejectPendingGesture() {
        val rejected = coordinator.rejectOrRetryPending() ?: return
        val practiceActive = _recognizeState.value.practiceTargetId != null
        _recognizeState.value = _recognizeState.value.copy(pendingConfirmation = null)
        viewModelScope.launch {
            historyRepo.insert(
                gestureId = rejected.gestureId,
                gestureLabel = rejected.titleLabel,
                spokenPhrase = rejected.spokenPhrase,
                engineMode = rejected.enginePath,
                confidence = rejected.confidence,
                margin = rejected.margin,
                confirmationStatus = ConfirmationStatus.REJECTED,
                spoken = false,
                practiceMode = practiceActive,
            )
        }
    }

    fun retryPendingGesture() {
        coordinator.rejectOrRetryPending()
        _recognizeState.value = _recognizeState.value.copy(pendingConfirmation = null)
    }

    fun replayLastConfirmedSpeech() {
        val phrase = _recognizeState.value.lastConfirmedPhrase ?: return
        val cfg = settings.value
        if (cfg.speechEnabled) {
            speech.speakConfirmed(
                phrase = phrase,
                rate = effectiveRate(cfg),
                pitch = cfg.presenterProfile.voicePitch,
                voiceName = cfg.selectedVoiceName,
            )
        }
    }

    fun appendTranscriptSpace() {
        _transcriptState.value = TranscriptComposer.appendSpace(_transcriptState.value)
    }

    fun undoTranscriptToken() {
        _transcriptState.value = TranscriptComposer.undo(_transcriptState.value)
    }

    fun clearTranscript() {
        _transcriptState.value = TranscriptComposer.clear()
    }

    fun updateTranscriptText(raw: String) {
        _transcriptState.value = TranscriptComposer.replaceText(_transcriptState.value, raw)
    }

    fun speakTranscript(): Boolean {
        val text = _transcriptState.value.text.trim()
        if (text.isEmpty()) return false
        val cfg = settings.value
        return speech.speakConfirmed(
            phrase = text,
            rate = effectiveRate(cfg),
            pitch = cfg.presenterProfile.voicePitch,
            voiceName = cfg.selectedVoiceName,
        )
    }

    fun runPracticeSelfCheck(spec: MvpGestureSpec) {
        _practiceChecks.value = _practiceChecks.value + (
            spec.id to PracticeSampleCheckResult(gestureId = spec.id, running = true)
            )
        viewModelScope.launch(Dispatchers.Default) {
            try {
                val initStatus = landmarker.initialize()
                if (initStatus !is LandmarkerStatus.Ready) {
                    _practiceChecks.value = _practiceChecks.value + (
                        spec.id to PracticeSampleCheckResult(
                            gestureId = spec.id,
                            running = false,
                            error = (initStatus as? LandmarkerStatus.Failed)?.reason ?: "Engine not ready",
                        )
                        )
                    return@launch
                }
                val bmp = app.assets.open(spec.referenceAssetPath).use { stream ->
                    BitmapFactory.decodeStream(stream)
                } ?: error("Failed to decode ${spec.referenceAssetPath}")

                val t0 = SystemClock.elapsedRealtime()
                val aspectRatio = bmp.width.toDouble() / max(1, bmp.height).toDouble()
                val hands = landmarker.detect(bmp, swapHandedness = true)
                bmp.recycle()

                val pipeline = UnifiedRecognitionPipeline()
                val result = pipeline.evaluate(
                    hands = hands,
                    mode = RecognitionEngineMode.TWO_HAND_MVP4,
                    timestampMs = 100.0,
                    aspectRatio = aspectRatio,
                    mirrored = false,
                    inferenceTimeMs = max(1L, SystemClock.elapsedRealtime() - t0),
                )
                _practiceChecks.value = _practiceChecks.value + (
                    spec.id to PracticeSampleCheckResult(
                        gestureId = spec.id,
                        running = false,
                        result = result,
                    )
                    )
            } catch (t: Throwable) {
                _practiceChecks.value = _practiceChecks.value + (
                    spec.id to PracticeSampleCheckResult(
                        gestureId = spec.id,
                        running = false,
                        error = t.message ?: t::class.java.simpleName,
                    )
                    )
            }
        }
    }

    fun grantParticipantConsent(
        participantId: String,
        splitRole: DatasetSplitRole,
        purpose: ConsentPurpose = ConsentPurpose.GESTURE_EVALUATION,
    ) {
        viewModelScope.launch {
            try {
                val rec = datasetRepo.grantConsent(participantId, splitRole, purpose)
                _datasetMessage.value = DatasetUiMessage(
                    isError = false,
                    message = "Consent saved offline for '${rec.participantId}' (${rec.splitRole.label} split locked).",
                )
            } catch (e: DatasetConsentException) {
                _datasetMessage.value = DatasetUiMessage(isError = true, message = e.message)
            } catch (t: Throwable) {
                _datasetMessage.value = DatasetUiMessage(isError = true, message = t.message ?: "Consent error")
            }
        }
    }

    fun captureLiveLandmarkSample(
        participantId: String,
        targetLabel: String,
        lightingCondition: String,
    ) {
        val handsSnapshot = latestDetectedHands
        viewModelScope.launch {
            if (handsSnapshot.isEmpty()) {
                _datasetMessage.value = DatasetUiMessage(
                    isError = true,
                    message = "No live hand landmarks detected yet. Position a hand in the camera preview and try again.",
                )
                return@launch
            }
            try {
                val rec = datasetRepo.saveLandmarkSample(
                    participantId = participantId,
                    targetLabel = targetLabel,
                    handsLandmarks = handsSnapshot.map { it.landmarks },
                    lightingCondition = lightingCondition,
                )
                _datasetMessage.value = DatasetUiMessage(
                    isError = false,
                    message = "Saved ${rec.handCount}-hand landmarks for '${rec.targetLabel}' (${rec.splitRole.label}, 0 images stored).",
                )
            } catch (e: DatasetConsentException) {
                _datasetMessage.value = DatasetUiMessage(isError = true, message = e.message)
            } catch (t: Throwable) {
                _datasetMessage.value = DatasetUiMessage(isError = true, message = t.message ?: "Capture error")
            }
        }
    }

    fun withdrawAndDeleteParticipant(participantId: String) {
        viewModelScope.launch {
            try {
                val deleted = datasetRepo.withdrawAndDeleteParticipant(participantId)
                _datasetMessage.value = DatasetUiMessage(
                    isError = false,
                    message = "Consent withdrawn for '$participantId' and $deleted sample(s) permanently erased.",
                )
            } catch (e: DatasetConsentException) {
                _datasetMessage.value = DatasetUiMessage(isError = true, message = e.message)
            } catch (t: Throwable) {
                _datasetMessage.value = DatasetUiMessage(isError = true, message = t.message ?: "Delete error")
            }
        }
    }

    fun purgeAllDataset() {
        viewModelScope.launch {
            datasetRepo.purgeAllLocalDataset()
            _datasetMessage.value = DatasetUiMessage(
                isError = false,
                message = "All local participant consents and landmark samples purged.",
            )
        }
    }

    fun clearDatasetMessage() {
        _datasetMessage.value = null
    }

    fun deleteHistoryRecord(id: Long) {
        viewModelScope.launch { historyRepo.deleteById(id) }
    }

    fun clearHistory() {
        viewModelScope.launch { historyRepo.clearAll() }
    }

    fun setEngineMode(mode: RecognitionEngineMode) {
        coordinator.reset()
        _recognizeState.value = _recognizeState.value.copy(pendingConfirmation = null)
        viewModelScope.launch { settingsRepo.setEngineMode(mode) }
    }

    fun setPresenterProfile(profile: PresenterProfile) {
        viewModelScope.launch { settingsRepo.setPresenterProfile(profile) }
    }

    fun setSpeechEnabled(enabled: Boolean) {
        if (!enabled) speech.stop()
        viewModelScope.launch { settingsRepo.setSpeechEnabled(enabled) }
    }

    fun setSpeechRate(rate: Float) {
        viewModelScope.launch { settingsRepo.setSpeechRate(rate) }
    }

    fun setSelectedVoiceName(voiceName: String?) {
        viewModelScope.launch { settingsRepo.setSelectedVoiceName(voiceName) }
    }

    fun setPreferFrontCamera(front: Boolean) {
        viewModelScope.launch { settingsRepo.setPreferFrontCamera(front) }
    }

    fun setShowLandmarkOverlay(show: Boolean) {
        viewModelScope.launch { settingsRepo.setShowLandmarkOverlay(show) }
    }

    fun setHapticOnRecognized(enabled: Boolean) {
        viewModelScope.launch { settingsRepo.setHapticOnRecognized(enabled) }
    }

    fun setSelectedLanguageCode(code: LanguageCode) {
        viewModelScope.launch { settingsRepo.setSelectedLanguageCode(code) }
        _signedTokenEvents.value = emptyList()
        _sentenceDraft.value = LinguisticSentenceComposer.translate(emptyList(), code)
    }

    fun setStaticDwellMs(dwellMs: Int) {
        viewModelScope.launch { settingsRepo.setStaticDwellMs(dwellMs) }
    }

    fun undoSentenceToken() {
        val next = if (_signedTokenEvents.value.isNotEmpty()) _signedTokenEvents.value.dropLast(1) else emptyList()
        _signedTokenEvents.value = next
        _sentenceDraft.value = LinguisticSentenceComposer.translate(next, settings.value.selectedLanguageCode)
    }

    fun clearSentenceDraft() {
        _signedTokenEvents.value = emptyList()
        _sentenceDraft.value = LinguisticSentenceComposer.translate(emptyList(), settings.value.selectedLanguageCode)
    }

    fun speakSentenceDraft(): Boolean {
        val text = _sentenceDraft.value.sentenceDraft.trim()
        if (text.isEmpty()) return false
        val cfg = settings.value
        return speech.speakConfirmed(
            phrase = text,
            rate = effectiveRate(cfg),
            pitch = cfg.presenterProfile.voicePitch,
            voiceName = cfg.selectedVoiceName,
        )
    }

    fun applySentenceDraftToTranscript() {
        val draft = _sentenceDraft.value.sentenceDraft.trim()
        if (draft.isNotEmpty()) {
            _transcriptState.value = TranscriptComposer.replaceText(_transcriptState.value, draft)
        }
    }

    fun captureLivePersonalShortcut() {
        val handsSnapshot = latestDetectedHands
        if (handsSnapshot.isEmpty()) {
            _shortcutFeedback.value = ("Open Camera in Recognize tab and hold a hand in view first." to true)
            return
        }
        runCatching {
            val sig = PersonalShortcutMath.extractSignature(listOf(handsSnapshot), aspectRatio = 1.0)
            _capturedShortcutSignature.value = sig
            _shortcutCollisions.value = PersonalShortcutMath.detectCollisions(sig, shortcutRepo.shortcuts.value)
            _shortcutFeedback.value = ("Gesture captured cleanly. Enter a phrase and tap Save Shortcut." to false)
        }.onFailure { err ->
            _shortcutFeedback.value = ((err.message ?: "Unable to capture hand pose") to true)
        }
    }

    fun savePersonalShortcut(phrase: String, category: String, priority: ShortcutPriority) {
        val sig = _capturedShortcutSignature.value ?: run {
            _shortcutFeedback.value = ("Capture a live hand gesture before saving." to true)
            return
        }
        viewModelScope.launch {
            runCatching {
                val (saved, warns) = shortcutRepo.saveShortcut(
                    phrase = phrase,
                    category = category,
                    priority = priority,
                    signature = sig,
                )
                _capturedShortcutSignature.value = null
                _shortcutCollisions.value = warns
                _shortcutFeedback.value = ("Saved shortcut \"${saved.phrase}\"." to false)
            }.onFailure { err ->
                _shortcutFeedback.value = ((err.message ?: "Unable to save shortcut") to true)
            }
        }
    }

    fun updatePersonalShortcut(id: String, phrase: String, priority: ShortcutPriority) {
        viewModelScope.launch {
            shortcutRepo.updatePhraseAndPriority(id, phrase, priority)
            _shortcutFeedback.value = ("Updated personal shortcut." to false)
        }
    }

    fun deletePersonalShortcut(id: String) {
        viewModelScope.launch {
            shortcutRepo.removeShortcut(id)
            _shortcutFeedback.value = ("Removed personal shortcut." to false)
        }
    }

    fun exportPersonalShortcutsJson(): String = shortcutRepo.exportBundleJson()

    fun importPersonalShortcutsJson(rawJson: String) {
        viewModelScope.launch {
            runCatching {
                val (count, warns) = shortcutRepo.importBundleJson(rawJson)
                _shortcutCollisions.value = warns
                _shortcutFeedback.value = ("Imported $count verified shortcut(s)." to false)
            }.onFailure { err ->
                _shortcutFeedback.value = ((err.message ?: "Import checksum failed") to true)
            }
        }
    }

    fun speakCustomPhrase(phrase: String): Boolean {
        val clean = phrase.trim()
        if (clean.isEmpty()) return false
        val cfg = settings.value
        return speech.speakConfirmed(
            phrase = clean,
            rate = effectiveRate(cfg),
            pitch = cfg.presenterProfile.voicePitch,
            voiceName = cfg.selectedVoiceName,
        )
    }

    fun setShowAdvancedOptions(show: Boolean) {
        viewModelScope.launch { settingsRepo.setShowAdvancedOptions(show) }
    }

    fun downloadLanguageLibrary(id: String) {
        if (!app.connectivityChecker.isConnected()) {
            libraryManager.failDownload(id, "Offline: Connect to download new language packs. Installed packs continue working offline.")
            _languageLibraries.value = libraryManager.list()
            return
        }
        libraryManager.beginDownload(id)
        libraryManager.advanceProgress(id, 5_000_000L)
        _languageLibraries.value = libraryManager.list()
        val entry = libraryManager.get(id)
        if (entry != null) {
            val payload = "syne-pack:${entry.id}:${entry.version}".toByteArray()
            val result = libraryManager.verifyAndInstall(id, payload)
            _languageLibraries.value = libraryManager.list()
            if (result.status == com.signary.nativeapp.data.LibraryInstallStatus.INSTALLED) {
                viewModelScope.launch {
                    val updated = settings.value.installedLibraryIds + id
                    settingsRepo.setInstalledLibraryIds(updated)
                }
            }
        }
    }

    fun pauseLanguageLibraryDownload(id: String) {
        libraryManager.pauseDownload(id)
        _languageLibraries.value = libraryManager.list()
    }

    fun resumeLanguageLibraryDownload(id: String) {
        libraryManager.resumeDownload(id)
        _languageLibraries.value = libraryManager.list()
    }

    fun cancelLanguageLibraryDownload(id: String) {
        libraryManager.cancelDownload(id)
        _languageLibraries.value = libraryManager.list()
    }

    fun removeLanguageLibrary(id: String) {
        val current = libraryManager.get(id)
        libraryManager.removeLibrary(id)
        if (current != null && settings.value.selectedLanguageCode == current.languageCode) {
            viewModelScope.launch { settingsRepo.setSelectedLanguageCode(LanguageCode.ASL) }
        }
        viewModelScope.launch {
            settingsRepo.setInstalledLibraryIds(settings.value.installedLibraryIds - id)
        }
        _languageLibraries.value = libraryManager.list()
    }

    fun signIn(email: String, password: String, serverUrl: String, onSuccess: () -> Unit = {}) {
        viewModelScope.launch {
            if (authRepo.login(email, password, serverUrl)) {
                onSuccess()
            }
        }
    }

    fun registerAccount(
        email: String,
        password: String,
        displayName: String,
        serverUrl: String,
        onSuccess: () -> Unit = {},
    ) {
        viewModelScope.launch {
            if (authRepo.register(email, password, displayName, serverUrl)) {
                onSuccess()
            }
        }
    }

    fun refreshAccount() {
        viewModelScope.launch { authRepo.refreshOrValidateSession() }
    }

    fun updateAccountProfile(displayName: String, preferredHand: String, bio: String) {
        viewModelScope.launch { authRepo.updateProfile(displayName, preferredHand, bio) }
    }

    fun revokeAccountSession(sessionId: String) {
        viewModelScope.launch { authRepo.revokeSession(sessionId) }
    }

    fun signOutAccount(allDevices: Boolean, onDone: () -> Unit = {}) {
        viewModelScope.launch {
            authRepo.logout(allDevices)
            onDone()
        }
    }

    fun changeAccountPassword(currentPassword: String, newPassword: String, revokeOthers: Boolean) {
        viewModelScope.launch {
            authRepo.changePassword(currentPassword, newPassword, revokeOthers)
        }
    }

    fun requestEmailVerification() {
        viewModelScope.launch { authRepo.requestEmailVerification() }
    }

    fun confirmEmailVerification(token: String) {
        viewModelScope.launch { authRepo.confirmEmailVerification(token) }
    }

    fun requestPasswordReset(email: String, serverUrl: String) {
        viewModelScope.launch { authRepo.requestPasswordReset(email, serverUrl) }
    }

    fun confirmPasswordReset(token: String, newPassword: String, serverUrl: String, onSuccess: () -> Unit = {}) {
        viewModelScope.launch {
            if (authRepo.confirmPasswordReset(token, newPassword, serverUrl)) {
                onSuccess()
            }
        }
    }

    fun setAuthBackendUrl(url: String) {
        viewModelScope.launch { authRepo.setBackendUrl(url) }
    }

    fun clearAuthFeedback() {
        authRepo.clearFeedback()
    }

    fun testSpeechOutput(): Boolean {
        val cfg = settings.value
        return speech.speakConfirmed(
            phrase = "Hello, I am ${cfg.presenterProfile.displayName}. Syne offline speech is ready.",
            rate = effectiveRate(cfg),
            pitch = cfg.presenterProfile.voicePitch,
            voiceName = cfg.selectedVoiceName,
        )
    }

    private fun effectiveRate(cfg: SignarySettings): Float =
        (cfg.speechRate * (cfg.presenterProfile.defaultRate / 0.96f)).coerceIn(0.65f, 1.5f)

    override fun onCleared() {
        analysisExecutor.shutdown()
        super.onCleared()
    }
}
