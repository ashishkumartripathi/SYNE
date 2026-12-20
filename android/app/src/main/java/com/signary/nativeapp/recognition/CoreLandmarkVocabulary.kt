package com.signary.nativeapp.recognition

import kotlin.random.Random

enum class RecognitionEngineMode(val id: String, val shortLabel: String, val description: String) {
    UNIFIED_AUTO(
        id = "unified_auto",
        shortLabel = "Unified (1H + 2H)",
        description = "Routes 1-hand poses to the 12 static signs and 2-hand / clapping motion to G01–G04.",
    ),
    SINGLE_HAND_CORE(
        id = "landmark_core",
        shortLabel = "Single-Hand (12)",
        description = "Deterministic 12-gesture static handshape engine (HELLO, STOP, YES, NO, OK, PEACE, ILY…).",
    ),
    TWO_HAND_MVP4(
        id = "landmark_mvp4",
        shortLabel = "Two-Hand MVP (4)",
        description = "Strict two-hand custom prototype mode for G01–G04 (Clapping, Good Luck, Good, Triangle).",
    ),
}

enum class CoreGestureKind {
    WORD,
    CONTROL,
}

data class CoreGestureSpec(
    val id: String,
    val label: String,
    val display: String,
    val textToken: String,
    val kind: CoreGestureKind,
    val meaning: String,
    val handConfiguration: String,
    val limitations: String,
    val semanticOverlapNote: String? = null,
)

enum class Target19Status(val badgeLabel: String) {
    VERIFIED_STATIC("Verified Static"),
    AWAITING_EVALUATION("Awaiting Eval"),
    REQUIRES_MOTION("Motion Dependent"),
    REQUIRES_BODY_ANCHOR("Body Anchored"),
    NOT_IMPLEMENTED("Unsupported"),
}

data class ReferenceTarget19Spec(
    val id: String,
    val targetLabel: String,
    val status: Target19Status,
    val requiresTemporal: Boolean,
    val requiresTwoHands: Boolean,
    val requiresBodyContext: Boolean,
    val requiresPalmOrientation: Boolean,
    val shippedAliasId: String?,
    val notes: String,
)

data class GlyphPoint(val x: Float, val y: Float)

data class HandGlyphPose(
    val points: List<GlyphPoint>,
    val activeTips: Set<Int>,
    val showOkPinchRing: Boolean = false,
)

