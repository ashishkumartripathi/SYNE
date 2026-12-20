package com.signary.nativeapp.shortcuts

import android.content.Context
import androidx.datastore.core.DataStore
import androidx.datastore.preferences.core.Preferences
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import com.signary.nativeapp.auth.AndroidKeyStoreCipher
import com.signary.nativeapp.auth.SecretCipher
import com.signary.nativeapp.recognition.CoreLandmarkVocabulary
import com.signary.nativeapp.recognition.DetectedHandObservation
import com.signary.nativeapp.recognition.FingerName
import com.signary.nativeapp.recognition.LandmarkCoreClassifier
import com.signary.nativeapp.recognition.LandmarkFeatureExtractor
import com.signary.nativeapp.recognition.NormalizedHandFeatures
import com.signary.nativeapp.recognition.Vec3
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.first
import org.json.JSONArray
import org.json.JSONObject
import java.nio.charset.StandardCharsets
import java.security.MessageDigest
import java.time.Instant
import java.util.UUID
import kotlin.math.hypot
import kotlin.math.sqrt

private val Context.shortcutVaultDataStore: DataStore<Preferences> by preferencesDataStore(name = "syne_personal_shortcuts_vault")

enum class ShortcutPriority(val wireName: String, val label: String) {
    PERSONAL_FIRST("personal_first", "My shortcut wins"),
    LANGUAGE_FIRST("language_first", "ASL / ISL sign wins"),
    ;

    companion object {
        fun fromWire(value: String?): ShortcutPriority =
            entries.firstOrNull { it.wireName == value } ?: PERSONAL_FIRST
    }
}

data class GestureSignatureDescriptor(
    val version: Int = 1,
    val handCount: Int = 1,
    val isDynamic: Boolean = false,
    val featureVector: List<Double>,
    val motionMagnitude: Double = 0.0,
)

data class PersonalShortcutRecord(
    val id: String,
    val phrase: String,
    val category: String,
    val priority: ShortcutPriority,
    val signature: GestureSignatureDescriptor,
    val createdAtIso: String,
    val updatedAtIso: String,
)

data class ShortcutCollisionWarning(
    val targetType: String, // "standardized_sign" | "personal_shortcut"
    val targetId: String,
    val targetLabel: String,
    val similarity: Double,
    val message: String,
)

data class ShortcutMatchResult(
    val matched: Boolean,
    val shortcut: PersonalShortcutRecord?,
    val similarity: Double,
)

object PersonalShortcutMath {
    fun cosineSimilarity(a: List<Double>, b: List<Double>): Double {
        val len = minOf(a.size, b.size)
        if (len == 0) return 0.0
        var dot = 0.0
        var normA = 0.0
        var normB = 0.0
        for (i in 0 until len) {
            dot += a[i] * b[i]
            normA += a[i] * a[i]
            normB += b[i] * b[i]
        }
        val denom = sqrt(normA) * sqrt(normB)
        return if (denom < 1e-8) 0.0 else (dot / denom)
    }

    fun sha256Hex(text: String): String {
        val bytes = MessageDigest.getInstance("SHA-256")
            .digest(text.toByteArray(StandardCharsets.UTF_8))
        return bytes.joinToString("") { "%02x".format(it) }
    }

