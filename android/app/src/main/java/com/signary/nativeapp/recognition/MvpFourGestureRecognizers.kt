package com.signary.nativeapp.recognition

import com.signary.nativeapp.recognition.HandTopology.INDEX_MCP
import com.signary.nativeapp.recognition.HandTopology.INDEX_TIP
import com.signary.nativeapp.recognition.HandTopology.THUMB_MCP
import com.signary.nativeapp.recognition.HandTopology.THUMB_TIP
import com.signary.nativeapp.recognition.HandTopology.WRIST
import kotlin.math.abs
import kotlin.math.acos
import kotlin.math.exp
import kotlin.math.hypot
import kotlin.math.ln
import kotlin.math.max
import kotlin.math.min
import kotlin.math.round
import kotlin.math.sqrt

data class GestureMatchResult(
    val gestureId: MvpGestureId,
    val score: Double,
    val matched: Boolean,
    val rejectionReason: String? = null,
    val diagnostics: Map<String, String> = emptyMap(),
)

private object MvpMath {
    fun rangeScore(valIn: Double, low: Double, high: Double, margin: Double = 0.16): Double {
        if (valIn in low..high) return 1.0
        val denom = max(margin, 1e-4)
        return if (valIn < low) {
            max(0.0, 1.0 - (low - valIn) / denom)
        } else {
            max(0.0, 1.0 - (valIn - high) / denom)
        }
    }

    fun conjunctive(factors: List<Double>): Double {
        if (factors.isEmpty()) return 0.0
        var minVal = Double.POSITIVE_INFINITY
        var logSum = 0.0
        for (f in factors) {
            val clipped = max(0.005, min(1.0, f))
            if (clipped < minVal) minVal = clipped
            logSum += ln(clipped)
        }
        val geom = exp(logSum / factors.size.toDouble())
        return minVal * 0.60 + geom * 0.40
    }

    fun segmentDistanceAndParams(a0: Vec2, a1: Vec2, b0: Vec2, b1: Vec2): Triple<Double, Double, Double> {
        val u = a1 - a0
        val v = b1 - b0
        val w = a0 - b0
        val a = u.dot(u)
        val b = u.dot(v)
        val c = v.dot(v)
        val d = u.dot(w)
        val e = v.dot(w)
        val denom = a * c - b * b

        var sN: Double
        var sD = denom
        var tN: Double
        var tD = denom

        if (denom < 1e-9) {
            sN = 0.0
            sD = 1.0
            tN = e
            tD = c
        } else {
            sN = b * e - c * d
            tN = a * e - b * d
            if (sN < 0.0) {
                sN = 0.0
                tN = e
                tD = c
            } else if (sN > sD) {
                sN = sD
                tN = e + b
                tD = c
            }
        }

        if (tN < 0.0) {
            tN = 0.0
            if (-d < 0.0) {
                sN = 0.0
            } else if (-d > a) {
                sN = sD
            } else {
                sN = -d
                sD = a
            }
        } else if (tN > tD) {
            tN = tD
            if (-d + b < 0.0) {
                sN = 0.0
            } else if (-d + b > a) {
                sN = sD
            } else {
                sN = -d + b
                sD = a
            }
        }

        val sc = if (abs(sN) < 1e-12) 0.0 else sN / max(sD, 1e-12)
        val tc = if (abs(tN) < 1e-12) 0.0 else tN / max(tD, 1e-12)
        val diff = w + u * sc - v * tc
        return Triple(diff.norm(), sc, tc)
    }

    fun triangleArea2d(p1: Vec2, p2: Vec2, p3: Vec2): Double {
        return 0.5 * abs(p1.x * (p2.y - p3.y) + p2.x * (p3.y - p1.y) + p3.x * (p1.y - p2.y))
    }

    fun median(values: List<Double>): Double {
        if (values.isEmpty()) return 0.0
        val sorted = values.sorted()
        val n = sorted.size
        return if (n % 2 == 1) {
            sorted[n / 2]
        } else {
            0.5 * (sorted[n / 2 - 1] + sorted[n / 2])
        }
    }

    fun round4(v: Double): Double = round(v * 10_000.0) / 10_000.0
    fun fmt3(v: Double): String = "%.3f".format(v)
    fun fmt1(v: Double): String = "%.1f".format(v)
}

private data class PairFeatures(
    val fa: NormalizedHandFeatures,
    val fb: NormalizedHandFeatures,
    val pairScale: Double,
)

private fun extractPairFeatures(
    handA: TrackedHand,
    handB: TrackedHand,
    aspectRatio: Double,
): PairFeatures {
    val fa = LandmarkFeatureExtractor.extract(
        handA.landmarks,
        handedness = handA.handedness ?: "Left",
        aspectRatio = aspectRatio,
    )
    val fb = LandmarkFeatureExtractor.extract(
        handB.landmarks,
        handedness = handB.handedness ?: "Right",
        aspectRatio = aspectRatio,
    )
    val pairScale = max(0.04, 0.5 * (handA.palmSize + handB.palmSize))
    return PairFeatures(fa, fb, pairScale)
}

