package com.signary.nativeapp

import com.signary.nativeapp.recognition.ContractStatus
import com.signary.nativeapp.recognition.DetectedHandObservation
import com.signary.nativeapp.recognition.G01ClappingRecognizer
import com.signary.nativeapp.recognition.G02GoodLuckRecognizer
import com.signary.nativeapp.recognition.G03GoodRecognizer
import com.signary.nativeapp.recognition.G04TriangleRecognizer
import com.signary.nativeapp.recognition.LandmarkPoint
import com.signary.nativeapp.recognition.MvpFourGestureEngine
import com.signary.nativeapp.recognition.MvpFourVocabulary
import com.signary.nativeapp.recognition.MvpGestureId
import com.signary.nativeapp.recognition.RecognitionUiPhase
import com.signary.nativeapp.recognition.TemporalSequenceException
import com.signary.nativeapp.recognition.TwoHandTracker
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test
import kotlin.math.abs

class MvpFourGestureEngineTest {
    private fun makeHandFromParts(
        wrist: Pair<Float, Float>,
        thumb: List<Triple<Float, Float, Float>>,
        index: List<Triple<Float, Float, Float>>,
        middle: List<Triple<Float, Float, Float>>,
        ring: List<Triple<Float, Float, Float>>,
        pinky: List<Triple<Float, Float, Float>>,
    ): List<LandmarkPoint> {
        val out = ArrayList<LandmarkPoint>(21)
        out.add(LandmarkPoint(wrist.first, wrist.second, 0f))
        (thumb + index + middle + ring + pinky).forEach { (x, y, z) ->
            out.add(LandmarkPoint(x, y, z))
        }
        return out
    }

    private fun openHandAt(cx: Float, cy: Float = 0.55f, scale: Float = 0.9f): List<LandmarkPoint> {
        fun pt(dx: Float, dy: Float) = Triple(cx + dx * scale, cy + dy * scale, 0f)
        return makeHandFromParts(
            wrist = cx to (cy + 0.14f * scale),
            thumb = listOf(pt(-0.05f, 0.09f), pt(-0.08f, 0.04f), pt(-0.11f, -0.01f), pt(-0.14f, -0.05f)),
            index = listOf(pt(-0.04f, -0.02f), pt(-0.05f, -0.10f), pt(-0.05f, -0.16f), pt(-0.05f, -0.22f)),
            middle = listOf(pt(0.0f, -0.04f), pt(0.0f, -0.12f), pt(0.0f, -0.19f), pt(0.0f, -0.25f)),
            ring = listOf(pt(0.04f, -0.02f), pt(0.05f, -0.10f), pt(0.05f, -0.16f), pt(0.05f, -0.21f)),
            pinky = listOf(pt(0.08f, 0.01f), pt(0.09f, -0.06f), pt(0.10f, -0.11f), pt(0.11f, -0.16f)),
        )
    }

    private fun closedFistAt(cx: Float, cy: Float = 0.55f): List<LandmarkPoint> {
        fun pt(dx: Float, dy: Float) = Triple(cx + dx, cy + dy, 0f)
        return makeHandFromParts(
            wrist = cx to (cy + 0.14f),
            thumb = listOf(pt(-0.04f, 0.08f), pt(-0.05f, 0.04f), pt(-0.03f, 0.02f), pt(-0.01f, 0.02f)),
            index = listOf(pt(-0.03f, 0.0f), pt(-0.03f, 0.03f), pt(-0.03f, 0.07f), pt(-0.03f, 0.06f)),
            middle = listOf(pt(0.0f, 0.0f), pt(0.0f, 0.03f), pt(0.0f, 0.07f), pt(0.0f, 0.06f)),
            ring = listOf(pt(0.03f, 0.0f), pt(0.03f, 0.03f), pt(0.03f, 0.07f), pt(0.03f, 0.06f)),
            pinky = listOf(pt(0.06f, 0.01f), pt(0.06f, 0.04f), pt(0.06f, 0.07f), pt(0.06f, 0.06f)),
        )
    }

