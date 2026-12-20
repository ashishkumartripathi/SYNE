package com.signary.nativeapp.recognition

import kotlin.math.min

enum class ActiveEnginePath(val wireName: String, val badge: String) {
    NONE("none", "IDLE"),
    SINGLE_HAND_CORE("landmark_core", "SINGLE-HAND · 12 STATIC"),
    TWO_HAND_MVP4("landmark_mvp4", "TWO-HAND · G01–G04"),
}

data class UnifiedRecognitionResult(
    val enginePath: ActiveEnginePath,
    val contractStatus: ContractStatus,
    val uiPhase: RecognitionUiPhase,
    val statusHeadline: String,
    val handCount: Int,
    val gestureId: String?,
    val displayLabel: String?,
    val titleLabel: String?,
    val meaning: String?,
    val spokenPhrase: String?,
    val textToken: String?,
    val isSpaceControl: Boolean,
    val isTwoHandGesture: Boolean,
    val temporalRequired: Boolean,
    val confidence: Float,
    val rawScore: Float,
    val margin: Float,
    val rejectionReason: String?,
    val scoreSemanticsKind: String,
    val trackedHands: List<TrackedHand>,
    val inferenceTimeMs: Long,
)

/**
 * Unified single-hand (12 static signs via LandmarkCoreClassifier) and two-hand
 * (G01-G04 via TwoHandTracker + MvpFourGestureEngine) recognition pipeline.
 */
