# Signary 3D Experience — Implementation Documentation

**Branch:** `feature/signary-3d-experience` (branched from `feature/mission-07-human-dataset-infrastructure` @ `d2c46906e00ea2c8c64aab47c42c44e40145455d`)  
**Product Scope:** Light-themed Signary redesign featuring a rigged 3D human presenter (`michelle.glb`), localized interactive particle field, validated static sign-posture playback, and redesigned `/app` Recognition Studio + `/dataset` Dataset Studio with full backend preservation.

---

## 1. Design Decisions & Light Theme System

Replaced the warm-paper (`#F6F4EF`) + forest-green (`#1F4B43`) palette with a restrained light editorial accessibility palette across [`frontend/tailwind.config.js`](../frontend/tailwind.config.js), [`frontend/src/styles/index.css`](../frontend/src/styles/index.css), [`frontend/index.html`](../frontend/index.html), [`frontend/public/favicon.svg`](../frontend/public/favicon.svg), and [`frontend/src/components/Logo.tsx`](../frontend/src/components/Logo.tsx):

| Role | Token / Hex | Application |
|---|---|---|
| Canvas background | `paper` / `canvas`: `#F7F9FC` | Page canvas, secondary input backgrounds |
| Surface | `surface` / `paper-card`: `#FFFFFF` | Cards, navigation bar on scroll, modals/panels |
| Primary Blue | `brand-500`: `#2463A6` | Active tabs, focus rings, particle accents, structural badges |
| Deep Blue | `brand-700`: `#174574` | Primary display accents, brand mark, Final CTA section band |
| Restrained Orange | `signal`: `#F28C28` | Primary CTA buttons, confirmation progress, logo fingertip dot |
| Primary Text | `ink`: `#172B45` | Headings, transcripts, high-contrast body text |
| Secondary Text | `ink-muted`: `#64748B` | Captions, metadata labels, helper copy |
| Borders | `line`: `#E5EAF1` | 1 px hairline card and section boundaries |
| Success / Error | `success`: `#16865C`, `danger`: `#D94848` | Acceptance chips, API online indicators, validation alerts |

Typography keeps `Instrument Serif` (display headings), `Inter` (UI & body), and `JetBrains Mono` (telemetry & confidence metrics).

---

## 2. New & Updated Frontend Components

### 2.1 3D Hero, Character, Particles & Fallbacks
- [`frontend/src/landing/HeroSceneWrapper.tsx`](../frontend/src/landing/HeroSceneWrapper.tsx): Checks WebGL availability (`supportsWebGL`), detects `prefers-reduced-motion` and low-core/small-screen constraints (`hardwareConcurrency <= 2 || innerWidth < 420`), wraps the lazy 3D scene in `SceneErrorBoundary` + `Suspense`, renders an accessible 21-point `HeroFallbackGraphic` if WebGL or asset load fails, and provides sign selection pills (`HELLO`, `PEACE`, `OK`, `YES`, `I LOVE YOU`, plus explicit unvalidated `THANK YOU`) alongside **Pause / Play**, **Replay**, and **0.5x slow** buttons.
- [`frontend/src/landing/Hero3DScene.tsx`](../frontend/src/landing/Hero3DScene.tsx): Lazy-loaded React Three Fiber `<Canvas>` configured with `dpr={[1, 1.75]}` (`[1, 1.25]` low-perf), three-point studio lighting (`ambientLight`, `hemisphereLight`, warm key `directionalLight` with soft shadow map, cool fill, and rim light), plus container pointer normalization for the character and particles.
- [`frontend/src/landing/HeroHumanModel.tsx`](../frontend/src/landing/HeroHumanModel.tsx): Loads `/models/michelle.glb` via `@react-three/drei`'s `useGLTF`, replaces the bind T-pose with a symmetric relaxed standing posture immediately on mount, drives chest breathing (`Spine1`/`Spine2`), gentle head curiosity sway, pointer orientation response, and smooth `slerp` arm + 15-joint right-hand finger signing playback (`LeftArm` + `RightArm` + `RightForeArm` + `RightHand*`).
- [`frontend/src/landing/ParticleField.tsx`](../frontend/src/landing/ParticleField.tsx): Renders a bounded `140`-particle `THREE.Points` halo around the character using pre-allocated `Float32Array` buffers (`basePositions`, `positions`, `phases`) with Signary Blue (`#2463A6`), soft blue (`#4C8DCE`), muted slate (`#94A3B8`), and restrained orange (`#F28C28`). Pointer repulsion runs strictly within `radius = 0.54` in `useFrame` with **zero per-frame heap allocations** and **zero React state updates**, freezing cleanly under `prefers-reduced-motion` or omitting cleanly on `lowPerf` devices.
- [`frontend/src/lib/signAnimations.ts`](../frontend/src/lib/signAnimations.ts): Typed pose & sign sequence interface (`SignSequenceSpec`, `ArmAndHandPose`) validating all 12 `landmark_core` static gestures while marking dynamic ASL phrases (`my_name_is`, `thank_you`) `available: false` with explicit `unavailableReason`.

