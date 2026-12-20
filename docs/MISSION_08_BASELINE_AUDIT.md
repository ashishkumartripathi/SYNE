# Mission 08 — Baseline & Architecture Audit

**Workspace:** `K:\All Project - One Place\SIGN LANGUAGE\Sign Language Gesture Recognition Prototype`  
**Branch:** `feature/signary-3d-experience`  
**Base Commit (`HEAD`):** `d2c46906e00ea2c8c64aab47c42c44e40145455d`  
**`scripts/run.ps1` SHA-256:** `782A6525DA86E6563BC5874C182C3D1CCEEC80BEB3B8A08656797885985A2578` (verified byte-identical)

---

## 1. Baseline Test & Build Inventory

- **Frontend TypeScript (`npx tsc --noEmit -p tsconfig.app.json`):** Passed (`exit 0`)
- **Frontend Tests (`npx vitest run`):** `8` test files, `33/33` passing (`temporalCommitter`, `ballPhysics`, `signAnimations`, `transcript`, `RecognitionApp`, `RecognitionApp.walkthrough`, `RecognitionApp.confirmation`, `LandingPage`)
- **Frontend Production Build (`npm run build`):** Emitted cleanly into `backend/frontend_dist/` (`exit 0`)
- **Backend Tests (`pytest -q`):** `119/119` passing (`exit 0`, including `test_temporal_training_pipeline.py`)

---

## 2. Presenter Asset & Animation Inventory

- **Michelle (`female`):** [`frontend/public/models/michelle.glb`](file:///k:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/frontend/public/models/michelle.glb) (`3,276,888` bytes, Mixamo `Ch03`, 67 skeletal nodes including 42 left/right hand & finger bones, `0` facial morphs).
- **Liam (`male`):** Asset absent at `frontend/public/models/male_presenter.glb`. Cached non-production candidates inspected earlier (`Soldier.glb` armored trooper, `jay.glb` 3.2-head cap/shades character, `m2m_human_model.glb` gray mannequin, `rpm_halfbody.glb` half-body torso) fail parity & proportion standards and are excluded honestly.
- **Animations ([`signAnimations.ts`](file:///k:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/frontend/src/lib/signAnimations.ts)):**
  - `12` validated static pose definitions matching `landmark_core`.
  - `my_name_is` and `thank_you` marked explicitly `available: false`.
- **Phase B Gap Identified:** `/app` Studio `PresenterViewport` currently lacks Pause / Replay / 0.5× Slow playback controls, explicit visible communication state badges (`Idle`, `Signing`, `Speaking`), high-contrast non-color status icons, and aria-live announcements.

---

## 3. Baseline Recognition Architecture (`landmark_core` & `landmark_features`)

- **Input Representation ([`landmark_features.py`](file:///k:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/backend/app/vision/landmark_features.py)):** 21 `(x, y, z)` MediaPipe HandLandmarker coordinates normalized by frame aspect ratio (`iso[:, 0] *= aspect_ratio`, `iso[:, 2] *= aspect_ratio`), wrist-centered, scaled by `max(palm_len_3d, palm_width_3d, 1e-4)`, 2D rotated onto `(0, -1)`, handedness-mirrored into canonical right-hand space (`79`-dim ML vector + invariant ratios).
- **Geometric Classifier Rules ([`landmark_classifier.py`](file:///k:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/backend/app/vision/landmark_classifier.py)):** Conjunctive scoring (`0.55 * mean + 0.45 * min`) across 12 classes -> sharpened temperature `logits * 10` softmax against `0.55` OOD anchor residual.
- **Decision & Stability Gates:** `top_raw >= 0.72`, `calibrated_top_prob >= 0.62`, `margin >= 0.08`, `calibrated_margin >= 0.14`; `transcript.ts` requires `3` consecutive matching frames (`4 fps`) and `1.1 s` / hand-release cooldown.
- **Identified Gaps for Phase C & D:**
  1. `four_fingers` vs `open_palm` margin competition when thumb extension sits near `0.50–0.62` (`_range_score(t, 0.0, 0.52)` keeps scoring `~0.50` up to `t = 0.65`).
  2. `closed_fist` vs tilted `thumbs_up` / `thumbs_down` margin sensitivity under loose thumb tucking.
  3. `extract_landmark_features` accepts exploded out-of-range coordinates (`|coord| > 2.0`) or zero-length finger spans without explicit structural rejection.
  4. `evaluate_landmarks.py` currently omits explicit confidence distribution quartiles (`min`, `p25`, `median`, `p75`, `max`, `mean`) and participant leakage / pending human dataset status reporting.
  5. `temporal_features.py` tracks sliding-window kinematics without explicit active-motion onset/offset span (`boundary_detection`) and unified 5-state classification categories (`static_verified`, `motion_awaiting_validation`, `incomplete_sequence`, `unrecognized`, `experimental_model_output`).

---

## 4. Vocabulary vs Implementation Mapping

- **12 Active `landmark_core` Rules:** `open_palm` (`HELLO` shortcut), `closed_fist` (`STOP` shortcut), `thumbs_up` (`YES` shortcut), `thumbs_down` (`NO` shortcut), `ok_sign` (`OK`), `peace_sign` (`PEACE`), `pointing_index` (`ATTENTION`), `three_fingers` (`THREE`), `four_fingers` (`FOUR`), `i_love_you` (`I LOVE YOU`), `call_me` (`CALL`), `l_sign` (`SPACE`).
- **19 Target Vocabulary Audit (`REFERENCE_VOCABULARY_19`):**
  - Only `i_love_you` is unambiguously statically valid in true ASL correspondence.
  - `stop` has orientation caveat (`closed_fist` active alias).
  - `hello`, `yes`, `no` work as documented static convenience aliases (`open_palm`, `thumbs_up`, `thumbs_down`), while authentic ASL dynamic forms require motion/head anchors.
  - All other dynamic/body-anchored targets (`my_name_is`, `thank_you`, `help`, `please`, `sorry`, `pain`, `eat`, `drink`, `more`, `bathroom`, `how`, `what`, `where`, `when`) are NOT claimed live without human-validated temporal evidence.
