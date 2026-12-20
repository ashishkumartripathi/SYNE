# Signary 3D Experience — Evaluator & Demo Guide

**Recommended Demonstration URL:** `http://127.0.0.1:8000` (default via `scripts/run.ps1` / `backend/run.py`) or `http://127.0.0.1:8088` (verified side-by-side instance when port `8000` is occupied).

---

## 1. How to Launch Locally

Ensure the production frontend is built into `backend/frontend_dist/` (already built and verified):

```powershell
# From repository root (K:\All Project - One Place\SIGN LANGUAGE\Sign Language Gesture Recognition Prototype)
.\.venv\Scripts\python.exe backend\run.py
```

Optional port override (if port `8000` is already in use):

```powershell
$env:SIGNARY_HOST = '127.0.0.1'
$env:SIGNARY_PORT = '8088'
.\.venv\Scripts\python.exe backend\run.py
```

*(Note: To use Dataset Capture & Model Promotion on `/dataset`, start with `$env:SIGNARY_ENABLE_DATA_CAPTURE = 'true'`.)*

---

## 2. Pages & Endpoints to Demonstrate

| Route | Purpose |
|---|---|
| `/` | Light-themed Signary landing page with 3D human presenter, interactive particles, sign posture preview bar, live inference widget, vocabulary scope, honesty limits, accessibility & privacy overview |
| `/app` | Recognition Studio: camera / image upload, engine selector (`landmark_core`, `landmark_ml`, diagnostic `asl_cnn`), 4-stage pipeline bar, confidence + margin thresholds, editable transcript, session history, and simulated Evaluator Guide |
| `/dataset` | Operator Dataset Studio: consent-gated local sample collection, group-split training, F1 promotion gate, and model registry |
| `/api/docs` | Interactive OpenAPI 3.1 / Swagger UI generated from FastAPI |
| `/api/v1/health` | Runtime health JSON verifying MediaPipe Hand Landmarker + classifiers |

---

## 3. What Works Offline vs With Camera

- **Works cleanly without webcam hardware:**
  - Full landing page + 3D character (`michelle.glb` bundled locally in `/models/michelle.glb`) + localized interactive particle field.
  - Sign posture preview playback (`HELLO`, `PEACE`, `OK`, `YES`, `I LOVE YOU`, plus `Pause`, `Replay`, `0.5x slow`, and unavailable phrase inspection).
  - Real `Upload` recognition via `POST /api/v1/predict/image` on `/` and `/app` using PNG/JPEG/WebP/BMP hand photos.
  - Simulated **Evaluator guide** walkthrough in `/app` showing how acceptance, 3-frame commit, weak-margin rejection, and `no_hand` behave.
  - Read-only Model Registry inspection on `/dataset` and Swagger UI at `/api/docs`.
- **Requires browser webcam access:**
  - Live `4 fps` webcam streaming on `/app` (`camera` mode) and `/` Live Demo (`Camera` tab), plus webcam sample capture in `/dataset`.

---

## 4. Short Evaluator Presentation Sequence (3–4 Minutes)

1. **Open `/` (Hero & 3D Presenter):** Highlight **"Communication, made more accessible."**, move your pointer near the 3D character to demonstrate restrained localized particle displacement, and click **`PEACE`**, **`OK`**, **`0.5x slow`**, and **`THANK YOU · Unavail.`** to demonstrate honest scope enforcement.
2. **Scroll to `#demo` & `#vocabulary`:** Show that live inference calls FastAPI (`API online · signary-landmark-core-v1`) and review the 12 static geometric gestures vs out-of-scope dynamic ASL phrases.
3. **Navigate to `/app` (Recognition Studio):**
   - Point out the 4-stage telemetry header (`1. Input source -> 2. Active model -> 3. Policy gate -> 4. Output state`).
   - Open **`Evaluator guide`** (`Step 1`–`Step 4`) to explain three-frame stability and rejection rules cleanly without affecting live transcript state.
   - Switch to **`upload`** mode (or grant webcam permission) to run real inference, inspect candidate bars + `conf`/`margin` thresholds, edit the transcript, and test **`Replay / Speak`**.
4. **Visit `/dataset` & `/api/docs`:** Show explicit local consent gating, blocked `signary-cnn-v1` (`3.85%` eval), and typed FastAPI OpenAPI contracts.

---

## 5. Known Limitations to Mention Proactively

- Signary recognises **12 single-hand static gestures** via `landmark_core`; it does not recognise motion-dependent signs, two-handed signs, or continuous grammar.
- `michelle.glb` has zero facial morph targets (`morphs: 0`), so blinking and lip movement are intentionally omitted.
- Live WebGL requires browser GPU/WebGL support; headless/restricted environments cleanly display the 2D landmark architectural fallback.