class G01ClappingRecognizer(
    private val minSequenceFrames: Int = 6,
    private val minTwoHandFraction: Double = 0.50,
    private val contactThreshold: Double = 1.32,
    private val minAmplitude: Double = 0.40,
    private val minOpenPosture: Double = 0.52,
) {
    fun scoreSequence(frames: List<TrackedTwoHandFrame>): GestureMatchResult {
        if (frames.size < minSequenceFrames) {
            return GestureMatchResult(
                gestureId = MvpGestureId.G01,
                score = 0.0,
                matched = false,
                rejectionReason = "clapping_requires_temporal_sequence",
                diagnostics = mapOf("frameCount" to "${frames.size}", "minRequired" to "$minSequenceFrames"),
            )
        }

        val validFrames = frames.filter { it.validTwoHands && it.trackedHands.size == 2 }
        val twoHandFraction = validFrames.size.toDouble() / max(1, frames.size).toDouble()
        if (validFrames.size < minSequenceFrames || twoHandFraction < minTwoHandFraction) {
            return GestureMatchResult(
                gestureId = MvpGestureId.G01,
                score = 0.0,
                matched = false,
                rejectionReason = "incomplete_two_hand_sequence",
                diagnostics = mapOf(
                    "validTwoHandFrames" to "${validFrames.size}",
                    "twoHandFraction" to MvpMath.fmt3(twoHandFraction),
                ),
            )
        }

        val durationMs = validFrames.last().timestampMs - validFrames.first().timestampMs
        if (durationMs < 250.0) {
            return GestureMatchResult(
                gestureId = MvpGestureId.G01,
                score = 0.0,
                matched = false,
                rejectionReason = "insufficient_clapping_duration",
                diagnostics = mapOf("durationMs" to MvpMath.fmt1(durationMs)),
            )
        }

        val perFrameDist = mutableMapOf<Int, Double>()
        val openScores = mutableListOf<Double>()
        var hasVerticalThumbFlag = false

        for ((idx, f) in frames.withIndex()) {
            if (!(f.validTwoHands && f.trackedHands.size == 2)) continue
            val ha = f.trackedHands[0]
            val hb = f.trackedHands[1]
            val pair = try {
                extractPairFeatures(ha, hb, f.aspectRatio)
            } catch (_: LandmarkValidationException) {
                continue
            }
            val palmDist = hypot(ha.palmCenter.first - hb.palmCenter.first, ha.palmCenter.second - hb.palmCenter.second)
            perFrameDist[idx] = palmDist / pair.pairScale
            val openA = 0.25 * (
                pair.fa.fingerExtension.getValue(FingerName.INDEX) +
                    pair.fa.fingerExtension.getValue(FingerName.MIDDLE) +
                    pair.fa.fingerExtension.getValue(FingerName.RING) +
                    pair.fa.fingerExtension.getValue(FingerName.PINKY)
                )
            val openB = 0.25 * (
                pair.fb.fingerExtension.getValue(FingerName.INDEX) +
                    pair.fb.fingerExtension.getValue(FingerName.MIDDLE) +
                    pair.fb.fingerExtension.getValue(FingerName.RING) +
                    pair.fb.fingerExtension.getValue(FingerName.PINKY)
                )
            openScores.add(min(openA, openB))
            val tUp = max(abs(pair.fa.thumbVerticalScore), abs(pair.fb.thumbVerticalScore))
            if (openA < 0.40 && openB < 0.40 && tUp > 0.65) {
                hasVerticalThumbFlag = true
            }
        }

        val dists = mutableListOf<Double>()
        val validIndices = perFrameDist.keys.sorted()
        for ((idx, f) in frames.withIndex()) {
            val d = perFrameDist[idx]
            if (d != null) {
                dists.add(d)
            } else if (f.trackedHands.size == 1 && !f.trackedHands[0].tooSmall && validIndices.isNotEmpty()) {
                val prevIdx = validIndices.lastOrNull { it < idx }
                val nextIdx = validIndices.firstOrNull { it > idx }
                if (
                    prevIdx != null &&
                    nextIdx != null &&
                    (idx - prevIdx) <= 3 &&
                    (nextIdx - idx) <= 3 &&
                    (nextIdx - prevIdx) <= 4 &&
                    perFrameDist.getValue(prevIdx) <= 1.85 &&
                    perFrameDist.getValue(nextIdx) <= 1.85
                ) {
                    dists.add(0.50)
                }
            }
        }

        if (dists.size < minSequenceFrames || hasVerticalThumbFlag) {
            return GestureMatchResult(
                gestureId = MvpGestureId.G01,
                score = 0.0,
                matched = false,
                rejectionReason = "invalid_clapping_hand_posture",
                diagnostics = mapOf("validDistanceSamples" to "${dists.size}"),
            )
        }

        val dMin = dists.min()
        val dMax = dists.max()
        val amp = dMax - dMin
        val medianOpen = MvpMath.median(openScores)

        if (medianOpen < minOpenPosture) {
            return GestureMatchResult(
                gestureId = MvpGestureId.G01,
                score = 0.08,
                matched = false,
                rejectionReason = "clapping_requires_open_palms",
                diagnostics = mapOf("medianOpenScore" to MvpMath.fmt3(medianOpen)),
            )
        }
        if (dMin > contactThreshold) {
            return GestureMatchResult(
                gestureId = MvpGestureId.G01,
                score = 0.10,
                matched = false,
                rejectionReason = "hands_never_approached_clap_proximity",
                diagnostics = mapOf("minNormalizedPalmDist" to MvpMath.fmt3(dMin)),
            )
        }
        if (amp < minAmplitude) {
            return GestureMatchResult(
                gestureId = MvpGestureId.G01,
                score = 0.12,
                matched = false,
                rejectionReason = "insufficient_clapping_oscillation",
                diagnostics = mapOf(
                    "amplitude" to MvpMath.fmt3(amp),
                    "minNormalizedPalmDist" to MvpMath.fmt3(dMin),
                ),
            )
        }

        val hyst = max(0.24, amp * 0.35)
        var direction = 0
        var anchor = dists[0]
        val extrema = mutableListOf<Pair<String, Double>>()
        for (valCur in dists.subList(1, dists.size)) {
            when (direction) {
                0 -> {
                    if (valCur - anchor >= hyst) {
                        extrema.add("trough" to anchor)
                        direction = 1
                        anchor = valCur
                    } else if (anchor - valCur >= hyst) {
                        extrema.add("peak" to anchor)
                        direction = -1
                        anchor = valCur
                    }
                }
                1 -> {
                    if (valCur > anchor) {
                        anchor = valCur
                    } else if (anchor - valCur >= hyst) {
                        extrema.add("peak" to anchor)
                        direction = -1
                        anchor = valCur
                    }
                }
                else -> {
                    if (valCur < anchor) {
                        anchor = valCur
                    } else if (valCur - anchor >= hyst) {
                        extrema.add("trough" to anchor)
                        direction = 1
                        anchor = valCur
                    }
                }
            }
        }
        if (direction == -1 && anchor <= contactThreshold) {
            extrema.add("trough" to anchor)
        } else if (direction == 1 && anchor >= dMin + hyst) {
            extrema.add("peak" to anchor)
        }

        val troughCount = extrema.count { it.first == "trough" && it.second <= contactThreshold + 0.15 }
        val peakCount = extrema.count { it.first == "peak" }
        val transitions = max(0, extrema.size - 1)

        if (transitions < 2 || troughCount < 1 || (troughCount + peakCount) < 3) {
            return GestureMatchResult(
                gestureId = MvpGestureId.G01,
                score = 0.22,
                matched = false,
                rejectionReason = "requires_repeated_clap_cycles",
                diagnostics = mapOf(
                    "troughs" to "$troughCount",
                    "peaks" to "$peakCount",
                    "transitions" to "$transitions",
                    "amplitude" to MvpMath.fmt3(amp),
                ),
            )
        }

        val proximityScore = MvpMath.rangeScore(dMin, 0.0, contactThreshold, margin = 0.45)
        val ampScore = max(0.0, min(1.0, (amp - 0.32) / 0.55))
        val cycleScore = max(0.0, min(1.0, (transitions - 1) / 1.5))
        val openScore = max(0.0, min(1.0, (medianOpen - 0.45) / 0.35))
        val finalScore = MvpMath.conjunctive(listOf(proximityScore, ampScore, cycleScore, openScore))

        return GestureMatchResult(
            gestureId = MvpGestureId.G01,
            score = MvpMath.round4(finalScore),
            matched = finalScore >= 0.65,
            rejectionReason = if (finalScore >= 0.65) null else "weak_clapping_pattern",
            diagnostics = mapOf(
                "minNormalizedPalmDist" to MvpMath.fmt3(dMin),
                "maxNormalizedPalmDist" to MvpMath.fmt3(dMax),
                "amplitude" to MvpMath.fmt3(amp),
                "troughs" to "$troughCount",
                "peaks" to "$peakCount",
                "transitions" to "$transitions",
                "medianOpenScore" to MvpMath.fmt3(medianOpen),
            ),
        )
    }
}

