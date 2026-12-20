package com.signary.nativeapp.vision

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Matrix
import com.google.mediapipe.framework.image.BitmapImageBuilder
import com.google.mediapipe.tasks.core.BaseOptions
import com.google.mediapipe.tasks.vision.core.RunningMode
import com.google.mediapipe.tasks.vision.handlandmarker.HandLandmarker
import com.google.mediapipe.tasks.vision.handlandmarker.HandLandmarkerResult
import com.signary.nativeapp.recognition.DetectedHandObservation
import com.signary.nativeapp.recognition.LandmarkPoint
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt

sealed interface LandmarkerStatus {
    data object Initializing : LandmarkerStatus
    data class Ready(val modelAssetPath: String) : LandmarkerStatus
    data class Failed(val reason: String) : LandmarkerStatus
}

class MediaPipeHandLandmarkerClient(
    private val context: Context,
    private val modelAssetPath: String = "models/hand_landmarker.task",
    private val maxHands: Int = 2,
    private val minDetectionConfidence: Float = 0.55f,
    private val minPresenceConfidence: Float = 0.55f,
    private val minTrackingConfidence: Float = 0.50f,
) {
    private val lock = Any()
    @Volatile
    private var landmarker: HandLandmarker? = null

    @Volatile
    var status: LandmarkerStatus = LandmarkerStatus.Initializing
        private set

    fun initialize(): LandmarkerStatus {
        synchronized(lock) {
            if (landmarker != null && status is LandmarkerStatus.Ready) {
                return status
            }
            return try {
                val baseOptions = BaseOptions.builder()
                    .setModelAssetPath(modelAssetPath)
                    .build()
                val options = HandLandmarker.HandLandmarkerOptions.builder()
                    .setBaseOptions(baseOptions)
                    .setRunningMode(RunningMode.IMAGE)
                    .setNumHands(maxHands)
                    .setMinHandDetectionConfidence(minDetectionConfidence)
                    .setMinHandPresenceConfidence(minPresenceConfidence)
                    .setMinTrackingConfidence(minTrackingConfidence)
                    .build()
                landmarker = HandLandmarker.createFromOptions(context.applicationContext, options)
                status = LandmarkerStatus.Ready(modelAssetPath)
                status
            } catch (t: Throwable) {
                val msg = t.message ?: t::class.java.simpleName
                status = LandmarkerStatus.Failed("MediaPipe initialization failed: $msg")
                status
            }
        }
    }

    fun detect(bitmap: Bitmap, swapHandedness: Boolean = true): List<DetectedHandObservation> {
        val instance = synchronized(lock) {
            if (landmarker == null && status !is LandmarkerStatus.Failed) {
                initialize()
            }
            landmarker
        } ?: return emptyList()

        val scaled = downscaleIfNeeded(bitmap, maxDim = 640)
        return try {
            val mpImage = BitmapImageBuilder(scaled).build()
            val result: HandLandmarkerResult = synchronized(lock) {
                instance.detect(mpImage)
            }
            parseResult(result, scaled.width, scaled.height, swapHandedness)
        } finally {
            if (scaled !== bitmap) {
                scaled.recycle()
            }
        }
    }

    private fun parseResult(
        result: HandLandmarkerResult,
        frameW: Int,
        frameH: Int,
        swapHandedness: Boolean,
    ): List<DetectedHandObservation> {
        val hands = result.landmarks()
        if (hands.isEmpty()) return emptyList()
        val handednesses = result.handednesses()
        val out = ArrayList<DetectedHandObservation>(hands.size)

        for (idx in hands.indices) {
            val rawList = hands[idx]
            if (rawList.size != 21) continue
            val points = ArrayList<LandmarkPoint>(21)
            var minX = Float.POSITIVE_INFINITY
            var minY = Float.POSITIVE_INFINITY
            var maxX = Float.NEGATIVE_INFINITY
            var maxY = Float.NEGATIVE_INFINITY
            var malformed = false
            for (lm in rawList) {
                val x = lm.x()
                val y = lm.y()
                val z = lm.z()
                if (!x.isFinite() || !y.isFinite() || !z.isFinite()) {
                    malformed = true
                    break
                }
                val px = x.coerceIn(0f, 1f) * frameW
                val py = y.coerceIn(0f, 1f) * frameH
                if (px < minX) minX = px
                if (px > maxX) maxX = px
                if (py < minY) minY = py
                if (py > maxY) maxY = py
                points.add(LandmarkPoint(x, y, z))
            }
            if (malformed) continue

            val side = max(maxX - minX, maxY - minY)
            val tooSmall = side < 40f

            var label: String? = null
            var score = 0f
            if (idx < handednesses.size && handednesses[idx].isNotEmpty()) {
                val cat = handednesses[idx][0]
                score = cat.score()
                val rawLabel = cat.categoryName()
                label = if (!swapHandedness) {
                    rawLabel
                } else {
                    when (rawLabel) {
                        "Left" -> "Right"
                        "Right" -> "Left"
                        else -> rawLabel
                    }
                }
            }

            out.add(
                DetectedHandObservation(
                    landmarks = points,
                    handedness = label,
                    score = score,
                    tooSmall = tooSmall,
                )
            )
        }
        return out
    }

    fun close() {
        synchronized(lock) {
            try {
                landmarker?.close()
            } catch (_: Throwable) {
            } finally {
                landmarker = null
            }
        }
    }

    companion object {
        fun rotateBitmap(source: Bitmap, rotationDegrees: Int): Bitmap {
            val normalized = ((rotationDegrees % 360) + 360) % 360
            if (normalized == 0) return source
            val matrix = Matrix().apply { postRotate(normalized.toFloat()) }
            return Bitmap.createBitmap(source, 0, 0, source.width, source.height, matrix, true)
        }

        internal fun downscaleIfNeeded(bitmap: Bitmap, maxDim: Int): Bitmap {
            val longest = max(bitmap.width, bitmap.height)
            if (longest <= maxDim) return bitmap
            val scale = maxDim.toFloat() / longest.toFloat()
            val w = max(1, (bitmap.width * scale).roundToInt())
            val h = max(1, (bitmap.height * scale).roundToInt())
            return Bitmap.createScaledBitmap(bitmap, w, h, true)
        }
    }
}
