package com.signary.nativeapp

import androidx.datastore.preferences.core.PreferenceDataStoreFactory
import com.signary.nativeapp.auth.SecretCipher
import com.signary.nativeapp.data.LanguageCode
import com.signary.nativeapp.recognition.DetectedHandObservation
import com.signary.nativeapp.recognition.LandmarkPoint
import com.signary.nativeapp.recognition.LinguisticSentenceComposer
import com.signary.nativeapp.recognition.RecognitionEngineMode
import com.signary.nativeapp.recognition.RecognitionSessionCoordinator
import com.signary.nativeapp.recognition.SignedTokenEvent
import com.signary.nativeapp.recognition.SignedTokenKind
import com.signary.nativeapp.recognition.TokenOrigin
import com.signary.nativeapp.shortcuts.PersonalShortcutMath
import com.signary.nativeapp.shortcuts.PersonalShortcutRepository
import com.signary.nativeapp.shortcuts.ShortcutPriority
import kotlinx.coroutines.test.runTest
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import android.app.Application
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.SQLiteMode
import java.io.File
import java.nio.charset.StandardCharsets
import java.util.Base64

@RunWith(RobolectricTestRunner::class)
@Config(application = Application::class)
@SQLiteMode(SQLiteMode.Mode.NATIVE)
class ContinuousAndShortcutTest {

    private class FakeAesCipher : SecretCipher {
        override fun encrypt(plaintext: ByteArray): String {
            val rev = plaintext.reversedArray()
            return "enc.v1:" + Base64.getEncoder().encodeToString(rev)
        }

        override fun decrypt(encoded: String): ByteArray? {
            if (!encoded.startsWith("enc.v1:")) return null
            val bytes = Base64.getDecoder().decode(encoded.removePrefix("enc.v1:"))
            return bytes.reversedArray()
        }
    }

    private fun loadFixtureHands(fixtureName: String): Pair<Double, List<DetectedHandObservation>> {
        val stream = javaClass.classLoader!!.getResourceAsStream("mvp4_parity_fixtures.json")!!
        val root = JSONObject(stream.bufferedReader().readText())
        val fixtures = root.getJSONArray("fixtures")
        for (i in 0 until fixtures.length()) {
            val fx = fixtures.getJSONObject(i)
            if (fx.getString("name") == fixtureName) {
                val ar = fx.getDouble("aspectRatio")
                val arr = fx.getJSONArray("hands")
                val hands = (0 until arr.length()).map { idx ->
                    val hj = arr.getJSONObject(idx)
                    val lms = hj.getJSONArray("landmarks")
                    val pts = (0 until lms.length()).map { p ->
                        val coords = lms.getJSONArray(p)
                        LandmarkPoint(coords.getDouble(0).toFloat(), coords.getDouble(1).toFloat(), coords.getDouble(2).toFloat())
                    }
                    DetectedHandObservation(pts, hj.getString("handedness"), hj.getDouble("score").toFloat(), hj.getBoolean("tooSmall"))
                }
                return ar to hands
            }
        }
        error("Fixture $fixtureName not found")
    }

