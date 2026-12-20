package com.signary.nativeapp.recognition

import com.signary.nativeapp.shortcuts.PersonalShortcutMath
import com.signary.nativeapp.shortcuts.PersonalShortcutRecord
import com.signary.nativeapp.shortcuts.ShortcutPriority
import kotlin.math.min

enum class ConfirmationStatus(val dbValue: String) {
    CONFIRMED("confirmed"),
    REJECTED("rejected"),
}

data class PendingConfirmation(
    val gestureId: String,
    val displayLabel: String,
    val titleLabel: String,
    val spokenPhrase: String,
    val textToken: String,
    val meaning: String,
    val isSpaceControl: Boolean,
    val enginePath: ActiveEnginePath,
    val confidence: Float,
    val rawScore: Float,
    val margin: Float,
    val detectedAtMs: Long,
    val origin: TokenOrigin = TokenOrigin.STATIC_DWELL,
)

data class SessionStepResult(
    val result: UnifiedRecognitionResult,
    val pendingConfirmation: PendingConfirmation?,
    val dwellProgress: Float = 0f,
    val origin: TokenOrigin? = null,
)

/**
 * Unified coordinator for static baseline, dynamic spatiotemporal trajectories, and
 * personal gesture shortcuts with calibrated dwell separation and mandatory confirmation.
 */
