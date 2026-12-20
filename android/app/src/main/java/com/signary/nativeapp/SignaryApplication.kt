package com.signary.nativeapp

import android.app.Application
import com.signary.nativeapp.auth.AndroidConnectivityChecker
import com.signary.nativeapp.auth.AuthRepository
import com.signary.nativeapp.auth.HttpAuthTransport
import com.signary.nativeapp.auth.KeystoreDataStoreVault
import com.signary.nativeapp.data.DatasetConsentRepository
import com.signary.nativeapp.data.HistoryRepository
import com.signary.nativeapp.data.SettingsRepository
import com.signary.nativeapp.shortcuts.PersonalShortcutRepository
import com.signary.nativeapp.speech.AndroidSpeechController
import com.signary.nativeapp.vision.MediaPipeHandLandmarkerClient
import com.signary.nativeapp.vision.MediaPipeHolisticLandmarkerClient

class SignaryApplication : Application() {
    lateinit var settingsRepository: SettingsRepository
        private set
    lateinit var historyRepository: HistoryRepository
        private set
    lateinit var datasetRepository: DatasetConsentRepository
        private set
    lateinit var speechController: AndroidSpeechController
        private set
    lateinit var landmarkerClient: MediaPipeHandLandmarkerClient
        private set
    lateinit var holisticLandmarkerClient: MediaPipeHolisticLandmarkerClient
        private set
    lateinit var authRepository: AuthRepository
        private set
    lateinit var connectivityChecker: AndroidConnectivityChecker
        private set
    lateinit var shortcutRepository: PersonalShortcutRepository
        private set

    override fun onCreate() {
        super.onCreate()
        settingsRepository = SettingsRepository(this)
        historyRepository = HistoryRepository(this)
        datasetRepository = DatasetConsentRepository(this)
        speechController = AndroidSpeechController(this)
        landmarkerClient = MediaPipeHandLandmarkerClient(this)
        holisticLandmarkerClient = MediaPipeHolisticLandmarkerClient(this)
        connectivityChecker = AndroidConnectivityChecker(this)
        shortcutRepository = PersonalShortcutRepository(this)
        authRepository = AuthRepository(
            vault = KeystoreDataStoreVault(this),
            transport = HttpAuthTransport(),
            connectivityChecker = connectivityChecker,
        )
    }

    override fun onTerminate() {
        speechController.shutdown()
        landmarkerClient.close()
        holisticLandmarkerClient.close()
        historyRepository.close()
        super.onTerminate()
    }
}
