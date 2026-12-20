package com.signary.nativeapp.recognition

import com.signary.nativeapp.data.LanguageCode

enum class TokenOrigin(val wireName: String) {
    STATIC_DWELL("static_dwell"),
    DYNAMIC_MOTION("dynamic_motion"),
    PERSONAL_SHORTCUT("personal_shortcut"),
    MANUAL_EDIT("manual_edit"),
}

enum class SignedTokenKind {
    WORD,
    LETTER,
    CONTROL,
    SHORTCUT,
    PAUSE,
}

data class SignedTokenEvent(
    val tokenId: String,
    val gloss: String,
    val displayText: String,
    val kind: SignedTokenKind,
    val origin: TokenOrigin,
    val confidence: Float,
    val timestampMs: Long,
    val language: LanguageCode,
    val uncertain: Boolean = false,
    val questionNms: Boolean = false,
    val negationNms: Boolean = false,
    val affirmationNms: Boolean = false,
)

data class FiveLayerTranslationDraft(
    val language: LanguageCode,
    val poseStatus: String,
    val completedSigns: List<SignedTokenEvent>,
    val sequenceTokens: List<String>,
    val linguisticClauses: List<String>,
    val sentenceDraft: String,
    val rawTokenSummary: String,
    val attribution: String, // "recognized_raw" | "structured_linguistic_draft"
    val confidence: Float,
    val hasUncertainTokens: Boolean,
    val requiresHumanConfirmation: Boolean = true,
    val linguisticTier: String = "experimental_structured_translator",
    val linguisticValidated: Boolean = false,
)

/**
 * Five-layer continuous translation composer keeping ASL and ISL pathways separate
 * and distinguishing direct recognized sign tokens from draft natural-language phrasing.
 */
object LinguisticSentenceComposer {
    private val correctionTokens = setOf("del", "undo", "correction", "cancel_last")
    private val whWords = setOf("WHAT", "WHERE", "WHEN", "WHO", "WHY", "HOW", "WHICH")
    private val timeWords = setOf("NOW", "TODAY", "TOMORROW", "YESTERDAY", "MORNING", "NIGHT", "SOON")
    private val pronounMap = mapOf(
        "ME" to "I",
        "MYSELF" to "I",
        "I" to "I",
        "YOU" to "You",
        "HE" to "He",
        "SHE" to "She",
        "WE" to "We",
        "THEY" to "They",
    )

