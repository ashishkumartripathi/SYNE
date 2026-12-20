package com.signary.nativeapp.recognition

import com.signary.nativeapp.recognition.HandTopology.INDEX_MCP
import com.signary.nativeapp.recognition.HandTopology.MIDDLE_MCP
import com.signary.nativeapp.recognition.HandTopology.PINKY_MCP
import com.signary.nativeapp.recognition.HandTopology.RING_MCP
import com.signary.nativeapp.recognition.HandTopology.WRIST
import kotlin.math.hypot
import kotlin.math.max
import kotlin.math.sqrt

class TemporalSequenceException(message: String) : IllegalArgumentException(message)

data class TrackedHand(
    val trackId: String,
    val handedness: String?,
    val score: Float,
    val tooSmall: Boolean,
    val landmarks: List<LandmarkPoint>,
    val palmCenter: Pair<Double, Double>,
    val palmSize: Double,
)

data class TrackedTwoHandFrame(
    val timestampMs: Double,
    val aspectRatio: Double,
    val mirrored: Boolean,
    val rawHandCount: Int,
    val validTwoHands: Boolean,
    val rejectionReason: String?,
    val trackedHands: List<TrackedHand>,
)

object TwoHandGeometry {
    private val palmIndices = intArrayOf(WRIST, INDEX_MCP, MIDDLE_MCP, RING_MCP, PINKY_MCP)

    fun normalizeHandedness(label: String?, mirrored: Boolean = false): String? {
        if (label != "Left" && label != "Right") return null
        if (!mirrored) return label
        return if (label == "Left") "Right" else "Left"
    }

    fun extractPalmCenter(landmarks: List<LandmarkPoint>, aspectRatio: Double = 1.0): Pair<Double, Double> {
        var sumX = 0.0
        var sumY = 0.0
        for (i in palmIndices) {
            sumX += landmarks[i].x
            sumY += landmarks[i].y
        }
        val n = palmIndices.size.toDouble()
        return ((sumX / n) * aspectRatio) to (sumY / n)
    }

    fun estimatePalmSize(landmarks: List<LandmarkPoint>, aspectRatio: Double = 1.0): Double {
        val w = landmarks[WRIST]
        val m = landmarks[MIDDLE_MCP]
        val idx = landmarks[INDEX_MCP]
        val pky = landmarks[PINKY_MCP]
        val wristMid = hypot((m.x - w.x) * aspectRatio, (m.y - w.y).toDouble())
        val knuckleSpan = hypot((pky.x - idx.x) * aspectRatio, (pky.y - idx.y).toDouble())
        return max(0.035, 0.5 * (wristMid + knuckleSpan))
    }

    private fun meanLandmarkDistance(
        a: List<LandmarkPoint>,
        b: List<LandmarkPoint>,
        aspectRatio: Double,
    ): Double {
        var sum = 0.0
        for (i in 0 until 21) {
            val dx = (a[i].x - b[i].x) * aspectRatio
            val dy = (a[i].y - b[i].y).toDouble()
            sum += sqrt(dx * dx + dy * dy)
        }
        return sum / 21.0
    }

    fun deduplicateHands(
        hands: List<DetectedHandObservation>,
        aspectRatio: Double = 1.0,
    ): List<DetectedHandObservation> {
        val ordered = hands.sortedByDescending { it.score }
        val kept = mutableListOf<DetectedHandObservation>()
        for (candidate in ordered) {
            if (candidate.landmarks.size != 21) continue
            if (candidate.landmarks.any { !it.x.isFinite() || !it.y.isFinite() || !it.z.isFinite() }) {
                continue
            }
            var duplicate = false
            for (existing in kept) {
                val meanD = meanLandmarkDistance(candidate.landmarks, existing.landmarks, aspectRatio)
                val cPalm = extractPalmCenter(candidate.landmarks, aspectRatio)
                val ePalm = extractPalmCenter(existing.landmarks, aspectRatio)
                val palmD = hypot(cPalm.first - ePalm.first, cPalm.second - ePalm.second)
                val scale = max(0.04, estimatePalmSize(existing.landmarks, aspectRatio))
                if (meanD < 0.35 * scale && palmD < 0.38 * scale) {
                    duplicate = true
                    break
                }
            }
            if (!duplicate) {
                kept.add(candidate)
            }
            if (kept.size >= 2) break
        }
        return kept
    }
}

