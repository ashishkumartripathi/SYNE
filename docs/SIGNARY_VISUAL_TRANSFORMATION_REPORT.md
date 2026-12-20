# Signary — Visual Transformation Report

**Workspace:** `K:\All Project - One Place\SIGN LANGUAGE\Sign Language Gesture Recognition Prototype`  
**Branch:** `feature/signary-3d-experience`  
**Base Commit (`HEAD`):** `d2c46906e00ea2c8c64aab47c42c44e40145455d`  
**Preservation Check:** All backend Python recognition, MediaPipe extraction, dataset/privacy APIs, and tests remain unmodified. `scripts/run.ps1` SHA-256 verified unchanged (`782A6525DA86E6563BC5874C182C3D1CCEEC80BEB3B8A08656797885985A2578`).

---

## 1. Stage A — Root-Cause Audit Findings

1. **Hero 3D Camera Framing Defect (`Hero3DScene.tsx`):**
   - `Michelle.glb` (`Ch03` skinned mesh) spans `y = -0.0028` (shoes) to `y = 1.6616` (hair crown), with `mixamorigHips` at `y = 1.0263`, `mixamorigSpine2` at `y = 1.2239`, and `mixamorigHead` at `y = 1.3685`.
   - Previously `<Canvas camera={{ position: [0.06, 1.18, 2.05], fov: 36 }}>` did not aim the camera lookAt target, causing React Three Fiber to pitch downward toward `(0, 0, 0)` and clip everything above `y ≈ 0.75 m` (hips, torso, signing arm, hands, and head).
2. **Mixamo Sanitized Bone Lookup Defect (`HeroHumanModel.tsx`):**
   - `THREE.GLTFLoader` strips colons via `PropertyBinding.sanitizeNodeName` (`mixamorig:RightArm` becomes `mixamorigRightArm`).
   - `HeroHumanModel.tsx` queried `bones.get('mixamorig:LeftArm')` and `bones.get('mixamorig:RightArm')`, returning `undefined` and leaving the character frozen in bind T-pose.
3. **Anatomical Thumb Orientation (`signAnimations.ts`):**
   - Verified world bone positions in Three.js showed `thumbs_down` placed the wrist inward with thumb tip above thumb CMC (`+Y`), rather than downward.
4. **Disconnected Hero Controls & Particle Depth (`HeroSceneWrapper.tsx`, `ParticleField.tsx`):**
   - Gesture selection sat in a detached card beneath the hero viewport, and particles spanned `z = -0.55..+0.10` across the character plane.
5. **Landing Storytelling & Empty-State Contrast (`Problem.tsx`, `Solution.tsx`, `HowItWorks.tsx`, `VocabularyShowcase.tsx`, `Stage.tsx`, `DatasetStudio.tsx`):**
   - Landing sections relied heavily on text cards without visual signal diagrams or hand-shape illustrations.
   - `/app` (`Stage.tsx`) and `/dataset` (`DatasetStudio.tsx`) displayed dark `bg-brand-900` voids when the camera or file upload was idle.

---

## 2. Implemented Fixes Across Stages B–F