    fun extractSignature(
        frames: List<List<DetectedHandObservation>>,
        aspectRatio: Double = 1.0,
    ): GestureSignatureDescriptor {
        val valid = frames.filter { it.isNotEmpty() }
        require(valid.isNotEmpty()) { "Show at least one hand clearly to record a personal gesture." }

        val vectors = mutableListOf<DoubleArray>()
        val wrists = mutableListOf<Pair<Double, Double>>()
        var maxHands = 1

        for (hands in valid) {
            if (hands.size >= 2) maxHands = 2
            val primary = hands.first()
            val feats = LandmarkFeatureExtractor.extract(
                landmarks = primary.landmarks,
                handedness = primary.handedness ?: "Right",
                aspectRatio = aspectRatio,
            )
            vectors.add(feats.featureVector)
            wrists.add(primary.landmarks[0].x.toDouble() to primary.landmarks[0].y.toDouble())
        }

        val dim = vectors.first().size
        val centroid = DoubleArray(dim)
        for (vec in vectors) {
            for (i in 0 until dim) centroid[i] += vec[i] / vectors.size.toDouble()
        }

        var disp = 0.0
        for (i in 1 until wrists.size) {
            disp += hypot(wrists[i].first - wrists[i - 1].first, wrists[i].second - wrists[i - 1].second)
        }

        return GestureSignatureDescriptor(
            version = 1,
            handCount = maxHands,
            isDynamic = disp >= 0.08,
            featureVector = centroid.map { Math.round(it * 1_000_000.0) / 1_000_000.0 },
            motionMagnitude = Math.round(disp * 10_000.0) / 10_000.0,
        )
    }

    fun detectCollisions(
        signature: GestureSignatureDescriptor,
        existing: List<PersonalShortcutRecord>,
        ignoreId: String? = null,
    ): List<ShortcutCollisionWarning> {
        val warnings = mutableListOf<ShortcutCollisionWarning>()
        if (signature.featureVector.size == 79) {
            val v = signature.featureVector
            val synthFeatures = NormalizedHandFeatures(
                rawLandmarks = emptyList(),
                canonicalCoords = emptyList(),
                palmSize = 0.2,
                handedness = "Right",
                bboxArea = 0.16,
                edgeClipped = false,
                tiltCos = v[78],
                tiltSin = 0.0,
                fingerExtension = mapOf(
                    FingerName.THUMB to v[63],
                    FingerName.INDEX to v[64],
                    FingerName.MIDDLE to v[65],
                    FingerName.RING to v[66],
                    FingerName.PINKY to v[67],
                ),
                fingerStraightness = mapOf(
                    FingerName.THUMB to v[68],
                    FingerName.INDEX to v[69],
                    FingerName.MIDDLE to v[70],
                    FingerName.RING to v[71],
                    FingerName.PINKY to v[72],
                ),
                thumbVerticalScore = v[73],
                thumbOutRatio = v[74],
                thumbIndexPinchRatio = v[75],
                indexMiddleSepRatio = v[76],
                fingerSpreadRatio = v[77],
                featureVector = v.toDoubleArray(),
                palmNormal = Vec3(0.0, 0.0, -1.0),
            )
            val coreOut = LandmarkCoreClassifier(minConfidence = 0.60, minMargin = 0.12).predict(synthFeatures)
            if (!coreOut.rejected && coreOut.gestureId != null) {
                val spec = CoreLandmarkVocabulary.byId[coreOut.gestureId]
                val label = spec?.label ?: coreOut.gestureId
                warnings.add(
                    ShortcutCollisionWarning(
                        targetType = "standardized_sign",
                        targetId = coreOut.gestureId,
                        targetLabel = label,
                        similarity = coreOut.confidence,
                        message = "Similar to standard sign \"$label\". Choose whether your shortcut wins.",
                    ),
                )
            }
        }

        for (item in existing) {
            if (ignoreId != null && item.id == ignoreId) continue
            if (item.signature.handCount != signature.handCount) continue
            val sim = cosineSimilarity(signature.featureVector, item.signature.featureVector)
            if (sim >= 0.90) {
                warnings.add(
                    ShortcutCollisionWarning(
                        targetType = "personal_shortcut",
                        targetId = item.id,
                        targetLabel = item.phrase,
                        similarity = sim,
                        message = "Very close to your existing shortcut \"${item.phrase}\".",
                    ),
                )
            }
        }
        return warnings
    }