object CoreLandmarkVocabulary {
    val specs: List<CoreGestureSpec> = listOf(
        CoreGestureSpec(
            id = "open_palm",
            label = "Open Palm",
            display = "HELLO",
            textToken = "HELLO",
            kind = CoreGestureKind.WORD,
            meaning = "HELLO",
            handConfiguration = "All five digits extended and comfortably spread, palm facing camera.",
            limitations = "Fingers must be visibly separated; pressed fingers lower spread confidence.",
            semanticOverlapNote = "Static open hand maps to HELLO shortcut; dynamic ASL HELLO adds temple-to-outward motion.",
        ),
        CoreGestureSpec(
            id = "closed_fist",
            label = "Closed Fist",
            display = "STOP",
            textToken = "STOP",
            kind = CoreGestureKind.WORD,
            meaning = "STOP",
            handConfiguration = "Index, middle, ring, and pinky curled into palm; thumb tucked neutrally.",
            limitations = "Extreme side-on angles that hide curled fingertips reduce landmark stability.",
            semanticOverlapNote = "Static closed fist maps to STOP shortcut; orientation-aware ASL STOP awaits signer validation.",
        ),
        CoreGestureSpec(
            id = "thumbs_up",
            label = "Thumbs Up",
            display = "YES",
            textToken = "YES",
            kind = CoreGestureKind.WORD,
            meaning = "YES",
            handConfiguration = "Thumb extended upward above wrist; four fingers curled.",
            limitations = "Orientation-dependent: thumb must point clearly upward in image coordinates.",
            semanticOverlapNote = "Static thumbs-up maps to YES shortcut; canonical ASL YES uses a nodding S-fist.",
        ),
        CoreGestureSpec(
            id = "thumbs_down",
            label = "Thumbs Down",
            display = "NO",
            textToken = "NO",
            kind = CoreGestureKind.WORD,
            meaning = "NO",
            handConfiguration = "Thumb extended downward below wrist; four fingers curled.",
            limitations = "Orientation-dependent: thumb must point clearly downward in image coordinates.",
            semanticOverlapNote = "Static thumbs-down maps to NO shortcut; canonical ASL NO snaps index/middle/thumb.",
        ),
        CoreGestureSpec(
            id = "ok_sign",
            label = "OK Sign",
            display = "OK",
            textToken = "OK",
            kind = CoreGestureKind.WORD,
            meaning = "OK",
            handConfiguration = "Thumb tip and index tip pinched together; middle, ring, and pinky extended.",
            limitations = "Requires visible thumb-index tip proximity.",
        ),
        CoreGestureSpec(
            id = "peace_sign",
            label = "Peace / Two",
            display = "PEACE",
            textToken = "PEACE",
            kind = CoreGestureKind.WORD,
            meaning = "PEACE",
            handConfiguration = "Index and middle fingers extended in a V shape; thumb, ring, pinky curled.",
            limitations = "Keeping index and middle pressed together lowers separation score.",
        ),
        CoreGestureSpec(
            id = "pointing_index",
            label = "Pointing Index",
            display = "ATTENTION",
            textToken = "ATTENTION",
            kind = CoreGestureKind.WORD,
            meaning = "ATTENTION",
            handConfiguration = "Index finger extended; thumb, middle, ring, and pinky curled.",
            limitations = "Pointing straight into the lens foreshortens the index finger.",
        ),
        CoreGestureSpec(
            id = "three_fingers",
            label = "Three Fingers",
            display = "THREE",
            textToken = "THREE",
            kind = CoreGestureKind.WORD,
            meaning = "THREE",
            handConfiguration = "Index, middle, and ring extended; thumb and pinky curled.",
            limitations = "Requires thumb tucked to stay distinct from OK Sign.",
        ),
        CoreGestureSpec(
            id = "four_fingers",
            label = "Four Fingers",
            display = "FOUR",
            textToken = "FOUR",
            kind = CoreGestureKind.WORD,
            meaning = "FOUR",
            handConfiguration = "Index, middle, ring, and pinky extended; thumb tucked across palm.",
            limitations = "Thumb must be tucked inward to distinguish from Open Palm.",
        ),
        CoreGestureSpec(
            id = "i_love_you",
            label = "ILY Sign",
            display = "I LOVE YOU",
            textToken = "I LOVE YOU",
            kind = CoreGestureKind.WORD,
            meaning = "I LOVE YOU",
            handConfiguration = "Thumb, index, and pinky extended; middle and ring curled.",
            limitations = "Middle and ring fingers must stay visibly curled.",
        ),
        CoreGestureSpec(
            id = "call_me",
            label = "Call / Shaka",
            display = "CALL",
            textToken = "CALL",
            kind = CoreGestureKind.WORD,
            meaning = "CALL",
            handConfiguration = "Thumb and pinky extended; index, middle, and ring curled.",
            limitations = "Partially curled pinky may overlap with closed fist.",
        ),
        CoreGestureSpec(
            id = "l_sign",
            label = "L Shape",
            display = "SPACE",
            textToken = " ",
            kind = CoreGestureKind.CONTROL,
            meaning = "Insert a space",
            handConfiguration = "Thumb and index extended roughly perpendicular; middle, ring, pinky curled.",
            limitations = "Acts as a word separator when composing phrases.",
        ),
    )

    val byId: Map<String, CoreGestureSpec> = specs.associateBy { it.id }

    const val CORE_DISCLAIMER: String =
        "Single-hand landmark recognition covers 12 deterministic static handshapes over a closed vocabulary — not a full ASL or ISL grammar translator."
}

