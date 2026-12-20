package com.signary.nativeapp

import com.signary.nativeapp.recognition.HolisticFeatureExtractor
import com.signary.nativeapp.recognition.NormalizedLandmarkInput
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class HolisticFeatureExtractorTest {
    private fun makePose(): List<NormalizedLandmarkInput> {
        val pts = MutableList(33) { NormalizedLandmarkInput(0.5f, 0.5f, 0f, 0.9f) }
        pts[0] = NormalizedLandmarkInput(0.50f, 0.24f, 0f, 0.95f)
        pts[11] = NormalizedLandmarkInput(0.64f, 0.44f, 0f, 0.94f)
        pts[12] = NormalizedLandmarkInput(0.36f, 0.44f, 0f, 0.92f)
        pts[23] = NormalizedLandmarkInput(0.60f, 0.78f, 0f, 0.88f)
        pts[24] = NormalizedLandmarkInput(0.40f, 0.78f, 0f, 0.88f)
        return pts
    }

    private fun makeFace(noseX: Float = 0.50f, noseY: Float = 0.24f): List<NormalizedLandmarkInput> {
        val pts = MutableList(468) { NormalizedLandmarkInput(0.50f, 0.24f, 0f) }
        pts[1] = NormalizedLandmarkInput(noseX, noseY, 0f)
        pts[10] = NormalizedLandmarkInput(0.50f, 0.14f, 0f)
        pts[152] = NormalizedLandmarkInput(0.50f, 0.33f, 0f)
        pts[33] = NormalizedLandmarkInput(0.44f, 0.21f, 0f)
        pts[263] = NormalizedLandmarkInput(0.56f, 0.21f, 0f)
        pts[65] = NormalizedLandmarkInput(0.46f, 0.175f, 0f)
        pts[159] = NormalizedLandmarkInput(0.46f, 0.21f, 0f)
        pts[13] = NormalizedLandmarkInput(0.50f, 0.27f, 0f)
        pts[14] = NormalizedLandmarkInput(0.50f, 0.285f, 0f)
        return pts
    }

    @Test
    fun extractsSynchronizedPoseAnchorsAndFaceChinForehead() {
        val pose = HolisticFeatureExtractor.extractPoseAnchors(makePose(), makeFace())
        assertNotNull(pose)
        assertEquals(0.50f, pose!!.shoulderCenter.first, 0.001f)
        assertEquals(0.44f, pose.shoulderCenter.second, 0.001f)
        assertEquals(0.28f, pose.shoulderWidth, 0.01f)
        assertEquals(0.33f, pose.chin!!.second, 0.001f)
        assertEquals(0.14f, pose.forehead!!.second, 0.001f)
        assertNull(HolisticFeatureExtractor.extractPoseAnchors(emptyList()))
    }

    @Test
    fun extractsBlendshapeNmsAndTemporalHeadVelocities() {
        val (obs1, head1) = HolisticFeatureExtractor.extractNonManualSignals(
            faceLandmarks = makeFace(0.50f, 0.24f),
            blendshapes = mapOf("browInnerUp" to 0.7f, "jawOpen" to 0.45f),
            timestampMs = 1000.0,
            prevHead = null,
        )
        assertNotNull(obs1)
        assertTrue(obs1!!.browRaise > 0.4f)
        assertEquals(0.45f, obs1.mouthOpen, 0.01f)

        val (obs2, _) = HolisticFeatureExtractor.extractNonManualSignals(
            faceLandmarks = makeFace(0.53f, 0.24f),
            blendshapes = emptyMap(),
            timestampMs = 1200.0,
            prevHead = head1,
        )
        assertNotNull(obs2)
        assertTrue(obs2!!.headShakeVel > 0.5f)
        assertNull(HolisticFeatureExtractor.extractNonManualSignals(null, emptyMap(), 1300.0).first)
    }
}