    private fun parallelIndexPair(): Pair<List<LandmarkPoint>, List<LandmarkPoint>> {
        val left = makeHandFromParts(
            wrist = 0.30f to 0.72f,
            thumb = listOf(Triple(0.33f, 0.67f, 0f), Triple(0.35f, 0.63f, 0f), Triple(0.36f, 0.60f, 0f), Triple(0.36f, 0.58f, 0f)),
            index = listOf(Triple(0.30f, 0.56f, 0f), Triple(0.30f, 0.48f, 0f), Triple(0.30f, 0.41f, 0f), Triple(0.30f, 0.34f, 0f)),
            middle = listOf(Triple(0.33f, 0.60f, 0f), Triple(0.34f, 0.63f, -0.01f), Triple(0.32f, 0.66f, -0.01f), Triple(0.31f, 0.65f, -0.01f)),
            ring = listOf(Triple(0.36f, 0.62f, 0f), Triple(0.36f, 0.65f, -0.01f), Triple(0.34f, 0.67f, -0.01f), Triple(0.33f, 0.66f, -0.01f)),
            pinky = listOf(Triple(0.38f, 0.64f, 0f), Triple(0.38f, 0.67f, -0.01f), Triple(0.36f, 0.69f, -0.01f), Triple(0.35f, 0.68f, -0.01f)),
        )
        val right = makeHandFromParts(
            wrist = 0.70f to 0.72f,
            thumb = listOf(Triple(0.67f, 0.67f, 0f), Triple(0.65f, 0.63f, 0f), Triple(0.64f, 0.60f, 0f), Triple(0.64f, 0.58f, 0f)),
            index = listOf(Triple(0.70f, 0.56f, 0f), Triple(0.70f, 0.48f, 0f), Triple(0.70f, 0.41f, 0f), Triple(0.70f, 0.34f, 0f)),
            middle = listOf(Triple(0.67f, 0.60f, 0f), Triple(0.66f, 0.63f, -0.01f), Triple(0.68f, 0.66f, -0.01f), Triple(0.69f, 0.65f, -0.01f)),
            ring = listOf(Triple(0.64f, 0.62f, 0f), Triple(0.64f, 0.65f, -0.01f), Triple(0.66f, 0.67f, -0.01f), Triple(0.67f, 0.66f, -0.01f)),
            pinky = listOf(Triple(0.62f, 0.64f, 0f), Triple(0.62f, 0.67f, -0.01f), Triple(0.64f, 0.69f, -0.01f), Triple(0.65f, 0.68f, -0.01f)),
        )
        return left to right
    }

    private fun thumbsDownPair(): Pair<List<LandmarkPoint>, List<LandmarkPoint>> {
        val left = makeHandFromParts(
            wrist = 0.30f to 0.38f,
            thumb = listOf(Triple(0.32f, 0.43f, 0f), Triple(0.32f, 0.49f, 0f), Triple(0.31f, 0.56f, 0f), Triple(0.30f, 0.63f, 0f)),
            index = listOf(Triple(0.28f, 0.43f, 0f), Triple(0.27f, 0.41f, -0.01f), Triple(0.29f, 0.39f, -0.01f), Triple(0.30f, 0.40f, -0.01f)),
            middle = listOf(Triple(0.26f, 0.44f, 0f), Triple(0.25f, 0.42f, -0.01f), Triple(0.27f, 0.40f, -0.01f), Triple(0.28f, 0.41f, -0.01f)),
            ring = listOf(Triple(0.24f, 0.45f, 0f), Triple(0.23f, 0.43f, -0.01f), Triple(0.25f, 0.41f, -0.01f), Triple(0.26f, 0.42f, -0.01f)),
            pinky = listOf(Triple(0.22f, 0.46f, 0f), Triple(0.21f, 0.44f, -0.01f), Triple(0.23f, 0.42f, -0.01f), Triple(0.24f, 0.43f, -0.01f)),
        )
        val right = makeHandFromParts(
            wrist = 0.70f to 0.38f,
            thumb = listOf(Triple(0.68f, 0.43f, 0f), Triple(0.68f, 0.49f, 0f), Triple(0.69f, 0.56f, 0f), Triple(0.70f, 0.63f, 0f)),
            index = listOf(Triple(0.72f, 0.43f, 0f), Triple(0.73f, 0.41f, -0.01f), Triple(0.71f, 0.39f, -0.01f), Triple(0.70f, 0.40f, -0.01f)),
            middle = listOf(Triple(0.74f, 0.44f, 0f), Triple(0.75f, 0.42f, -0.01f), Triple(0.73f, 0.40f, -0.01f), Triple(0.72f, 0.41f, -0.01f)),
            ring = listOf(Triple(0.76f, 0.45f, 0f), Triple(0.77f, 0.43f, -0.01f), Triple(0.75f, 0.41f, -0.01f), Triple(0.74f, 0.42f, -0.01f)),
            pinky = listOf(Triple(0.78f, 0.46f, 0f), Triple(0.79f, 0.44f, -0.01f), Triple(0.77f, 0.42f, -0.01f), Triple(0.76f, 0.43f, -0.01f)),
        )
        return left to right
    }