    fun translate(
        events: List<SignedTokenEvent>,
        language: LanguageCode,
        poseStatus: String = "idle",
        pauseBoundaryMs: Long = 950L,
    ): FiveLayerTranslationDraft {
        val resolved = mutableListOf<SignedTokenEvent>()
        var hasUncertain = false

        for (ev in events) {
            if (ev.uncertain) {
                hasUncertain = true
                continue
            }
            val glossLow = ev.gloss.trim().lowercase()
            if (ev.kind == SignedTokenKind.CONTROL && glossLow in correctionTokens) {
                if (resolved.isNotEmpty()) resolved.removeAt(resolved.lastIndex)
                continue
            }
            if (ev.kind == SignedTokenKind.CONTROL && (glossLow == "clear" || glossLow == "reset")) {
                resolved.clear()
                continue
            }
            val prev = resolved.lastOrNull()
            if (prev != null &&
                prev.kind != SignedTokenKind.LETTER &&
                prev.kind != SignedTokenKind.PAUSE &&
                ev.kind != SignedTokenKind.LETTER &&
                prev.gloss.equals(ev.gloss, ignoreCase = true) &&
                (ev.timestampMs - prev.timestampMs) <= 450L
            ) {
                continue
            }
            resolved.add(ev)
        }

        val clauses = mutableListOf<List<SignedTokenEvent>>()
        var current = mutableListOf<SignedTokenEvent>()
        val letterBuf = mutableListOf<SignedTokenEvent>()

        fun flushLetters() {
            if (letterBuf.isEmpty()) return
            val word = letterBuf.joinToString("") { it.displayText.trim() }
            val first = letterBuf.first()
            val last = letterBuf.last()
            current.add(
                SignedTokenEvent(
                    tokenId = "fs_${first.tokenId}",
                    gloss = word.uppercase(),
                    displayText = word,
                    kind = SignedTokenKind.WORD,
                    origin = first.origin,
                    confidence = letterBuf.minOf { it.confidence },
                    timestampMs = last.timestampMs,
                    language = first.language,
                    questionNms = letterBuf.any { it.questionNms },
                    negationNms = letterBuf.any { it.negationNms },
                    affirmationNms = letterBuf.any { it.affirmationNms },
                ),
            )
            letterBuf.clear()
        }

        for (ev in resolved) {
            if (ev.kind == SignedTokenKind.PAUSE) {
                flushLetters()
                if (current.isNotEmpty()) {
                    clauses.add(current)
                    current = mutableListOf()
                }
                continue
            }
            val prev = current.lastOrNull()
            if (prev != null && (ev.timestampMs - prev.timestampMs) >= pauseBoundaryMs) {
                flushLetters()
                clauses.add(current)
                current = mutableListOf()
            }
            if (ev.kind == SignedTokenKind.LETTER) {
                letterBuf.add(ev)
            } else if (ev.kind == SignedTokenKind.CONTROL &&
                (ev.gloss.equals("space", ignoreCase = true) || ev.gloss.equals("l_sign", ignoreCase = true))
            ) {
                flushLetters()
            } else {
                flushLetters()
                current.add(ev)
            }
        }
        flushLetters()
        if (current.isNotEmpty()) clauses.add(current)

        val clauseTexts = mutableListOf<String>()
        var attribution = "recognized_raw"
        for (clause in clauses) {
            val (txt, attr) = if (language == LanguageCode.ASL) translateAslClause(clause) else translateIslClause(clause)
            if (txt.isNotEmpty()) {
                clauseTexts.add(txt)
                if (attr == "structured_linguistic_draft") {
                    attribution = "structured_linguistic_draft"
                }
            }
        }

        val tokens = resolved.filter { it.kind != SignedTokenKind.PAUSE }
            .map { it.displayText.trim().ifEmpty { it.gloss } }
        val confidences = resolved.filter { it.kind != SignedTokenKind.PAUSE }.map { it.confidence }
        val meanConf = if (confidences.isNotEmpty()) confidences.average().toFloat() else 0f

        return FiveLayerTranslationDraft(
            language = language,
            poseStatus = poseStatus,
            completedSigns = resolved,
            sequenceTokens = tokens,
            linguisticClauses = clauseTexts,
            sentenceDraft = clauseTexts.joinToString(" ").trim(),
            rawTokenSummary = tokens.joinToString(" "),
            attribution = attribution,
            confidence = meanConf,
            hasUncertainTokens = hasUncertain,
        )
    }

    private fun formatSentence(raw: String, punctuation: Char = '.'): String {
        val cleaned = raw.trim().replace(Regex("\\s+"), " ")
        if (cleaned.isEmpty()) return ""
        val capped = cleaned.replaceFirstChar { it.uppercaseChar() }
        val last = capped.last()
        return if (last == '.' || last == '?' || last == '!') capped else "$capped$punctuation"
    }

