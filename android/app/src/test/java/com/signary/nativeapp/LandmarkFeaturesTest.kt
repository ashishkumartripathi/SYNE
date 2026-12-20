package com.signary.nativeapp

import com.signary.nativeapp.recognition.FingerName
import com.signary.nativeapp.recognition.LandmarkFeatureExtractor
import com.signary.nativeapp.recognition.LandmarkPoint
import com.signary.nativeapp.recognition.LandmarkValidationException
import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test
import kotlin.math.abs

class LandmarkFeaturesTest {
    private fun sampleOpenHand(offsetX: Float = 0f, offsetY: Float = 0f, scale: Float = 1f, mirrorX: Boolean = false): List<LandmarkPoint> {
        val raw = listOf(
            0.50f to 0.72f, // 0 wrist
            0.44f to 0.68f, // 1 thumb cmc
            0.40f to 0.62f, // 2 thumb mcp
            0.36f to 0.56f, // 3 thumb ip
            0.33f to 0.51f, // 4 thumb tip
            0.45f to 0.54f, // 5 index mcp
            0.44f to 0.44f, // 6 index pip
            0.43f to 0.37f, // 7 index dip
            0.42f to 0.31f, // 8 index tip
            0.50f to 0.52f, // 9 middle mcp
            0.50f to 0.41f, // 10 middle pip
            0.50f to 0.33f, // 11 middle dip
            0.50f to 0.26f, // 12 middle tip
            0.55f to 0.54f, // 13 ring mcp
            0.56f to 0.44f, // 14 ring pip
            0.57f to 0.37f, // 15 ring dip
            0.58f to 0.31f, // 16 ring tip
            0.60f to 0.57f, // 17 pinky mcp
            0.62f to 0.49f, // 18 pinky pip
            0.64f to 0.43f, // 19 pinky dip
            0.66f to 0.38f, // 20 pinky tip
        )
        return raw.map { (rx, ry) ->
            val sx = 0.5f + (rx - 0.5f) * scale + offsetX
            val sy = 0.5f + (ry - 0.5f) * scale + offsetY
            val fx = if (mirrorX) 1.0f - sx else sx
            LandmarkPoint(fx, sy, 0.0f)
        }
    }

    @Test
    fun `extract rejects malformed counts NaN and collapsed bounding box`() {
        assertThrows(LandmarkValidationException::class.java) {
            LandmarkFeatureExtractor.extract(sampleOpenHand().take(10))
        }
        val withNaN = sampleOpenHand().toMutableList().apply {
            this[4] = LandmarkPoint(Float.NaN, 0.5f, 0f)
        }
        assertThrows(LandmarkValidationException::class.java) {
            LandmarkFeatureExtractor.extract(withNaN)
        }
        val outOfBounds = sampleOpenHand(offsetX = 2.0f)
        assertThrows(LandmarkValidationException::class.java) {
            LandmarkFeatureExtractor.extract(outOfBounds)
        }
        val collapsed = List(21) { LandmarkPoint(0.5f, 0.5f, 0f) }
        assertThrows(LandmarkValidationException::class.java) {
            LandmarkFeatureExtractor.extract(collapsed)
        }
        assertThrows(LandmarkValidationException::class.java) {
            LandmarkFeatureExtractor.extract(sampleOpenHand(), aspectRatio = -1.0)
        }
    }

    @Test
    fun `extract produces 79-dim feature vector invariant to translation scale and mirroring`() {
        val fBase = LandmarkFeatureExtractor.extract(sampleOpenHand(), handedness = "Right")
        val fScaled = LandmarkFeatureExtractor.extract(sampleOpenHand(offsetX = 0.14f, offsetY = -0.10f, scale = 0.65f), handedness = "Right")
        val fMirroredLeft = LandmarkFeatureExtractor.extract(sampleOpenHand(mirrorX = true), handedness = "Left")

        assertEquals(79, fBase.featureVector.size)
        assertEquals(79, fScaled.featureVector.size)
        assertEquals("Left", fMirroredLeft.handedness)
        assertTrue(fBase.fingerExtension.getValue(FingerName.INDEX) > 0.75)
        assertTrue(abs(fBase.fingerExtension.getValue(FingerName.MIDDLE) - fScaled.fingerExtension.getValue(FingerName.MIDDLE)) < 1e-4)
        assertTrue(abs(fBase.fingerExtension.getValue(FingerName.INDEX) - fMirroredLeft.fingerExtension.getValue(FingerName.INDEX)) < 1e-4)
        for (i in 0 until 21) {
            assertTrue(abs(fBase.canonicalCoords[i].x - fMirroredLeft.canonicalCoords[i].x) < 1e-4)
            assertTrue(abs(fBase.canonicalCoords[i].y - fMirroredLeft.canonicalCoords[i].y) < 1e-4)
        }
    }
}
