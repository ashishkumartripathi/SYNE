package com.signary.nativeapp.data

import android.content.Context
import androidx.datastore.core.DataStore
import androidx.datastore.preferences.core.Preferences
import androidx.datastore.preferences.core.booleanPreferencesKey
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.floatPreferencesKey
import androidx.datastore.preferences.core.intPreferencesKey
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.core.stringSetPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import com.signary.nativeapp.recognition.RecognitionEngineMode
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.map

private val Context.signaryDataStore: DataStore<Preferences> by preferencesDataStore(name = "signary_settings")

enum class PresenterProfile(
    val id: String,
    val displayName: String,
    val roleLabel: String,
    val defaultRate: Float,
    val voicePitch: Float,
    val meshAssetStatus: String,
) {
    MICHELLE(
        id = "michelle",
        displayName = "Michelle",
        roleLabel = "Female presenter",
        defaultRate = 0.96f,
        voicePitch = 1.04f,
        meshAssetStatus = "Profile & voice tuning active; native 3D GLB skeleton planned (Three.js asset not directly runnable without WebView & Mixamo license review).",
    ),
    LIAM(
        id = "liam",
        displayName = "Liam",
        roleLabel = "Male presenter",
        defaultRate = 0.95f,
        voicePitch = 0.92f,
        meshAssetStatus = "Profile & voice tuning active; native 3D GLB skeleton planned (Filament glTF bridge deferred).",
    ),
    ;

    companion object {
        fun fromId(id: String?): PresenterProfile = entries.firstOrNull { it.id == id } ?: MICHELLE
    }
}

data class SignarySettings(
    val engineMode: RecognitionEngineMode = RecognitionEngineMode.UNIFIED_AUTO,
    val presenterProfile: PresenterProfile = PresenterProfile.MICHELLE,
    val speechEnabled: Boolean = true,
    val speechRate: Float = 1.0f,
    val selectedVoiceName: String? = null,
    val preferFrontCamera: Boolean = true,
    val showLandmarkOverlay: Boolean = true,
    val hapticOnRecognized: Boolean = true,
    val selectedLanguageCode: LanguageCode = LanguageCode.ASL,
    val showAdvancedOptions: Boolean = false,
    val installedLibraryIds: Set<String> = setOf("asl-starter-v1"),
    val staticDwellMs: Int = 1600,
)

class SettingsRepository(private val dataStore: DataStore<Preferences>) {
    constructor(context: Context) : this(context.applicationContext.signaryDataStore)

    private object Keys {
        val ENGINE_MODE = stringPreferencesKey("recognition_engine_mode")
        val PRESENTER_ID = stringPreferencesKey("presenter_profile_id")
        val SPEECH_ENABLED = booleanPreferencesKey("speech_enabled")
        val SPEECH_RATE = floatPreferencesKey("speech_rate")
        val VOICE_NAME = stringPreferencesKey("selected_voice_name")
        val PREFER_FRONT_CAMERA = booleanPreferencesKey("prefer_front_camera")
        val SHOW_LANDMARK_OVERLAY = booleanPreferencesKey("show_landmark_overlay")
        val HAPTIC_ON_RECOGNIZED = booleanPreferencesKey("haptic_on_recognized")
        val SELECTED_LANGUAGE = stringPreferencesKey("selected_language_code")
        val SHOW_ADVANCED_OPTIONS = booleanPreferencesKey("show_advanced_options")
        val INSTALLED_LIBRARY_IDS = stringSetPreferencesKey("installed_library_ids")
        val STATIC_DWELL_MS = intPreferencesKey("static_dwell_ms")
    }

    val settings: Flow<SignarySettings> = dataStore.data.map { prefs ->
        val modeId = prefs[Keys.ENGINE_MODE]
        val mode = RecognitionEngineMode.entries.firstOrNull { it.id == modeId } ?: RecognitionEngineMode.UNIFIED_AUTO
        SignarySettings(
            engineMode = mode,
            presenterProfile = PresenterProfile.fromId(prefs[Keys.PRESENTER_ID]),
            speechEnabled = prefs[Keys.SPEECH_ENABLED] ?: true,
            speechRate = prefs[Keys.SPEECH_RATE] ?: 1.0f,
            selectedVoiceName = prefs[Keys.VOICE_NAME]?.takeIf { it.isNotBlank() },
            preferFrontCamera = prefs[Keys.PREFER_FRONT_CAMERA] ?: true,
            showLandmarkOverlay = prefs[Keys.SHOW_LANDMARK_OVERLAY] ?: true,
            hapticOnRecognized = prefs[Keys.HAPTIC_ON_RECOGNIZED] ?: true,
            selectedLanguageCode = LanguageCode.fromCode(prefs[Keys.SELECTED_LANGUAGE]),
            showAdvancedOptions = prefs[Keys.SHOW_ADVANCED_OPTIONS] ?: false,
            installedLibraryIds = prefs[Keys.INSTALLED_LIBRARY_IDS] ?: setOf("asl-starter-v1"),
            staticDwellMs = (prefs[Keys.STATIC_DWELL_MS] ?: 1600).coerceIn(1000, 2500),
        )
    }

    suspend fun setEngineMode(mode: RecognitionEngineMode) {
        dataStore.edit { it[Keys.ENGINE_MODE] = mode.id }
    }

    suspend fun setPresenterProfile(profile: PresenterProfile) {
        dataStore.edit { it[Keys.PRESENTER_ID] = profile.id }
    }

    suspend fun setSpeechEnabled(enabled: Boolean) {
        dataStore.edit { it[Keys.SPEECH_ENABLED] = enabled }
    }

    suspend fun setSpeechRate(rate: Float) {
        dataStore.edit { it[Keys.SPEECH_RATE] = rate.coerceIn(0.65f, 1.5f) }
    }

    suspend fun setSelectedVoiceName(voiceName: String?) {
        dataStore.edit {
            if (voiceName.isNullOrBlank()) it.remove(Keys.VOICE_NAME) else it[Keys.VOICE_NAME] = voiceName
        }
    }

    suspend fun setPreferFrontCamera(front: Boolean) {
        dataStore.edit { it[Keys.PREFER_FRONT_CAMERA] = front }
    }

    suspend fun setShowLandmarkOverlay(show: Boolean) {
        dataStore.edit { it[Keys.SHOW_LANDMARK_OVERLAY] = show }
    }

    suspend fun setHapticOnRecognized(enabled: Boolean) {
        dataStore.edit { it[Keys.HAPTIC_ON_RECOGNIZED] = enabled }
    }

    suspend fun setSelectedLanguageCode(languageCode: LanguageCode) {
        dataStore.edit { it[Keys.SELECTED_LANGUAGE] = languageCode.code }
    }

    suspend fun setShowAdvancedOptions(show: Boolean) {
        dataStore.edit { it[Keys.SHOW_ADVANCED_OPTIONS] = show }
    }

    suspend fun setInstalledLibraryIds(ids: Set<String>) {
        dataStore.edit { it[Keys.INSTALLED_LIBRARY_IDS] = ids }
    }

    suspend fun setStaticDwellMs(dwellMs: Int) {
        dataStore.edit { it[Keys.STATIC_DWELL_MS] = dwellMs.coerceIn(1000, 2500) }
    }
}
