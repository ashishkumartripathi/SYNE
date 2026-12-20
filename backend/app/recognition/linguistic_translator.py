"""Five-layer continuous signing sequence state & separate ASL / ISL sentence translator."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal, Sequence

SignLanguageCode = Literal["ASL", "ISL"]
SourceOrigin = Literal["static_dwell", "dynamic_motion", "personal_shortcut", "manual_edit"]
DraftAttribution = Literal["recognized_raw", "structured_linguistic_draft"]

DEFAULT_STATIC_DWELL_MS = 1600.0
MIN_STATIC_DWELL_MS = 1000.0
MAX_STATIC_DWELL_MS = 2500.0


@dataclass(frozen=True, slots=True)
class SignedTokenEvent:
    """One recognized sign, fingerspelled letter, correction, or shortcut event in sequence order."""

    token_id: str
    gloss: str
    display_text: str
    kind: Literal["word", "letter", "control", "shortcut", "pause"]
    origin: SourceOrigin
    confidence: float
    timestamp_ms: float
    language: SignLanguageCode
    uncertain: bool = False
    question_nms: bool = False
    negation_nms: bool = False
    affirmation_nms: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "tokenId": self.token_id,
            "gloss": self.gloss,
            "displayText": self.display_text,
            "kind": self.kind,
            "origin": self.origin,
            "confidence": round(float(self.confidence), 4),
            "timestampMs": round(float(self.timestamp_ms), 2),
            "language": self.language,
            "uncertain": self.uncertain,
            "nms": {
                "question": self.question_nms,
                "negation": self.negation_nms,
                "affirmation": self.affirmation_nms,
            },
        }


@dataclass(frozen=True, slots=True)
class FiveLayerTranslationResult:
    """Structured five-layer output separating direct sign tokens from sentence drafting."""

    language: SignLanguageCode
    layer1_pose_status: str
    layer2_completed_signs: list[dict[str, Any]]
    layer3_sequence_tokens: list[str]
    layer4_clauses: list[str]
    layer5_sentence_draft: str
    raw_token_summary: str
    attribution: DraftAttribution
    confidence: float
    has_uncertain_tokens: bool
    requires_human_confirmation: bool = True
    linguistic_tier: str = "experimental_structured_translator"
    linguistic_validated: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "language": self.language,
            "layers": {
                "poseStatus": self.layer1_pose_status,
                "completedSigns": self.layer2_completed_signs,
                "sequenceTokens": self.layer3_sequence_tokens,
                "linguisticClauses": self.layer4_clauses,
                "sentenceDraft": self.layer5_sentence_draft,
            },
            "rawTokenSummary": self.raw_token_summary,
            "translatedText": self.layer5_sentence_draft,
            "attribution": self.attribution,
            "confidence": round(float(self.confidence), 4),
            "hasUncertainTokens": self.has_uncertain_tokens,
            "requiresHumanConfirmation": self.requires_human_confirmation,
            "linguisticTier": self.linguistic_tier,
            "linguisticValidated": self.linguistic_validated,
        }


_CORRECTION_TOKENS = frozenset({"del", "undo", "correction", "cancel_last"})
_WH_WORDS_ASL = frozenset({"WHAT", "WHERE", "WHEN", "WHO", "WHY", "HOW", "WHICH"})
_WH_WORDS_ISL = frozenset({"WHAT", "WHERE", "WHEN", "WHO", "WHY", "HOW"})
_PRONOUN_SUBJECT_MAP = {"ME": "I", "MYSELF": "I", "I": "I", "YOU": "You", "HE": "He", "SHE": "She", "WE": "We", "THEY": "They"}
_TIME_WORDS = frozenset({"NOW", "TODAY", "TOMORROW", "YESTERDAY", "MORNING", "NIGHT", "SOON"})


def normalize_sequence_events(
    events: Sequence[SignedTokenEvent],
    *,
    pause_boundary_ms: float = 950.0,
) -> tuple[list[SignedTokenEvent], list[list[SignedTokenEvent]], bool]:
    """Resolve corrections, collapse unintended duplicates, and split clauses by pause."""
    resolved: list[SignedTokenEvent] = []
    any_uncertain = False

    for ev in events:
        if ev.uncertain:
            # Uncertain interpretations must never silently turn into confirmed prose
            any_uncertain = True
            continue
        gloss_norm = ev.gloss.strip().lower()
        if ev.kind == "control" and gloss_norm in _CORRECTION_TOKENS:
            if resolved:
                resolved.pop()
            continue
        if ev.kind == "control" and gloss_norm in {"clear", "reset"}:
            resolved.clear()
            continue
        # Collapse accidental immediate duplicate dynamic/static repeats within 450ms
        if (
            resolved
            and resolved[-1].kind != "letter"
            and resolved[-1].kind != "pause"
            and ev.kind != "letter"
            and resolved[-1].gloss.upper() == ev.gloss.upper()
            and (ev.timestamp_ms - resolved[-1].timestamp_ms) <= 450.0
        ):
            continue
        resolved.append(ev)

    # Merge contiguous fingerspelled letters into unified words while splitting on pauses
    clauses: list[list[SignedTokenEvent]] = []
    current_clause: list[SignedTokenEvent] = []
    letter_buf: list[SignedTokenEvent] = []

    def _flush_letters() -> None:
        nonlocal letter_buf
        if not letter_buf:
            return
        word = "".join(e.display_text.strip() for e in letter_buf)
        first = letter_buf[0]
        last = letter_buf[-1]
        current_clause.append(
            SignedTokenEvent(
                token_id=f"fs_{first.token_id}",
                gloss=word.upper(),
                display_text=word,
                kind="word",
                origin=first.origin,
                confidence=min(e.confidence for e in letter_buf),
                timestamp_ms=last.timestamp_ms,
                language=first.language,
                question_nms=any(e.question_nms for e in letter_buf),
                negation_nms=any(e.negation_nms for e in letter_buf),
                affirmation_nms=any(e.affirmation_nms for e in letter_buf),
            )
        )
        letter_buf = []

    for ev in resolved:
        if ev.kind == "pause":
            _flush_letters()
            if current_clause:
                clauses.append(current_clause)
                current_clause = []
            continue

        if current_clause and (ev.timestamp_ms - current_clause[-1].timestamp_ms) >= pause_boundary_ms:
            _flush_letters()
            clauses.append(current_clause)
            current_clause = []

        if ev.kind == "letter":
            letter_buf.append(ev)
        elif ev.kind == "control" and ev.gloss.strip().lower() in {"space", "l_sign"}:
            _flush_letters()
        else:
            _flush_letters()
            current_clause.append(ev)

    _flush_letters()
    if current_clause:
        clauses.append(current_clause)

    return resolved, clauses, any_uncertain


def _format_sentence_case(text: str, *, punctuation: str = ".") -> str:
    cleaned = " ".join(text.strip().split())
    if not cleaned:
        return ""
    if cleaned[-1] in {".", "?", "!"}:
        return cleaned[0].upper() + cleaned[1:]
    return cleaned[0].upper() + cleaned[1:] + punctuation


def _translate_clause_asl(tokens: Sequence[SignedTokenEvent]) -> tuple[str, DraftAttribution]:
    """Transform an ASL gloss sequence respecting ASL topic-comment, WH-final, and NMS markers."""
    if len(tokens) == 1 and tokens[0].kind == "shortcut":
        return _format_sentence_case(tokens[0].display_text, punctuation="."), "recognized_raw"

    words = [t.display_text.strip() for t in tokens if t.display_text.strip()]
    upper = [w.upper() for w in words]
    has_q_nms = any(t.question_nms for t in tokens)
    has_neg_nms = any(t.negation_nms for t in tokens)

    if not upper:
        return "", "recognized_raw"

    # Preserve pre-formed multi-word everyday/shortcut utterances directly when stand-alone
    if len(tokens) == 1 and len(words[0].split()) > 1:
        punct = "?" if has_q_nms else "."
        return _format_sentence_case(words[0], punctuation=punct), "recognized_raw"

    # ASL WH-final clause reordering: e.g. ["YOU", "GO", "WHERE"] -> "Where are you going?"
    if len(upper) >= 2 and upper[-1] in _WH_WORDS_ASL:
        wh = upper[-1].capitalize()
        rest = [_PRONOUN_SUBJECT_MAP.get(w, w.lower()) for w in upper[:-1]]
        if rest == ["you", "name"] or rest == ["your", "name"]:
            return f"{wh} is your name?", "structured_linguistic_draft"
        if len(rest) == 2 and rest[0] == "you":
            return f"{wh} do you {rest[1]}?", "structured_linguistic_draft"
        return f"{wh} {' '.join(rest)}?", "structured_linguistic_draft"

    # ASL time-first topic fronting: e.g. ["TODAY", "ME", "WORK"] -> "Today, I work."
    prefix = ""
    core = list(upper)
    if len(core) >= 3 and core[0] in _TIME_WORDS:
        prefix = f"{core[0].capitalize()}, "
        core = core[1:]

    # ASL possessive/introduction pattern: ["NAME", "ME", "ALEX"] -> "My name is Alex."
    if len(core) == 3 and core[0] == "NAME" and core[1] in {"ME", "MY"}:
        name_val = words[-1] if len(words) >= 3 else core[2].capitalize()
        return _format_sentence_case(f"{prefix}my name is {name_val}"), "structured_linguistic_draft"

    # Negation via trailing NOT/NO or head-shake NMS
    negated = has_neg_nms or (len(core) >= 2 and core[-1] in {"NOT", "NO"})
    if len(core) >= 2 and core[-1] in {"NOT", "NO"}:
        core = core[:-1]

    mapped = [_PRONOUN_SUBJECT_MAP.get(w, w.lower()) for w in core]
    if negated and len(mapped) >= 2:
        subj = mapped[0]
        verb = mapped[1]
        tail = " ".join(mapped[2:])
        phrase = f"{prefix}{subj} do not {verb}" + (f" {tail}" if tail else "")
        return _format_sentence_case(phrase, punctuation="?" if has_q_nms else "."), "structured_linguistic_draft"

    if has_q_nms:
        if len(mapped) == 2 and mapped[0] in {"you", "You"}:
            return _format_sentence_case(f"{prefix}are you {mapped[1]}", punctuation="?"), "structured_linguistic_draft"
        return _format_sentence_case(prefix + " ".join(mapped), punctuation="?"), "structured_linguistic_draft"

    if len(mapped) == 1:
        return mapped[0].upper() if mapped[0].isupper() else _format_sentence_case(mapped[0]), "recognized_raw"

    return _format_sentence_case(prefix + " ".join(mapped)), "structured_linguistic_draft"


def _translate_clause_isl(tokens: Sequence[SignedTokenEvent]) -> tuple[str, DraftAttribution]:
    """Transform an ISL gloss sequence respecting ISL SOV word order & final negation/WH cues."""
    if len(tokens) == 1 and tokens[0].kind == "shortcut":
        return _format_sentence_case(tokens[0].display_text, punctuation="."), "recognized_raw"

    words = [t.display_text.strip() for t in tokens if t.display_text.strip()]
    upper = [w.upper() for w in words]
    has_q_nms = any(t.question_nms for t in tokens)
    has_neg_nms = any(t.negation_nms for t in tokens)

    if not upper:
        return "", "recognized_raw"

    if len(tokens) == 1 and len(words[0].split()) > 1:
        punct = "?" if has_q_nms else "."
        return _format_sentence_case(words[0], punctuation=punct), "recognized_raw"

    # ISL final negation: ["I", "WATER", "WANT", "NO"] or head shake
    negated = has_neg_nms or (len(upper) >= 2 and upper[-1] in {"NO", "NOT", "NEVER"})
    core = list(upper[:-1]) if (len(upper) >= 2 and upper[-1] in {"NO", "NOT", "NEVER"}) else list(upper)

    # ISL WH-final: ["YOU", "WHERE"] / ["YOU", "NAME", "WHAT"]
    if len(core) >= 2 and core[-1] in _WH_WORDS_ISL:
        wh = core[-1].capitalize()
        rest = [_PRONOUN_SUBJECT_MAP.get(w, w.lower()) for w in core[:-1]]
        if rest == ["You", "name"] or rest == ["you", "name"]:
            return f"{wh} is your name?", "structured_linguistic_draft"
        return _format_sentence_case(f"{wh} {' '.join(rest)}", punctuation="?"), "structured_linguistic_draft"

    # ISL canonical SOV reordering: [Subject, Object, Verb] -> "Subject verb object."
    if len(core) == 3 and core[0] in _PRONOUN_SUBJECT_MAP:
        subj = _PRONOUN_SUBJECT_MAP[core[0]]
        obj = core[1].lower()
        verb = core[2].lower()
        if negated:
            return _format_sentence_case(f"{subj} do not {verb} {obj}", punctuation="?" if has_q_nms else "."), "structured_linguistic_draft"
        return _format_sentence_case(f"{subj} {verb} {obj}", punctuation="?" if has_q_nms else "."), "structured_linguistic_draft"

    mapped = [_PRONOUN_SUBJECT_MAP.get(w, w.lower()) for w in core]
    if negated and len(mapped) >= 2:
        phrase = f"{mapped[0]} do not {' '.join(mapped[1:])}"
        return _format_sentence_case(phrase, punctuation="?" if has_q_nms else "."), "structured_linguistic_draft"

    if len(mapped) == 1:
        return _format_sentence_case(mapped[0], punctuation="?" if has_q_nms else "."), "recognized_raw"

    return _format_sentence_case(" ".join(mapped), punctuation="?" if has_q_nms else "."), "structured_linguistic_draft"


class LinguisticSentenceTranslator:
    """Maintains separated ASL vs ISL 5-layer signing translation state with explicit confirmation."""

    def __init__(self, *, language: SignLanguageCode = "ASL") -> None:
        self.language: SignLanguageCode = language
        self._events: list[SignedTokenEvent] = []
        self._pose_status: str = "idle"

    def set_language(self, language: SignLanguageCode) -> None:
        if language != self.language:
            self.language = language
            self._events.clear()

    def set_pose_status(self, status: str) -> None:
        self._pose_status = status

    def add_event(self, event: SignedTokenEvent) -> FiveLayerTranslationResult:
        self._events.append(event)
        return self.build()

    def clear(self) -> FiveLayerTranslationResult:
        self._events.clear()
        return self.build()

    def undo_last(self) -> FiveLayerTranslationResult:
        if self._events:
            self._events.pop()
        return self.build()

    def build(self) -> FiveLayerTranslationResult:
        resolved, clauses, any_uncertain = normalize_sequence_events(self._events)
        clause_texts: list[str] = []
        attribution: DraftAttribution = "recognized_raw"

        translator_fn = _translate_clause_asl if self.language == "ASL" else _translate_clause_isl
        for clause in clauses:
            text, attr = translator_fn(clause)
            if text:
                clause_texts.append(text)
                if attr == "structured_linguistic_draft":
                    attribution = "structured_linguistic_draft"

        sentence = " ".join(clause_texts).strip()
        raw_tokens = [e.display_text.strip() or e.gloss for e in resolved if e.kind != "pause"]
        raw_summary = " ".join(raw_tokens)
        confs = [e.confidence for e in resolved if e.kind != "pause"]
        mean_conf = float(sum(confs) / len(confs)) if confs else 0.0

        return FiveLayerTranslationResult(
            language=self.language,
            layer1_pose_status=self._pose_status,
            layer2_completed_signs=[e.to_dict() for e in resolved],
            layer3_sequence_tokens=raw_tokens,
            layer4_clauses=clause_texts,
            layer5_sentence_draft=sentence,
            raw_token_summary=raw_summary,
            attribution=attribution,
            confidence=mean_conf,
            has_uncertain_tokens=any_uncertain,
            requires_human_confirmation=True,
        )