class RecognitionSessionCoordinator(
    private val pipeline: UnifiedRecognitionPipeline = UnifiedRecognitionPipeline(),
    private val staticHoldFrames: Int = 2,
    private val defaultStaticDwellMs: Double = 0.0,
) {
    private var pending: PendingConfirmation? = null
    private var lastCandidateId: String? = null
    private var candidateStartMs: Double? = null
    private var consecutiveMatches: Int = 0
    private var cooldownGestureId: String? = null
    private var cooldownUntilMs: Double = 0.0

    @Synchronized
    fun reset() {
        pipeline.reset()
        pending = null
        lastCandidateId = null
        candidateStartMs = null
        consecutiveMatches = 0
        cooldownGestureId = null
        cooldownUntilMs = 0.0
    }

    @Synchronized
    fun processObservation(
        hands: List<DetectedHandObservation>,
        mode: RecognitionEngineMode,
        timestampMs: Double,
        aspectRatio: Double,
        mirrored: Boolean = false,
        inferenceTimeMs: Long = 0L,
        staticDwellMsOverride: Double? = null,
        personalShortcuts: List<PersonalShortcutRecord> = emptyList(),
    ): SessionStepResult {
        var result = pipeline.evaluate(
            hands = hands,
            mode = mode,
            timestampMs = timestampMs,
            aspectRatio = aspectRatio,
            mirrored = mirrored,
            inferenceTimeMs = inferenceTimeMs,
        )

        var matchedShortcut: PersonalShortcutRecord? = null
        var shortcutSimilarity = 0f
        if (hands.isNotEmpty() && personalShortcuts.isNotEmpty() && !hands.first().tooSmall) {
            runCatching {
                val primary = hands.first()
                val feats = LandmarkFeatureExtractor.extract(
                    landmarks = primary.landmarks,
                    handedness = primary.handedness ?: "Right",
                    aspectRatio = aspectRatio,
                )
                val match = PersonalShortcutMath.matchLive(feats.featureVector, hands.size, personalShortcuts)
                if (match.matched && match.shortcut != null) {
                    matchedShortcut = match.shortcut
                    shortcutSimilarity = match.similarity.toFloat()
                }
            }
        }

        val useShortcut = matchedShortcut != null && (
            result.contractStatus != ContractStatus.RECOGNIZED ||
                matchedShortcut!!.priority == ShortcutPriority.PERSONAL_FIRST
            )

        if (useShortcut && matchedShortcut != null) {
            val sc = matchedShortcut!!
            result = UnifiedRecognitionResult(
                enginePath = result.enginePath.takeIf { it != ActiveEnginePath.NONE } ?: ActiveEnginePath.SINGLE_HAND_CORE,
                contractStatus = ContractStatus.RECOGNIZED,
                uiPhase = RecognitionUiPhase.RECOGNIZED,
                statusHeadline = sc.phrase,
                handCount = hands.size,
                gestureId = "shortcut_${sc.id}",
                displayLabel = sc.phrase,
                titleLabel = sc.phrase,
                meaning = "Personal shortcut (${sc.category})",
                spokenPhrase = sc.phrase,
                textToken = sc.phrase,
                isSpaceControl = false,
                isTwoHandGesture = sc.signature.handCount >= 2,
                temporalRequired = sc.signature.isDynamic,
                confidence = shortcutSimilarity,
                rawScore = shortcutSimilarity,
                margin = 0.25f,
                rejectionReason = null,
                scoreSemanticsKind = "personal_shortcut_cosine",
                trackedHands = result.trackedHands,
                inferenceTimeMs = inferenceTimeMs,
            )
        }

        var dwellProgress = 0f
        val detectedOrigin = when {
            result.gestureId?.startsWith("shortcut_") == true -> TokenOrigin.PERSONAL_SHORTCUT
            result.temporalRequired -> TokenOrigin.DYNAMIC_MOTION
            result.contractStatus == ContractStatus.RECOGNIZED -> TokenOrigin.STATIC_DWELL
            else -> null
        }

        if (result.contractStatus == ContractStatus.RECOGNIZED &&
            result.gestureId != null &&
            result.displayLabel != null &&
            result.spokenPhrase != null
        ) {
            val gid = result.gestureId!!
            if (gid == lastCandidateId) {
                consecutiveMatches++
            } else {
                lastCandidateId = gid
                candidateStartMs = timestampMs
                consecutiveMatches = 1
            }

            val targetDwellMs = staticDwellMsOverride ?: defaultStaticDwellMs
            val heldMs = if (candidateStartMs != null) (timestampMs - candidateStartMs!!) else 0.0
            val requiredHoldFrames = if (result.temporalRequired) 1 else staticHoldFrames
            val dwellSatisfied = if (result.temporalRequired || targetDwellMs <= 0.0) {
                true
            } else {
                val cap = if (gid.startsWith("shortcut_")) min(targetDwellMs, 1500.0) else targetDwellMs
                dwellProgress = min(1f, (heldMs / cap).toFloat().coerceAtLeast(0f))
                heldMs >= cap
            }
            if (result.temporalRequired) dwellProgress = 1f

            val inCooldown = cooldownGestureId == gid && timestampMs < cooldownUntilMs

            if (pending == null && !inCooldown && consecutiveMatches >= requiredHoldFrames && dwellSatisfied) {
                pending = PendingConfirmation(
                    gestureId = gid,
                    displayLabel = result.displayLabel!!,
                    titleLabel = result.titleLabel ?: result.displayLabel!!,
                    spokenPhrase = result.spokenPhrase!!,
                    textToken = result.textToken ?: result.displayLabel!!,
                    meaning = result.meaning ?: result.displayLabel!!,
                    isSpaceControl = result.isSpaceControl,
                    enginePath = result.enginePath,
                    confidence = result.confidence,
                    rawScore = result.rawScore,
                    margin = result.margin,
                    detectedAtMs = System.currentTimeMillis(),
                    origin = detectedOrigin ?: TokenOrigin.STATIC_DWELL,
                )
                dwellProgress = 1f
            }
        } else if (result.contractStatus == ContractStatus.NO_HAND) {
            lastCandidateId = null
            candidateStartMs = null
            consecutiveMatches = 0
            if (timestampMs >= cooldownUntilMs) {
                cooldownGestureId = null
            }
        } else {
            lastCandidateId = null
            candidateStartMs = null
            consecutiveMatches = 0
        }

        return SessionStepResult(
            result = result,
            pendingConfirmation = pending,
            dwellProgress = dwellProgress,
            origin = detectedOrigin,
        )
    }

    @Synchronized
    fun confirmPending(nowMs: Double): PendingConfirmation? {
        val current = pending ?: return null
        pending = null
        cooldownGestureId = current.gestureId
        cooldownUntilMs = nowMs + 1400.0
        lastCandidateId = null
        candidateStartMs = null
        consecutiveMatches = 0
        if (current.gestureId == "G01") {
            pipeline.reset()
        }
        return current
    }

    @Synchronized
    fun rejectOrRetryPending(): PendingConfirmation? {
        val current = pending
        pending = null
        lastCandidateId = null
        candidateStartMs = null
        consecutiveMatches = 0
        cooldownGestureId = null
        cooldownUntilMs = 0.0
        pipeline.reset()
        return current
    }
}