### Stage C — 3D Presenter, Framing, Lighting, Grounding & Integrated Controls
- **[`Hero3DScene.tsx`](file:///k:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/frontend/src/landing/Hero3DScene.tsx):** Added `<CameraRig />` aiming camera `[0.16, 1.02, 4.02]` (`fov: 30`) directly at `[0, 0.72, 0.02]` with subtle damped pointer parallax, plus warm key light with tightened shadow frustum, cool fill, and rear rim separation light.
- **Verified Three.js Screen Projections (`aspect = 4 / 4.65`):**
  - Crown (`y = 1.665`): `x = 50.1%`, `y = 5.9%` from top
  - Head (`mixamorigHead`): `x = 50.0%`, `y = 19.6%`
  - Chest (`mixamorigSpine2`): `x = 50.0%`, `y = 26.3%`
  - Shoes sole (`y = 0`): `x = 50.0%`, `y = 82.7%` (anchored above the bottom integrated control dock)
- **[`HeroHumanModel.tsx`](file:///k:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/frontend/src/landing/HeroHumanModel.tsx):** Added colon/sanitized dual indexing for all `mixamorig*` bones, subtle asymmetric standing hips/spine contrapposto, softened PBR roughness (`>= 0.62`), raised root `y = 0.003` so shoes meet `y = 0`, and added a soft tonal studio plinth disc + ring + directional shadow catcher at `y = 0`.
- **[`signAnimations.ts`](file:///k:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/frontend/src/lib/signAnimations.ts):** Refined `thumbs_up` (`thumbDeltaY = +0.082 m`) and `thumbs_down` (`thumbDeltaY = -0.077 m`) forearm/wrist/thumb rotations; verified in Node Three.js.
- **[`ParticleField.tsx`](file:///k:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/frontend/src/landing/ParticleField.tsx):** Localized `112` subtle circular particles behind the upper torso (`y = 1.24`, `z = -0.56..-0.20`) so fingers and face remain completely clear.
- **[`HeroSceneWrapper.tsx`](file:///k:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/frontend/src/landing/HeroSceneWrapper.tsx):** Unified the 3D stage and frosted gesture selector dock (`HELLO`, `PEACE`, `OK`, `THUMBS UP`, `I LOVE YOU`, `THANK YOU · Unavail.`) plus compact top-right `Pause / Play`, `Replay`, and `0.5x slow` controls inside one continuous hero canvas frame.

### Stage B & D — Narrative Storytelling & Bespoke Hand Diagrams
- **[`HandGlyphSvg.tsx`](file:///k:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/frontend/src/components/HandGlyphSvg.tsx):** Built reusable 21-point MediaPipe anatomical SVG hand diagrams highlighting active fingertips (`#F28C28`) and skeletal joints (`#2463A6`) for every one of the 12 validated static signs.
- **[`Hero.tsx`](file:///k:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/frontend/src/landing/sections/Hero.tsx):** Updated eyebrow to `"Every gesture has something to say"` with concise editorial positioning aligned cleanly beside the 3D stage.
- **[`Problem.tsx`](file:///k:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/frontend/src/landing/sections/Problem.tsx):** Reframed around `"Communication barriers are real"` with a side-by-side `"Typical raw classifier"` vs `"Signary calibrated path"` visual integrity contrast card.
- **[`Solution.tsx`](file:///k:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/frontend/src/landing/sections/Solution.tsx):** Integrated `HandGlyphSvg`, normalized gate bar (`conf 0.89`, `margin +0.34`), and transcript flow schematic.
- **[`HowItWorks.tsx`](file:///k:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/frontend/src/landing/sections/HowItWorks.tsx):** Added a 4-stage flow schematic (`01 Gesture -> 02 Landmark analysis -> 03 Recognition -> 04 Text`) above the 6 architectural steps.
- **[`VocabularyShowcase.tsx`](file:///k:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/frontend/src/landing/sections/VocabularyShowcase.tsx):** Paired all 12 static vocabulary cards with their bespoke `HandGlyphSvg` diagrams and honest static-only boundary note.

### Stage E — `/app` Recognition Studio & `/dataset` Studio Redesign
- **[`Stage.tsx`](file:///k:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/frontend/src/app/Stage.tsx):** Replaced dark `bg-brand-900` idle camera/upload voids with a light studio onboarding canvas showing `<HandGlyphSvg />`, setup tips, and clear action buttons (`Enable camera` / `Upload image` / `Choose image`), switching smoothly to dark framing only during active camera/uploaded media display.
- **[`RecognitionPanel.tsx`](file:///k:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/frontend/src/app/RecognitionPanel.tsx):** Added status-tinted output display card highlighting recognized vs uncertain states cleanly.
- **[`DatasetStudio.tsx`](file:///k:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/frontend/src/pages/DatasetStudio.tsx):** Added a 4-step pipeline status strip (`Consent gate -> Subject capture -> Group-split eval -> Promotion gate`) and replaced the dark empty capture box with a light studio viewport displaying the selected target gesture glyph.

---

## 3. Automated Test, Build & Live Endpoint Verification

| Check | Scope | Result |
| --- | --- | --- |
| `npx tsc --noEmit -p tsconfig.app.json` | Frontend TypeScript typecheck | Passed (exit `0`) |
| `npx vitest run` | All 6 frontend unit & integration test files | Passed (`6` files, `28/28` tests) |
| `npm run build` (`tsc -b && vite build`) | Production bundle to `backend/frontend_dist/` | Passed (exit `0`) |
| `.venv\Scripts\python.exe -m pytest -q` (in `backend/`) | Complete backend test suite | Passed (`118/118`, exit `0`) |
| Node Three.js projection & pose script (`verify_stage_c.cjs`) | `michelle.glb` bone resolution, camera framing, thumbs pose Y deltas | Passed (exit `0`) |
| Live FastAPI checks (`http://127.0.0.1:8088`) | `/`, `/app`, `/dataset`, `/api/v1/health`, `/api/v1/gestures?engine=landmark_core`, `/models/michelle.glb` | All returned `HTTP 200` |

---

## 4. Stage G Real-Browser Inspection Status & Access Block

Real-browser visual inspection and screenshot capture via Chrome DevTools MCP (`browser` subagent) could **not** execute in this environment because Chrome remote debugging is not active on the host:

- Error returned by `chrome_devtools`: `Could not find DevToolsActivePort for chrome at C:\Users\ashis\AppData\Local\Google\Chrome\User Data\DevToolsActivePort` (`ENOENT`).
- `playwright` is not installed in either `.venv` or `frontend/node_modules`.

Per assurance policy, real-browser screenshot visual sign-off across desktop/tablet/mobile widths (`1920×1080`, `1440×900`, `1024×768`, `768×1024`, `390×844`, `360×800`) cannot be marked verified until Chrome remote debugging is enabled (`chrome://inspect/#remote-debugging`) and inspected.

---

## 5. Live Demonstration URLs

- **Landing Page (`/`):** `http://127.0.0.1:8088/`
- **Recognition Studio (`/app`):** `http://127.0.0.1:8088/app`
- **Dataset Studio (`/dataset`):** `http://127.0.0.1:8088/dataset`
- **Health Endpoint:** `http://127.0.0.1:8088/api/v1/health`
- **API Docs:** `http://127.0.0.1:8088/api/docs`