    @Test
    fun `exact locked four-gesture vocabulary matches G01 to G04`() {
        assertEquals(listOf("G01", "G02", "G03", "G04"), MvpFourVocabulary.specs.map { it.id.code })
        assertTrue(MvpFourVocabulary.specs.all { it.requiresTwoHands })
        assertTrue(MvpFourVocabulary.byId.getValue(MvpGestureId.G01).temporalRequired)
        assertFalse(MvpFourVocabulary.byId.getValue(MvpGestureId.G02).temporalRequired)
    }

    @Test
    fun `cross-language parity against Python golden fixtures`() {
        val stream = javaClass.classLoader!!.getResourceAsStream("mvp4_parity_fixtures.json")
        assertNotNull("mvp4_parity_fixtures.json must exist in test resources", stream)
        val jsonText = stream!!.bufferedReader().readText()
        val root = JSONObject(jsonText)
        val fixtures = root.getJSONArray("fixtures")
        val engine = MvpFourGestureEngine()

        for (i in 0 until fixtures.length()) {
            val fx = fixtures.getJSONObject(i)
            val name = fx.getString("name")
            val ar = fx.getDouble("aspectRatio")
            val handsJson = fx.getJSONArray("hands")
            val obsList = (0 until handsJson.length()).map { hIdx ->
                val hj = handsJson.getJSONObject(hIdx)
                val lms = hj.getJSONArray("landmarks")
                val pts = (0 until lms.length()).map { pIdx ->
                    val arr = lms.getJSONArray(pIdx)
                    LandmarkPoint(arr.getDouble(0).toFloat(), arr.getDouble(1).toFloat(), arr.getDouble(2).toFloat())
                }
                DetectedHandObservation(
                    landmarks = pts,
                    handedness = hj.getString("handedness"),
                    score = hj.getDouble("score").toFloat(),
                    tooSmall = hj.getBoolean("tooSmall"),
                )
            }
            val tracker = TwoHandTracker()
            val (_, frames) = tracker.update(obsList, timestampMs = 100.0, aspectRatio = ar, mirrored = false)
            val actual = engine.evaluateTrackedFrames(frames)
            val exp = fx.getJSONObject("expected")

            assertEquals("$name status", exp.getString("status"), actual.contractStatus.wireValue)
            val expLabel = if (exp.isNull("predictedLabel")) null else exp.getString("predictedLabel")
            assertEquals("$name predictedLabel", expLabel, actual.predictedGesture?.id?.code)
            val expRej = if (exp.isNull("rejectionReason")) null else exp.getString("rejectionReason")
            assertEquals("$name rejectionReason", expRej, actual.rejectionReason)
            assertTrue("$name confidence diff", abs(exp.getDouble("confidence") - actual.confidence) < 0.002)
            assertTrue("$name margin diff", abs(exp.getDouble("margin") - actual.margin) < 0.002)
        }
    }

    @Test
    fun `G01 clapping matches repeated open-palm oscillation and rejects static or closed fist`() {
        val tracker = TwoHandTracker(windowSize = 24)
        val xOffsets = listOf(0.24f, 0.14f, 0.07f, 0.16f, 0.25f, 0.15f, 0.07f, 0.16f, 0.25f)
        var frames = emptyList<com.signary.nativeapp.recognition.TrackedTwoHandFrame>()
        xOffsets.forEachIndexed { idx, dx ->
            val hLeft = openHandAt(0.50f - dx)
            val hRight = openHandAt(0.50f + dx)
            frames = tracker.update(
                listOf(
                    DetectedHandObservation(hLeft, "Left", 0.96f, false),
                    DetectedHandObservation(hRight, "Right", 0.96f, false),
                ),
                timestampMs = (idx * 80L + 100L).toDouble(),
                aspectRatio = 1.0,
            ).second
        }
        val posDecision = MvpFourGestureEngine().evaluateTrackedFrames(frames)
        assertEquals(ContractStatus.RECOGNIZED, posDecision.contractStatus)
        assertEquals(MvpGestureId.G01, posDecision.predictedGesture?.id)
        assertEquals(RecognitionUiPhase.RECOGNIZED, posDecision.uiPhase)

        // Closed fists clapping together/apart must reject (clapping_requires_open_palms)
        val fistTracker = TwoHandTracker(windowSize = 24)
        var fistFrames = emptyList<com.signary.nativeapp.recognition.TrackedTwoHandFrame>()
        xOffsets.forEachIndexed { idx, dx ->
            fistFrames = fistTracker.update(
                listOf(
                    DetectedHandObservation(closedFistAt(0.50f - dx), "Left", 0.95f, false),
                    DetectedHandObservation(closedFistAt(0.50f + dx), "Right", 0.95f, false),
                ),
                timestampMs = (idx * 80L + 100L).toDouble(),
            ).second
        }
        val fistMatch = G01ClappingRecognizer().scoreSequence(fistFrames)
        assertFalse(fistMatch.matched)
        assertEquals("clapping_requires_open_palms", fistMatch.rejectionReason)

        // Single static frame rejects G01 temporal sequence
        val staticMatch = G01ClappingRecognizer().scoreSequence(listOf(frames.first()))
        assertFalse(staticMatch.matched)
        assertEquals("clapping_requires_temporal_sequence", staticMatch.rejectionReason)
    }

