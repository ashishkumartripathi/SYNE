package com.signary.nativeapp

import com.signary.nativeapp.recognition.ActiveEnginePath
import com.signary.nativeapp.recognition.ContractStatus
import com.signary.nativeapp.recognition.DetectedHandObservation
import com.signary.nativeapp.recognition.LandmarkPoint
import com.signary.nativeapp.recognition.RecognitionEngineMode
import com.signary.nativeapp.recognition.RecognitionSessionCoordinator
import com.signary.nativeapp.recognition.RecognitionUiPhase
import com.signary.nativeapp.recognition.UnifiedRecognitionPipeline
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class UnifiedPipelineTest {
    private fun loadMvpFixture(name: String): Pair<Double, List<DetectedHandObservation>> {
        val stream = javaClass.classLoader!!.getResourceAsStream("mvp4_parity_fixtures.json")!!
        val fixtures = JSONObject(stream.bufferedReader().readText()).getJSONArray("fixtures")
        for (i in 0 until fixtures.length()) {
            val fx = fixtures.getJSONObject(i)
            if (fx.getString("name") == name) {
                val ar = fx.getDouble("aspectRatio")
                val arr = fx.getJSONArray("hands")
                val hands = (0 until arr.length()).map { idx ->
                    val hj = arr.getJSONObject(idx)
                    val lms = hj.getJSONArray("landmarks")
                    val pts = (0 until lms.length()).map { p ->
                        val c = lms.getJSONArray(p)
                        LandmarkPoint(c.getDouble(0).toFloat(), c.getDouble(1).toFloat(), c.getDouble(2).toFloat())
                    }
                    DetectedHandObservation(pts, hj.getString("handedness"), hj.getDouble("score").toFloat(), hj.getBoolean("tooSmall"))
                }
                return ar to hands
            }
        }
        error("Missing mvp4 fixture $name")
    }

    private fun loadGoldenSingleHand(caseId: String): Pair<Double, DetectedHandObservation> {
        val stream = javaClass.classLoader!!.getResourceAsStream("landmark_core_golden_v1.json")!!
        val arr = JSONObject(stream.bufferedReader().readText()).getJSONArray("cases")
        for (i in 0 until arr.length()) {
            val obj = arr.getJSONObject(i)
            if (obj.getString("caseId") == caseId) {
                val ar = obj.getDouble("aspectRatio")
                val rawArr = obj.getJSONArray("rawLandmarks")
                val pts = (0 until rawArr.length()).map { p ->
                    val c = rawArr.getJSONArray(p)
                    LandmarkPoint(c.getDouble(0).toFloat(), c.getDouble(1).toFloat(), c.getDouble(2).toFloat())
                }
                return ar to DetectedHandObservation(
                    landmarks = pts,
                    handedness = obj.getString("handedness"),
                    score = 0.96f,
                    tooSmall = obj.getBoolean("tooSmall"),
                )
            }
        }
        error("Missing golden case $caseId")
    }

    private fun openPalm(centerX: Float, centerY: Float, handedness: String): DetectedHandObservation {
        val xSign = if (handedness == "Right") 1f else -1f
        val pts = listOf(
            0.0f to 0.0f,
            -0.06f * xSign to -0.04f, -0.10f * xSign to -0.09f, -0.13f * xSign to -0.14f, -0.15f * xSign to -0.19f,
            -0.05f * xSign to -0.16f, -0.06f * xSign to -0.25f, -0.06f * xSign to -0.32f, -0.06f * xSign to -0.38f,
            0.0f to -0.17f, 0.0f to -0.27f, 0.0f to -0.34f, 0.0f to -0.40f,
            0.05f * xSign to -0.15f, 0.06f * xSign to -0.24f, 0.06f * xSign to -0.31f, 0.06f * xSign to -0.37f,
            0.10f * xSign to -0.12f, 0.12f * xSign to -0.19f, 0.13f * xSign to -0.25f, 0.14f * xSign to -0.30f,
        ).map { (dx, dy) -> LandmarkPoint(centerX + dx, centerY + dy, 0f) }
        return DetectedHandObservation(pts, handedness, 0.95f, tooSmall = false)
    }

    @Test
    fun `unified auto routes 1 hand to 12 static core and 2 hands to G01-G04 cleanly across transitions`() {
        val pipeline = UnifiedRecognitionPipeline()
        val (coreAr, openPalmRight) = loadGoldenSingleHand("open_palm_right")
        val (mvpAr, g04Hands) = loadMvpFixture("synth_triangle")

        // 0 hands -> NO_HAND
        val r0 = pipeline.evaluate(emptyList(), RecognitionEngineMode.UNIFIED_AUTO, timestampMs = 100.0, aspectRatio = 1.0)
        assertEquals(ContractStatus.NO_HAND, r0.contractStatus)
        assertEquals(ActiveEnginePath.NONE, r0.enginePath)

        // 1 hand -> SINGLE_HAND_CORE (HELLO / open_palm)
        val r1 = pipeline.evaluate(listOf(openPalmRight), RecognitionEngineMode.UNIFIED_AUTO, timestampMs = 200.0, aspectRatio = coreAr)
        assertEquals(ActiveEnginePath.SINGLE_HAND_CORE, r1.enginePath)
        assertEquals(ContractStatus.RECOGNIZED, r1.contractStatus)
        assertEquals("open_palm", r1.gestureId)

        // Transition to 2 hands -> TWO_HAND_MVP4 (G04 Triangle)
        val r2 = pipeline.evaluate(g04Hands, RecognitionEngineMode.UNIFIED_AUTO, timestampMs = 350.0, aspectRatio = mvpAr)
        assertEquals(ActiveEnginePath.TWO_HAND_MVP4, r2.enginePath)
        assertEquals(ContractStatus.RECOGNIZED, r2.contractStatus)
        assertEquals("G04", r2.gestureId)

        // Drop back to 1 hand -> returns cleanly to SINGLE_HAND_CORE without stale state
        val (_, peaceLeft) = loadGoldenSingleHand("peace_sign_left_rotated")
        val r3 = pipeline.evaluate(listOf(peaceLeft), RecognitionEngineMode.UNIFIED_AUTO, timestampMs = 500.0, aspectRatio = coreAr)
        assertEquals(ActiveEnginePath.SINGLE_HAND_CORE, r3.enginePath)
        assertEquals("peace_sign", r3.gestureId)
    }

    @Test
    fun `unified auto detects dynamic clapping across open-close cycles and mode filters isolate engines`() {
        val pipeline = UnifiedRecognitionPipeline()
        val offsets = listOf(0.28f, 0.09f, 0.27f, 0.08f, 0.26f, 0.09f, 0.27f, 0.09f)
        var recognizedClap = false
        offsets.forEachIndexed { idx, dx ->
            val l = openPalm(0.5f - dx, 0.72f, "Left")
            val r = openPalm(0.5f + dx, 0.72f, "Right")
            val res = pipeline.evaluate(
                listOf(l, r),
                mode = RecognitionEngineMode.UNIFIED_AUTO,
                timestampMs = (idx + 1) * 140.0,
                aspectRatio = 1.0,
            )
            if (res.gestureId == "G01" && res.contractStatus == ContractStatus.RECOGNIZED) {
                recognizedClap = true
            }
        }
        assertTrue("Expected G01 clapping recognition across cycles", recognizedClap)

        // Mode isolation: TWO_HAND_MVP4 rejects 1 hand with ONE_HAND phase
        pipeline.reset()
        val (_, singleHand) = loadGoldenSingleHand("open_palm_right")
        val oneHandInMvp = pipeline.evaluate(
            listOf(singleHand),
            mode = RecognitionEngineMode.TWO_HAND_MVP4,
            timestampMs = 100.0,
            aspectRatio = 1.0,
        )
        assertEquals(ActiveEnginePath.TWO_HAND_MVP4, oneHandInMvp.enginePath)
        assertEquals(RecognitionUiPhase.ONE_HAND, oneHandInMvp.uiPhase)
        assertEquals("single_hand_only", oneHandInMvp.rejectionReason)
        assertNull(oneHandInMvp.gestureId)

        // Tracking loss resets gracefully
        val coordinator = RecognitionSessionCoordinator(staticHoldFrames = 2)
        val (coreAr, thumbsUp) = loadGoldenSingleHand("thumbs_up_right")
        coordinator.processObservation(listOf(thumbsUp), RecognitionEngineMode.SINGLE_HAND_CORE, 100.0, coreAr)
        // Brief loss drops consecutive hold
        coordinator.processObservation(emptyList(), RecognitionEngineMode.SINGLE_HAND_CORE, 200.0, coreAr)
        val afterLoss = coordinator.processObservation(listOf(thumbsUp), RecognitionEngineMode.SINGLE_HAND_CORE, 300.0, coreAr)
        assertNull(afterLoss.pendingConfirmation)
        val stable = coordinator.processObservation(listOf(thumbsUp), RecognitionEngineMode.SINGLE_HAND_CORE, 420.0, coreAr)
        assertNotNull(stable.pendingConfirmation)
        assertEquals("thumbs_up", stable.pendingConfirmation?.gestureId)
    }
}