class G02GoodLuckRecognizer {
    fun scorePair(handA: TrackedHand, handB: TrackedHand, aspectRatio: Double = 1.0): GestureMatchResult {
        val pair = try {
            extractPairFeatures(handA, handB, aspectRatio)
        } catch (exc: LandmarkValidationException) {
            return GestureMatchResult(MvpGestureId.G02, 0.0, false, exc.message ?: "invalid_landmarks")
        }
        val fa = pair.fa
        val fb = pair.fb
        val pairScale = pair.pairScale

        val idxA = MvpMath.rangeScore(fa.fingerExtension.getValue(FingerName.INDEX), 0.56, 1.0, margin = 0.22)
        val idxB = MvpMath.rangeScore(fb.fingerExtension.getValue(FingerName.INDEX), 0.56, 1.0, margin = 0.22)
        val strA = MvpMath.rangeScore(fa.fingerStraightness.getValue(FingerName.INDEX), 0.40, 1.0, margin = 0.35)
        val strB = MvpMath.rangeScore(fb.fingerStraightness.getValue(FingerName.INDEX), 0.40, 1.0, margin = 0.35)

        val curledA = max(
            fa.fingerExtension.getValue(FingerName.MIDDLE),
            max(fa.fingerExtension.getValue(FingerName.RING), fa.fingerExtension.getValue(FingerName.PINKY)),
        )
        val curledB = max(
            fb.fingerExtension.getValue(FingerName.MIDDLE),
            max(fb.fingerExtension.getValue(FingerName.RING), fb.fingerExtension.getValue(FingerName.PINKY)),
        )
        val curlScoreA = MvpMath.rangeScore(curledA, 0.0, 0.48, margin = 0.18)
        val curlScoreB = MvpMath.rangeScore(curledB, 0.0, 0.48, margin = 0.18)

        val a0 = LandmarkFeatureExtractor.isoPoint(handA.landmarks, INDEX_MCP, aspectRatio)
        val a1 = LandmarkFeatureExtractor.isoPoint(handA.landmarks, INDEX_TIP, aspectRatio)
        val b0 = LandmarkFeatureExtractor.isoPoint(handB.landmarks, INDEX_MCP, aspectRatio)
        val b1 = LandmarkFeatureExtractor.isoPoint(handB.landmarks, INDEX_TIP, aspectRatio)
        val va = a1 - a0
        val vb = b1 - b0
        val na = va.norm()
        val nb = vb.norm()
        if (na < 1e-4 || nb < 1e-4) {
            return GestureMatchResult(MvpGestureId.G02, 0.0, false, "degenerate_index_vector")
        }

        val (segDist, uParam, vParam) = MvpMath.segmentDistanceAndParams(a0, a1, b0, b1)
        val normSegDist = segDist / pairScale
        val cosTheta = max(-1.0, min(1.0, va.dot(vb) / (na * nb)))
        val angleDeg = Math.toDegrees(acos(cosTheta))

        val palmDist = hypot(handA.palmCenter.first - handB.palmCenter.first, handA.palmCenter.second - handB.palmCenter.second) / pairScale

        val crossProx = MvpMath.rangeScore(normSegDist, 0.0, 0.28, margin = 0.22)
        val shaftU = MvpMath.rangeScore(uParam, 0.22, 0.89, margin = 0.11)
        val shaftV = MvpMath.rangeScore(vParam, 0.22, 0.89, margin = 0.11)
        val angleScore = MvpMath.rangeScore(angleDeg, 24.0, 152.0, margin = 16.0)
        val palmSep = MvpMath.rangeScore(palmDist, 0.65, 4.5, margin = 0.25)

        val finalScore = MvpMath.conjunctive(
            listOf(idxA, idxB, strA, strB, curlScoreA, curlScoreB, crossProx, shaftU, shaftV, angleScore, palmSep)
        )

        val reason: String? = if (finalScore < 0.65) {
            when {
                curledA > 0.55 || curledB > 0.55 -> "non_index_fingers_not_curled"
                normSegDist > 0.36 || (uParam > 0.92 && vParam > 0.92) -> "index_fingers_not_crossed"
                angleDeg < 22.0 || angleDeg > 158.0 -> "index_crossing_angle_invalid"
                palmDist < 0.60 -> "hands_too_overlapping"
                else -> "good_luck_geometry_incomplete"
            }
        } else {
            null
        }

        return GestureMatchResult(
            gestureId = MvpGestureId.G02,
            score = MvpMath.round4(finalScore),
            matched = finalScore >= 0.65,
            rejectionReason = reason,
            diagnostics = mapOf(
                "normSegDist" to MvpMath.fmt3(normSegDist),
                "uParam" to MvpMath.fmt3(uParam),
                "vParam" to MvpMath.fmt3(vParam),
                "crossingAngleDeg" to MvpMath.fmt1(angleDeg),
                "normPalmDist" to MvpMath.fmt3(palmDist),
                "maxCurledScore" to MvpMath.fmt3(max(curledA, curledB)),
            ),
        )
    }
}