    fun matchLive(
        featureVector: DoubleArray,
        handCount: Int,
        shortcuts: List<PersonalShortcutRecord>,
        minSimilarity: Double = 0.92,
    ): ShortcutMatchResult {
        if (shortcuts.isEmpty()) return ShortcutMatchResult(false, null, 0.0)
        val probe = featureVector.toList()
        var best: PersonalShortcutRecord? = null
        var bestSim = 0.0
        for (sc in shortcuts) {
            if (sc.signature.handCount > handCount) continue
            val sim = cosineSimilarity(probe, sc.signature.featureVector)
            if (sim > bestSim) {
                bestSim = sim
                best = sc
            }
        }
        return if (best != null && bestSim >= minSimilarity) {
            ShortcutMatchResult(true, best, bestSim)
        } else {
            ShortcutMatchResult(false, null, bestSim)
        }
    }
}

class PersonalShortcutRepository(
    private val dataStore: DataStore<Preferences>,
    private val cipher: SecretCipher = AndroidKeyStoreCipher(keyAlias = "syne_personal_shortcuts_aes_v1"),
) {
    constructor(context: Context) : this(context.applicationContext.shortcutVaultDataStore)

    private object Keys {
        val ENCRYPTED_SHORTCUTS = stringPreferencesKey("encrypted_shortcuts_v1")
    }

    private val _shortcuts = MutableStateFlow<List<PersonalShortcutRecord>>(emptyList())
    val shortcuts: StateFlow<List<PersonalShortcutRecord>> = _shortcuts.asStateFlow()

    suspend fun initialize() {
        val prefs = dataStore.data.first()
        val blob = prefs[Keys.ENCRYPTED_SHORTCUTS]
        if (blob.isNullOrBlank()) {
            _shortcuts.value = emptyList()
            return
        }
        val plain = cipher.decrypt(blob) ?: run {
            _shortcuts.value = emptyList()
            return
        }
        _shortcuts.value = runCatching {
            parseRecordsJson(String(plain, StandardCharsets.UTF_8))
        }.getOrDefault(emptyList())
    }

    private suspend fun persist(records: List<PersonalShortcutRecord>) {
        val jsonText = serializeRecordsArray(records).toString()
        val encrypted = cipher.encrypt(jsonText.toByteArray(StandardCharsets.UTF_8))
        dataStore.edit { it[Keys.ENCRYPTED_SHORTCUTS] = encrypted }
        _shortcuts.value = records
    }

    suspend fun saveShortcut(
        phrase: String,
        category: String = "Personal",
        priority: ShortcutPriority = ShortcutPriority.PERSONAL_FIRST,
        signature: GestureSignatureDescriptor,
        existingId: String? = null,
    ): Pair<PersonalShortcutRecord, List<ShortcutCollisionWarning>> {
        val cleanPhrase = phrase.trim().take(160)
        require(cleanPhrase.isNotEmpty()) { "Enter the phrase this gesture should say." }
        val now = Instant.now().toString()
        val id = existingId ?: "sc_${UUID.randomUUID().toString().take(8)}"
        val current = _shortcuts.value
        val collisions = PersonalShortcutMath.detectCollisions(signature, current, ignoreId = id)
        val prior = current.firstOrNull { it.id == id }
        val record = PersonalShortcutRecord(
            id = id,
            phrase = cleanPhrase,
            category = category.trim().ifEmpty { "Personal" },
            priority = priority,
            signature = signature,
            createdAtIso = prior?.createdAtIso ?: now,
            updatedAtIso = now,
        )
        val next = listOf(record) + current.filterNot { it.id == id }
        persist(next)
        return record to collisions
    }

    suspend fun updatePhraseAndPriority(id: String, phrase: String, priority: ShortcutPriority) {
        val clean = phrase.trim().take(160)
        val next = _shortcuts.value.map {
            if (it.id == id) {
                it.copy(
                    phrase = clean.ifEmpty { it.phrase },
                    priority = priority,
                    updatedAtIso = Instant.now().toString(),
                )
            } else {
                it
            }
        }
        persist(next)
    }

    suspend fun removeShortcut(id: String) {
        val next = _shortcuts.value.filterNot { it.id == id }
        persist(next)
    }

    fun exportBundleJson(): String {
        val records = _shortcuts.value
        val recordsArray = serializeRecordsArray(records)
        val checksum = PersonalShortcutMath.sha256Hex(recordsArray.toString())
        return JSONObject().apply {
            put("schema", "syne.personal_shortcuts.v1")
            put("exportedAt", Instant.now().toString())
            put("checksumSha256", checksum)
            put("shortcuts", recordsArray)
        }.toString(2)
    }

    suspend fun importBundleJson(rawJson: String): Pair<Int, List<ShortcutCollisionWarning>> {
        val obj = JSONObject(rawJson)
        require(obj.optString("schema") == "syne.personal_shortcuts.v1") {
            "Unsupported personal shortcuts backup format."
        }
        val expectedHash = obj.optString("checksumSha256").lowercase()
        val arr = obj.getJSONArray("shortcuts")
        val computedHash = PersonalShortcutMath.sha256Hex(arr.toString())
        require(expectedHash.isNotEmpty() && expectedHash == computedHash) {
            "Shortcut backup checksum mismatch — file may be altered or corrupted."
        }
        val imported = parseRecordsArray(arr)
        val collisions = mutableListOf<ShortcutCollisionWarning>()
        var next = _shortcuts.value
        var count = 0
        for (item in imported) {
            if (item.signature.featureVector.size != 79) continue
            collisions.addAll(PersonalShortcutMath.detectCollisions(item.signature, next, ignoreId = item.id))
            next = listOf(item) + next.filterNot { it.id == item.id }
            count++
        }
        persist(next)
        return count to collisions
    }

    private fun serializeRecordsArray(records: List<PersonalShortcutRecord>): JSONArray {
        val arr = JSONArray()
        for (r in records) {
            val sigObj = JSONObject().apply {
                put("version", r.signature.version)
                put("handCount", r.signature.handCount)
                put("isDynamic", r.signature.isDynamic)
                put("motionMagnitude", r.signature.motionMagnitude)
                put("featureVector", JSONArray(r.signature.featureVector))
            }
            arr.put(
                JSONObject().apply {
                    put("id", r.id)
                    put("phrase", r.phrase)
                    put("category", r.category)
                    put("priority", r.priority.wireName)
                    put("createdAt", r.createdAtIso)
                    put("updatedAt", r.updatedAtIso)
                    put("signature", sigObj)
                },
            )
        }
        return arr
    }

    private fun parseRecordsJson(raw: String): List<PersonalShortcutRecord> = parseRecordsArray(JSONArray(raw))

    private fun parseRecordsArray(arr: JSONArray): List<PersonalShortcutRecord> {
        val list = mutableListOf<PersonalShortcutRecord>()
        for (i in 0 until arr.length()) {
            val o = arr.getJSONObject(i)
            val sigObj = o.getJSONObject("signature")
            val vecArr = sigObj.getJSONArray("featureVector")
            val vec = List(vecArr.length()) { idx -> vecArr.getDouble(idx) }
            list.add(
                PersonalShortcutRecord(
                    id = o.getString("id"),
                    phrase = o.getString("phrase"),
                    category = o.optString("category", "Personal"),
                    priority = ShortcutPriority.fromWire(o.optString("priority")),
                    createdAtIso = o.optString("createdAt", ""),
                    updatedAtIso = o.optString("updatedAt", ""),
                    signature = GestureSignatureDescriptor(
                        version = sigObj.optInt("version", 1),
                        handCount = sigObj.optInt("handCount", 1),
                        isDynamic = sigObj.optBoolean("isDynamic", false),
                        motionMagnitude = sigObj.optDouble("motionMagnitude", 0.0),
                        featureVector = vec,
                    ),
                ),
            )
        }
        return list
    }
}