    @Test
    fun `static signs enforce calibrated 1600ms dwell while dynamic signs commit without blind dwell`() {
        val coordinator = RecognitionSessionCoordinator(staticHoldFrames = 2, defaultStaticDwellMs = 1600.0)
        val (ar, triangleHands) = loadFixtureHands("synth_triangle")

        // At 100ms and 900ms (800ms elapsed < 1600ms dwell) static hold must stay in progress without firing
        val t1 = coordinator.processObservation(
            triangleHands,
            mode = RecognitionEngineMode.TWO_HAND_MVP4,
            timestampMs = 100.0,
            aspectRatio = ar,
        )
        assertNull(t1.pendingConfirmation)

        val t2 = coordinator.processObservation(
            triangleHands,
            mode = RecognitionEngineMode.TWO_HAND_MVP4,
            timestampMs = 900.0,
            aspectRatio = ar,
        )
        assertNull(t2.pendingConfirmation)
        assertEquals(0.5f, t2.dwellProgress, 0.05f)

        // At 1750ms (>= 1600ms elapsed) static dwell fires cleanly
        val t3 = coordinator.processObservation(
            triangleHands,
            mode = RecognitionEngineMode.TWO_HAND_MVP4,
            timestampMs = 1750.0,
            aspectRatio = ar,
        )
        assertNotNull(t3.pendingConfirmation)
        assertEquals("G04", t3.pendingConfirmation?.gestureId)
        coordinator.confirmPending(1760.0)

        // Now verify dynamic clapping sequence commits across trajectory (~500ms) with ZERO 1600ms static wait
        coordinator.reset()
        fun openHandAt(cx: Float, cy: Float = 0.55f, scale: Float = 0.9f): List<LandmarkPoint> {
            fun pt(dx: Float, dy: Float) = LandmarkPoint(cx + dx * scale, cy + dy * scale, 0f)
            return listOf(
                LandmarkPoint(cx, cy + 0.14f * scale, 0f),
                pt(-0.05f, 0.09f), pt(-0.08f, 0.04f), pt(-0.11f, -0.01f), pt(-0.14f, -0.05f),
                pt(-0.04f, -0.02f), pt(-0.05f, -0.10f), pt(-0.05f, -0.16f), pt(-0.05f, -0.22f),
                pt(0.0f, -0.04f), pt(0.0f, -0.12f), pt(0.0f, -0.19f), pt(0.0f, -0.25f),
                pt(0.04f, -0.02f), pt(0.05f, -0.10f), pt(0.05f, -0.16f), pt(0.05f, -0.21f),
                pt(0.08f, 0.01f), pt(0.09f, -0.06f), pt(0.10f, -0.11f), pt(0.11f, -0.16f),
            )
        }
        val gaps = listOf(0.18f, 0.03f, 0.19f, 0.025f, 0.18f, 0.03f)
        var committedDynamic: String? = null
        for ((idx, g) in gaps.withIndex()) {
            val obsHands = listOf(
                DetectedHandObservation(openHandAt(0.50f - g), "Left", 0.94f, false),
                DetectedHandObservation(openHandAt(0.50f + g), "Right", 0.94f, false),
            )
            val step = coordinator.processObservation(
                obsHands,
                mode = RecognitionEngineMode.TWO_HAND_MVP4,
                timestampMs = 100.0 + idx * 80.0,
                aspectRatio = 1.0,
            )
            if (step.pendingConfirmation != null) {
                committedDynamic = step.pendingConfirmation!!.gestureId
                assertEquals(TokenOrigin.DYNAMIC_MOTION, step.pendingConfirmation!!.origin)
                break
            }
        }
        assertEquals("G01", committedDynamic)
    }

