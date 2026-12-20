package com.signary.nativeapp

import android.app.Application
import android.content.Context
import androidx.test.core.app.ApplicationProvider
import com.signary.nativeapp.data.ConsentPurpose
import com.signary.nativeapp.data.DatasetConsentException
import com.signary.nativeapp.data.DatasetConsentRepository
import com.signary.nativeapp.data.DatasetSplitRole
import com.signary.nativeapp.recognition.CoreLandmarkVocabulary
import com.signary.nativeapp.recognition.LandmarkPoint
import com.signary.nativeapp.recognition.LearningDeckBuilder
import com.signary.nativeapp.recognition.ReferenceVocabulary19
import com.signary.nativeapp.recognition.StaticHandGlyphLibrary
import com.signary.nativeapp.recognition.Target19Status
import com.signary.nativeapp.recognition.TranscriptComposer
import com.signary.nativeapp.recognition.TranscriptState
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import java.io.File
import kotlin.random.Random

class TranscriptAndLearningWorkflowTest {
    @Test
    fun `transcript composer appends words spaces undo and respects max length`() {
        var state = TranscriptState()
        state = TranscriptComposer.commitConfirmed(state, "HELLO", isSpaceControl = false, label = "Open Palm")
        state = TranscriptComposer.commitConfirmed(state, " ", isSpaceControl = true, label = "L-Sign")
        state = TranscriptComposer.commitConfirmed(state, "YES", isSpaceControl = false, label = "Thumbs Up")
        assertEquals("HELLO YES", state.text)

        state = TranscriptComposer.appendSpace(state)
        assertEquals("HELLO YES ", state.text)

        state = TranscriptComposer.undo(state)
        assertEquals("HELLO ", state.text)

        state = TranscriptComposer.undo(state)
        assertEquals("", state.text)

        val longText = "A".repeat(TranscriptState.MAX_LENGTH + 50)
        state = TranscriptComposer.replaceText(state, longText)
        assertEquals(TranscriptState.MAX_LENGTH, state.text.length)

        state = TranscriptComposer.clear()
        assertEquals("", state.text)
    }

    @Test
    fun `vocabulary 19 targets 12 glyphs and randomized quiz deck preserve completeness`() {
        assertEquals(12, CoreLandmarkVocabulary.specs.size)
        CoreLandmarkVocabulary.specs.forEach { spec ->
            assertEquals(21, StaticHandGlyphLibrary.poseFor(spec.id).points.size)
        }

        assertEquals(19, ReferenceVocabulary19.targets.size)
        val statusesPresent = ReferenceVocabulary19.targets.map { it.status }.toSet()
        assertEquals(Target19Status.entries.toSet(), statusesPresent)

        val questions = LearningDeckBuilder.buildQuizQuestions(random = Random(42))
        assertEquals(12, questions.size)
        assertEquals(CoreLandmarkVocabulary.specs.map { it.id }.toSet(), questions.map { it.target.id }.toSet())
        questions.forEach { q ->
            assertEquals(4, q.choices.size)
            assertEquals(4, q.choices.map { it.id }.toSet().size)
            assertTrue(q.choices.any { it.id == q.target.id })
        }
    }
}

@RunWith(RobolectricTestRunner::class)
@Config(application = Application::class)
class DatasetConsentWorkflowTest {
    private val sampleHand = List(21) { i -> LandmarkPoint(0.2f + i * 0.01f, 0.3f + i * 0.01f, 0f) }

    @Test
    fun `dataset consent enforces pseudonymous IDs split locks landmarks-only capture and full erasure`() = runTest {
        val context = ApplicationProvider.getApplicationContext<Context>()
        val folder = "dataset_test_${System.nanoTime()}"
        val repo = DatasetConsentRepository(context, folderName = folder)

        // Capture without consent must fail
        try {
            repo.saveLandmarkSample("signer_01", "open_palm", listOf(sampleHand), "indoor")
            fail("Expected missing consent exception")
        } catch (e: DatasetConsentException) {
            assertEquals("consent_required", e.code)
        }

        // PII-looking ID must fail
        try {
            repo.grantConsent("alice@example.com", DatasetSplitRole.TRAIN)
            fail("Expected invalid participant ID / PII rejection")
        } catch (e: DatasetConsentException) {
            assertTrue(e.code == "invalid_participant_id" || e.code == "pii_rejected")
        }

        // Valid grant + split lock conflict check
        val granted = repo.grantConsent("signer_01", DatasetSplitRole.TRAIN, ConsentPurpose.LANDMARK_TRAINING)
        assertEquals("signer_01", granted.participantId)
        assertFalse(granted.withdrawn)

        try {
            repo.grantConsent("signer_01", DatasetSplitRole.VAL, ConsentPurpose.LANDMARK_TRAINING)
            fail("Expected split conflict")
        } catch (e: DatasetConsentException) {
            assertEquals("participant_split_conflict", e.code)
        }

        // Capture stores JSONL landmarks only, zero image files
        val captured = repo.saveLandmarkSample("signer_01", "open_palm", listOf(sampleHand), "indoor_neutral")
        assertEquals(1, captured.handCount)
        assertEquals(1, repo.samples.value.size)

        val dir = File(context.filesDir, folder)
        val imageFiles = dir.walkTopDown().filter { it.extension.lowercase() in setOf("jpg", "jpeg", "png", "mp4") }.toList()
        assertTrue("No image or video files may ever be saved", imageFiles.isEmpty())

        // Withdraw and erase removes participant samples
        val removed = repo.withdrawAndDeleteParticipant("signer_01")
        assertEquals(1, removed)
        assertEquals(0, repo.samples.value.size)
        assertTrue(repo.consents.value.first { it.participantId == "signer_01" }.withdrawn)
    }
}
