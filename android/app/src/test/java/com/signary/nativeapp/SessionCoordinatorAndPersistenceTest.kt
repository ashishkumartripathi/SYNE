package com.signary.nativeapp

import android.app.Application
import android.content.Context
import androidx.datastore.preferences.core.PreferenceDataStoreFactory
import androidx.test.core.app.ApplicationProvider
import com.signary.nativeapp.data.HistoryRepository
import com.signary.nativeapp.data.PresenterProfile
import com.signary.nativeapp.data.SettingsRepository
import com.signary.nativeapp.recognition.ActiveEnginePath
import com.signary.nativeapp.recognition.ConfirmationStatus
import com.signary.nativeapp.recognition.ContractStatus
import com.signary.nativeapp.recognition.DetectedHandObservation
import com.signary.nativeapp.recognition.LandmarkPoint
import com.signary.nativeapp.recognition.RecognitionEngineMode
import com.signary.nativeapp.recognition.RecognitionSessionCoordinator
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.test.runTest
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.SQLiteMode
import java.io.File

class SessionCoordinatorTest {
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
    fun `coordinator enforces hold frames and explicit confirmation or rejection before speech`() {
        val coordinator = RecognitionSessionCoordinator(staticHoldFrames = 2)
        val (ar, triangleHands) = loadFixtureHands("synth_triangle")

        val step1 = coordinator.processObservation(
            triangleHands,
            mode = RecognitionEngineMode.TWO_HAND_MVP4,
            timestampMs = 100.0,
            aspectRatio = ar,
        )
        assertEquals(ContractStatus.RECOGNIZED, step1.result.contractStatus)
        assertNull(step1.pendingConfirmation)

        val step2 = coordinator.processObservation(
            triangleHands,
            mode = RecognitionEngineMode.TWO_HAND_MVP4,
            timestampMs = 260.0,
            aspectRatio = ar,
        )
        assertNotNull(step2.pendingConfirmation)
        assertEquals("G04", step2.pendingConfirmation?.gestureId)

        val rejected = coordinator.rejectOrRetryPending()
        assertNotNull(rejected)
        assertEquals("G04", rejected?.gestureId)

        coordinator.processObservation(
            triangleHands,
            mode = RecognitionEngineMode.TWO_HAND_MVP4,
            timestampMs = 500.0,
            aspectRatio = ar,
        )
        val step4 = coordinator.processObservation(
            triangleHands,
            mode = RecognitionEngineMode.TWO_HAND_MVP4,
            timestampMs = 660.0,
            aspectRatio = ar,
        )
        assertNotNull(step4.pendingConfirmation)
        val confirmed = coordinator.confirmPending(nowMs = 700.0)
        assertEquals("G04", confirmed?.gestureId)

        val stepCooldown = coordinator.processObservation(
            triangleHands,
            mode = RecognitionEngineMode.TWO_HAND_MVP4,
            timestampMs = 900.0,
            aspectRatio = ar,
        )
        assertNull(stepCooldown.pendingConfirmation)
    }
}

@RunWith(RobolectricTestRunner::class)
@Config(application = Application::class)
@SQLiteMode(SQLiteMode.Mode.NATIVE)
class PersistenceTest {
    @Test
    fun `history persists single and two hand events`() = runTest {
        val context = ApplicationProvider.getApplicationContext<Context>()
        val dbName = "signary_test_${System.nanoTime()}.db"
        val repo1 = HistoryRepository(context, dbName = dbName)

        val r1 = repo1.insert(
            gestureId = "G03",
            gestureLabel = "Good",
            spokenPhrase = "Good",
            engineMode = ActiveEnginePath.TWO_HAND_MVP4,
            confidence = 0.973f,
            margin = 0.972f,
            confirmationStatus = ConfirmationStatus.CONFIRMED,
            spoken = true,
            practiceMode = false,
            createdAtMs = 1_700_000_001_000L,
        )
        val r2 = repo1.insert(
            gestureId = "open_palm",
            gestureLabel = "Open Palm",
            spokenPhrase = "HELLO",
            engineMode = ActiveEnginePath.SINGLE_HAND_CORE,
            confidence = 0.979f,
            margin = 0.975f,
            confirmationStatus = ConfirmationStatus.REJECTED,
            spoken = false,
            practiceMode = true,
            createdAtMs = 1_700_000_002_000L,
        )
        assertEquals(2, repo1.records.value.size)
        repo1.close()

        val repo2 = HistoryRepository(context, dbName = dbName)
        val loaded = repo2.records.value
        assertEquals(2, loaded.size)
        assertEquals(r2.id, loaded[0].id)
        assertEquals("open_palm", loaded[0].gestureId)
        assertEquals("landmark_core", loaded[0].engineMode)
        assertEquals(ConfirmationStatus.REJECTED, loaded[0].confirmationStatus)
        assertTrue(loaded[0].practiceMode)
        assertEquals(r1.id, loaded[1].id)
        assertEquals("landmark_mvp4", loaded[1].engineMode)
        assertTrue(loaded[1].spoken)

        repo2.deleteById(r2.id)
        assertEquals(1, repo2.records.value.size)

        repo2.clearAll()
        assertEquals(0, repo2.records.value.size)
        repo2.close()
    }

    @Test
    fun `settings repository persists engine mode presenter and preferences cleanly offline`() = runTest {
        val context = ApplicationProvider.getApplicationContext<Context>()
        val testFile = File(context.filesDir, "datastore_test_${System.nanoTime()}.preferences_pb")
        val ds = PreferenceDataStoreFactory.create(scope = backgroundScope) { testFile }
        val repo = SettingsRepository(ds)

        val initial = repo.settings.first()
        assertEquals(RecognitionEngineMode.UNIFIED_AUTO, initial.engineMode)
        assertEquals(PresenterProfile.MICHELLE, initial.presenterProfile)
        assertTrue(initial.speechEnabled)
        assertEquals(1.0f, initial.speechRate, 0.001f)

        repo.setEngineMode(RecognitionEngineMode.SINGLE_HAND_CORE)
        repo.setPresenterProfile(PresenterProfile.LIAM)
        repo.setSpeechEnabled(false)
        repo.setSpeechRate(1.25f)
        repo.setPreferFrontCamera(false)
        repo.setShowLandmarkOverlay(false)
        repo.setSelectedVoiceName("en-us-x-sfg-local")

        val updated = repo.settings.first()
        assertEquals(RecognitionEngineMode.SINGLE_HAND_CORE, updated.engineMode)
        assertEquals(PresenterProfile.LIAM, updated.presenterProfile)
        assertEquals(false, updated.speechEnabled)
        assertEquals(1.25f, updated.speechRate, 0.001f)
        assertEquals(false, updated.preferFrontCamera)
        assertEquals(false, updated.showLandmarkOverlay)
        assertEquals("en-us-x-sfg-local", updated.selectedVoiceName)
    }
}