object ReferenceVocabulary19 {
    val targets: List<ReferenceTarget19Spec> = listOf(
        ReferenceTarget19Spec("hello", "HELLO", Target19Status.REQUIRES_BODY_ANCHOR, true, false, true, true, "open_palm", "ASL HELLO moves outward from temple/forehead; shipped open_palm fires statically."),
        ReferenceTarget19Spec("my_name_is", "MY NAME IS", Target19Status.NOT_IMPLEMENTED, true, true, true, true, null, "Multi-sign phrase combining chest tap + two-hand H-tap."),
        ReferenceTarget19Spec("thank_you", "THANK YOU", Target19Status.REQUIRES_BODY_ANCHOR, true, false, true, true, "open_palm", "Requires chin anchor plus outward downward trajectory."),
        ReferenceTarget19Spec("yes", "YES", Target19Status.REQUIRES_MOTION, true, false, false, false, "thumbs_up", "ASL YES nods an S-fist; static thumbs_up provides YES shortcut."),
        ReferenceTarget19Spec("no", "NO", Target19Status.REQUIRES_MOTION, true, false, false, false, "thumbs_down", "ASL NO snaps index/middle onto thumb; static thumbs_down provides NO shortcut."),
        ReferenceTarget19Spec("help", "HELP", Target19Status.REQUIRES_MOTION, true, true, false, true, null, "Closed fist on open palm lifting upward."),
        ReferenceTarget19Spec("i_love_you", "I LOVE YOU", Target19Status.VERIFIED_STATIC, false, false, false, false, "i_love_you", "Genuinely static single-hand shape (thumb + index + pinky extended)."),
        ReferenceTarget19Spec("please", "PLEASE", Target19Status.REQUIRES_BODY_ANCHOR, true, false, true, true, "open_palm", "Open palm circling on chest."),
        ReferenceTarget19Spec("sorry", "SORRY", Target19Status.REQUIRES_BODY_ANCHOR, true, false, true, true, "closed_fist", "Closed fist circling on chest."),
        ReferenceTarget19Spec("stop", "STOP", Target19Status.AWAITING_EVALUATION, false, false, false, true, "closed_fist", "Flat raised open palm vs static STOP fist control awaits orientation/signer validation."),
        ReferenceTarget19Spec("pain", "PAIN", Target19Status.REQUIRES_MOTION, true, true, false, false, null, "Two index fingers alternating near each other."),
        ReferenceTarget19Spec("eat", "EAT", Target19Status.REQUIRES_BODY_ANCHOR, true, false, true, true, null, "Flattened-O hand moving repeatedly toward mouth anchor."),
        ReferenceTarget19Spec("drink", "DRINK", Target19Status.REQUIRES_BODY_ANCHOR, true, false, true, true, null, "C-hand tilting toward mouth anchor."),
        ReferenceTarget19Spec("more", "MORE", Target19Status.REQUIRES_MOTION, true, true, false, true, null, "Both flattened-O hands tapping fingertips together."),
        ReferenceTarget19Spec("bathroom", "BATHROOM", Target19Status.REQUIRES_MOTION, true, false, false, false, null, "Shaking initialized T-hand sequence."),
        ReferenceTarget19Spec("how", "HOW", Target19Status.REQUIRES_MOTION, true, true, false, true, null, "Two curved hands rotating outward together."),
        ReferenceTarget19Spec("what", "WHAT", Target19Status.REQUIRES_MOTION, true, true, false, true, "open_palm", "Upturned open palms shaking laterally."),
        ReferenceTarget19Spec("where", "WHERE", Target19Status.REQUIRES_MOTION, true, false, false, false, "pointing_index", "Raised index finger oscillating horizontally."),
        ReferenceTarget19Spec("when", "WHEN", Target19Status.REQUIRES_MOTION, true, true, false, false, null, "Dominant index circling stationary non-dominant index."),
    )
}

