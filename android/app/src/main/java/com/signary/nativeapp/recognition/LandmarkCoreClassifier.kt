package com.signary.nativeapp.recognition

import kotlin.math.abs
import kotlin.math.exp
import kotlin.math.max
import kotlin.math.min
import kotlin.math.round

data class CoreCandidate(
    val gestureId: String,
    val displayName: String,
    val meaning: String,
    val rawScore: Double,
    val probability: Double,
)

data class CoreClassificationOutput(
    val gestureId: String?,
    val gestureSpec: CoreGestureSpec?,
    val confidence: Double,
    val rawScore: Double,
    val margin: Double,
    val rawMargin: Double,
    val rejected: Boolean,
    val rejectionReason: String?,
    val topCandidates: List<CoreCandidate>,
)

/**
 * Bit-for-bit Kotlin port of Python `LandmarkCoreClassifier` (`landmark_classifier.py`)
 * across all 12 static single-hand gestures with sharpened softmax + OOD anchor (0.55).
 */
class LandmarkCoreClassifier(
    private val minConfidence: Double = 0.62,
    private val minMargin: Double = 0.14,
) {
    private fun extMatch(valIn: Double, targetExtended: Boolean): Double {
        return if (targetExtended) {
            max(0.0, min(1.0, (valIn - 0.32) / 0.42))
        } else {
            max(0.0, min(1.0, (0.68 - valIn) / 0.42))
        }
    }

    private fun rangeScore(valIn: Double, low: Double, high: Double): Double {
        if (valIn in low..high) return 1.0
        val span = max(0.15, (high - low) * 0.5)
        return if (valIn < low) {
            max(0.0, 1.0 - (low - valIn) / span)
        } else {
            max(0.0, 1.0 - (valIn - high) / span)
        }
    }

    private fun conjunctive(terms: List<Double>): Double {
        val meanVal = terms.sum() / terms.size.toDouble()
        val minVal = terms.min()
        return 0.55 * meanVal + 0.45 * minVal
    }

    private fun round4(v: Double): Double = round(v * 10_000.0) / 10_000.0

    fun predict(
        features: NormalizedHandFeatures,
        minConfidenceOverride: Double = minConfidence,
        minMarginOverride: Double = minMargin,
    ): CoreClassificationOutput {
        val ext = features.fingerExtension
        val t = ext.getValue(FingerName.THUMB)
        val i = ext.getValue(FingerName.INDEX)
        val m = ext.getValue(FingerName.MIDDLE)
        val r = ext.getValue(FingerName.RING)
        val p = ext.getValue(FingerName.PINKY)

        val rawScores = linkedMapOf<String, Double>()

        val spreadOk = rangeScore(features.fingerSpreadRatio, 0.15, 1.25)
        rawScores["open_palm"] = conjunctive(
            listOf(extMatch(t, true), extMatch(i, true), extMatch(m, true), extMatch(r, true), extMatch(p, true), spreadOk)
        )

        val thumbTucked = rangeScore(t, 0.0, 0.55)
        val thumbNotVertical = if (t < 0.45) 1.0 else rangeScore(abs(features.thumbVerticalScore), 0.0, 0.62)
        rawScores["closed_fist"] = conjunctive(
            listOf(thumbTucked, thumbNotVertical, extMatch(i, false), extMatch(m, false), extMatch(r, false), extMatch(p, false))
        )

        val upScore = max(0.0, min(1.0, (features.thumbVerticalScore - 0.35) / 0.45))
        rawScores["thumbs_up"] = conjunctive(
            listOf(extMatch(t, true), upScore, extMatch(i, false), extMatch(m, false), extMatch(r, false), extMatch(p, false))
        )

        val downScore = max(0.0, min(1.0, (-features.thumbVerticalScore - 0.35) / 0.45))
        rawScores["thumbs_down"] = conjunctive(
            listOf(extMatch(t, true), downScore, extMatch(i, false), extMatch(m, false), extMatch(r, false), extMatch(p, false))
        )

        val pinchOk = max(0.0, min(1.0, (0.46 - features.thumbIndexPinchRatio) / 0.26))
        val indexLooped = rangeScore(i, 0.0, 0.72)
        rawScores["ok_sign"] = conjunctive(
            listOf(pinchOk, indexLooped, extMatch(m, true), extMatch(r, true), extMatch(p, true))
        )

        val vSep = max(0.0, min(1.0, (features.indexMiddleSepRatio - 0.18) / 0.24))
        rawScores["peace_sign"] = conjunctive(
            listOf(extMatch(t, false), extMatch(i, true), extMatch(m, true), extMatch(r, false), extMatch(p, false), vSep)
        )

        rawScores["pointing_index"] = conjunctive(
            listOf(extMatch(t, false), extMatch(i, true), extMatch(m, false), extMatch(r, false), extMatch(p, false))
        )

        rawScores["three_fingers"] = conjunctive(
            listOf(extMatch(t, false), extMatch(i, true), extMatch(m, true), extMatch(r, true), extMatch(p, false))
        )

        val fourThumbTucked = rangeScore(t, 0.0, 0.44)
        rawScores["four_fingers"] = conjunctive(
            listOf(fourThumbTucked, extMatch(i, true), extMatch(m, true), extMatch(r, true), extMatch(p, true))
        )

        rawScores["i_love_you"] = conjunctive(
            listOf(extMatch(t, true), extMatch(i, true), extMatch(m, false), extMatch(r, false), extMatch(p, true))
        )

        rawScores["call_me"] = conjunctive(
            listOf(extMatch(t, true), extMatch(i, false), extMatch(m, false), extMatch(r, false), extMatch(p, true))
        )

        val lOpen = max(0.0, min(1.0, (features.thumbIndexPinchRatio - 0.55) / 0.40))
        rawScores["l_sign"] = conjunctive(
            listOf(extMatch(t, true), extMatch(i, true), lOpen, extMatch(m, false), extMatch(r, false), extMatch(p, false))
        )

        val ordered = rawScores.entries.sortedByDescending { it.value }
        val topId = ordered[0].key
        val topRaw = ordered[0].value
        val secondRaw = ordered[1].value
        val rawMargin = topRaw - secondRaw

        val logits = DoubleArray(ordered.size + 1) { idx ->
            if (idx < ordered.size) ordered[idx].value * 10.0 else 0.55 * 10.0
        }
        val maxLogit = logits.max()
        val exps = DoubleArray(logits.size) { exp(logits[it] - maxLogit) }
        val sumExps = exps.sum()
        val probs = DoubleArray(logits.size) { exps[it] / sumExps }

        val topProb = probs[0]
        val secondProb = probs[1]
        val calibratedMargin = topProb - secondProb

        val candidates = ordered.take(4).mapIndexed { idx, entry ->
            val spec = CoreLandmarkVocabulary.byId.getValue(entry.key)
            CoreCandidate(
                gestureId = entry.key,
                displayName = spec.label,
                meaning = spec.meaning,
                rawScore = round4(entry.value),
                probability = round4(probs[idx]),
            )
        }

        if (topRaw < 0.72 || topProb < minConfidenceOverride) {
            return CoreClassificationOutput(
                gestureId = null,
                gestureSpec = null,
                confidence = round4(min(topRaw, topProb)),
                rawScore = round4(topRaw),
                margin = round4(rawMargin),
                rawMargin = round4(rawMargin),
                rejected = true,
                rejectionReason = "unsupported_or_low_confidence",
                topCandidates = candidates,
            )
        }

        if (rawMargin < 0.08 || calibratedMargin < minMarginOverride) {
            return CoreClassificationOutput(
                gestureId = null,
                gestureSpec = null,
                confidence = round4(topProb),
                rawScore = round4(topRaw),
                margin = round4(calibratedMargin),
                rawMargin = round4(rawMargin),
                rejected = true,
                rejectionReason = "ambiguous_margin",
                topCandidates = candidates,
            )
        }

        return CoreClassificationOutput(
            gestureId = topId,
            gestureSpec = CoreLandmarkVocabulary.byId[topId],
            confidence = round4(topProb),
            rawScore = round4(topRaw),
            margin = round4(calibratedMargin),
            rawMargin = round4(rawMargin),
            rejected = false,
            rejectionReason = null,
            topCandidates = candidates,
        )
    }
}
