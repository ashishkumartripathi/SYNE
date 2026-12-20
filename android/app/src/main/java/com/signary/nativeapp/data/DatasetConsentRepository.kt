package com.signary.nativeapp.data

import android.content.Context
import com.signary.nativeapp.recognition.LandmarkPoint
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.util.UUID

enum class DatasetSplitRole(val wire: String, val label: String) {
    TRAIN("train", "Training"),
    VAL("val", "Validation"),
    TEST("test", "Held-out Test"),
}

enum class ConsentPurpose(val wire: String, val label: String) {
    GESTURE_EVALUATION("gesture_evaluation", "Gesture evaluation"),
    LANDMARK_TRAINING("landmark_training", "Static landmark training"),
    TEMPORAL_TRAINING("temporal_training", "Temporal sequence training"),
}

data class ParticipantConsentRecord(
    val participantId: String,
    val splitRole: DatasetSplitRole,
    val purpose: ConsentPurpose,
    val consentVersion: String,
    val grantedAtMs: Long,
    val withdrawn: Boolean = false,
)

data class LocalLandmarkSampleRecord(
    val sampleId: String,
    val participantId: String,
    val splitRole: DatasetSplitRole,
    val targetLabel: String,
    val handCount: Int,
    val lightingCondition: String,
    val createdAtMs: Long,
)

class DatasetConsentException(val code: String, override val message: String) : IllegalArgumentException(message)

/**
 * Offline, privacy-preserving Dataset Studio storage.
 * Enforces:
 * - Camera permission (product_use) NEVER grants dataset consent.
 * - Strict pseudonymous participant slugs & split-role lock.
 * - Zero camera images or video frames stored — 21-point landmarks + metadata only.
 */
