package com.signary.nativeapp.recognition

enum class MvpGestureId(val code: String) {
    G01("G01"),
    G02("G02"),
    G03("G03"),
    G04("G04"),
    ;

    companion object {
        fun fromCode(code: String?): MvpGestureId? = entries.firstOrNull { it.code == code }
    }
}

data class MvpGestureSpec(
    val id: MvpGestureId,
    val label: String,
    val spokenPhrase: String,
    val meaning: String,
    val handConfiguration: String,
    val limitations: String,
    val temporalRequired: Boolean,
    val requiresTwoHands: Boolean,
    val referenceAssetPath: String,
)

object MvpFourVocabulary {
    val specs: List<MvpGestureSpec> = listOf(
        MvpGestureSpec(
            id = MvpGestureId.G01,
            label = "Clapping",
            spokenPhrase = "Clapping",
            meaning = "Two hands repeatedly moving together and apart in a clapping motion",
            handConfiguration = "Both palms open/flat and brought repeatedly toward each other and apart in visible cycles.",
            limitations = "Requires a chronological multi-frame camera sequence showing repeated approach-and-separation cycles; rejected on single static images or motionless hands.",
            temporalRequired = true,
            requiresTwoHands = true,
            referenceAssetPath = "mvp4/clapping.jpeg",
        ),
        MvpGestureSpec(
            id = MvpGestureId.G02,
            label = "Good Luck",
            spokenPhrase = "Good luck",
            meaning = "Two index fingers crossed",
            handConfiguration = "Both hands present with middle, ring, and pinky fingers curled and both index fingers extended to cross in an X.",
            limitations = "Requires both hands in frame with clearly separated wrists and crossing index shafts (~22 to 158 deg).",
            temporalRequired = false,
            requiresTwoHands = true,
            referenceAssetPath = "mvp4/good-luck.jpeg",
        ),
        MvpGestureSpec(
            id = MvpGestureId.G03,
            label = "Good",
            spokenPhrase = "Good",
            meaning = "Both hands displaying thumbs-up",
            handConfiguration = "Both hands separated cleanly with thumbs extended upward and all four fingers curled into the palm.",
            limitations = "Requires both hands in frame displaying upward thumbs-up; rejected if only one hand is visible.",
            temporalRequired = false,
            requiresTwoHands = true,
            referenceAssetPath = "mvp4/good.jpeg",
        ),
        MvpGestureSpec(
            id = MvpGestureId.G04,
            label = "Triangle",
            spokenPhrase = "Triangle",
            meaning = "Both hands forming a triangular shape",
            handConfiguration = "Open palms slanted inward so index fingertips meet at the upper apex while thumbs extend horizontally together at the bottom base.",
            limitations = "Requires distinct apex convergence, wide lower wrist span, horizontal thumb base, and multi-frame stability in camera mode.",
            temporalRequired = false,
            requiresTwoHands = true,
            referenceAssetPath = "mvp4/triangle.jpeg",
        ),
    )

    val byId: Map<MvpGestureId, MvpGestureSpec> = specs.associateBy { it.id }

    const val PROTOTYPE_DISCLAIMER: String =
        "Custom prototype vocabulary (G01–G04) powered by on-device geometric and temporal heuristics — not a validated regional sign language (e.g., ISL or ASL)."
}

data class LandmarkPoint(
    val x: Float,
    val y: Float,
    val z: Float,
)

data class DetectedHandObservation(
    val landmarks: List<LandmarkPoint>,
    val handedness: String?,
    val score: Float,
    val tooSmall: Boolean,
)

/** Explicit UI/pipeline state covering all 7 required visual distinctions on Recognize screen. */
enum class RecognitionUiPhase(val displayTitle: String) {
    NO_HAND("No hand detected"),
    ONE_HAND("One hand detected — two hands required"),
    TWO_HANDS_EVALUATING("Two hands tracked — evaluating pose"),
    RECOGNIZED("Gesture recognised — confirm before speech"),
    AMBIGUOUS("Ambiguous gesture — adjust hand clarity"),
    REJECTED("Unsupported or rejected gesture"),
}

enum class ContractStatus(val wireValue: String) {
    NO_HAND("no_hand"),
    UNKNOWN("unknown"),
    UNCERTAIN("uncertain"),
    RECOGNIZED("recognized"),
}

data class AlternativeCandidate(
    val gestureId: MvpGestureId,
    val label: String,
    val display: String,
    val score: Float,
)

data class ScoreSemantics(
    val kind: String = "uncalibrated_heuristic_softmax",
    val calibrated: Boolean = false,
    val oodAnchorLogit: Float = 0.60f,
    val description: String =
        "Uncalibrated heuristic softmax over deterministic two-hand geometric/temporal rule scores " +
            "with a fixed OOD anchor (0.60). Not a calibrated posterior probability.",
)

data class RecognitionDecision(
    val contractStatus: ContractStatus,
    val uiPhase: RecognitionUiPhase,
    val handCount: Int,
    val predictedGesture: MvpGestureSpec?,
    val confidence: Float,
    val rawScore: Float,
    val margin: Float,
    val rejectionReason: String?,
    val alternatives: List<AlternativeCandidate>,
    val scoreSemantics: ScoreSemantics = ScoreSemantics(),
    val requiresHumanConfirmation: Boolean = true,
    val trackedHands: List<TrackedHand> = emptyList(),
    val inferenceTimeMs: Long = 0L,
    val diagnostics: Map<String, String> = emptyMap(),
)

object HandTopology {
    const val WRIST = 0
    const val THUMB_CMC = 1
    const val THUMB_MCP = 2
    const val THUMB_IP = 3
    const val THUMB_TIP = 4
    const val INDEX_MCP = 5
    const val INDEX_PIP = 6
    const val INDEX_DIP = 7
    const val INDEX_TIP = 8
    const val MIDDLE_MCP = 9
    const val MIDDLE_PIP = 10
    const val MIDDLE_DIP = 11
    const val MIDDLE_TIP = 12
    const val RING_MCP = 13
    const val RING_PIP = 14
    const val RING_DIP = 15
    const val RING_TIP = 16
    const val PINKY_MCP = 17
    const val PINKY_PIP = 18
    const val PINKY_DIP = 19
    const val PINKY_TIP = 20

    val connections: List<Pair<Int, Int>> = listOf(
        0 to 1, 1 to 2, 2 to 3, 3 to 4,
        0 to 5, 5 to 6, 6 to 7, 7 to 8,
        5 to 9, 9 to 10, 10 to 11, 11 to 12,
        9 to 13, 13 to 14, 14 to 15, 15 to 16,
        13 to 17, 0 to 17, 17 to 18, 18 to 19, 19 to 20,
    )
}