    @Test
    fun `negative controls and state transitions behave strictly`() {
        val engine = MvpFourGestureEngine()

        // No hand
        val noHand = engine.evaluateTrackedFrames(emptyList())
        assertEquals(ContractStatus.NO_HAND, noHand.contractStatus)
        assertEquals(RecognitionUiPhase.NO_HAND, noHand.uiPhase)

        // Single hand rejected for two-hand gestures
        val singleTracker = TwoHandTracker()
        val (_, singleFrames) = singleTracker.update(
            listOf(DetectedHandObservation(openHandAt(0.5f), "Right", 0.95f, false)),
            timestampMs = 100.0,
        )
        val oneHand = engine.evaluateTrackedFrames(singleFrames)
        assertEquals(RecognitionUiPhase.ONE_HAND, oneHand.uiPhase)
        assertEquals("single_hand_only", oneHand.rejectionReason)
        assertNull(oneHand.predictedGesture)

        // Parallel index fingers rejected for G02
        val (pA, pB) = parallelIndexPair()
        val parTracker = TwoHandTracker()
        val (_, parFrames) = parTracker.update(
            listOf(
                DetectedHandObservation(pA, "Left", 0.95f, false),
                DetectedHandObservation(pB, "Right", 0.95f, false),
            ),
            timestampMs = 100.0,
        )
        val g02Neg = G02GoodLuckRecognizer().scorePair(parFrames[0].trackedHands[0], parFrames[0].trackedHands[1])
        assertFalse(g02Neg.matched)
        assertEquals("index_fingers_not_crossed", g02Neg.rejectionReason)

        // Thumbs pointing down rejected for G03
        val (dA, dB) = thumbsDownPair()
        val downTracker = TwoHandTracker()
        val (_, downFrames) = downTracker.update(
            listOf(
                DetectedHandObservation(dA, "Left", 0.95f, false),
                DetectedHandObservation(dB, "Right", 0.95f, false),
            ),
            timestampMs = 100.0,
        )
        val g03Neg = G03GoodRecognizer().scorePair(downFrames[0].trackedHands[0], downFrames[0].trackedHands[1])
        assertFalse(g03Neg.matched)
        assertEquals("thumbs_not_pointing_upward", g03Neg.rejectionReason)

        // Open separated palms rejected for G04
        val openTracker = TwoHandTracker()
        val (_, openFrames) = openTracker.update(
            listOf(
                DetectedHandObservation(openHandAt(0.25f), "Left", 0.95f, false),
                DetectedHandObservation(openHandAt(0.75f), "Right", 0.95f, false),
            ),
            timestampMs = 100.0,
        )
        val g04Neg = G04TriangleRecognizer().scorePair(openFrames[0].trackedHands[0], openFrames[0].trackedHands[1])
        assertFalse(g04Neg.matched)
    }

    @Test
    fun `two hand tracker deduplicates overlapping detections and enforces monotonic timestamps`() {
        val tracker = TwoHandTracker()
        val hand = openHandAt(0.45f)
        val (frame, _) = tracker.update(
            listOf(
                DetectedHandObservation(hand, "Left", 0.94f, false),
                DetectedHandObservation(hand.map { LandmarkPoint(it.x + 0.005f, it.y + 0.004f, it.z) }, "Left", 0.80f, false),
            ),
            timestampMs = 200.0,
        )
        assertEquals(1, frame.rawHandCount)
        assertEquals("single_hand_only", frame.rejectionReason)

        assertThrows(TemporalSequenceException::class.java) {
            tracker.update(emptyList(), timestampMs = 200.0)
        }
    }
}