### 2.2 Complete 11-Section Landing Architecture
Updated in [`frontend/src/landing/LandingPage.tsx`](../frontend/src/landing/LandingPage.tsx) and `frontend/src/landing/`:
1. Navigation (`Nav.tsx`)
2. 3D Hero (`sections/Hero.tsx`)
3. Product Introduction (`sections/Problem.tsx` `#introduction` + `sections/Solution.tsx` `#solution`)
4. Recognition Workflow (`sections/HowItWorks.tsx` `#how-it-works`)
5. Live Recognition Demo (`LiveDemo.tsx` `#demo`, preserving real `POST /api/v1/predict/{image,frame}` calls)
6. Features & Capabilities (`sections/Features.tsx` `#features`)
7. Technology & Architecture Overview (`sections/Technology.tsx` `#technology`)
8. Supported Vocabulary (`sections/VocabularyShowcase.tsx` `#vocabulary`, synced with `GET /api/v1/gestures`)
9. Honest Limitations (`sections/Limitations.tsx` `#limitations`)
10. Accessibility & Privacy (`sections/AccessibilityPrivacy.tsx` `#accessibility-privacy`)
11. Final CTA & Footer (`sections/FinalCTA.tsx`, `sections/Footer.tsx`)

### 2.3 Recognition Studio (`/app`) & Dataset Studio (`/dataset`)
- [`frontend/src/app/RecognitionApp.tsx`](../frontend/src/app/RecognitionApp.tsx), [`Stage.tsx`](../frontend/src/app/Stage.tsx), [`RecognitionPanel.tsx`](../frontend/src/app/RecognitionPanel.tsx), [`TranscriptPanel.tsx`](../frontend/src/app/TranscriptPanel.tsx), [`VocabularyStrip.tsx`](../frontend/src/app/VocabularyStrip.tsx):
  - Unified light-theme workspace with a 4-stage pipeline telemetry header (`1. Input source -> 2. Active model -> 3. Policy gate -> 4. Output state`).
  - Added an **Evaluator guide** (`Predefined walkthrough · simulated demonstration data (not live model output)`) that inspects accepted, committed, weak-margin rejected, and no-hand states without modifying live prediction or transcript state.
  - Preserved all existing camera, image upload, engine switching (`landmark_core`, `landmark_ml`, `asl_cnn`), temporal confirmation (`3` frames), transcript editing, undo, clear, copy, and Web Speech playback (`Replay / Speak`) controls.
- [`frontend/src/pages/DatasetStudio.tsx`](../frontend/src/pages/DatasetStudio.tsx): Fully restyled in the light `#F7F9FC` / `#FFFFFF` / `#2463A6` palette while preserving consent gating, operator bearer token support, sample capture, group-split training, model promotion, and rollback.

---

## 3. 3D Character Source, Licence & Technical Limitations