class DatasetConsentRepository(
    context: Context,
    folderName: String = "signary_dataset",
) {
    private val rootDir = File(context.applicationContext.filesDir, folderName).apply { mkdirs() }
    private val ledgerFile = File(rootDir, "consent_ledger.json")
    private val samplesFile = File(rootDir, "landmark_samples.jsonl")

    private val participantSlugRegex = Regex("^[a-zA-Z0-9_-]{1,64}$")
    private val blockedPiiHints = setOf("email", "phone", "mobile", "address", "ssn", "passport", "@")

    private val _consents = MutableStateFlow<List<ParticipantConsentRecord>>(readConsentsSync())
    val consents: StateFlow<List<ParticipantConsentRecord>> = _consents.asStateFlow()

    private val _samples = MutableStateFlow<List<LocalLandmarkSampleRecord>>(readSamplesSync())
    val samples: StateFlow<List<LocalLandmarkSampleRecord>> = _samples.asStateFlow()

    fun validateParticipantId(rawId: String): String {
        val cleaned = rawId.trim()
        if (!participantSlugRegex.matches(cleaned)) {
            throw DatasetConsentException(
                "invalid_participant_id",
                "Participant ID must be 1–64 pseudonymous characters ([a-zA-Z0-9_-]).",
            )
        }
        val lower = cleaned.lowercase()
        if (blockedPiiHints.any { it in lower }) {
            throw DatasetConsentException(
                "pii_rejected",
                "Pseudonymous IDs only — never enter emails, phone numbers, or real identities.",
            )
        }
        return cleaned
    }

    suspend fun grantConsent(
        participantId: String,
        splitRole: DatasetSplitRole,
        purpose: ConsentPurpose = ConsentPurpose.GESTURE_EVALUATION,
        consentVersion: String = "1.0",
    ): ParticipantConsentRecord = withContext(Dispatchers.IO) {
        val pid = validateParticipantId(participantId)
        val existingList = readConsentsSync().toMutableList()
        val existing = existingList.firstOrNull { it.participantId == pid }
        if (existing != null && !existing.withdrawn && existing.splitRole != splitRole) {
            throw DatasetConsentException(
                "participant_split_conflict",
                "Participant '$pid' is already locked to '${existing.splitRole.label}' split to prevent data leakage.",
            )
        }
        val record = ParticipantConsentRecord(
            participantId = pid,
            splitRole = splitRole,
            purpose = purpose,
            consentVersion = consentVersion,
            grantedAtMs = System.currentTimeMillis(),
            withdrawn = false,
        )
        existingList.removeAll { it.participantId == pid }
        existingList.add(0, record)
        writeConsentsSync(existingList)
        _consents.value = existingList
        record
    }

    suspend fun saveLandmarkSample(
        participantId: String,
        targetLabel: String,
        handsLandmarks: List<List<LandmarkPoint>>,
        lightingCondition: String = "indoor_diffuse",
    ): LocalLandmarkSampleRecord = withContext(Dispatchers.IO) {
        val pid = validateParticipantId(participantId)
        val activeConsent = readConsentsSync().firstOrNull { it.participantId == pid && !it.withdrawn }
            ?: throw DatasetConsentException(
                "consent_required",
                "Explicit dataset consent must be granted for '$pid' before saving landmarks. Camera permission alone does not authorize capture.",
            )
        if (handsLandmarks.isEmpty()) {
            throw DatasetConsentException(
                "no_landmarks_detected",
                "No valid hand landmarks in current frame — show hands clearly before capturing.",
            )
        }

        val sampleId = UUID.randomUUID().toString().take(12)
        val now = System.currentTimeMillis()
        val payload = JSONObject().apply {
            put("sampleId", sampleId)
            put("participantId", pid)
            put("splitRole", activeConsent.splitRole.wire)
            put("purpose", activeConsent.purpose.wire)
            put("consentVersion", activeConsent.consentVersion)
            put("targetLabel", targetLabel)
            put("handCount", handsLandmarks.size)
            put("lightingCondition", lightingCondition)
            put("createdAtMs", now)
            // Landmarks ONLY (x, y, z) — zero images/video frames ever written
            put(
                "hands",
                JSONArray().apply {
                    handsLandmarks.forEach { pts ->
                        put(
                            JSONArray().apply {
                                pts.forEach { pt ->
                                    put(
                                        JSONArray().apply {
                                            put(pt.x.toDouble())
                                            put(pt.y.toDouble())
                                            put(pt.z.toDouble())
                                        }
                                    )
                                }
                            }
                        )
                    }
                },
            )
        }
        samplesFile.appendText(payload.toString() + "\n")
        val updatedSamples = readSamplesSync()
        _samples.value = updatedSamples
        updatedSamples.first { it.sampleId == sampleId }
    }

    suspend fun withdrawAndDeleteParticipant(participantId: String): Int = withContext(Dispatchers.IO) {
        val pid = participantId.trim()
        val nextConsents = readConsentsSync().map {
            if (it.participantId == pid) it.copy(withdrawn = true) else it
        }
        writeConsentsSync(nextConsents)
        _consents.value = nextConsents

        var removedCount = 0
        if (samplesFile.exists()) {
            val remainingLines = mutableListOf<String>()
            samplesFile.readLines().forEach { line ->
                if (line.isBlank()) return@forEach
                val obj = runCatching { JSONObject(line) }.getOrNull()
                if (obj?.optString("participantId") == pid) {
                    removedCount++
                } else {
                    remainingLines.add(line)
                }
            }
            samplesFile.writeText(
                if (remainingLines.isEmpty()) "" else remainingLines.joinToString("\n") + "\n"
            )
        }
        _samples.value = readSamplesSync()
        removedCount
    }

    suspend fun purgeAllLocalDataset(): Unit = withContext(Dispatchers.IO) {
        if (samplesFile.exists()) samplesFile.delete()
        if (ledgerFile.exists()) ledgerFile.delete()
        _consents.value = emptyList()
        _samples.value = emptyList()
    }

    private fun readConsentsSync(): List<ParticipantConsentRecord> {
        if (!ledgerFile.exists()) return emptyList()
        return runCatching {
            val arr = JSONArray(ledgerFile.readText())
            (0 until arr.length()).map { i ->
                val o = arr.getJSONObject(i)
                ParticipantConsentRecord(
                    participantId = o.getString("participantId"),
                    splitRole = DatasetSplitRole.entries.firstOrNull { it.wire == o.getString("splitRole") }
                        ?: DatasetSplitRole.TRAIN,
                    purpose = ConsentPurpose.entries.firstOrNull { it.wire == o.optString("purpose") }
                        ?: ConsentPurpose.GESTURE_EVALUATION,
                    consentVersion = o.optString("consentVersion", "1.0"),
                    grantedAtMs = o.optLong("grantedAtMs", 0L),
                    withdrawn = o.optBoolean("withdrawn", false),
                )
            }
        }.getOrDefault(emptyList())
    }

    private fun writeConsentsSync(items: List<ParticipantConsentRecord>) {
        val arr = JSONArray()
        items.forEach { rec ->
            arr.put(
                JSONObject().apply {
                    put("participantId", rec.participantId)
                    put("splitRole", rec.splitRole.wire)
                    put("purpose", rec.purpose.wire)
                    put("consentVersion", rec.consentVersion)
                    put("grantedAtMs", rec.grantedAtMs)
                    put("withdrawn", rec.withdrawn)
                }
            )
        }
        ledgerFile.writeText(arr.toString(2))
    }

    private fun readSamplesSync(): List<LocalLandmarkSampleRecord> {
        if (!samplesFile.exists()) return emptyList()
        val out = mutableListOf<LocalLandmarkSampleRecord>()
        samplesFile.readLines().forEach { line ->
            if (line.isBlank()) return@forEach
            runCatching {
                val o = JSONObject(line)
                out.add(
                    LocalLandmarkSampleRecord(
                        sampleId = o.getString("sampleId"),
                        participantId = o.getString("participantId"),
                        splitRole = DatasetSplitRole.entries.firstOrNull { it.wire == o.optString("splitRole") }
                            ?: DatasetSplitRole.TRAIN,
                        targetLabel = o.getString("targetLabel"),
                        handCount = o.optInt("handCount", 1),
                        lightingCondition = o.optString("lightingCondition", "indoor_diffuse"),
                        createdAtMs = o.optLong("createdAtMs", 0L),
                    )
                )
            }
        }
        return out.sortedByDescending { it.createdAtMs }
    }
}