class UnifiedRecognitionPipeline(
    private val tracker: TwoHandTracker = TwoHandTracker(windowSize = 24),
    private val coreClassifier: LandmarkCoreClassifier = LandmarkCoreClassifier(),
    private val mvp4Engine: MvpFourGestureEngine = MvpFourGestureEngine(),
    private val g01Recognizer: G01ClappingRecognizer = G01ClappingRecognizer(),
) {
    private var lastValidFeatures: NormalizedHandFeatures? = null
    private var trackingLossGraceFrames: Int = 0

    @Synchronized
    fun reset() {
        tracker.clear()
        lastValidFeatures = null
        trackingLossGraceFrames = 0
    }

    @Synchronized
    fun evaluate(
        hands: List<DetectedHandObservation>,
        mode: RecognitionEngineMode,
        timestampMs: Double,
        aspectRatio: Double = 1.0,
        mirrored: Boolean = false,
        inferenceTimeMs: Long = 0L,
    ): UnifiedRecognitionResult {
        val (frame, history) = tracker.update(
            hands = hands,
            timestampMs = timestampMs,
            aspectRatio = aspectRatio,
            mirrored = mirrored,
        )

        if (frame.rawHandCount == 0) {
            trackingLossGraceFrames++
            if (mode != RecognitionEngineMode.SINGLE_HAND_CORE &&
                history.size >= 6 &&
                trackingLossGraceFrames <= 2
            ) {
                val g01Res = g01Recognizer.scoreSequence(history)
                if (g01Res.matched) {
                    val g01Spec = MvpFourVocabulary.byId.getValue(MvpGestureId.G01)
                    return UnifiedRecognitionResult(
                        enginePath = ActiveEnginePath.TWO_HAND_MVP4,
                        contractStatus = ContractStatus.RECOGNIZED,
                        uiPhase = RecognitionUiPhase.RECOGNIZED,
                        statusHeadline = g01Spec.label,
                        handCount = 0,
                        gestureId = g01Spec.id.code,
                        displayLabel = g01Spec.label,
                        titleLabel = g01Spec.label,
                        meaning = g01Spec.meaning,
                        spokenPhrase = g01Spec.spokenPhrase,
                        textToken = g01Spec.spokenPhrase,
                        isSpaceControl = false,
                        isTwoHandGesture = true,
                        temporalRequired = true,
                        confidence = g01Res.score.toFloat(),
                        rawScore = g01Res.score.toFloat(),
                        margin = g01Res.score.toFloat(),
                        rejectionReason = null,
                        scoreSemanticsKind = "uncalibrated_heuristic_softmax",
                        trackedHands = emptyList(),
                        inferenceTimeMs = inferenceTimeMs,
                    )
                }
            }
            if (trackingLossGraceFrames > 3) {
                lastValidFeatures = null
            }
            return UnifiedRecognitionResult(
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
                inferenceTimeMs = inferenceTimeMs,
            )
        }

        trackingLossGraceFrames = 0

        return when (mode) {
            RecognitionEngineMode.SINGLE_HAND_CORE -> {
                evaluateSingleHandCore(frame.trackedHands.first(), frame.trackedHands, aspectRatio, inferenceTimeMs)
            }
            RecognitionEngineMode.TWO_HAND_MVP4 -> {
                fromMvp4Decision(mvp4Engine.evaluateTrackedFrames(history, inferenceTimeMs = inferenceTimeMs), frame.trackedHands)
            }
            RecognitionEngineMode.UNIFIED_AUTO -> {
                if (frame.rawHandCount == 1) {
                    val g01Window = if (history.size >= 6) g01Recognizer.scoreSequence(history) else null
                    if (g01Window != null && g01Window.matched && !frame.trackedHands.first().tooSmall) {
                        val g01Spec = MvpFourVocabulary.byId.getValue(MvpGestureId.G01)
                        return UnifiedRecognitionResult(
                            enginePath = ActiveEnginePath.TWO_HAND_MVP4,
                            contractStatus = ContractStatus.RECOGNIZED,
                            uiPhase = RecognitionUiPhase.RECOGNIZED,
                            statusHeadline = g01Spec.label,
                            handCount = 1,
                            gestureId = g01Spec.id.code,
                            displayLabel = g01Spec.label,
                            titleLabel = g01Spec.label,
                            meaning = g01Spec.meaning,
                            spokenPhrase = g01Spec.spokenPhrase,
                            textToken = g01Spec.spokenPhrase,
                            isSpaceControl = false,
                            isTwoHandGesture = true,
                            temporalRequired = true,
                            confidence = g01Window.score.toFloat(),
                            rawScore = g01Window.score.toFloat(),
                            margin = g01Window.score.toFloat(),
                            rejectionReason = null,
                            scoreSemanticsKind = "uncalibrated_heuristic_softmax",
                            trackedHands = frame.trackedHands,
                            inferenceTimeMs = inferenceTimeMs,
                        )
                    }
                    evaluateSingleHandCore(frame.trackedHands.first(), frame.trackedHands, aspectRatio, inferenceTimeMs)
                } else {
                    fromMvp4Decision(mvp4Engine.evaluateTrackedFrames(history, inferenceTimeMs = inferenceTimeMs), frame.trackedHands)
                }
            }
        }
    }

    private fun evaluateSingleHandCore(
        hand: TrackedHand,
        allTracked: List<TrackedHand>,
        aspectRatio: Double,
        inferenceTimeMs: Long,
    ): UnifiedRecognitionResult {
        if (hand.tooSmall) {
            return UnifiedRecognitionResult(
                enginePath = ActiveEnginePath.SINGLE_HAND_CORE,
                contractStatus = ContractStatus.UNKNOWN,
                uiPhase = RecognitionUiPhase.REJECTED,
                statusHeadline = "Move hand closer to camera",
                handCount = allTracked.size,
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
                rejectionReason = "hand_too_small",
                scoreSemanticsKind = "uncalibrated_heuristic_softmax",
                trackedHands = allTracked,
                inferenceTimeMs = inferenceTimeMs,
            )
        }
        val features = try {
            LandmarkFeatureExtractor.extract(
                hand.landmarks,
                handedness = hand.handedness ?: "Right",
                aspectRatio = aspectRatio,
            )
        } catch (exc: LandmarkValidationException) {
            return UnifiedRecognitionResult(
                enginePath = ActiveEnginePath.SINGLE_HAND_CORE,
                contractStatus = ContractStatus.UNKNOWN,
                uiPhase = RecognitionUiPhase.REJECTED,
                statusHeadline = "Hand landmarks unstable",
                handCount = allTracked.size,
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
                rejectionReason = exc.message ?: "invalid_landmarks",
                scoreSemanticsKind = "uncalibrated_heuristic_softmax",
                trackedHands = allTracked,
                inferenceTimeMs = inferenceTimeMs,
            )
        }
        lastValidFeatures = features
        val out = coreClassifier.predict(features)
        val spec = out.gestureSpec
        if (out.rejected || spec == null) {
            val status = if (out.rejectionReason == "unsupported_or_low_confidence" && out.confidence < 0.35) {
                ContractStatus.UNKNOWN
            } else {
                ContractStatus.UNCERTAIN
            }
            val uiPhase = if (out.rejectionReason == "ambiguous_margin") {
                RecognitionUiPhase.AMBIGUOUS
            } else {
                RecognitionUiPhase.REJECTED
            }
            return UnifiedRecognitionResult(
                enginePath = ActiveEnginePath.SINGLE_HAND_CORE,
                contractStatus = status,
                uiPhase = uiPhase,
                statusHeadline = if (uiPhase == RecognitionUiPhase.AMBIGUOUS) "Ambiguous handshape" else "Unsupported static handshape",
                handCount = allTracked.size,
                gestureId = null,
                displayLabel = null,
                titleLabel = null,
                meaning = null,
                spokenPhrase = null,
                textToken = null,
                isSpaceControl = false,
                isTwoHandGesture = false,
                temporalRequired = false,
                confidence = out.confidence.toFloat(),
                rawScore = out.rawScore.toFloat(),
                margin = out.margin.toFloat(),
                rejectionReason = out.rejectionReason ?: "unsupported_or_low_confidence",
                scoreSemanticsKind = "uncalibrated_heuristic_softmax",
                trackedHands = allTracked,
                inferenceTimeMs = inferenceTimeMs,
            )
        }

        val isSpace = spec.id == "l_sign"
        val spokenText = if (isSpace) "Space" else spec.display
        return UnifiedRecognitionResult(
            enginePath = ActiveEnginePath.SINGLE_HAND_CORE,
            contractStatus = ContractStatus.RECOGNIZED,
            uiPhase = RecognitionUiPhase.RECOGNIZED,
            statusHeadline = "${spec.display} · ${spec.label}",
            handCount = allTracked.size,
            gestureId = spec.id,
            displayLabel = spec.display,
            titleLabel = spec.label,
            meaning = spec.meaning,
            spokenPhrase = spokenText,
            textToken = spec.textToken,
            isSpaceControl = isSpace,
            isTwoHandGesture = false,
            temporalRequired = false,
            confidence = out.confidence.toFloat(),
            rawScore = out.rawScore.toFloat(),
            margin = out.margin.toFloat(),
            rejectionReason = null,
            scoreSemanticsKind = "uncalibrated_heuristic_softmax",
            trackedHands = allTracked,
            inferenceTimeMs = inferenceTimeMs,
        )
    }

    private fun fromMvp4Decision(
        decision: RecognitionDecision,
        trackedHands: List<TrackedHand>,
    ): UnifiedRecognitionResult {
        val spec = decision.predictedGesture
        val headline = spec?.label ?: when (decision.uiPhase) {
            RecognitionUiPhase.NO_HAND -> "Show both hands in frame"
            RecognitionUiPhase.ONE_HAND -> "1 hand seen — 2 hands needed for G01–G04"
            RecognitionUiPhase.TWO_HANDS_EVALUATING -> "Two hands tracked — evaluating pose"
            RecognitionUiPhase.AMBIGUOUS -> "Ambiguous two-hand pose"
            RecognitionUiPhase.REJECTED -> "Unsupported two-hand pose"
            RecognitionUiPhase.RECOGNIZED -> "Ready for confirmation"
        }
        return UnifiedRecognitionResult(
            enginePath = ActiveEnginePath.TWO_HAND_MVP4,
            contractStatus = decision.contractStatus,
            uiPhase = decision.uiPhase,
            statusHeadline = headline,
            handCount = min(2, decision.handCount),
            gestureId = spec?.id?.code,
            displayLabel = spec?.label,
            titleLabel = spec?.label,
            meaning = spec?.meaning,
            spokenPhrase = spec?.spokenPhrase,
            textToken = spec?.spokenPhrase,
            isSpaceControl = false,
            isTwoHandGesture = true,
            temporalRequired = spec?.temporalRequired == true,
            confidence = decision.confidence,
            rawScore = decision.rawScore,
            margin = decision.margin,
            rejectionReason = decision.rejectionReason,
            scoreSemanticsKind = decision.scoreSemantics.kind,
            trackedHands = trackedHands,
            inferenceTimeMs = decision.inferenceTimeMs,
        )
    }
}