object StaticHandGlyphLibrary {
    private fun p(x: Float, y: Float) = GlyphPoint(x, y)

    private val defaultPalm = listOf(p(50f, 86f), p(27f, 56f), p(41f, 52f), p(56f, 54f), p(70f, 59f))
    private val curledIdx = listOf(p(30f, 62f), p(34f, 70f), p(36f, 63f))
    private val curledMid = listOf(p(43f, 60f), p(46f, 70f), p(47f, 63f))
    private val curledRng = listOf(p(56f, 61f), p(57f, 71f), p(57f, 64f))
    private val curledPnk = listOf(p(68f, 65f), p(67f, 73f), p(65f, 67f))
    private val tuckedThumb = listOf(p(35f, 76f), p(31f, 66f), p(39f, 63f), p(48f, 65f))

    private fun buildUpPose(
        thumb: List<GlyphPoint>,
        index: List<GlyphPoint>,
        middle: List<GlyphPoint>,
        ring: List<GlyphPoint>,
        pinky: List<GlyphPoint>,
        activeTips: Set<Int>,
        okRing: Boolean = false,
    ): HandGlyphPose {
        val pts = listOf(defaultPalm[0]) + thumb +
            listOf(defaultPalm[1]) + index +
            listOf(defaultPalm[2]) + middle +
            listOf(defaultPalm[3]) + ring +
            listOf(defaultPalm[4]) + pinky
        return HandGlyphPose(pts, activeTips, okRing)
    }

