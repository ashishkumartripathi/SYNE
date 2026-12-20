package com.signary.nativeapp.recognition

import com.signary.nativeapp.recognition.HandTopology.INDEX_DIP
import com.signary.nativeapp.recognition.HandTopology.INDEX_MCP
import com.signary.nativeapp.recognition.HandTopology.INDEX_PIP
import com.signary.nativeapp.recognition.HandTopology.INDEX_TIP
import com.signary.nativeapp.recognition.HandTopology.MIDDLE_DIP
import com.signary.nativeapp.recognition.HandTopology.MIDDLE_MCP
import com.signary.nativeapp.recognition.HandTopology.MIDDLE_PIP
import com.signary.nativeapp.recognition.HandTopology.MIDDLE_TIP
import com.signary.nativeapp.recognition.HandTopology.PINKY_DIP
import com.signary.nativeapp.recognition.HandTopology.PINKY_MCP
import com.signary.nativeapp.recognition.HandTopology.PINKY_PIP
import com.signary.nativeapp.recognition.HandTopology.PINKY_TIP
import com.signary.nativeapp.recognition.HandTopology.RING_DIP
import com.signary.nativeapp.recognition.HandTopology.RING_MCP
import com.signary.nativeapp.recognition.HandTopology.RING_PIP
import com.signary.nativeapp.recognition.HandTopology.RING_TIP
import com.signary.nativeapp.recognition.HandTopology.THUMB_IP
import com.signary.nativeapp.recognition.HandTopology.THUMB_MCP
import com.signary.nativeapp.recognition.HandTopology.THUMB_TIP
import com.signary.nativeapp.recognition.HandTopology.WRIST
import kotlin.math.abs
import kotlin.math.max
import kotlin.math.min
import kotlin.math.sqrt

class LandmarkValidationException(message: String) : IllegalArgumentException(message)

data class Vec3(val x: Double, val y: Double, val z: Double) {
    operator fun plus(o: Vec3) = Vec3(x + o.x, y + o.y, z + o.z)
    operator fun minus(o: Vec3) = Vec3(x - o.x, y - o.y, z - o.z)
    operator fun times(s: Double) = Vec3(x * s, y * s, z * s)
    fun dot(o: Vec3): Double = x * o.x + y * o.y + z * o.z
    fun cross(o: Vec3): Vec3 = Vec3(
        y * o.z - z * o.y,
        z * o.x - x * o.z,
        x * o.y - y * o.x,
    )
    fun norm(): Double = sqrt(x * x + y * y + z * z)
    fun safeUnit(): Vec3 {
        val n = norm()
        return if (n < 1e-6) Vec3(0.0, 0.0, 0.0) else Vec3(x / n, y / n, z / n)
    }
}

data class Vec2(val x: Double, val y: Double) {
    operator fun plus(o: Vec2) = Vec2(x + o.x, y + o.y)
    operator fun minus(o: Vec2) = Vec2(x - o.x, y - o.y)
    operator fun times(s: Double) = Vec2(x * s, y * s)
    fun dot(o: Vec2): Double = x * o.x + y * o.y
    fun norm(): Double = sqrt(x * x + y * y)
}

enum class FingerName {
    THUMB, INDEX, MIDDLE, RING, PINKY
}

data class NormalizedHandFeatures(
    val rawLandmarks: List<LandmarkPoint>,
    val canonicalCoords: List<Vec3>,
    val palmSize: Double,
    val handedness: String,
    val bboxArea: Double,
    val edgeClipped: Boolean,
    val tiltCos: Double,
    val tiltSin: Double,
    val fingerExtension: Map<FingerName, Double>,
    val fingerStraightness: Map<FingerName, Double>,
    val thumbVerticalScore: Double,
    val thumbOutRatio: Double,
    val thumbIndexPinchRatio: Double,
    val indexMiddleSepRatio: Double,
    val fingerSpreadRatio: Double,
    val featureVector: DoubleArray,
    val palmNormal: Vec3,
)

object LandmarkFeatureExtractor {
    private fun clip01(v: Double): Double = max(0.0, min(1.0, v))

    fun isoPoint(landmarks: List<LandmarkPoint>, idx: Int, aspectRatio: Double): Vec2 {
        val pt = landmarks[idx]
        return Vec2(pt.x.toDouble() * aspectRatio, pt.y.toDouble())
    }

    fun computePalmOrientation(iso: List<Vec3>, handedness: String): Vec3 {
        val vIndex = iso[INDEX_MCP] - iso[WRIST]
        val vPinky = iso[PINKY_MCP] - iso[WRIST]
        var cross = vIndex.cross(vPinky)
        if (handedness.lowercase().startsWith("l")) {
            cross = Vec3(-cross.x, -cross.y, -cross.z)
        }
        return cross.safeUnit()
    }