class G03GoodRecognizer {
    fun scorePair(handA: TrackedHand, handB: TrackedHand, aspectRatio: Double = 1.0): GestureMatchResult {
        val pair = try {
            extractPairFeatures(handA, handB, aspectRatio)
        } catch (exc: LandmarkValidationException) {
            return GestureMatchResult(MvpGestureId.G03, 0.0, false, exc.message ?: "invalid_landmarks")
        }
        val fa = pair.fa
        val fb = pair.fb
        val pairScale = pair.pairScale

        fun thumbsUpHand(f: NormalizedHandFeatures): Pair<Double, Double> {
            val tExt = MvpMath.rangeScore(f.fingerExtension.getValue(FingerName.THUMB), 0.56, 1.0, margin = 0.22)
            val upPol = max(0.0, min(1.0, (f.thumbVerticalScore - 0.32) / 0.44))
            val otherMax = maxOf(
                f.fingerExtension.getValue(FingerName.INDEX),
                f.fingerExtension.getValue(FingerName.MIDDLE),
                f.fingerExtension.getValue(FingerName.RING),
                f.fingerExtension.getValue(FingerName.PINKY),
            )
            val curled = MvpMath.rangeScore(otherMax, 0.0, 0.45, margin = 0.18)
            return MvpMath.conjunctive(listOf(tExt, upPol, curled)) to otherMax
        }

        val (sa, otherA) = thumbsUpHand(fa)
        val (sb, otherB) = thumbsUpHand(fb)

        val palmDist = hypot(handA.palmCenter.first - handB.palmCenter.first, handA.palmCenter.second - handB.palmCenter.second) / pairScale
        val sepScore = MvpMath.rangeScore(palmDist, 0.72, 6.0, margin = 0.28)
        val minDet = MvpMath.rangeScore(min(handA.score, handB.score).toDouble(), 0.50, 1.0, margin = 0.20)

        val finalScore = MvpMath.conjunctive(listOf(sa, sb, sepScore, minDet))
        val reason: String? = if (finalScore < 0.65) {
            when {
                fa.thumbVerticalScore < 0.40 || fb.thumbVerticalScore < 0.40 -> "thumbs_not_pointing_upward"
                max(otherA, otherB) > 0.50 -> "fingers_not_flexed"
                palmDist < 0.68 -> "hands_not_distinct"
                else -> "both_hands_thumbs_up_required"
            }
        } else {
            null
        }

        return GestureMatchResult(
            gestureId = MvpGestureId.G03,
            score = MvpMath.round4(finalScore),
            matched = finalScore >= 0.65,
            rejectionReason = reason,
            diagnostics = mapOf(
                "handAScore" to MvpMath.fmt3(sa),
                "handBScore" to MvpMath.fmt3(sb),
                "thumbVerticalMin" to MvpMath.fmt3(min(fa.thumbVerticalScore, fb.thumbVerticalScore)),
                "normPalmDist" to MvpMath.fmt3(palmDist),
            ),
        )
    }
}