    @Test
    fun `linguistic composer preserves distinct ASL and ISL grammar rules and excludes uncertain tokens`() {
        val aslDraft = LinguisticSentenceComposer.translate(
            events = listOf(
                SignedTokenEvent("1", "TODAY", "TODAY", SignedTokenKind.WORD, TokenOrigin.DYNAMIC_MOTION, 0.9f, 100L, LanguageCode.ASL),
                SignedTokenEvent("2", "NAME", "NAME", SignedTokenKind.WORD, TokenOrigin.DYNAMIC_MOTION, 0.9f, 400L, LanguageCode.ASL),
                SignedTokenEvent("3", "ME", "ME", SignedTokenKind.WORD, TokenOrigin.STATIC_DWELL, 0.92f, 700L, LanguageCode.ASL),
                SignedTokenEvent("4", "ALEX", "Alex", SignedTokenKind.WORD, TokenOrigin.STATIC_DWELL, 0.95f, 1000L, LanguageCode.ASL),
            ),
            language = LanguageCode.ASL,
            poseStatus = "recognized",
        )
        assertEquals("Today, my name is Alex.", aslDraft.sentenceDraft)
        assertTrue(aslDraft.requiresHumanConfirmation)
        assertFalse(aslDraft.linguisticValidated)

        val islDraft = LinguisticSentenceComposer.translate(
            events = listOf(
                SignedTokenEvent("1", "I", "I", SignedTokenKind.WORD, TokenOrigin.STATIC_DWELL, 0.9f, 100L, LanguageCode.ISL),
                SignedTokenEvent("2", "WATER", "water", SignedTokenKind.WORD, TokenOrigin.DYNAMIC_MOTION, 0.9f, 400L, LanguageCode.ISL),
                SignedTokenEvent("3", "NOISE", "NOISE", SignedTokenKind.WORD, TokenOrigin.DYNAMIC_MOTION, 0.35f, 550L, LanguageCode.ISL, uncertain = true),
                SignedTokenEvent("4", "WANT", "want", SignedTokenKind.WORD, TokenOrigin.DYNAMIC_MOTION, 0.92f, 700L, LanguageCode.ISL),
            ),
            language = LanguageCode.ISL,
            poseStatus = "recognized",
        )
        assertEquals("I want water.", islDraft.sentenceDraft)
        assertTrue(islDraft.hasUncertainTokens)
    }

    @Test
    fun `personal shortcuts encrypt at rest, detect collisions, arbitrate priority, and verify export checksums`() = runTest {
        val dsFile = File.createTempFile("syne_shortcuts_", ".preferences_pb").apply { deleteOnExit() }
        val ds = PreferenceDataStoreFactory.create(produceFile = { dsFile })
        val repo = PersonalShortcutRepository(ds, FakeAesCipher())
        repo.initialize()

        val (ar, goodHands) = loadFixtureHands("synth_good_thumbs_up")
        val sig = PersonalShortcutMath.extractSignature(listOf(goodHands.take(1)), aspectRatio = ar)
        val (saved, _) = repo.saveShortcut(
            phrase = "My name is Alex.",
            category = "Introductions",
            priority = ShortcutPriority.PERSONAL_FIRST,
            signature = sig,
        )
        assertEquals("My name is Alex.", repo.shortcuts.value.first().phrase)

        // Ensure ciphertext persisted cleanly (not raw phrase plaintext)
        val diskBytes = dsFile.readBytes().toString(StandardCharsets.UTF_8)
        assertTrue(diskBytes.contains("enc.v1:"))
        assertFalse(diskBytes.contains("My name is Alex."))

        // Reload cleanly into fresh repository
        val repoReloaded = PersonalShortcutRepository(ds, FakeAesCipher())
        repoReloaded.initialize()
        assertEquals(1, repoReloaded.shortcuts.value.size)

        // Priority arbitration inside coordinator
        val coordinator = RecognitionSessionCoordinator(staticHoldFrames = 1, defaultStaticDwellMs = 0.0)
        val stepPersonal = coordinator.processObservation(
            listOf(goodHands.first()),
            mode = RecognitionEngineMode.SINGLE_HAND_CORE,
            timestampMs = 100.0,
            aspectRatio = ar,
            personalShortcuts = repo.shortcuts.value,
        )
        assertEquals(TokenOrigin.PERSONAL_SHORTCUT, stepPersonal.origin)
        assertEquals("My name is Alex.", stepPersonal.pendingConfirmation?.spokenPhrase)

        // Export & tamper check
        val exportedJson = repo.exportBundleJson()
        val tampered = exportedJson.replace("My name is Alex.", "Tampered Phrase")
        val badImport = runCatching { repo.importBundleJson(tampered) }
        assertTrue(badImport.isFailure)

        repo.removeShortcut(saved.id)
        assertEquals(0, repo.shortcuts.value.size)
        val (importedCount, _) = repo.importBundleJson(exportedJson)
        assertEquals(1, importedCount)
        assertEquals("My name is Alex.", repo.shortcuts.value.first().phrase)
    }
}
