package com.signary.nativeapp.recognition

import kotlin.math.abs
import kotlin.math.hypot
import kotlin.math.max
import kotlin.math.min

data class NormalizedLandmarkInput(
    val x: Float,
    val y: Float,
    val z: Float = 0f,
    val visibility: Float? = null,
)

data class PoseAnchorObservation(
    val shoulderCenter: Pair<Float, Float>,
    val shoulderWidth: Float,
    val chin: Pair<Float, Float>?,
    val chest: Pair<Float, Float>?,
    val forehead: Pair<Float, Float>?,
    val confidence: Float,
)

data class NonManualSignalObservation(
    val browRaise: Float,
    val headNodVel: Float,
    val headShakeVel: Float,
    val mouthOpen: Float,
    val confidence: Float,
)

data class HeadPoseSample(
    val noseRelX: Double,
    val noseRelY: Double,
    val timestampMs: Double,
)

data class HolisticModalityAudit(
    val handsObserved: Boolean = false,
    val poseObserved: Boolean = false,
    val faceObserved: Boolean = false,
    val poseModelReady: Boolean = false,
    val faceModelReady: Boolean = false,
    val handsLatencyMs: Long = 0L,
    val poseLatencyMs: Long = 0L,
    val faceLatencyMs: Long = 0L,
    val combinedLatencyMs: Long = 0L,
    val syncSkewMs: Long = 0L,
)

data class HolisticObservation(
    val pose: PoseAnchorObservation? = null,
    val nonManual: NonManualSignalObservation? = null,
    val audit: HolisticModalityAudit = HolisticModalityAudit(),
)

object HolisticFeatureExtractor {
    private fun isValid(pt: NormalizedLandmarkInput?): Boolean =
        pt != null && pt.x.isFinite() && pt.y.isFinite()

    fun extractPoseAnchors(
        poseLandmarks: List<NormalizedLandmarkInput>?,
        faceLandmarks: List<NormalizedLandmarkInput>? = null,
    ): PoseAnchorObservation? {
        if (poseLandmarks == null || poseLandmarks.size < 25) return null
        val lSh = poseLandmarks[11]
        val rSh = poseLandmarks[12]
        if (!isValid(lSh) || !isValid(rSh)) return null

        val shoulderWidth = hypot((lSh.x - rSh.x).toDouble(), (lSh.y - rSh.y).toDouble()).toFloat()
        if (!shoulderWidth.isFinite() || shoulderWidth <= 0.02f) return null

        val scX = 0.5f * (lSh.x + rSh.x)
        val scY = 0.5f * (lSh.y + rSh.y)

        val lHip = poseLandmarks[23]
        val rHip = poseLandmarks[24]
        val chest = if (isValid(lHip) && isValid(rHip)) {
            Pair(
                scX + 0.32f * (0.5f * (lHip.x + rHip.x) - scX),
                scY + 0.32f * (0.5f * (lHip.y + rHip.y) - scY),
            )
        } else {
            Pair(scX, (scY + 0.22f * shoulderWidth).coerceIn(0f, 1f))
        }

        val nose = poseLandmarks.getOrNull(0)
        val faceChin = faceLandmarks?.getOrNull(152)
        val faceForehead = faceLandmarks?.getOrNull(10)

        val chin = when {
            isValid(faceChin) -> Pair(faceChin!!.x, faceChin.y)
            isValid(nose) -> Pair(nose!!.x, (nose.y + 0.18f * shoulderWidth).coerceIn(0f, 1f))
            else -> null
        }
        val forehead = when {
            isValid(faceForehead) -> Pair(faceForehead!!.x, faceForehead.y)
            isValid(nose) -> Pair(nose!!.x, (nose.y - 0.28f * shoulderWidth).coerceIn(0f, 1f))
            else -> null
        }

        val visL = lSh.visibility?.takeIf { it.isFinite() } ?: 0.85f
        val visR = rSh.visibility?.takeIf { it.isFinite() } ?: 0.85f
        val conf = (0.5f * (visL + visR)).coerceIn(0f, 1f)

        return PoseAnchorObservation(
            shoulderCenter = Pair(scX, scY),
            shoulderWidth = shoulderWidth,
            chin = chin,
            chest = chest,
            forehead = forehead,
            confidence = conf,
        )
    }

    fun extractNonManualSignals(
        faceLandmarks: List<NormalizedLandmarkInput>?,
        blendshapes: Map<String, Float> = emptyMap(),
        timestampMs: Double,
        prevHead: HeadPoseSample? = null,
    ): Pair<NonManualSignalObservation?, HeadPoseSample?> {
        if (faceLandmarks == null || faceLandmarks.size <= 263) return null to null
        val nose = faceLandmarks[1]
        val leftEye = faceLandmarks[33]
        val rightEye = faceLandmarks[263]
        if (!isValid(nose) || !isValid(leftEye) || !isValid(rightEye)) return null to null

        val eyeDist = max(
            0.02,
            hypot((rightEye.x - leftEye.x).toDouble(), (rightEye.y - leftEye.y).toDouble()),
        )
        val eyeMidX = 0.5 * (leftEye.x + rightEye.x)
        val eyeMidY = 0.5 * (leftEye.y + rightEye.y)

        val noseRelX = (nose.x - eyeMidX) / eyeDist
        val noseRelY = (nose.y - eyeMidY) / eyeDist
        val nextHead = HeadPoseSample(noseRelX = noseRelX, noseRelY = noseRelY, timestampMs = timestampMs)

        var nodVel = 0f
        var shakeVel = 0f
        if (prevHead != null && timestampMs > prevHead.timestampMs) {
            val dtSec = max(0.01, (timestampMs - prevHead.timestampMs) / 1000.0)
            nodVel = ((noseRelY - prevHead.noseRelY) / dtSec).toFloat().coerceIn(-3f, 3f)
            shakeVel = ((noseRelX - prevHead.noseRelX) / dtSec).toFloat().coerceIn(-3f, 3f)
        }

        val browRaise = if (blendshapes.containsKey("browInnerUp") || blendshapes.containsKey("browDownLeft")) {
            val up = (blendshapes["browInnerUp"] ?: 0f) * 0.5f +
                (blendshapes["browOuterUpLeft"] ?: 0f) * 0.25f +
                (blendshapes["browOuterUpRight"] ?: 0f) * 0.25f
            val down = 0.5f * ((blendshapes["browDownLeft"] ?: 0f) + (blendshapes["browDownRight"] ?: 0f))
            ((up - down) * 1.4f).coerceIn(-1f, 1f)
        } else if (faceLandmarks.size > 159) {
            val span = abs(faceLandmarks[159].y - faceLandmarks[65].y) / eyeDist
            ((span - 0.19) * 6.0).toFloat().coerceIn(-1f, 1f)
        } else {
            0f
        }

        val mouthOpen = if (blendshapes.containsKey("jawOpen")) {
            (blendshapes["jawOpen"] ?: 0f).coerceIn(0f, 1f)
        } else {
            val lipGap = hypot(
                (faceLandmarks[14].x - faceLandmarks[13].x).toDouble(),
                (faceLandmarks[14].y - faceLandmarks[13].y).toDouble(),
            ) / eyeDist
            (lipGap * 2.5).toFloat().coerceIn(0f, 1f)
        }

        return NonManualSignalObservation(
            browRaise = browRaise,
            headNodVel = nodVel,
            headShakeVel = shakeVel,
            mouthOpen = mouthOpen,
            confidence = 0.9f,
        ) to nextHead
    }
}