class G04TriangleRecognizer {
    fun scorePair(handA: TrackedHand, handB: TrackedHand, aspectRatio: Double = 1.0): GestureMatchResult {
        val pair = try {
            extractPairFeatures(handA, handB, aspectRatio)
        } catch (exc: LandmarkValidationException) {
            return GestureMatchResult(MvpGestureId.G04, 0.0, false, exc.message ?: "invalid_landmarks")
        }
        val fa = pair.fa
        val fb = pair.fb
        val pairScale = pair.pairScale

        fun openTriangleHand(f: NormalizedHandFeatures): Double {
            val idx = MvpMath.rangeScore(f.fingerExtension.getValue(FingerName.INDEX), 0.56, 1.0, margin = 0.22)
            val mid = MvpMath.rangeScore(f.fingerExtension.getValue(FingerName.MIDDLE), 0.52, 1.0, margin = 0.22)
            val ring = MvpMath.rangeScore(f.fingerExtension.getValue(FingerName.RING), 0.48, 1.0, margin = 0.24)
            val thumb = MvpMath.rangeScore(f.fingerExtension.getValue(FingerName.THUMB), 0.42, 1.0, margin = 0.24)
            return MvpMath.conjunctive(listOf(idx, mid, ring, thumb))
        }

        val sideA = openTriangleHand(fa)
        val sideB = openTriangleHand(fb)

        val idxA = LandmarkFeatureExtractor.isoPoint(handA.landmarks, INDEX_TIP, aspectRatio)
        val idxB = LandmarkFeatureExtractor.isoPoint(handB.landmarks, INDEX_TIP, aspectRatio)
        val thumbA = LandmarkFeatureExtractor.isoPoint(handA.landmarks, THUMB_TIP, aspectRatio)
        val thumbB = LandmarkFeatureExtractor.isoPoint(handB.landmarks, THUMB_TIP, aspectRatio)
        val wristA = LandmarkFeatureExtractor.isoPoint(handA.landmarks, WRIST, aspectRatio)
        val wristB = LandmarkFeatureExtractor.isoPoint(handB.landmarks, WRIST, aspectRatio)
        val tcmcA = LandmarkFeatureExtractor.isoPoint(handA.landmarks, THUMB_MCP, aspectRatio)
        val tcmcB = LandmarkFeatureExtractor.isoPoint(handB.landmarks, THUMB_MCP, aspectRatio)

        val apex = (idxA + idxB) * 0.5
        val thumbMid = (thumbA + thumbB) * 0.5

        val apexGap = (idxA - idxB).norm() / pairScale
        val thumbGap = (thumbA - thumbB).norm() / pairScale
        val wristSpan = (wristA - wristB).norm() / pairScale
        val verticalHeight = (thumbMid.y - apex.y) / pairScale
        val baseVec = wristB - wristA
        val baseLen = baseVec.norm()
        val effectiveHeight = if (baseLen > 1e-4 && verticalHeight > 0.20) {
            val baseUnit = Vec2(baseVec.x / baseLen, baseVec.y / baseLen)
            val rel = apex - wristA
            val perpHeight = abs(rel.x * baseUnit.y - rel.y * baseUnit.x) / pairScale
            max(verticalHeight, 0.85 * perpHeight)
        } else {
            verticalHeight
        }

        val va = wristA - apex
        val vb = wristB - apex
        val na = va.norm()
        val nb = vb.norm()
        if (na < 1e-4 || nb < 1e-4) {
            return GestureMatchResult(MvpGestureId.G04, 0.0, false, "degenerate_triangle_sides")
        }

        val cosAp = max(-1.0, min(1.0, va.dot(vb) / (na * nb)))
        val apexAngleDeg = Math.toDegrees(acos(cosAp))
        val areaNorm = MvpMath.triangleArea2d(apex, tcmcA, tcmcB) / (pairScale * pairScale)

        val apexClose = MvpMath.rangeScore(apexGap, 0.0, 0.62, margin = 0.28)
        val thumbBaseClose = MvpMath.rangeScore(thumbGap, 0.0, 0.72, margin = 0.35)
        val upright = MvpMath.rangeScore(effectiveHeight, 0.42, 5.0, margin = 0.30)
        val wideBase = MvpMath.rangeScore(wristSpan, 1.05, 5.5, margin = 0.35)
        val convergeRatio = wristSpan / max(0.22, apexGap)
        val taperOk = MvpMath.rangeScore(convergeRatio, 1.75, 25.0, margin = 0.55)
        val angleOk = MvpMath.rangeScore(apexAngleDeg, 24.0, 125.0, margin = 16.0)
        val areaOk = MvpMath.rangeScore(areaNorm, 0.35, 8.0, margin = 0.22)

        val finalScore = MvpMath.conjunctive(
            listOf(sideA, sideB, apexClose, thumbBaseClose, upright, wideBase, taperOk, angleOk, areaOk)
        )

        val reason: String? = if (finalScore < 0.65) {
            when {
                min(sideA, sideB) < 0.50 -> "triangle_requires_open_hands"
                apexGap > 0.70 || thumbGap > 0.85 -> "triangle_apex_or_base_open"
                verticalHeight < 0.38 || wristSpan < 1.0 || apexAngleDeg < 20.0 -> "hands_not_forming_triangle"
                else -> "triangle_geometry_incomplete"
            }
        } else {
            null
        }

        return GestureMatchResult(
            gestureId = MvpGestureId.G04,
            score = MvpMath.round4(finalScore),
            matched = finalScore >= 0.65,
            rejectionReason = reason,
            diagnostics = mapOf(
                "apexGap" to MvpMath.fmt3(apexGap),
                "thumbGap" to MvpMath.fmt3(thumbGap),
                "wristSpan" to MvpMath.fmt3(wristSpan),
                "verticalHeight" to MvpMath.fmt3(verticalHeight),
                "apexAngleDeg" to MvpMath.fmt1(apexAngleDeg),
                "enclosedArea" to MvpMath.fmt3(areaNorm),
            ),
        )
    }

