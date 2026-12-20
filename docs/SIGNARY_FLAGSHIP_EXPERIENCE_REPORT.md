# Signary — Flagship Human Experience & Motion Recognition Report

**Repository:** `SIGN`  
**Branch:** `feature/signary-3d-experience`  
**Base Commit (`HEAD`):** `d2c46906e00ea2c8c64aab47c42c44e40145455d`  
**Workspace:** `K:\All Project - One Place\SIGN LANGUAGE\Sign Language Gesture Recognition Prototype`

---

## 1. Architecture & Product Changes Summary

### 1.1 Existing Functionality Preservation
All existing core functionality remains intact and unmodified in behavior:
- **12 static gestures (`landmark_core`):** `open_palm` (`HELLO`), `closed_fist` (`STOP`), `thumbs_up` (`YES`), `thumbs_down` (`NO`), `ok_sign` (`OK`), `peace_sign` (`PEACE`), `pointing_index` (`ATTENTION`), `three_fingers` (`THREE`), `four_fingers` (`FOUR`), `i_love_you` (`I LOVE YOU`), `call_me` (`CALL`), `l_sign` (`SPACE`).
- MediaPipe 21-landmark extraction, normalization, geometric rules, confidence (`>= 0.62`) and margin (`>= 0.14`) gates, 3-frame stability confirmation (`transcript.ts`), privacy/consent audit trails, and `scripts/run.ps1` (`SHA-256: 782A6525DA86E6563BC5874C182C3D1CCEEC80BEB3B8A08656797885985A2578`) are preserved unchanged.

