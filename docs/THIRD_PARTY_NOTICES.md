# THIRD-PARTY NOTICES

Last reconciled: **2026-12-06** on `feature/signary-3d-experience` against [`backend/requirements.txt`](../backend/requirements.txt), `.venv` `importlib.metadata`, [`frontend/package.json`](../frontend/package.json), [`frontend/package-lock.json`](../frontend/package-lock.json), `frontend/node_modules`, binary assets, and [`legacy/`](../legacy/).

> [!IMPORTANT]
> The root MIT licence ([`LICENSE`](../LICENSE)) applies to original source code authored for Signary. Bundled or referenced third-party assets (notably [`frontend/public/models/michelle.glb`](../frontend/public/models/michelle.glb) and [`backend/models/mediapipe/hand_landmarker.task`](../backend/models/mediapipe/hand_landmarker.task)) and upstream/external datasets retain their own separate terms documented below.

---

## 1. Upstream Source Code: `314Harsh/Sign-Language-Translator`

- **Licence:** MIT License (full text reproduced in [`legacy/LICENSE`](../legacy/LICENSE); also acknowledged in root [`LICENSE`](../LICENSE))
- **Copyright:** © 2025 314Harsh
- **Repository:** `https://github.com/314Harsh/Sign-Language-Translator`
- **Preserved Verbatim in [`legacy/`](../legacy/):** `app.py`, `frontend.html`, `labels.json`, `LICENSE`, `ML.py`, `project.py`, `README.md`, `requirements.txt`, `split_data.py`, `train.py`. *(Note: the `.h5` weights file is not duplicated inside `legacy/`; only the canonical `model.h5` copy under `backend/models/signary-cnn-v1/` is stored in the repository.)*

### Distinction Between Reused Artefacts & Independently Written Code

| Upstream Item | Extent of Reuse / Independence Verification |
|---|---|
| `labels.json` -> [`backend/models/signary-cnn-v1/labels.json`](../backend/models/signary-cnn-v1/labels.json) | **Byte-identical copy** (`336` bytes, SHA-256 `597b2041ffdcf5c1fdae0014592d65f6e75c139482c85efc46e7b8abba37c50a` matches `legacy/labels.json`). |
| `sign_language_model.h5` -> [`backend/models/signary-cnn-v1/model.h5`](../backend/models/signary-cnn-v1/model.h5) | Copied unmodified (`8,291,872` bytes, SHA-256 `271becca6c79222a7b4dea08e6bfe5f81a8f8895193cba65ced76abdbc571d5c`). Marked `failed_evaluation` / `usable: false`. (`model.tflite` is not present on disk.) |
| `app.py` preprocessing -> [`backend/app/vision/cnn.py`](../backend/app/vision/cnn.py) (`preprocess`) | **Independently reimplemented** for strict compatibility (`RGB -> 64×64 BICUBIC -> /255.0 -> batch 1`) applied to padded hand crops (`crop_hand`) rather than full frames. |
| `frontend.html`, `project.py`, `ML.py`, `train.py`, `split_data.py` | **Not reused.** Defects (`Math.random()` demo, unsplit selection, chiral `RandomFlip`, division by zero) are documented in [`ENGINEERING_AUDIT.md`](ENGINEERING_AUDIT.md) and replaced cleanly by original Signary code. |

**No endorsement:** The original author has not reviewed or endorsed Signary.

---

## 2. 3D Character Assets (`michelle.glb` & `male_presenter.glb`)

### 2.1 `michelle.glb` (Primary Female Presenter) — Legal Review Required for Standalone Redistribution

- **Local Path:** [`frontend/public/models/michelle.glb`](../frontend/public/models/michelle.glb)
- **File Size & Verified SHA-256:** `3,276,888` bytes | `7a87e15a99ccbc5e5877be66e1e4ecae0a581adcafa0cce1a5569f49909e968e`
- **glTF 2.0 Embedded Metadata Inspection:** `asset = {"generator": "Khronos glTF Blender I/O v3.4.50", "version": "2.0"}`, `extras = None` (zero embedded copyright, author, or licence metadata fields in the binary `.glb` header).
- **Upstream Staging & Dual-Origin Licensing Analysis:**
  1. **Three.js Repository Origin:** Copied from `mrdoob/three.js` (`examples/models/gltf/Michelle.glb`). While `three.js` software source code is MIT-licensed, the MIT licence of `three.js` alone does **not** automatically resolve upstream third-party character copyright for every bundled example `.glb` asset.
  2. **Adobe Mixamo Character Origin:** The skeletal rig (`67` nodes, `42` `mixamorig:*` hand/finger bones, `0` facial morph targets) and humanoid character (`Ch03`) originate from Adobe Mixamo. Adobe Mixamo Terms of Use generally restrict redistributing standalone raw asset packs as stock models.
  3. **Distribution Status (`REQUIRES LEGAL / LICENSING REVIEW`):** Standalone redistribution rights of `michelle.glb` inside open-source/commercial downstream distributions have **not** been established from an authoritative Adobe/Three.js asset licence file in this repository and **require legal/licensing review** (or replacement with an explicitly CC0-licensed / self-authored asset) prior to public release.