    fun scoreSequence(frames: List<TrackedTwoHandFrame>): GestureMatchResult {
        val tail4 = if (frames.size > 4) frames.subList(frames.size - 4, frames.size) else frames
        val recentValid = tail4.filter { it.validTwoHands && it.trackedHands.size == 2 }
        if (recentValid.isEmpty()) {
            return GestureMatchResult(MvpGestureId.G04, 0.0, false, "single_hand_or_no_hand")
        }
        val latest = recentValid.last()
        val latestRes = scorePair(latest.trackedHands[0], latest.trackedHands[1], latest.aspectRatio)
        if (recentValid.size == 1) return latestRes

        val last3 = if (recentValid.size > 3) recentValid.subList(recentValid.size - 3, recentValid.size) else recentValid
        val scores = mutableListOf<Double>()
        val apexPoints = mutableListOf<Vec2>()
        for (f in last3) {
            val ha = f.trackedHands[0]
            val hb = f.trackedHands[1]
            scores.add(scorePair(ha, hb, f.aspectRatio).score)
            val apexA = LandmarkFeatureExtractor.isoPoint(ha.landmarks, INDEX_TIP, f.aspectRatio)
            val apexB = LandmarkFeatureExtractor.isoPoint(hb.landmarks, INDEX_TIP, f.aspectRatio)
            apexPoints.add((apexA + apexB) * 0.5)
        }

        val n = apexPoints.size.toDouble()
        val meanX = apexPoints.sumOf { it.x } / n
        val meanY = apexPoints.sumOf { it.y } / n
        val stdX = sqrt(apexPoints.sumOf { (it.x - meanX) * (it.x - meanX) } / n)
        val stdY = sqrt(apexPoints.sumOf { (it.y - meanY) * (it.y - meanY) } / n)
        val apexJitter = 0.5 * (stdX + stdY)
        val consistencyScore = MvpMath.rangeScore(apexJitter, 0.0, 0.075, margin = 0.05)
        val meanRecent = scores.sum() / scores.size.toDouble()
        val combined = MvpMath.conjunctive(listOf(latestRes.score, meanRecent, consistencyScore))
        val passed = combined >= 0.65 && scores.min() >= 0.50

        return GestureMatchResult(
            gestureId = MvpGestureId.G04,
            score = MvpMath.round4(combined),
            matched = passed,
            rejectionReason = if (passed) null else (latestRes.rejectionReason ?: "triangle_geometry_incomplete"),
            diagnostics = latestRes.diagnostics + mapOf(
                "apexJitter" to "%.4f".format(apexJitter),
            ),
        )
    }
}