### 1.2 Dual-Presenter System & Missing Male Asset Reporting ([`presenter.tsx`](file:///k:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/frontend/src/lib/presenter.tsx), [`PresenterSwitcher.tsx`](file:///k:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/frontend/src/components/PresenterSwitcher.tsx), [`PresenterViewport.tsx`](file:///k:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/frontend/src/components/PresenterViewport.tsx))
- **Persistent preference:** Selected presenter (`female` | `male`) persists in `localStorage` (`signary.presenter.v1`) across `/` and `/app`.
- **Female Presenter (`Michelle`):** Active via [`michelle.glb`](file:///k:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/frontend/public/models/michelle.glb) (`mrdoob/three.js` Mixamo rig, 67 nodes / 42 hand/finger bones, `0` facial morphs).
- **Male Presenter (`Liam`) Asset Dependency:** After inspecting cached assets (`Soldier.glb` armored visor trooper, `jay.glb` 3.2-head stylized skater in cap & sunglasses, `m2m_human_model.glb` untextured mannequin, `rpm_halfbody.glb` half-body torso) and encountering upstream GitHub TLS timeouts (`_ssl.c:1015`), no visually consistent, adult-proportioned, everyday-clothed male rigged GLB matching `michelle.glb` was available. Per Section 5, Signary refuses to ship a mismatched placeholder: selecting `Liam` renders a transparent missing-asset dependency state and automatically activates once a matching GLB is placed at `frontend/public/models/male_presenter.glb`.

### 1.3 Natural Vital Animation & Restrained Speech Animation ([`HeroHumanModel.tsx`](file:///k:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/frontend/src/landing/HeroHumanModel.tsx))
- **Natural idle cadence:** Chest breathing (`Spine1`/`Spine2`), gentle asymmetric standing weight shift (`Hips`/`Spine`), relaxed left-arm sway, micro head gaze movement, and pointer parallax.
- **Restrained speech animation:** When `speaking === true`, Michelle performs an attentive conversational head nod, slight chest lean, and subtle left-arm gesture cadence. No fake phoneme lip synchronization is claimed or synthesized because `michelle.glb` contains `0` facial morph targets.

### 1.4 `/app` Presenter Integration & Mandatory Confirmation Workflow ([`RecognitionApp.tsx`](file:///k:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/frontend/src/app/RecognitionApp.tsx), [`ConfirmationCard.tsx`](file:///k:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/frontend/src/app/ConfirmationCard.tsx), [`useSpeech.ts`](file:///k:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/frontend/src/lib/useSpeech.ts))
- Raw predictions are **never spoken automatically**.
- Live camera predictions require stability gating (`3` consecutive matching frames in `landmark_core`/`landmark_ml`, `2` confirmations in `landmark_temporal`), and accepted uploads queue cleanly into `pendingConfirm`.
- The user explicitly clicks **`Confirm & speak`** (committing cleanly to editable transcript + session history and triggering `speechSynthesis` + Presenter speaking cadence), **`Reject`** (discarding cleanly), **`Retry`** (resetting streak), or **`Replay last`**, with speech mute/voice/speed (`0.75×`, `1.0×`, `1.2×`) and unsupported-browser fallback.

---

## 2. Honest Status Across All 19 Target Expressions

| Expression | Category | Hands | Anchors Needed | Current Shipped Status | Honest Notes |
| --- | --- | --- | --- | --- | --- |
| **Hello** | Dynamic / Alias | 1 | Forehead/temple | `Static alias (open_palm -> HELLO)` | Static rule triggers on open palm; authentic temple-wave ASL form awaits pose/body context + human temporal footage |
| **My Name Is** | Multi-sign Phrase | 2 | Chest | `Blocked (phrase & body locus)` | Multi-sign phrase (`MY` chest tap + two-hand `NAME`); unavailable in hero & static pipelines |
| **Thank You** | Dynamic + Locus | 1 | Chin | `Blocked (body locus + motion)` | Explicitly disabled in Hero preview (`Unavailable sequence`); requires chin anchor & downward trajectory |
| **Yes** | Static Alias / Dynamic | 1 | — | `Static alias (thumbs_up -> YES)` | Works statically on thumbs-up trigger; ASL nodding S-fist requires temporal sequence data |
| **No** | Static Alias / Dynamic | 1 | — | `Static alias (thumbs_down -> NO)` | Works statically on thumbs-down trigger; ASL finger-snap requires temporal sequence data |
| **Help** | Dynamic | 2 | — | `Temporal pipeline ready (untrained)` | Two-hand lift modeled in `landmark_temporal`; unpromoted until consented human data passes F1 gate |
| **Please** | Dynamic + Locus | 1 | Chest | `Blocked (chest locus + motion)` | Requires circular palm rubbing on torso beyond MediaPipe Hands alone |
| **Sorry** | Dynamic + Locus | 1 | Chest | `Blocked (chest locus + motion)` | Requires circular fist rubbing on torso beyond MediaPipe Hands alone |
| **Stop** | Static Caveated | 1 | Palm normal | `Static active (closed_fist -> STOP)` | Active on `closed_fist` shortcut; upright flat palm distinguishes orientation caveats |
| **I Love You** | Static | 1 | — | `Verified Static (i_love_you)` | Unambiguously supported single-hand shape (`landmark_core`) |
| **Pain** | Dynamic | 2 | — | `Temporal pipeline ready (untrained)` | Two-hand alternating twist modeled in `landmark_temporal`; unpromoted awaiting human sequences |
| **Eat** | Dynamic + Locus | 1 | Mouth | `Blocked (mouth locus + motion)` | Requires mouth proximity anchor |
| **Drink** | Dynamic + Locus | 1 | Mouth | `Blocked (mouth locus + motion)` | Requires mouth/chin tilt anchor |
| **More** | Dynamic | 2 | — | `Temporal pipeline ready (untrained)` | Two-hand tapping modeled in `landmark_temporal` with 2-hand enforcement; tested on synthetic splits |
| **Bathroom** | Dynamic | 1 | — | `Temporal pipeline ready (untrained)` | Shaking sequence modeled in `landmark_temporal`; tested on synthetic splits |
| **How** | Dynamic | 2 | — | `Temporal pipeline ready (untrained)` | Two-hand rotational sequence modeled in `landmark_temporal`; unpromoted awaiting human sequences |
| **What** | Dynamic | 2 | — | `Temporal pipeline ready (untrained)` | Upturned oscillating palms modeled in `landmark_temporal`; unpromoted awaiting human sequences |
| **Where** | Dynamic | 1 | — | `Temporal pipeline ready (untrained)` | Oscillating index sequence modeled in `landmark_temporal`; tested on synthetic splits |
| **When** | Dynamic | 2 | — | `Temporal pipeline ready (untrained)` | Dominant index circling non-dominant index modeled in `landmark_temporal` |

Additional auxiliary static classes remain active cleanly: **OK** (`ok_sign`), **PEACE** (`peace_sign`), **ATTENTION** (`pointing_index`), **THREE** (`three_fingers`), **FOUR** (`four_fingers`), **CALL** (`call_me`), and **SPACE** (`l_sign`).

---

## 3. Motion-Aware Sequence Architecture & Dataset Evaluation

- **Runtime Sequence Inference ([`services.py`](file:///k:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/backend/app/services.py), [`temporal_classifier.py`](file:///k:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/backend/app/vision/temporal_classifier.py), [`routes.py`](file:///k:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/backend/app/routes.py)):**
  - `POST /api/v1/predict/sequence` buffers chronological frames (`windowSize = 20`, `minFrames = 8`), tracks 1 or 2 hands (`_assign_hand_slots`), computes 30-dimensional dual-hand kinematic features (`extract_window_kinematics`), and routes to a promoted validated `TemporalSequenceClassifier` when active in `ModelRegistry` (`landmark_temporal`), or fails closed on `TemporalFoundationRecognizer` (`temporal_model_untrained`) when unpromoted.
  - Enforces explicit failure states: `no_hand_detected`, `insufficient_temporal_window`, `interrupted_hand_dropout`, `missing_second_hand_for_two_hand_sign`, `insufficient_motion`, `low_confidence`, `ambiguous_margin`.
  - Frontend [`useRecognition.ts`](file:///k:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/frontend/src/lib/useRecognition.ts) streams sliding sequence steps to `/api/v1/predict/sequence` whenever `landmark_temporal` is selected in `/app`.
- **Participant-Disjoint Training & Promotion Gates ([`train_temporal.py`](file:///k:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/backend/training/train_temporal.py), [`dataset_routes.py`](file:///k:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/backend/app/dataset_routes.py), [`DatasetStudio.tsx`](file:///k:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/frontend/src/pages/DatasetStudio.tsx)):**
  - `POST /api/v1/dataset/temporal/{dataset_id}/train` splits strictly by `participant_id` via `split_participant_dataset` (zero cross-participant/sequence leakage), selects candidate pipelines solely on `val`, and gates promotion on held-out `test` macro-F1, OOD false acceptance rate, and **per-class F1 thresholds** alongside full confusion matrices and class balance reports.
  - Default production `backend/models/registry.json` keeps `"landmark_temporal": null` honestly unpromoted until consented human sequence recordings are collected and verified.

---

## 4. Subtle Ambient Physics Ball ([`ballPhysics.ts`](file:///k:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/frontend/src/lib/ballPhysics.ts), [`AmbientPhysicsBall.tsx`](file:///k:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/frontend/src/components/AmbientPhysicsBall.tsx))

- Implements continuous `requestAnimationFrame` simulation in a `pointer-events-none fixed inset-0 z-0` canvas strictly behind page content (`z-10`).
- Includes gravity (`210 px/s²`), wall/floor restitution (`0.78`), velocity damping (`0.992`), `maxDt = 0.05 s` stability clamping, gentle low-energy impulse sustain, `visibilitychange` pausing, `prefers-reduced-motion: reduce` disablement, and soft blue/white/orange radial shading (`opacity = 0.34`).

---

## 5. Verification Results & Browser Status

| Verification Check | Observed Scope | Outcome |
| --- | --- | --- |
| `npx tsc --noEmit -p tsconfig.app.json` | Frontend TypeScript compiler | Passed (`exit 0`) |
| `npx vitest run` | `8` test files (`ballPhysics`, `temporalCommitter`, `transcript`, `signAnimations`, `RecognitionApp`, `RecognitionApp.walkthrough`, `RecognitionApp.confirmation`, `LandingPage`) | Passed (`33/33` tests) |
| `npm run build` (`tsc -b && vite build`) | Production SPA build -> `backend/frontend_dist/` | Passed (`exit 0`) |
| `.venv\Scripts\python.exe -m pytest -q` (in `backend/`) | Complete backend suite including new `test_temporal_training_pipeline.py` | Passed (`119/119` tests) |
| Live FastAPI checks (`http://127.0.0.1:8088`) | `/`, `/app`, `/dataset`, `/api/v1/health`, `/api/v1/model/info`, `/api/v1/gestures?engine=landmark_core`, `/api/v1/gestures?engine=landmark_temporal`, `/models/michelle.glb` | All returned `HTTP 200` |

### Real-Browser Screenshot & Console Verification Block
Chrome DevTools MCP (`browser` subagent) could **not** connect on this host because `C:\Users\ashis\AppData\Local\Google\Chrome\User Data\DevToolsActivePort` does not exist (Chrome remote debugging `chrome://inspect/#remote-debugging` is disabled), and `playwright` is not installed locally. Live browser screenshots across desktop/tablet/mobile viewports therefore remain unverified and require Chrome remote debugging to be enabled first.

---

## 6. Local Launch Command, Verified URLs & Evaluator Sequence

### Launch Command
```powershell
Set-Location 'K:\All Project - One Place\SIGN LANGUAGE\Sign Language Gesture Recognition Prototype'
powershell -ExecutionPolicy Bypass -File .\scripts\run.ps1
```
*(Currently running live for evaluation at port `8088`:)*
- **Landing Page:** http://127.0.0.1:8088/
- **Recognition Studio:** http://127.0.0.1:8088/app
- **Dataset Studio:** http://127.0.0.1:8088/dataset
- **Health API:** http://127.0.0.1:8088/api/v1/health

### Evaluator Demonstration Sequence
1. Open `/` — inspect Michelle performing validated static signs (`HELLO`, `PEACE`, `OK`, `THUMBS UP`, `I LOVE YOU`), verify `THANK YOU · Unavail.` stays blocked, switch presenter to `Liam` to observe the honest missing-GLB dependency notice and restore `Michelle`, and observe the subtle physics ball roaming gently behind page content.
2. Scroll through the 4-node inference workflow (`Gesture -> Landmarks -> Recognition -> Text`) and the 12 static + 19-expression target vocabulary showcase.
3. Click **`Launch Sign Recognition`** to open `/app` — switch to `upload` or enable the webcam, present/upload a clear open-palm image, verify **`Confirmed candidate: HELLO`** waits in Pending Confirmation without premature speech, click **`Confirm & speak`** (hearing Michelle speak `HELLO` with restrained speaking cadence and appending `HELLO` to the transcript), test **`Reject`** / **`Retry`**, and inspect **`Motion Sequence`** streaming (`/api/v1/predict/sequence`).
4. Open `/dataset` (`Motion Sequences (19)` tab) to inspect participant enrollment, `temporal_training` consent gating, 16-frame sequence start/stop controls, participant-disjoint evaluation, and per-class F1 promotion gates.