class TwoHandTracker(
    private val windowSize: Int = 24,
    private val minHandScore: Float = 0.45f,
    private val maxAgeMs: Double = 3600.0,
    private val maxGapMs: Double = 1100.0,
) {
    private data class SlotAnchor(val center: Pair<Double, Double>, val handedness: String?)
    private data class CandidateItem(
        val hand: DetectedHandObservation,
        val handedness: String?,
        val center: Pair<Double, Double>,
        val palmSize: Double,
    )

    private val lock = Any()
    private val slotAnchors = mutableMapOf<String, SlotAnchor>()
    private val frames = ArrayDeque<TrackedTwoHandFrame>()

    fun clear() {
        synchronized(lock) {
            slotAnchors.clear()
            frames.clear()
        }
    }

    private fun assignSlots(
        candidates: List<DetectedHandObservation>,
        aspectRatio: Double,
        mirrored: Boolean,
    ): List<TrackedHand> {
        if (candidates.isEmpty()) return emptyList()
        val items = candidates.map { h ->
            CandidateItem(
                hand = h,
                handedness = TwoHandGeometry.normalizeHandedness(h.handedness, mirrored),
                center = TwoHandGeometry.extractPalmCenter(h.landmarks, aspectRatio),
                palmSize = TwoHandGeometry.estimatePalmSize(h.landmarks, aspectRatio),
            )
        }

        if (items.size == 1) {
            val item = items[0]
            var bestSlot = "slot_a"
            if (slotAnchors.isNotEmpty()) {
                var bestCost = Double.POSITIVE_INFINITY
                for ((sid, anchor) in slotAnchors) {
                    val dist = hypot(item.center.first - anchor.center.first, item.center.second - anchor.center.second)
                    val lblPen =
                        if (item.handedness == null || anchor.handedness == null || item.handedness == anchor.handedness) {
                            0.0
                        } else {
                            0.45
                        }
                    if (dist + lblPen < bestCost) {
                        bestCost = dist + lblPen
                        bestSlot = sid
                    }
                }
            } else if (item.handedness == "Right") {
                bestSlot = "slot_b"
            }
            slotAnchors[bestSlot] = SlotAnchor(item.center, item.handedness)
            return listOf(
                TrackedHand(
                    trackId = bestSlot,
                    handedness = item.handedness,
                    score = item.hand.score,
                    tooSmall = item.hand.tooSmall,
                    landmarks = item.hand.landmarks,
                    palmCenter = item.center,
                    palmSize = item.palmSize,
                )
            )
        }

        val i0 = items[0]
        val i1 = items[1]
        val slotAItem: CandidateItem
        val slotBItem: CandidateItem
        val anchorA = slotAnchors["slot_a"]
        val anchorB = slotAnchors["slot_b"]
        if (anchorA != null && anchorB != null) {
            fun pairCost(firstIdx: Int, secondIdx: Int): Double {
                val f = items[firstIdx]
                val s = items[secondIdx]
                var cost = hypot(f.center.first - anchorA.center.first, f.center.second - anchorA.center.second) +
                    hypot(s.center.first - anchorB.center.first, s.center.second - anchorB.center.second)
                if (f.handedness != null && anchorA.handedness != null && f.handedness != anchorA.handedness) {
                    cost += 0.35
                }
                if (s.handedness != null && anchorB.handedness != null && s.handedness != anchorB.handedness) {
                    cost += 0.35
                }
                return cost
            }
            if (pairCost(0, 1) <= pairCost(1, 0)) {
                slotAItem = i0
                slotBItem = i1
            } else {
                slotAItem = i1
                slotBItem = i0
            }
        } else {
            val ordered = listOf(i0, i1).sortedWith(
                compareBy<CandidateItem>(
                    {
                        when (it.handedness) {
                            "Left" -> 0
                            "Right" -> 2
                            else -> 1
                        }
                    },
                    { it.center.first },
                )
            )
            slotAItem = ordered[0]
            slotBItem = ordered[1]
        }

        slotAnchors["slot_a"] = SlotAnchor(slotAItem.center, slotAItem.handedness)
        slotAnchors["slot_b"] = SlotAnchor(slotBItem.center, slotBItem.handedness)
        return listOf(
            TrackedHand(
                trackId = "slot_a",
                handedness = slotAItem.handedness,
                score = slotAItem.hand.score,
                tooSmall = slotAItem.hand.tooSmall,
                landmarks = slotAItem.hand.landmarks,
                palmCenter = slotAItem.center,
                palmSize = slotAItem.palmSize,
            ),
            TrackedHand(
                trackId = "slot_b",
                handedness = slotBItem.handedness,
                score = slotBItem.hand.score,
                tooSmall = slotBItem.hand.tooSmall,
                landmarks = slotBItem.hand.landmarks,
                palmCenter = slotBItem.center,
                palmSize = slotBItem.palmSize,
            ),
        )
    }

    fun update(
        hands: List<DetectedHandObservation>,
        timestampMs: Double,
        aspectRatio: Double = 1.0,
        mirrored: Boolean = false,
    ): Pair<TrackedTwoHandFrame, List<TrackedTwoHandFrame>> {
        if (!timestampMs.isFinite() || timestampMs < 0.0) {
            throw TemporalSequenceException("Invalid timestampMs: $timestampMs")
        }
        synchronized(lock) {
            if (frames.isNotEmpty()) {
                val lastTs = frames.last().timestampMs
                if (timestampMs <= lastTs) {
                    throw TemporalSequenceException("Out-of-order or duplicate timestamp $timestampMs <= $lastTs.")
                }
                if ((timestampMs - lastTs) > maxGapMs) {
                    frames.clear()
                    slotAnchors.clear()
                }
            }

            val deduped = TwoHandGeometry.deduplicateHands(hands, aspectRatio)
            val tracked = assignSlots(deduped, aspectRatio, mirrored)
            var rejectionReason: String? = null
            var validTwo = false
            when (tracked.size) {
                0 -> rejectionReason = "no_hand_detected"
                1 -> rejectionReason = "single_hand_only"
                else -> {
                    when {
                        tracked.any { it.tooSmall } -> rejectionReason = "hand_too_small"
                        tracked.any { it.score < minHandScore } -> rejectionReason = "low_hand_confidence"
                        else -> validTwo = true
                    }
                }
            }

            val frame = TrackedTwoHandFrame(
                timestampMs = timestampMs,
                aspectRatio = aspectRatio,
                mirrored = mirrored,
                rawHandCount = deduped.size,
                validTwoHands = validTwo,
                rejectionReason = rejectionReason,
                trackedHands = tracked,
            )
            if (frames.size >= windowSize) {
                frames.removeFirst()
            }
            frames.addLast(frame)
            val cutoff = timestampMs - maxAgeMs
            while (frames.size > 1 && frames.first().timestampMs < cutoff) {
                frames.removeFirst()
            }
            return frame to frames.toList()
        }
    }

    fun snapshot(): List<TrackedTwoHandFrame> = synchronized(lock) { frames.toList() }
}
