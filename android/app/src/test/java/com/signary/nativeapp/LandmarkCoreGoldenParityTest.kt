package com.signary.nativeapp

import com.signary.nativeapp.recognition.ActiveEnginePath
import com.signary.nativeapp.recognition.ContractStatus
import com.signary.nativeapp.recognition.CoreLandmarkVocabulary
import com.signary.nativeapp.recognition.DetectedHandObservation
import com.signary.nativeapp.recognition.LandmarkCoreClassifier
import com.signary.nativeapp.recognition.LandmarkFeatureExtractor
import com.signary.nativeapp.recognition.LandmarkPoint
import com.signary.nativeapp.recognition.RecognitionEngineMode
import com.signary.nativeapp.recognition.UnifiedRecognitionPipeline
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import kotlin.math.abs

class LandmarkCoreGoldenParityTest {
    private data class GoldenCase(
        val caseId: String,
        val handedness: String,
        val aspectRatio: Double,
        val tooSmall: Boolean,
        val landmarks: List<LandmarkPoint>,
        val expectedFeatureVector: List<Double>,
        val expectedStatus: String,
        val expectedGestureId: String?,
        val expectedScore: Double,
        val expectedMargin: Double,
        val expectedRejectionReason: String?,
    )

    private fun loadGoldenCases(): List<GoldenCase> {
        val stream = javaClass.classLoader!!.getResourceAsStream("landmark_core_golden_v1.json")
            ?: error("Missing test resource landmark_core_golden_v1.json")
        val root = JSONObject(stream.bufferedReader().readText())
        val arr = root.getJSONArray("cases")
        return (0 until arr.length()).map { idx ->
            val obj = arr.getJSONObject(idx)
            val rawArr = obj.getJSONArray("rawLandmarks")
            val pts = (0 until rawArr.length()).map { p ->
                val c = rawArr.getJSONArray(p)
                LandmarkPoint(c.getDouble(0).toFloat(), c.getDouble(1).toFloat(), c.getDouble(2).toFloat())
            }
            val fvArr = obj.getJSONArray("normalizedFeatures")
            val fv = (0 until fvArr.length()).map { k -> fvArr.getDouble(k) }
            val exp = obj.getJSONObject("expected")
            GoldenCase(
                caseId = obj.getString("caseId"),
                handedness = obj.getString("handedness"),
                aspectRatio = obj.getDouble("aspectRatio"),
                tooSmall = obj.getBoolean("tooSmall"),
                landmarks = pts,
                expectedFeatureVector = fv,
                expectedStatus = exp.getString("status"),
                expectedGestureId = if (exp.isNull("gestureId")) null else exp.getString("gestureId"),
                expectedScore = exp.getDouble("score"),
                expectedMargin = exp.getDouble("margin"),
                expectedRejectionReason = if (exp.isNull("rejectionReason")) null else exp.getString("rejectionReason"),
            )
        }
    }

    @Test
    fun `all 18 Python landmark_core golden cases match exactly across feature vector classifier and unified pipeline`() {
        val cases = loadGoldenCases()
        assertEquals(18, cases.size)

        val classifier = LandmarkCoreClassifier()
        val pipeline = UnifiedRecognitionPipeline()

        cases.forEach { tc ->
            val features = LandmarkFeatureExtractor.extract(
                landmarks = tc.landmarks,
                handedness = tc.handedness,
                aspectRatio = tc.aspectRatio,
            )
            assertEquals("Feature vector size mismatch for ${tc.caseId}", 79, features.featureVector.size)
            assertEquals("Golden fixture size mismatch for ${tc.caseId}", features.featureVector.size, tc.expectedFeatureVector.size)
            for (k in features.featureVector.indices) {
                val diff = abs(features.featureVector[k] - tc.expectedFeatureVector[k])
                assertTrue(
                    "Feature[$k] drift on ${tc.caseId}: expected ${tc.expectedFeatureVector[k]}, got ${features.featureVector[k]}",
                    diff < 1e-4,
                )
            }

            if (!tc.tooSmall) {
                val out = classifier.predict(features)
                assertEquals("Classifier gesture mismatch on ${tc.caseId}", tc.expectedGestureId, out.gestureId)
                assertEquals("Classifier score mismatch on ${tc.caseId}", tc.expectedScore, out.confidence, 1e-3)
                assertEquals("Classifier margin mismatch on ${tc.caseId}", tc.expectedMargin, out.margin, 1e-3)
                assertEquals("Classifier reason mismatch on ${tc.caseId}", tc.expectedRejectionReason, out.rejectionReason)
            }

            pipeline.reset()
            val obs = DetectedHandObservation(
                landmarks = tc.landmarks,
                handedness = tc.handedness,
                score = 0.96f,
                tooSmall = tc.tooSmall,
            )
            val result = pipeline.evaluate(
                hands = listOf(obs),
                mode = RecognitionEngineMode.SINGLE_HAND_CORE,
                timestampMs = 100.0,
                aspectRatio = tc.aspectRatio,
            )
            assertEquals(ActiveEnginePath.SINGLE_HAND_CORE, result.enginePath)
            assertEquals("Pipeline status mismatch on ${tc.caseId}", tc.expectedStatus, result.contractStatus.wireValue)
            if (tc.expectedGestureId == null) {
                assertNull("Expected null gestureId on ${tc.caseId}", result.gestureId)
            } else {
                assertEquals("Pipeline gestureId mismatch on ${tc.caseId}", tc.expectedGestureId, result.gestureId)
            }
            assertEquals("Pipeline reason mismatch on ${tc.caseId}", tc.expectedRejectionReason, result.rejectionReason)
        }
    }

    @Test
    fun `vocabulary contains all 12 static gesture IDs covered by golden suite`() {
        val cases = loadGoldenCases()
        val goldenRecognizedIds = cases.mapNotNull { it.expectedGestureId }.toSet()
        assertEquals(12, CoreLandmarkVocabulary.specs.size)
        assertEquals(CoreLandmarkVocabulary.byId.keys, goldenRecognizedIds)
    }
}