### 2.2 `male_presenter.glb` (Liam — Adult Male Presenter)

- **Local Path:** [`frontend/public/models/male_presenter.glb`](../frontend/public/models/male_presenter.glb)
- **Upstream Source:** [`White_M_1_Casual.glb`](https://github.com/c-frame/valid-avatars-glb/blob/main/avatars/White/White_M_1_Casual.glb) from the Validated Avatar Library for Inclusion and Diversity (VALID), authored by Tiffany D. Do, Steve Zelenty, Mar Gonzalez-Franco, and Ryan P. McMahan (University of Central Florida & Google Labs — [`google/valid-avatar-library`](https://github.com/google/valid-avatar-library), *Frontiers in Virtual Reality* 2023, DOI `10.3389/frvir.2023.1248915`), authored using Autodesk Character Generator (permissive redistribution licence per Do et al.) + Blender and published under **MIT License** (`Copyright (c) 2022 Tiffany Do`).
- **Asset Preparation Applied:** Decompressed `EXT_meshopt_compression` & `KHR_mesh_quantization` to standard glTF 2.0 Float32 attributes, pruned unused facial blendshape targets (`0` morph targets — consistent with Signary's zero fabricated lip-sync contract), decimated interior mesh density to **`42,601` triangles** (`<= 45,000` budget), and transcoded `2048x2048` WebP maps to lossless `1024x1024` embedded PNG textures (`extensionsRequired = []`, vanilla `GLTFLoader` compatible).
- **Verified Geometry & Rig Metrics:** Height `1.8145 m` (`min.y = 0.0000 m`), all `29` `REQUIRED_PRESENTER_BONES` + `15` left-hand finger bones resolved (`44/44`), rest-axis discrepancies on `Hips`/`Spine`/`Head` and `RightHandThumb1..3` automatically corrected via `computeBoneBasisAdjustments()`.
- **File Size & Verified SHA-256:** `3,711,360` bytes (`3.54 MiB`) | `07f51086467b7470d4b2ac95d96455837e44c1e65f252133e87dc70b873215f9`
- **Distribution Status:** **Permitted (MIT License)** — retain attribution & MIT copyright notice above.

### 2.3 Editorial & Studio Visual Photography (`frontend/public/images/`)

| Local Asset | Dimensions | Size (B) | Verified SHA-256 | Source & Licence |
|---|---:|---:|---|---|
| [`sign-language-hands-studio.webp`](../frontend/public/images/sign-language-hands-studio.webp) | `1024x683` | `18,242` | `9e024352396f6442445e0b9e535838714803efe493b38e168fef56e82e289f0a` | Rawpixel [`5967572`](https://www.rawpixel.com/image/5967572/sign-language-hands) — **CC0 1.0 Public Domain** |
| [`sign-ok-hand-studio.webp`](../frontend/public/images/sign-ok-hand-studio.webp) | `683x1024` | `13,156` | `bcb13c890709d03d4233b38e168fd765506d812837873b6cbbf03e2330` | Rawpixel [`5904302`](https://www.rawpixel.com/image/5904302/photo-image-background-public-domain-hand) — **CC0 1.0 Public Domain** |

---

## 3. MediaPipe Hand Landmarker Model Bundle

- **Local Path:** [`backend/models/mediapipe/hand_landmarker.task`](../backend/models/mediapipe/hand_landmarker.task)
- **File Size & Verified SHA-256:** `7,819,105` bytes | `fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1`
- **Upstream Source:** `https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task`
- **Licence & Obligations:** Distributed under **Apache License 2.0** (Google MediaPipe Solutions). Redistribution and use require retaining Apache-2.0 licence notice and any upstream attribution/NOTICE declarations bundled with MediaPipe (`mediapipe-1.3.0.dist-info/licenses/{LICENSE,NOTICE}` verified in `.venv`).

---

## 4. Python Dependencies (Pinned Spec, Installed `.venv` Metadata)

Verified directly against [`backend/requirements.txt`](../backend/requirements.txt) and `.venv` `importlib.metadata`:

| Package | Requirements Spec | Installed Pinned Version | Licence Identifier (Metadata) | Role | Source of Licence Evidence |
|---|---|---|---:|---|---|
| `fastapi` | `==0.165.1` | `0.165.1` | `MIT` | HTTP / ASGI framework | `.venv` metadata (`License-Expression`, `LICENSE`) |
| `uvicorn` | `[standard]==0.55.0` | `0.55.0` | `BSD-3-Clause` | ASGI server | `.venv` metadata (`License-Expression`, `LICENSE.md`) |
| `pydantic` | `==2.14.4` | `2.14.4` | `MIT` | Strict v2 schema validation | `.venv` metadata (`License-Expression`, `LICENSE`) |
| `python-multipart` | `==0.0.34` | `0.0.34` | `Apache-2.0` | Multipart upload parsing | `.venv` metadata (`License-Expression`, `LICENSE.txt`) |
| `numpy` | `>=2.0.2,<3.0.0` | `2.5.5` | `BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0` | Array math, NumPy CNN backend | `.venv` metadata (`License-Expression`, `LICENSE.txt`) |
| `pillow` | `==13.0.0` | `13.0.0` | `MIT-CMU` | Image decode, EXIF transpose, resize | `.venv` metadata (`License-Expression`, `LICENSE`) |
| `h5py` | `==3.14.0` | `3.14.0` | `BSD-3-Clause` | HDF5 weight loading (`NumPy` CNN path) | `.venv` metadata (`License-Expression`, `LICENSE`) |
| `mediapipe` | `==1.3.0` | `1.3.0` | `Apache 2.0` | 21-landmark hand detection | `.venv` metadata (`License`, classifier, `LICENSE`, `NOTICE`) |
| `opencv-contrib-python` | `==5.1.0.95` | `5.1.0.95` | `Apache 2.0` | MediaPipe transitive dependency | `.venv` metadata (`License`, `cv2/LICENSE.txt`, `LICENSE-3RD-PARTY.txt`) |
| `tensorflow` | `==2.22.0` | `2.22.0` | `Apache 2.0` | Optional Keras CNN execution/training | `.venv` metadata (`License`, classifier, `include/LICENSE`) |
| `keras` | `==3.16.0` | `3.16.0` | `Apache License 2.0` | Model loading/training | `.venv` metadata (`License` field) |
| `scikit-learn` | `==1.9.1` | `1.9.1` | `BSD-3-Clause` | Group split, `landmark_ml` & `train_temporal` | `.venv` metadata (`License-Expression`, `COPYING`) |
| `httpx` | `==0.29.0` | `0.29.0` | `BSD-3-Clause` | Corpus tooling & FastAPI `TestClient` | `.venv` metadata (`License-Expression`, `LICENSE.md`) |
| `pytest` | `==9.2.0` | `9.2.0` | `MIT` | Backend test runner | `.venv` metadata (`License-Expression`, `LICENSE`) |

---

## 5. JavaScript Dependencies (Pinned `package.json` / `package-lock.json` / `node_modules`)

Verified against [`frontend/package.json`](../frontend/package.json), [`frontend/package-lock.json`](../frontend/package-lock.json), and installed `frontend/node_modules/*/package.json`:

| Package | Pinned Spec | Installed Version | Licence Identifier | Role | Source of Licence Evidence |
|---|---|---|---:|---|---|
| `react` | `18.3.1` | `18.3.1` | `MIT` | UI runtime | `node_modules/react/package.json` & `LICENSE` |
| `react-dom` | `18.3.1` | `18.3.1` | `MIT` | DOM renderer | `node_modules/react-dom/package.json` & `LICENSE` |
| `react-router-dom` | `6.28.0` | `6.28.0` | `MIT` | Client routing (`/`, `/app`, `/dataset`) | `node_modules/react-router-dom/package.json` & `LICENSE.md` |
| `three` | `0.169.0` | `0.169.0` | `MIT` | WebGL 3D scene & particle field | `node_modules/three/package.json` & `LICENSE` |
| `@react-three/fiber` | `8.17.10` | `8.17.10` | `MIT` | React reconciler for Three.js | `node_modules/@react-three/fiber/package.json` *(no standalone LICENSE file unpacked)* |
| `@react-three/drei` | `9.114.3` | `9.114.3` | `MIT` | `useGLTF` loader for `michelle.glb` | `node_modules/@react-three/drei/package.json` & `LICENSE` |
| `framer-motion` | `11.11.17` | `11.11.17` | `MIT` | Reduced-motion-aware UI motion | `node_modules/framer-motion/package.json` & `LICENSE.md` |
| `typescript` *(dev)* | `5.6.3` | `5.6.3` | `Apache-2.0` | Type checking | `node_modules/typescript/package.json` & `LICENSE.txt` |
| `vite` *(dev)* | `5.4.11` | `5.4.11` | `MIT` | Dev server & production bundler | `node_modules/vite/package.json` & `LICENSE.md` |
| `@vitejs/plugin-react` *(dev)* | `4.3.3` | `4.3.3` | `MIT` | Vite React transform | `node_modules/@vitejs/plugin-react/package.json` & `LICENSE` |
| `tailwindcss` *(dev)* | `3.4.15` | `3.4.15` | `MIT` | Design-system CSS utilities | `node_modules/tailwindcss/package.json` & `LICENSE` |
| `postcss` *(dev)* | `8.4.49` | `8.4.49` | `MIT` | CSS pipeline | `node_modules/postcss/package.json` & `LICENSE` |
| `autoprefixer` *(dev)* | `10.4.20` | `10.4.20` | `MIT` | Vendor CSS prefixes | `node_modules/autoprefixer/package.json` & `LICENSE` |
| `vitest` *(dev)* | `2.1.5` | `2.1.5` | `MIT` | Frontend unit/integration runner | `node_modules/vitest/package.json` & `LICENSE.md` |
| `jsdom` *(dev)* | `25.0.1` | `25.0.1` | `MIT` | Headless DOM test runtime | `node_modules/jsdom/package.json` & `LICENSE.txt` |
| `@testing-library/react` *(dev)* | `16.0.1` | `16.0.1` | `MIT` | React UI test utilities | `node_modules/@testing-library/react/package.json` & `LICENSE` |
| `@testing-library/jest-dom` *(dev)* | `6.6.3` | `6.6.3` | `MIT` | DOM assertion matchers | `node_modules/@testing-library/jest-dom/package.json` & `LICENSE` |
| `@testing-library/user-event` *(dev)* | `14.5.2` | `14.5.2` | `MIT` | Simulated user input | `node_modules/@testing-library/user-event/package.json` & `LICENSE` |
| `@types/three` *(dev)* | `0.169.0` | `0.169.0` | `MIT` | Three.js TypeScript defs | `node_modules/@types/three/package.json` & `LICENSE` |
| `@types/react` *(dev)* | `18.3.12` | `18.3.12` | `MIT` | React TypeScript defs | `node_modules/@types/react/package.json` & `LICENSE` |
| `@types/react-dom` *(dev)* | `18.3.1` | `18.3.1` | `MIT` | React DOM TypeScript defs | `node_modules/@types/react-dom/package.json` & `LICENSE` |
| `@types/node` *(dev)* | `^22.9.0` | `22.9.0` | `MIT` | Node TypeScript defs | `node_modules/@types/node/package.json` & `LICENSE` |

---

## 6. Datasets & Training / Evaluation Corpora

| Corpus / Data Source | Classification | Provenance & Repository Status | Licence & Redistribution Terms |
|---|---|---|---|
| **`Marxulia/asl_sign_languages_alphabets_v03`** | **External Evaluation-Only Data** | Used offline (`26` images `A`–`Z`) to benchmark `signary-cnn-v1` ([`docs/eval_smoke/report.json`](eval_smoke/report.json)); **not redistributed** in this repository. | **Not declared** upstream; zero redistribution rights claimed. |
| **Kaggle "ASL Alphabet" (inferred)** | **Unverified Training Origin** | Inferred only from inherited `signary-cnn-v1` class ordering; corpus absent and provenance unverified. | **Unknown**; no dataset redistribution claimed. |
| **Synthetic Test Poses (`test_vision.py`, `test_temporal_foundation.py`)** | **Synthetic Test Data** | Generated programmatically in unit tests cleanly under Signary source. | Project MIT licence ([`LICENSE`](../LICENSE)). |
| **Consented Human Dataset (`backend/data/`)** | **User-Contributed Consented Data** | Operator-gated local storage (`backend/data/` is git-ignored; `backend/data/raw/` currently contains **`0` recordings**). | Controlled exclusively by operator privacy/consent ledger; **never committed or redistributed**. |

---

## 7. Fonts & Trademarks

- **Typography Loading & Licensing:** [`frontend/index.html`](../frontend/index.html#L20-L25) loads `Instrument Serif`, `Inter`, and `JetBrains Mono` at page load from Google Fonts (`fonts.googleapis.com` stylesheet link) under **SIL Open Font License 1.1** *(declared upstream by Google Fonts; no `.woff2`/OFL font binaries or local licence files are bundled inside this repository)*. If offline or blocked, [`frontend/tailwind.config.js`](../frontend/tailwind.config.js#L48-L52) falls back to local system serif/sans/monospace stacks.
- **Trademarks:** **"Signary"** is a working project name chosen for this prototype. **No trademark search has been performed and no claim of availability or registration rights is made.** Clearing the mark is required prior to any commercial launch. Signary does not use or claim rights to upstream "Neural Sign Translator" naming/branding.
