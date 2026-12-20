# ADR-009: Signed Multi-Language Packs & Vocabulary Versioning

- **Status:** `Proposed` *(Draft recommendation — awaiting owner approval)*

## 1. Context
Vocabulary definitions, meanings, SVG handshapes, and 3D bone pose targets are currently coupled and hardcoded across Python ([`backend/app/vocabulary.py`](../../../backend/app/vocabulary.py) `CORE_LANDMARK_VOCABULARY`, `REFERENCE_VOCABULARY_19`) and TypeScript ([`signAnimations.ts`](../../../frontend/src/lib/signAnimations.ts), [`HandGlyphSvg.tsx`](../../../frontend/src/components/HandGlyphSvg.tsx)), even though temporal sessions already store metadata fields `sign_language` (`"ASL"`) and `vocabulary_id`.

## 2. Problem
Supporting multiple independently defined signed languages (e.g., ASL, ISL, BSL, regional varieties, or user custom lexicons) and personalized spoken pronunciation aliases requires decoupling vocabulary presentation and 3D demonstration packs cleanly from model weights while preserving honest capability tags (`verified` vs. `awaiting evaluation`).

## 3. Options Considered
1. **Hardcode extra language dictionaries inside app JS/Python bundles:** Requires app binary updates for every vocabulary fix or new language pack.
2. **Allow arbitrary raw HTML/SVG strings embedded inside untrusted JSON uploads:** Severe stored XSS vulnerability if user packs render directly inside the React DOM.
3. **Versioned Language-Pack Bundles (`LanguagePackManifest v1`) + Data-Driven Pose/Glyph Schemas:** Define portable packs (`packId`, `signLanguage`, `region`, `semver`, `entries[]` referencing parameterized JSON 21-point coordinates, declarative Mixamo bone-Euler pose keyframes, localized text strings, speech pronunciation aliases, and explicit `capabilityStatus`), cryptographically signed alongside compatible `.onnx` model IDs.

## 4. Recommended Decision
Adopt **Option 3 (Declarative Data-Driven Versioned Language Packs)** using numeric 21-point arrays & bone pose JSON rather than raw SVG/HTML execution.

## 5. Consequences
- Positive: Enables dynamic language switching in Landing Flashcards, Studio, and Custom Studio cleanly without touching code; supports custom speech aliases per user.
- Negative: Refactoring `CORE_LANDMARK_VOCABULARY` + `signAnimations.ts` callers (`M7`); must strictly bind every pack class to honest `modelSupport` capability badges so installing a dictionary pack never falsely implies model accuracy!

## 6. Security Implications
- Rendering 21 normalized numeric keypoints through `HandGlyphSvg` prevents arbitrary SVG `<script>`/`onload` XSS attacks cleanly; official packs verify via Ed25519 signatures.

## 7. Dependencies
- `ADR-001` (Contract `languagePackId`), `ADR-005` (Signed bundles), `M7`.

## 8. Verification Criteria
- Switching active language packs cleanly updates `/app`, Vocabulary Deck/Quiz, and TTS output; automated sanitizer tests reject invalid/XSS pack payloads (`M7`).
