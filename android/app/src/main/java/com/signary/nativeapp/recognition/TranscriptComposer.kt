package com.signary.nativeapp.recognition

data class TranscriptState(
    val text: String = "",
    val lastCommittedLabel: String? = null,
    val lastCommittedAtMs: Long = 0L,
) {
    companion object {
        const val MAX_LENGTH = 400
    }
}

object TranscriptComposer {
    fun commitConfirmed(
        state: TranscriptState,
        textToken: String,
        isSpaceControl: Boolean,
        label: String,
        atMs: Long = System.currentTimeMillis(),
    ): TranscriptState {
        val nextText = if (isSpaceControl) {
            if (state.text.isEmpty() || state.text.endsWith(" ")) {
                state.text
            } else {
                (state.text + " ").take(TranscriptState.MAX_LENGTH)
            }
        } else {
            val cleaned = textToken.trim()
            if (cleaned.isEmpty()) {
                state.text
            } else {
                val prefix = if (state.text.isNotEmpty() && !state.text.endsWith(" ")) " " else ""
                (state.text + prefix + cleaned).take(TranscriptState.MAX_LENGTH)
            }
        }
        return TranscriptState(
            text = nextText,
            lastCommittedLabel = label,
            lastCommittedAtMs = atMs,
        )
    }

    fun appendSpace(state: TranscriptState): TranscriptState {
        if (state.text.isEmpty() || state.text.endsWith(" ")) return state
        return state.copy(text = (state.text + " ").take(TranscriptState.MAX_LENGTH))
    }

    fun undo(state: TranscriptState): TranscriptState {
        if (state.text.isEmpty()) return state
        val trimmed = state.text.trimEnd()
        val lastSpace = trimmed.lastIndexOf(' ')
        val next = if (lastSpace >= 0) trimmed.substring(0, lastSpace + 1) else ""
        return state.copy(text = next)
    }

    fun clear(): TranscriptState = TranscriptState()

    fun replaceText(state: TranscriptState, raw: String): TranscriptState =
        state.copy(text = raw.take(TranscriptState.MAX_LENGTH))
}