    fun extract(
        landmarks: List<LandmarkPoint>,
        handedness: String = "Right",
        aspectRatio: Double = 1.0,
    ): NormalizedHandFeatures {
        if (landmarks.size != 21) {
            throw LandmarkValidationException("Expected 21 landmarks, got ${landmarks.size}.")
        }
        for (pt in landmarks) {
            if (!pt.x.isFinite() || !pt.y.isFinite() || !pt.z.isFinite()) {
                throw LandmarkValidationException("Hand landmarks contain NaN or infinite values.")
            }
        }
        if (!aspectRatio.isFinite() || aspectRatio <= 0.0) {
            throw LandmarkValidationException("Frame aspectRatio must be a finite positive number.")
        }

        var xMin = Double.POSITIVE_INFINITY
        var yMin = Double.POSITIVE_INFINITY
        var xMax = Double.NEGATIVE_INFINITY
        var yMax = Double.NEGATIVE_INFINITY
        var maxAbsZ = 0.0
        for (pt in landmarks) {
            val xd = pt.x.toDouble()
            val yd = pt.y.toDouble()
            val zd = abs(pt.z.toDouble())
            if (xd < xMin) xMin = xd
            if (xd > xMax) xMax = xd
            if (yd < yMin) yMin = yd
            if (yd > yMax) yMax = yd
            if (zd > maxAbsZ) maxAbsZ = zd
        }
        if (xMin < -0.5 || xMax > 1.5 || yMin < -0.5 || yMax > 1.5 || maxAbsZ > 2.0) {
            throw LandmarkValidationException(
                "Hand landmarks fall outside plausible normalized image bounds [-0.5, 1.5]."
            )
        }
        val bboxArea = max(0.0, xMax - xMin) * max(0.0, yMax - yMin)
        if (bboxArea < 1e-4) {
            throw LandmarkValidationException("Hand bounding box area is too small or collapsed.")
        }
        val edgeClipped = xMin < 0.012 || yMin < 0.012 || xMax > 0.988 || yMax > 0.988

        val xScale = if (abs(aspectRatio - 1.0) > 1e-6) aspectRatio else 1.0
        val iso = landmarks.map { Vec3(it.x.toDouble() * xScale, it.y.toDouble(), it.z.toDouble() * xScale) }
        val isoXy = iso.map { Vec2(it.x, it.y) }

        val palmAxis2d = isoXy[MIDDLE_MCP] - isoXy[WRIST]
        val palmLen2d = palmAxis2d.norm()
        val palmLen3d = (iso[MIDDLE_MCP] - iso[WRIST]).norm()
        val palmWidth3d = (iso[INDEX_MCP] - iso[PINKY_MCP]).norm()
        val palmSize = max(palmLen3d, max(palmWidth3d, 1e-4))
        if (palmLen2d < 1e-4 && palmLen3d < 1e-4) {
            throw LandmarkValidationException("Degenerate palm scale detected.")
        }

        val wristIso = iso[WRIST]
        val centered = iso.map {
            Vec3(
                (it.x - wristIso.x) / palmSize,
                (it.y - wristIso.y) / palmSize,
                (it.z - wristIso.z) / palmSize,
            )
        }

        val cosA: Double
        val sinA: Double
        val tiltCos: Double
        val tiltSin: Double
        if (palmLen2d >= 1e-4) {
            val ux = palmAxis2d.x / palmLen2d
            val uy = palmAxis2d.y / palmLen2d
            cosA = -uy
            sinA = -ux
            tiltCos = -uy
            tiltSin = ux
        } else {
            cosA = 1.0
            sinA = 0.0
            tiltCos = 1.0
            tiltSin = 0.0
        }

        val normHandedness = if (handedness.lowercase().startsWith("l")) "Left" else "Right"
        val canonical = centered.map { c ->
            val rx = c.x * cosA - c.y * sinA
            val ry = c.x * sinA + c.y * cosA
            Vec3(if (normHandedness == "Left") -rx else rx, ry, c.z)
        }

        val palmNormal = computePalmOrientation(iso, normHandedness)

        val fingerSpecs = mapOf(
            FingerName.INDEX to intArrayOf(INDEX_MCP, INDEX_PIP, INDEX_DIP, INDEX_TIP),
            FingerName.MIDDLE to intArrayOf(MIDDLE_MCP, MIDDLE_PIP, MIDDLE_DIP, MIDDLE_TIP),
            FingerName.RING to intArrayOf(RING_MCP, RING_PIP, RING_DIP, RING_TIP),
            FingerName.PINKY to intArrayOf(PINKY_MCP, PINKY_PIP, PINKY_DIP, PINKY_TIP),
        )

        val fingerExtension = mutableMapOf<FingerName, Double>()
        val fingerStraightness = mutableMapOf<FingerName, Double>()

        for ((name, idxs) in fingerSpecs) {
            val mcp = idxs[0]
            val pip = idxs[1]
            val tip = idxs[3]
            val dTipWrist = (iso[tip] - wristIso).norm()
            val dPipWrist = (iso[pip] - wristIso).norm()
            val dMcpWrist = max((iso[mcp] - wristIso).norm(), 1e-5)

            val ratioTipMcp = dTipWrist / dMcpWrist
            val extFromRatio = clip01((ratioTipMcp - 1.10) / 0.65)
            val tipBeyondPip = clip01(((dTipWrist - dPipWrist) / palmSize + 0.10) / 0.45)

            val v1 = (iso[pip] - iso[mcp]).safeUnit()
            val v2 = (iso[tip] - iso[pip]).safeUnit()
            val straight = v1.dot(v2)
            val extFromAngle = clip01((straight - 0.15) / 0.70)

            fingerExtension[name] = 0.45 * extFromRatio + 0.30 * extFromAngle + 0.25 * tipBeyondPip
            fingerStraightness[name] = straight
        }

        val thumbV1 = (iso[THUMB_IP] - iso[THUMB_MCP]).safeUnit()
        val thumbV2 = (iso[THUMB_TIP] - iso[THUMB_IP]).safeUnit()
        val thumbStraight = thumbV1.dot(thumbV2)
        val thumbOutPinky = (iso[THUMB_TIP] - iso[PINKY_MCP]).norm() / palmSize
        val thumbOutIndex = (iso[THUMB_TIP] - iso[INDEX_MCP]).norm() / palmSize
        val thumbTipWrist = (iso[THUMB_TIP] - wristIso).norm() / palmSize
        val thumbExtScore =
            0.35 * clip01((thumbOutIndex - 0.38) / 0.45) +
                0.30 * clip01((thumbOutPinky - 0.80) / 0.55) +
                0.20 * clip01((thumbTipWrist - 0.85) / 0.55) +
                0.15 * clip01((thumbStraight - 0.20) / 0.65)

        fingerExtension[FingerName.THUMB] = thumbExtScore
        fingerStraightness[FingerName.THUMB] = thumbStraight

        val thumbVecImg = isoXy[THUMB_TIP] - isoXy[THUMB_MCP]
        val thumbLenImg = thumbVecImg.norm()
        val thumbVerticalScore = if (thumbLenImg > 1e-4) -thumbVecImg.y / thumbLenImg else 0.0

        val thumbIndexPinchRatio = (iso[THUMB_TIP] - iso[INDEX_TIP]).norm() / palmSize
        val indexMiddleSepRatio = (iso[INDEX_TIP] - iso[MIDDLE_TIP]).norm() / palmSize
        val midRingSep = (iso[MIDDLE_TIP] - iso[RING_TIP]).norm() / palmSize
        val ringPinkySep = (iso[RING_TIP] - iso[PINKY_TIP]).norm() / palmSize
        val fingerSpreadRatio = (indexMiddleSepRatio + midRingSep + ringPinkySep) / 3.0

        val featureVector = DoubleArray(79)
        var ptr = 0
        for (c in canonical) {
            featureVector[ptr++] = c.x
            featureVector[ptr++] = c.y
            featureVector[ptr++] = c.z
        }
        featureVector[ptr++] = fingerExtension.getValue(FingerName.THUMB)
        featureVector[ptr++] = fingerExtension.getValue(FingerName.INDEX)
        featureVector[ptr++] = fingerExtension.getValue(FingerName.MIDDLE)
        featureVector[ptr++] = fingerExtension.getValue(FingerName.RING)
        featureVector[ptr++] = fingerExtension.getValue(FingerName.PINKY)
        featureVector[ptr++] = fingerStraightness.getValue(FingerName.THUMB)
        featureVector[ptr++] = fingerStraightness.getValue(FingerName.INDEX)
        featureVector[ptr++] = fingerStraightness.getValue(FingerName.MIDDLE)
        featureVector[ptr++] = fingerStraightness.getValue(FingerName.RING)
        featureVector[ptr++] = fingerStraightness.getValue(FingerName.PINKY)
        featureVector[ptr++] = thumbVerticalScore
        featureVector[ptr++] = thumbOutPinky
        featureVector[ptr++] = thumbIndexPinchRatio
        featureVector[ptr++] = indexMiddleSepRatio
        featureVector[ptr++] = fingerSpreadRatio
        featureVector[ptr] = tiltCos

        return NormalizedHandFeatures(
            rawLandmarks = landmarks,
            canonicalCoords = canonical,
            palmSize = palmSize,
            handedness = normHandedness,
            bboxArea = bboxArea,
            edgeClipped = edgeClipped,
            tiltCos = tiltCos,
            tiltSin = tiltSin,
            fingerExtension = fingerExtension,
            fingerStraightness = fingerStraightness,
            thumbVerticalScore = thumbVerticalScore,
            thumbOutRatio = thumbOutPinky,
            thumbIndexPinchRatio = thumbIndexPinchRatio,
            indexMiddleSepRatio = indexMiddleSepRatio,
            fingerSpreadRatio = fingerSpreadRatio,
            featureVector = featureVector,
            palmNormal = palmNormal,
        )
    }
}