class MvpFourGestureEngine(
    private val minConfidence: Double = 0.62,
    private val minMargin: Double = 0.14,
) {
    private val g01 = G01ClappingRecognizer()
    private val g02 = G02GoodLuckRecognizer()
    private val g03 = G03GoodRecognizer()
    private val g04 = G04TriangleRecognizer()

    fun evaluateTrackedFrames(
        frames: List<TrackedTwoHandFrame>,
        confidenceThreshold: Double = minConfidence,
        marginThreshold: Double = minMargin,
        inferenceTimeMs: Long = 0L,
    ): RecognitionDecision {
        if (frames.isEmpty()) {
            return RecognitionDecision(
                contractStatus = ContractStatus.NO_HAND,
                uiPhase = RecognitionUiPhase.NO_HAND,
                handCount = 0,
                predictedGesture = null,
                confidence = 0f,
                rawScore = 0f,
                margin = 0f,
                rejectionReason = "no_hand_detected",
                alternatives = emptyList(),
                inferenceTimeMs = inferenceTimeMs,
            )
        }

        val latest = frames.last()
        if (latest.rawHandCount == 0) {
            return RecognitionDecision(
                contractStatus = ContractStatus.NO_HAND,
                uiPhase = RecognitionUiPhase.NO_HAND,
                handCount = 0,
                predictedGesture = null,
                confidence = 0f,
                rawScore = 0f,
                margin = 0f,
                rejectionReason = "no_hand_detected",
                alternatives = emptyList(),
                inferenceTimeMs = inferenceTimeMs,
            )
        }

        val g01Res = g01.scoreSequence(frames)

        if (!latest.validTwoHands || latest.trackedHands.size < 2) {
            if (frames.size >= 6 && g01Res.matched && latest.rejectionReason != "hand_too_small") {
                val spec = MvpFourVocabulary.byId.getValue(MvpGestureId.G01)
                val rounded = MvpMath.round4(g01Res.score).toFloat()
                return RecognitionDecision(
                    contractStatus = ContractStatus.RECOGNIZED,
                    uiPhase = RecognitionUiPhase.RECOGNIZED,
                    handCount = latest.rawHandCount,
                    predictedGesture = spec,
                    confidence = rounded,
                    rawScore = rounded,
                    margin = rounded,
                    rejectionReason = null,
                    alternatives = listOf(
                        AlternativeCandidate(MvpGestureId.G01, spec.label, spec.spokenPhrase, rounded)
                    ),
                    trackedHands = latest.trackedHands,
                    inferenceTimeMs = inferenceTimeMs,
                    diagnostics = g01Res.diagnostics,
                )
            }

            val phase = when {
                latest.rawHandCount == 1 -> RecognitionUiPhase.ONE_HAND
                else -> RecognitionUiPhase.REJECTED
            }
            val contractSt =
                if (latest.rejectionReason == "hand_too_small") ContractStatus.UNKNOWN else ContractStatus.UNCERTAIN

            return RecognitionDecision(
                contractStatus = contractSt,
                uiPhase = phase,
                handCount = latest.rawHandCount,
                predictedGesture = null,
                confidence = 0f,
                rawScore = 0f,
                margin = 0f,
                rejectionReason = latest.rejectionReason ?: "incomplete_two_hand_observation",
                alternatives = emptyList(),
                trackedHands = latest.trackedHands,
                inferenceTimeMs = inferenceTimeMs,
            )
        }

        val ha = latest.trackedHands[0]
        val hb = latest.trackedHands[1]
        val g02Res = g02.scorePair(ha, hb, latest.aspectRatio)
        val g03Res = g03.scorePair(ha, hb, latest.aspectRatio)
        val g04Res = if (frames.size > 1) g04.scoreSequence(frames) else g04.scorePair(ha, hb, latest.aspectRatio)

        val ordered = listOf(
            MvpGestureId.G01 to g01Res,
            MvpGestureId.G02 to g02Res,
            MvpGestureId.G03 to g03Res,
            MvpGestureId.G04 to g04Res,
        ).sortedByDescending { it.second.score }

        val (topId, topRes) = ordered[0]
        val secondScore = ordered[1].second.score

        val logits = DoubleArray(ordered.size + 1) { idx ->
            if (idx < ordered.size) ordered[idx].second.score * 9.0 else 0.60 * 9.0
        }
        val maxLogit = logits.max()
        val exps = DoubleArray(logits.size) { exp(logits[it] - maxLogit) }
        val sumExps = exps.sum()
        val probs = DoubleArray(logits.size) { exps[it] / sumExps }

        val topProb = probs[0]
        val secondProb = probs[1]
        val probMargin = topProb - secondProb
        val rawMargin = topRes.score - secondScore

        val alternatives = ordered.mapIndexed { idx, (gid, _) ->
            val spec = MvpFourVocabulary.byId.getValue(gid)
            AlternativeCandidate(
                gestureId = gid,
                label = spec.label,
                display = spec.spokenPhrase,
                score = MvpMath.round4(probs[idx]).toFloat(),
            )
        }

        if (!topRes.matched || topRes.score < 0.65 || topProb < confidenceThreshold) {
            val effScore = MvpMath.round4(min(topRes.score, topProb)).toFloat()
            val contractSt = if (effScore < 0.35f) ContractStatus.UNKNOWN else ContractStatus.UNCERTAIN
            val rejReason = topRes.rejectionReason ?: "unsupported_or_low_confidence"
            val isEvaluating = rejReason in setOf(
                "clapping_requires_temporal_sequence",
                "incomplete_two_hand_sequence",
                "insufficient_clapping_duration",
                "insufficient_clapping_oscillation",
            ) && effScore > 0.01f
            val uiPhase = when {
                isEvaluating -> RecognitionUiPhase.TWO_HANDS_EVALUATING
                else -> RecognitionUiPhase.REJECTED
            }
            return RecognitionDecision(
                contractStatus = contractSt,
                uiPhase = uiPhase,
                handCount = latest.rawHandCount,
                predictedGesture = null,
                confidence = effScore,
                rawScore = MvpMath.round4(topRes.score).toFloat(),
                margin = MvpMath.round4(rawMargin).toFloat(),
                rejectionReason = rejReason,
                alternatives = alternatives,
                trackedHands = latest.trackedHands,
                inferenceTimeMs = inferenceTimeMs,
                diagnostics = topRes.diagnostics,
            )
        }

        if (rawMargin < 0.08 || probMargin < marginThreshold) {
            return RecognitionDecision(
                contractStatus = ContractStatus.UNCERTAIN,
                uiPhase = RecognitionUiPhase.AMBIGUOUS,
                handCount = latest.rawHandCount,
                predictedGesture = null,
                confidence = MvpMath.round4(topProb).toFloat(),
                rawScore = MvpMath.round4(topRes.score).toFloat(),
                margin = MvpMath.round4(probMargin).toFloat(),
                rejectionReason = "ambiguous_margin",
                alternatives = alternatives,
                trackedHands = latest.trackedHands,
                inferenceTimeMs = inferenceTimeMs,
                diagnostics = topRes.diagnostics,
            )
        }

        val spec = MvpFourVocabulary.byId.getValue(topId)
        return RecognitionDecision(
            contractStatus = ContractStatus.RECOGNIZED,
            uiPhase = RecognitionUiPhase.RECOGNIZED,
            handCount = latest.rawHandCount,
            predictedGesture = spec,
            confidence = MvpMath.round4(topProb).toFloat(),
            rawScore = MvpMath.round4(topRes.score).toFloat(),
            margin = MvpMath.round4(probMargin).toFloat(),
            rejectionReason = null,
            alternatives = alternatives,
            trackedHands = latest.trackedHands,
            inferenceTimeMs = inferenceTimeMs,
            diagnostics = topRes.diagnostics,
        )
    }
}