    val poses: Map<String, HandGlyphPose> = mapOf(
        "open_palm" to buildUpPose(
            thumb = listOf(p(35f, 76f), p(23f, 66f), p(15f, 54f), p(11f, 42f)),
            index = listOf(p(25f, 40f), p(24f, 27f), p(23f, 15f)),
            middle = listOf(p(41f, 35f), p(41f, 21f), p(41f, 10f)),
            ring = listOf(p(58f, 37f), p(59f, 24f), p(60f, 14f)),
            pinky = listOf(p(74f, 44f), p(77f, 34f), p(80f, 24f)),
            activeTips = setOf(4, 8, 12, 16, 20),
        ),
        "closed_fist" to buildUpPose(
            thumb = tuckedThumb,
            index = curledIdx,
            middle = curledMid,
            ring = curledRng,
            pinky = curledPnk,
            activeTips = emptySet(),
        ),
        "thumbs_up" to HandGlyphPose(
            points = listOf(
                p(30f, 68f),
                p(42f, 55f), p(46f, 40f), p(47f, 25f), p(48f, 12f),
                p(52f, 48f), p(66f, 48f), p(62f, 55f), p(54f, 54f),
                p(52f, 57f), p(67f, 57f), p(63f, 64f), p(54f, 62f),
                p(51f, 65f), p(65f, 65f), p(61f, 71f), p(53f, 69f),
                p(48f, 72f), p(61f, 73f), p(57f, 78f), p(50f, 76f),
            ),
            activeTips = setOf(4),
        ),
        "thumbs_down" to HandGlyphPose(
            points = listOf(
                p(30f, 32f),
                p(42f, 45f), p(46f, 60f), p(47f, 75f), p(48f, 88f),
                p(52f, 52f), p(66f, 52f), p(62f, 45f), p(54f, 46f),
                p(52f, 43f), p(67f, 43f), p(63f, 36f), p(54f, 38f),
                p(51f, 35f), p(65f, 35f), p(61f, 29f), p(53f, 31f),
                p(48f, 28f), p(61f, 27f), p(57f, 22f), p(50f, 24f),
            ),
            activeTips = setOf(4),
        ),
        "ok_sign" to buildUpPose(
            thumb = listOf(p(34f, 75f), p(25f, 62f), p(27f, 49f), p(36f, 44f)),
            index = listOf(p(26f, 42f), p(34f, 38f), p(38f, 44f)),
            middle = listOf(p(44f, 34f), p(46f, 20f), p(48f, 10f)),
            ring = listOf(p(60f, 37f), p(62f, 24f), p(64f, 13f)),
            pinky = listOf(p(75f, 45f), p(78f, 34f), p(81f, 23f)),
            activeTips = setOf(4, 8, 12, 16, 20),
            okRing = true,
        ),
        "peace_sign" to buildUpPose(
            thumb = tuckedThumb,
            index = listOf(p(24f, 39f), p(21f, 26f), p(18f, 14f)),
            middle = listOf(p(46f, 36f), p(50f, 23f), p(54f, 11f)),
            ring = curledRng,
            pinky = curledPnk,
            activeTips = setOf(8, 12),
        ),
        "pointing_index" to buildUpPose(
            thumb = tuckedThumb,
            index = listOf(p(31f, 38f), p(33f, 24f), p(34f, 11f)),
            middle = curledMid,
            ring = curledRng,
            pinky = curledPnk,
            activeTips = setOf(8),
        ),
        "three_fingers" to buildUpPose(
            thumb = tuckedThumb,
            index = listOf(p(24f, 40f), p(22f, 26f), p(20f, 14f)),
            middle = listOf(p(42f, 35f), p(42f, 22f), p(42f, 10f)),
            ring = listOf(p(59f, 38f), p(62f, 26f), p(65f, 16f)),
            pinky = curledPnk,
            activeTips = setOf(8, 12, 16),
        ),
        "four_fingers" to buildUpPose(
            thumb = tuckedThumb,
            index = listOf(p(24f, 40f), p(23f, 26f), p(22f, 14f)),
            middle = listOf(p(41f, 35f), p(41f, 21f), p(41f, 10f)),
            ring = listOf(p(58f, 37f), p(59f, 24f), p(61f, 13f)),
            pinky = listOf(p(74f, 44f), p(77f, 33f), p(79f, 23f)),
            activeTips = setOf(8, 12, 16, 20),
        ),
        "i_love_you" to buildUpPose(
            thumb = listOf(p(35f, 76f), p(23f, 66f), p(14f, 57f), p(9f, 46f)),
            index = listOf(p(28f, 39f), p(28f, 25f), p(28f, 13f)),
            middle = curledMid,
            ring = curledRng,
            pinky = listOf(p(74f, 43f), p(77f, 31f), p(80f, 20f)),
            activeTips = setOf(4, 8, 20),
        ),
        "call_me" to buildUpPose(
            thumb = listOf(p(35f, 75f), p(22f, 60f), p(15f, 47f), p(12f, 34f)),
            index = curledIdx,
            middle = curledMid,
            ring = curledRng,
            pinky = listOf(p(75f, 47f), p(81f, 39f), p(87f, 31f)),
            activeTips = setOf(4, 20),
        ),
        "l_sign" to buildUpPose(
            thumb = listOf(p(35f, 76f), p(23f, 72f), p(13f, 69f), p(6f, 66f)),
            index = listOf(p(31f, 38f), p(32f, 24f), p(33f, 11f)),
            middle = curledMid,
            ring = curledRng,
            pinky = curledPnk,
            activeTips = setOf(4, 8),
        ),
    )

    fun poseFor(gestureId: String?): HandGlyphPose = poses[gestureId] ?: poses.getValue("open_palm")
}

data class QuizQuestion(
    val target: CoreGestureSpec,
    val choices: List<CoreGestureSpec>,
)

object LearningDeckBuilder {
    fun buildQuizQuestions(
        deck: List<CoreGestureSpec> = CoreLandmarkVocabulary.specs,
        random: Random = Random.Default,
    ): List<QuizQuestion> {
        val shuffledTargets = deck.shuffled(random)
        return shuffledTargets.map { target ->
            val distractors = deck.filter { it.id != target.id }.shuffled(random).take(3)
            val choices = (listOf(target) + distractors).shuffled(random)
            QuizQuestion(target = target, choices = choices)
        }
    }
}