- **Asset Path:** [`frontend/public/models/michelle.glb`](../frontend/public/models/michelle.glb) (copied into `backend/frontend_dist/models/michelle.glb` during build).
- **Source & Checksum:** Sourced from [`mrdoob/three.js` (`examples/models/gltf/Michelle.glb`)](https://github.com/mrdoob/three.js/blob/dev/examples/models/gltf/Michelle.glb) — `3,276,888` bytes, SHA-256 `7A87E15A99CCBC5E5877BE66E1E4ECAE0A581ADCAFA0CCE1A5569F49909E968E`.
- **Licence Terms:** Distributed inside MIT-licensed `three.js` examples; character model originates from Adobe Mixamo (`Ch03`), governed by Adobe Mixamo Terms of Use (free for personal/commercial projects; standalone raw asset pack redistribution restricted — documented in [`docs/THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md)).
- **Limitations Honestly Noted:**
  - `michelle.glb` contains **0 facial morph targets (`morphs: 0`)**, so eye blinking and speech lip-sync visemes are omitted rather than simulated inaccurately.
  - Only the 12 closed-vocabulary static handshapes from `landmark_core` have procedural pose mappings; continuous/two-handed ASL sentences (`my_name_is`, `thank_you`) are marked unavailable.

---

## 4. Performance & Accessibility Measures

- **Lazy Route & 3D Code Splitting ([`frontend/vite.config.ts`](../frontend/vite.config.ts)):**
  - Initial entry bundle (`index.js`): `88.29 kB` (`27.93 kB` gzip).
  - Lazy 3D canvas wrapper chunk (`Hero3DScene.js`): `8.72 kB` (`3.54 kB` gzip); `r3f.js`: `267.85 kB` (`86.62 kB` gzip); `three.js`: `754.50 kB` (`196.14 kB` gzip). Zero chunk size warnings.
  - `/app` (`RecognitionApp.js`: `32.01 kB`) and `/dataset` (`DatasetStudio.js`: `11.38 kB`) remain separate route chunks so landing visitors do not load camera/dataset UI bundles until needed.
- **Accessibility:**
  - `prefers-reduced-motion: reduce` disables particle loop, breathing/head drift, and auto-playback while holding a calm accessible posture.
  - WebGL fallback renders an inline SVG landmark diagram (`HeroFallbackGraphic`) whenever WebGL is unsupported or `michelle.glb` fails to load.
  - `aria-live="polite"` transcript announcements, skip-to-content link, `:focus-visible` `#2463A6` rings, and keyboard-operable tabs/controls.

---

## 5. Verification Summary

- **Frontend TypeScript (`npx tsc --noEmit -p tsconfig.app.json`):** Exit `0`.
- **Frontend Tests (`npx vitest run`):** `6` test files, `28/28` passed (`temporalCommitter.test.ts` 3, `transcript.test.ts` 15, `signAnimations.test.ts` 2, `RecognitionApp.test.tsx` 5, `RecognitionApp.walkthrough.test.tsx` 1, `LandingPage.test.tsx` 2).
- **Frontend Production Build (`npm run build`):** Succeeded in `5.88 s`, emitting into `backend/frontend_dist/`.
- **Backend Regression Suite (`pytest -q`):** `118/118` passed (`exit 0`).
- **3D Rig Kinematics Node Verification:** Verified symmetric relaxed idle wrists (`LeftHand [0.242, 0.85, 0.075]`, `RightHand [-0.244, 0.851, 0.074]`) and chest-level signing zone (`RightHand [-0.17, 1.30, 0.20]`, palm normal `[0.12, -0.17, 0.98]`, fingers `[ -0.12, 0.98, 0.18]`).
- **Browser UI Check Status:** `chrome_devtools` MCP could not connect because Chrome remote debugging (`DevToolsActivePort`) was unavailable on host; HTTP serving across `/`, `/app`, `/dataset`, `/api/v1/*`, `/api/docs`, and `/models/michelle.glb` plus live `POST /api/v1/predict/image` were verified directly against Uvicorn on `http://127.0.0.1:8088`.