    private fun translateAslClause(tokens: List<SignedTokenEvent>): Pair<String, String> {
        if (tokens.size == 1 && tokens.first().kind == SignedTokenKind.SHORTCUT) {
            return formatSentence(tokens.first().displayText, '.') to "recognized_raw"
        }
        val words = tokens.mapNotNull { it.displayText.trim().takeIf { s -> s.isNotEmpty() } }
        val upper = words.map { it.uppercase() }
        val hasQ = tokens.any { it.questionNms }
        val hasNeg = tokens.any { it.negationNms }
        if (upper.isEmpty()) return "" to "recognized_raw"

        if (tokens.size == 1 && words.first().split(Regex("\\s+")).size > 1) {
            return formatSentence(words.first(), if (hasQ) '?' else '.') to "recognized_raw"
        }

        if (upper.size >= 2 && upper.last() in whWords) {
            val wh = upper.last().lowercase().replaceFirstChar { it.uppercaseChar() }
            val rest = upper.dropLast(1).map { pronounMap[it] ?: it.lowercase() }
            if (rest.joinToString(" ").equals("you name", ignoreCase = true)) {
                return "$wh is your name?" to "structured_linguistic_draft"
            }
            if (rest.size == 2 && rest[0].equals("you", ignoreCase = true)) {
                return "$wh do you ${rest[1]}?" to "structured_linguistic_draft"
            }
            return formatSentence("$wh ${rest.joinToString(" ")}", '?') to "structured_linguistic_draft"
        }

        var prefix = ""
        var core = upper
        if (core.size >= 3 && core.first() in timeWords) {
            prefix = "${core.first().lowercase().replaceFirstChar { it.uppercaseChar() }}, "
            core = core.drop(1)
        }

        if (core.size == 3 && core[0] == "NAME" && (core[1] == "ME" || core[1] == "MY")) {
            return formatSentence("${prefix}my name is ${words.last()}") to "structured_linguistic_draft"
        }

        val trailingNeg = core.size >= 2 && (core.last() == "NOT" || core.last() == "NO")
        val negated = hasNeg || trailingNeg
        if (trailingNeg) core = core.dropLast(1)

        val mapped = core.map { pronounMap[it] ?: it.lowercase() }
        if (negated && mapped.size >= 2) {
            val tail = if (mapped.size > 2) " ${mapped.drop(2).joinToString(" ")}" else ""
            return formatSentence("$prefix${mapped[0]} do not ${mapped[1]}$tail", if (hasQ) '?' else '.') to "structured_linguistic_draft"
        }

        if (hasQ) {
            if (mapped.size == 2 && mapped[0].equals("you", ignoreCase = true)) {
                return formatSentence("${prefix}are you ${mapped[1]}", '?') to "structured_linguistic_draft"
            }
            return formatSentence("$prefix${mapped.joinToString(" ")}", '?') to "structured_linguistic_draft"
        }

        if (mapped.size == 1) {
            return formatSentence(mapped[0]) to "recognized_raw"
        }
        return formatSentence("$prefix${mapped.joinToString(" ")}") to "structured_linguistic_draft"
    }

    private fun translateIslClause(tokens: List<SignedTokenEvent>): Pair<String, String> {
        if (tokens.size == 1 && tokens.first().kind == SignedTokenKind.SHORTCUT) {
            return formatSentence(tokens.first().displayText, '.') to "recognized_raw"
        }
        val words = tokens.mapNotNull { it.displayText.trim().takeIf { s -> s.isNotEmpty() } }
        val upper = words.map { it.uppercase() }
        val hasQ = tokens.any { it.questionNms }
        val hasNeg = tokens.any { it.negationNms }
        if (upper.isEmpty()) return "" to "recognized_raw"

        if (tokens.size == 1 && words.first().split(Regex("\\s+")).size > 1) {
            return formatSentence(words.first(), if (hasQ) '?' else '.') to "recognized_raw"
        }

        val trailingNeg = upper.size >= 2 && (upper.last() == "NO" || upper.last() == "NOT" || upper.last() == "NEVER")
        val negated = hasNeg || trailingNeg
        val core = if (trailingNeg) upper.dropLast(1) else upper

        if (core.size >= 2 && core.last() in whWords) {
            val wh = core.last().lowercase().replaceFirstChar { it.uppercaseChar() }
            val rest = core.dropLast(1).map { pronounMap[it] ?: it.lowercase() }
            if (rest.joinToString(" ").equals("you name", ignoreCase = true)) {
                return "$wh is your name?" to "structured_linguistic_draft"
            }
            return formatSentence("$wh ${rest.joinToString(" ")}", '?') to "structured_linguistic_draft"
        }

        if (core.size == 3 && pronounMap.containsKey(core[0])) {
            val subj = pronounMap.getValue(core[0])
            val obj = core[1].lowercase()
            val verb = core[2].lowercase()
            val phrase = if (negated) "$subj do not $verb $obj" else "$subj $verb $obj"
            return formatSentence(phrase, if (hasQ) '?' else '.') to "structured_linguistic_draft"
        }

        val mapped = core.map { pronounMap[it] ?: it.lowercase() }
        if (negated && mapped.size >= 2) {
            return formatSentence("${mapped[0]} do not ${mapped.drop(1).joinToString(" ")}", if (hasQ) '?' else '.') to "structured_linguistic_draft"
        }
        if (mapped.size == 1) {
            return formatSentence(mapped[0], if (hasQ) '?' else '.') to "recognized_raw"
        }
        return formatSentence(mapped.joinToString(" "), if (hasQ) '?' else '.') to "structured_linguistic_draft"
    }
}
