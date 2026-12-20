package com.signary.nativeapp.speech

import android.content.Context
import android.os.Bundle
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import android.speech.tts.Voice
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import java.util.Locale
import java.util.UUID

data class SpeechVoiceOption(
    val name: String,
    val label: String,
    val networkRequired: Boolean,
)

data class SpeechEngineState(
    val ready: Boolean = false,
    val initializing: Boolean = true,
    val speaking: Boolean = false,
    val engineSummary: String = "Checking Android speech engine…",
    val languageAvailable: Boolean = false,
    val voices: List<SpeechVoiceOption> = emptyList(),
    val error: String? = null,
)

class AndroidSpeechController(context: Context) {
    private val appContext = context.applicationContext
    private var tts: TextToSpeech? = null
    private val _state = MutableStateFlow(SpeechEngineState())
    val state: StateFlow<SpeechEngineState> = _state.asStateFlow()

    init {
        initializeEngine()
    }

    private fun initializeEngine() {
        try {
            tts = TextToSpeech(appContext) { status ->
                val engine = tts
                if (status != TextToSpeech.SUCCESS || engine == null) {
                    _state.value = SpeechEngineState(
                        ready = false,
                        initializing = false,
                        engineSummary = "No active Android TextToSpeech engine detected",
                        languageAvailable = false,
                        error = "Install or enable an Android Text-to-Speech engine in Android Settings.",
                    )
                    return@TextToSpeech
                }

                val langResult = engine.setLanguage(Locale.US)
                val langOk = langResult != TextToSpeech.LANG_MISSING_DATA &&
                    langResult != TextToSpeech.LANG_NOT_SUPPORTED
                val engines = engine.engines
                val defaultPkg = engine.defaultEngine ?: engines.firstOrNull()?.name ?: "system-tts"
                val voiceOptions = try {
                    engine.voices
                        ?.filter { it.locale.language == "en" }
                        ?.sortedWith(compareBy<Voice> { it.isNetworkConnectionRequired }.thenBy { it.name })
                        ?.take(12)
                        ?.map { v ->
                            SpeechVoiceOption(
                                name = v.name,
                                label = "${v.locale.displayLanguage} (${v.locale.country}) · ${v.name.takeLast(14)}",
                                networkRequired = v.isNetworkConnectionRequired,
                            )
                        }
                        .orEmpty()
                } catch (_: Throwable) {
                    emptyList()
                }

                engine.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
                    override fun onStart(utteranceId: String?) {
                        _state.value = _state.value.copy(speaking = true, error = null)
                    }

                    override fun onDone(utteranceId: String?) {
                        _state.value = _state.value.copy(speaking = false)
                    }

                    @Deprecated("Deprecated in Android API")
                    override fun onError(utteranceId: String?) {
                        _state.value = _state.value.copy(
                            speaking = false,
                            error = "TTS playback failed on device speech engine.",
                        )
                    }

                    override fun onError(utteranceId: String?, errorCode: Int) {
                        _state.value = _state.value.copy(
                            speaking = false,
                            error = "TTS error code $errorCode. Verify installed offline voice data in Android Settings.",
                        )
                    }
                })

                _state.value = SpeechEngineState(
                    ready = langOk,
                    initializing = false,
                    engineSummary = if (langOk) {
                        "System TTS ready ($defaultPkg)"
                    } else {
                        "TTS engine ($defaultPkg) missing English voice data"
                    },
                    languageAvailable = langOk,
                    voices = voiceOptions,
                    error = if (langOk) null else "Offline English TTS voice data is missing on this device.",
                )
            }
        } catch (t: Throwable) {
            _state.value = SpeechEngineState(
                ready = false,
                initializing = false,
                engineSummary = "TextToSpeech unavailable",
                error = t.message ?: "Failed to bind Android TextToSpeech service.",
            )
        }
    }

    fun speakConfirmed(
        phrase: String,
        rate: Float = 1.0f,
        pitch: Float = 1.0f,
        voiceName: String? = null,
    ): Boolean {
        val engine = tts ?: return false
        val current = _state.value
        if (!current.ready) return false
        return try {
            engine.setSpeechRate(rate.coerceIn(0.65f, 1.5f))
            engine.setPitch(pitch.coerceIn(0.75f, 1.3f))
            if (!voiceName.isNullOrBlank()) {
                engine.voices?.firstOrNull { it.name == voiceName }?.let { engine.voice = it }
            }
            val utteranceId = UUID.randomUUID().toString()
            val params = Bundle()
            val code = engine.speak(phrase, TextToSpeech.QUEUE_FLUSH, params, utteranceId)
            code == TextToSpeech.SUCCESS
        } catch (t: Throwable) {
            _state.value = _state.value.copy(
                speaking = false,
                error = t.message ?: "Speech synthesis failed.",
            )
            false
        }
    }

    fun stop() {
        try {
            tts?.stop()
        } catch (_: Throwable) {
        }
        _state.value = _state.value.copy(speaking = false)
    }

    fun shutdown() {
        try {
            tts?.stop()
            tts?.shutdown()
        } catch (_: Throwable) {
        } finally {
            tts = null
        }
    }
}
