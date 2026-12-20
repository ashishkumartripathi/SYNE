package com.signary.nativeapp.vision

import android.content.Context
import android.graphics.Bitmap
import android.os.SystemClock
import com.google.mediapipe.framework.image.BitmapImageBuilder
import com.google.mediapipe.tasks.core.BaseOptions
import com.google.mediapipe.tasks.vision.core.RunningMode
import com.google.mediapipe.tasks.vision.facelandmarker.FaceLandmarker
import com.google.mediapipe.tasks.vision.poselandmarker.PoseLandmarker
import com.signary.nativeapp.recognition.HeadPoseSample
import com.signary.nativeapp.recognition.HolisticFeatureExtractor
import com.signary.nativeapp.recognition.HolisticModalityAudit
import com.signary.nativeapp.recognition.HolisticObservation
import com.signary.nativeapp.recognition.NormalizedLandmarkInput
import kotlin.math.max

/**
 * Native offline MediaPipe PoseLandmarker + FaceLandmarker client synchronized with CameraX frames.
 * Degrades gracefully without failing core HandLandmarker recognition if a model fails or is slow.
 */
class MediaPipeHolisticLandmarkerClient(
    private val context: Context,
    private val poseModelAssetPath: String = "models/pose_landmarker_lite.task",
    private val faceModelAssetPath: String = "models/face_landmarker.task",
) {
    private val lock = Any()

    @Volatile
    private var poseLandmarker: PoseLandmarker? = null

    @Volatile
    private var faceLandmarker: FaceLandmarker? = null

    @Volatile
    private var poseFailed = false

    @Volatile
    private var faceFailed = false

    @Volatile
    private var prevHeadSample: HeadPoseSample? = null

    val isPoseReady: Boolean
        get() = poseLandmarker != null

    val isFaceReady: Boolean
        get() = faceLandmarker != null

    fun initialize(): Pair<Boolean, Boolean> {
        synchronized(lock) {
            if (poseLandmarker == null && !poseFailed) {
                try {
                    val poseBase = BaseOptions.builder().setModelAssetPath(poseModelAssetPath).build()
                    val poseOpts = PoseLandmarker.PoseLandmarkerOptions.builder()
                        .setBaseOptions(poseBase)
                        .setRunningMode(RunningMode.IMAGE)
                        .setNumPoses(1)
                        .setMinPoseDetectionConfidence(0.5f)
                        .setMinPosePresenceConfidence(0.5f)
                        .setMinTrackingConfidence(0.5f)
                        .build()
                    poseLandmarker = PoseLandmarker.createFromOptions(context.applicationContext, poseOpts)
                } catch (_: Throwable) {
                    poseFailed = true
                    poseLandmarker = null
                }
            }

            if (faceLandmarker == null && !faceFailed) {
                try {
                    val faceBase = BaseOptions.builder().setModelAssetPath(faceModelAssetPath).build()
                    val faceOpts = FaceLandmarker.FaceLandmarkerOptions.builder()
                        .setBaseOptions(faceBase)
                        .setRunningMode(RunningMode.IMAGE)
                        .setNumFaces(1)
                        .setOutputFaceBlendshapes(true)
                        .setMinFaceDetectionConfidence(0.5f)
                        .setMinFacePresenceConfidence(0.5f)
                        .setMinTrackingConfidence(0.5f)
                        .build()
                    faceLandmarker = FaceLandmarker.createFromOptions(context.applicationContext, faceOpts)
                } catch (_: Throwable) {
                    faceFailed = true
                    faceLandmarker = null
                }
            }
            return (poseLandmarker != null) to (faceLandmarker != null)
        }
    }

    fun detectPoseAndFace(
        uprightBitmap: Bitmap,
        timestampMs: Double,
        handsObserved: Boolean,
        handsLatencyMs: Long,
    ): HolisticObservation {
        val (poseInst, faceInst) = synchronized(lock) {
            if (poseLandmarker == null && !poseFailed && faceLandmarker == null && !faceFailed) {
                initialize()
            }
            poseLandmarker to faceLandmarker
        }

        val scaled = MediaPipeHandLandmarkerClient.downscaleIfNeeded(uprightBitmap, maxDim = 512)
        return try {
            val mpImage = BitmapImageBuilder(scaled).build()
            val tFace0 = SystemClock.elapsedRealtime()
            var facePts: List<NormalizedLandmarkInput>? = null
            var blendMap: Map<String, Float> = emptyMap()
            if (faceInst != null) {
                val faceRes = synchronized(lock) { faceInst.detect(mpImage) }
                val rawFace = faceRes.faceLandmarks().firstOrNull()
                if (rawFace != null) {
                    facePts = rawFace.map { NormalizedLandmarkInput(it.x(), it.y(), it.z()) }
                }
                val catsOpt = faceRes.faceBlendshapes()
                if (catsOpt.isPresent && catsOpt.get().isNotEmpty()) {
                    blendMap = catsOpt.get()[0].associate { it.categoryName() to it.score() }
                }
            }
            val faceLatencyMs = if (faceInst != null) max(1L, SystemClock.elapsedRealtime() - tFace0) else 0L

            val tPose0 = SystemClock.elapsedRealtime()
            var posePts: List<NormalizedLandmarkInput>? = null
            if (poseInst != null) {
                val poseRes = synchronized(lock) { poseInst.detect(mpImage) }
                val rawPose = poseRes.landmarks().firstOrNull()
                if (rawPose != null) {
                    posePts = rawPose.map {
                        NormalizedLandmarkInput(
                            x = it.x(),
                            y = it.y(),
                            z = it.z(),
                            visibility = if (it.visibility().isPresent) it.visibility().get() else null,
                        )
                    }
                }
            }
            val poseLatencyMs = if (poseInst != null) max(1L, SystemClock.elapsedRealtime() - tPose0) else 0L

            val poseAnchor = HolisticFeatureExtractor.extractPoseAnchors(posePts, facePts)
            val (nmsObs, nextHead) = HolisticFeatureExtractor.extractNonManualSignals(
                faceLandmarks = facePts,
                blendshapes = blendMap,
                timestampMs = timestampMs,
                prevHead = prevHeadSample,
            )
            if (nextHead != null) {
                prevHeadSample = nextHead
            }

            val combinedMs = handsLatencyMs + poseLatencyMs + faceLatencyMs
            HolisticObservation(
                pose = poseAnchor,
                nonManual = nmsObs,
                audit = HolisticModalityAudit(
                    handsObserved = handsObserved,
                    poseObserved = poseAnchor != null,
                    faceObserved = nmsObs != null,
                    poseModelReady = poseInst != null,
                    faceModelReady = faceInst != null,
                    handsLatencyMs = handsLatencyMs,
                    poseLatencyMs = poseLatencyMs,
                    faceLatencyMs = faceLatencyMs,
                    combinedLatencyMs = combinedMs,
                    syncSkewMs = poseLatencyMs + faceLatencyMs,
                ),
            )
        } finally {
            if (scaled !== uprightBitmap) {
                scaled.recycle()
            }
        }
    }

    fun close() {
        synchronized(lock) {
            try {
                poseLandmarker?.close()
            } catch (_: Throwable) {
            }
            try {
                faceLandmarker?.close()
            } catch (_: Throwable) {
            }
            poseLandmarker = null
            faceLandmarker = null
            prevHeadSample = null
        }
    }
}
