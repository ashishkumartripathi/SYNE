# Signary — Presentation Evidence & Claim Register

**Purpose:** Prevent accidental overclaiming, conflation of synthetic checks with human evaluation, stale UI asset reuse, or unverified metrics in the future flagship presentation.  
**Rule:** Any statement presented externally as fact must sit inside **Section 1**, **Section 2 (with explicit scope caveat)**, or **Section 3 (attributed to external source)**. Never move **Section 4**, **Section 5**, or **Section 6** items into verified fact wording.

---

## 1. Verified Project Claims *(Safe for Presentation With Stated Scope)*

| Claim | Source in Repo / Observed Output | Exact Condition or Scope Caveat | Slide Safe? |
|---|---|---|---|
| Active default recognizer `landmark_core` (`signary-landmark-core-v1` v1.0.0) classifies **12 closed static single-hand gestures** via deterministic geometric rules over **21 MediaPipe 3D landmarks** (79 normalized features). | [`docs/AI_MODEL_CARD.md`](../AI_MODEL_CARD.md), [`backend/app/vocabulary.py`](../../backend/app/vocabulary.py), live `/api/v1/health` | Recognizes isolated stationary handshapes only; **not** full ASL/ISL translation or continuous grammar. | Yes |
| Out of the **19-expression target reference vocabulary**, only **`1` (`i_love_you`)** is an unambiguous `verified_static` match; **`1`** (`stop` via `closed_fist` orientation alias) is `awaiting_evaluation`, while `open_palm` (`HELLO`), `thumbs_up` (`YES`), `thumbs_down` (`NO`) serve strictly as static shortcuts. | [`frontend/src/landing/vocabulary/GestureReferenceIndex.tsx`](../../frontend/src/landing/vocabulary/GestureReferenceIndex.tsx), [`docs/AI_MODEL_CARD.md`](../AI_MODEL_CARD.md) | State clearly in speaker notes that `HELLO`/`YES`/`NO`/`STOP` static shortcuts do not represent full dynamic ASL signs. | Yes |
| Live recognition routes (`/api/v1/predict/image` and `/api/v1/predict/frame`) decode payloads strictly **in RAM and discard bytes immediately**, enforce **PNG/JPEG/WEBP/BMP** magic-byte validation (refusing animated GIFs), cap uploads (`8 MiB` image / `3 MiB` frame / `24M` pixels), and require user confirmation (**Confirm & speak / Reject / Retry**) before adding transcript text or speaking aloud. | [`docs/ARCHITECTURE.md`](../ARCHITECTURE.md), [`docs/SECURITY_AND_PRIVACY.md`](../SECURITY_AND_PRIVACY.md), [`ConfirmationCard.tsx`](../../frontend/src/app/ConfirmationCard.tsx), [`LiveDemo.tsx`](../../frontend/src/landing/LiveDemo.tsx) | Note `SECURITY_AND_PRIVACY.md` mentions `X-Frame-Options: DENY` & `CSP` whereas [`main.py`](../../backend/app/main.py) actually emits `X-Frame-Options: SAMEORIGIN` without `CSP` (`DOCUMENTATION_RECONCILIATION_REPORT.md` §11). | Yes |
| **Michelle (`michelle.glb`, `3.28 MB`)** and **Liam (`male_presenter.glb`, `3.71 MB`)** both load and render cleanly over same-origin HTTP (`HTTP 200`, `application/octet-stream`), isolate per-mount bone transforms via `SkeletonUtils.clone`, support `Pause` / `Replay` / `0.5x Slow`, and cleanly fall back to a 2D SVG silhouette when WebGL is absent. | [`frontend/src/landing/HeroHumanModel.tsx`](../../frontend/src/landing/HeroHumanModel.tsx), [`HeroSceneWrapper.tsx`](../../frontend/src/landing/HeroSceneWrapper.tsx), [`MISSION_16_FINAL_REPORT.md`](../mission16/MISSION_16_FINAL_REPORT.md), [`SIGNARY_PRESENTER_AND_VISUAL_EXPERIENCE_REPORT.md`](../mission17/SIGNARY_PRESENTER_AND_VISUAL_EXPERIENCE_REPORT.md) | Observed in headless Chromium SwiftShader software WebGL (`0` facial blendshapes on both avatars). **`michelle.glb` requires formal Adobe Mixamo legal review before public commercial redistribution**; `male_presenter.glb` is MIT-licensed. | Yes *(with avatar caveat)* |
| Interactive **Vocabulary Studio** offers stacked warm-ivory **Explore Cards** (flipping flashcards), a randomized non-repeating 12-question **Test Yourself** quiz, and a collapsed-by-default **Gesture Reference** index drawer across all 19 targets. | [`VocabularyShowcase.tsx`](../../frontend/src/landing/sections/VocabularyShowcase.tsx), [`GestureReferenceIndex.tsx`](../../frontend/src/landing/vocabulary/GestureReferenceIndex.tsx), [`MISSION_16_FINAL_REPORT.md`](../mission16/MISSION_16_FINAL_REPORT.md) | Verified in **`56/56`** frontend Vitest DOM tests (`15` files), `tsc` (`exit 0`), `vite build` (`1018` modules), and Playwright Chromium across `1440×900`, `390×844`, and `360×800` (`0` overflow). | Yes |
| Dataset collection routes (`/api/v1/dataset/*`) default to **disabled (`SIGNARY_ENABLE_DATA_CAPTURE=false`, `HTTP 403`)** and require operator bearer auth, purpose-separated consent (`product_use` != research consent), zero-PII checks, and distinct second-person verification before dataset promotion. | [`docs/AI_MODEL_CARD.md`](../AI_MODEL_CARD.md), [`docs/SECURITY_AND_PRIVACY.md`](../SECURITY_AND_PRIVACY.md), [`docs/mission15/DOCUMENTATION_RECONCILIATION_REPORT.md`](../mission15/DOCUMENTATION_RECONCILIATION_REPORT.md) | Code/API verified in tests; not externally certified for regulatory compliance ("do not claim certified GDPR/HIPAA compliance"). | Yes |
| Temporal recognition engine **`landmark_temporal` (`signary-temporal-foundation-v1`)** and inherited CNN **`asl_cnn` (`signary-cnn-v1`)** remain **blocked from active default promotion**: temporal has **`0` consented human sequences (`usable: false`)** and fails closed cleanly; inherited CNN scored **`3.85%` (`1/26`)** on external smoke evaluation and raises `RegistryError` on promotion attempts. | [`docs/AI_MODEL_CARD.md`](../AI_MODEL_CARD.md), [`docs/eval_smoke/report.json`](../eval_smoke/report.json), [`MISSION_12_PROMOTION_DECISION.md`](../mission12/MISSION_12_PROMOTION_DECISION.md) | Present openly on **Slide 13** to demonstrate engineering honesty. | Yes |

### Important Internal Number Reconciliation for Designer Awareness
- **Confidence / Margin Threshold Copy vs. Live Registry:** Landing section copy ([`Problem.tsx`](../../frontend/src/landing/sections/Problem.tsx), [`HowItWorks.tsx`](../../frontend/src/landing/sections/HowItWorks.tsx), [`Features.tsx`](../../frontend/src/landing/sections/Features.tsx)) mentions **`0.55` score floor / `+0.20` margin lead** (`3×` steady frames), whereas `backend/models/registry.json` (`signary-landmark-core-v1`, displayed inside Studio `RecognitionApp.tsx` via `/api/v1/model/info`) specifies **`0.62` (`62%`) confidence gate / `0.14` (`14`) margin threshold**. **Storyboard recommendation:** Avoid hardcoding conflicting numeric thresholds on primary overview slides (`04`, `06`); if shown inside Recognition Studio screenshots, let the live `62%` / `14` Studio telemetry speak naturally.

---

## 2. Claims Supported by Documentation But Not Independently Reverified Here

| Claim / Measurement | Documentation Source | Why Caution Applies Today | Safe Wording If Referenced |
|---|---|---|---|
| **Backend `pytest` full suite status (`126/126` in Mission 15 vs. recent quick runs)** | [`TESTING_REPORT.md`](../TESTING_REPORT.md) (`126/126` uncontended) vs. Mission 16/17 runs hitting `1–2` timing/validation failures | Earlier uncontended run passed `126/126`; subsequent quick runs hit a `1s` model-ID timestamp collision (`test_landmark_training_...`) and a temporal synthetic validation assertion (`test_participant_disjoint_temporal_...`). | Do **not** put backend test-pass percentages in the customer deck; state qualitatively that automated test suites guard recognition gates. |
| **Host CPU HTTP latency `~1,028–1,176 ms` (`MediaPipe 1.3.0 IMAGE` mode)** | [`PRODUCT_REQUIREMENTS.md`](../PRODUCT_REQUIREMENTS.md), [`IMPLEMENTATION_ROADMAP.md`](../IMPLEMENTATION_ROADMAP.md) | Measured on local Windows host CPU during earlier baseline HTTP benchmarks; depends on CPU load and not benchmarked across target user hardware. | Frame qualitatively: *"Current server-side image processing creates noticeable CPU delay (~1 second per frame), motivating future client-side optimization."* |
| **Synthetic geometric core check `120/120` (`landmark_core`)** | [`AI_MODEL_CARD.md`](../AI_MODEL_CARD.md), [`test_vision.py`](../../backend/tests/test_vision.py) | Verifies mathematical separation on **synthetic generated landmarks only** (`humanCorpusEvaluation: null`). | **Never cite `120/120` (`100%`) without adding "synthetic geometry rule tests only — untested on real signers."** Safer to omit `100%` completely from slides! |
| **Physical webcam, live microphone/audio speech output, hardware GPU WebGL & screen-reader assistive tech testing** | [`MISSION_13_USABILITY_REPORT.md`](../mission13/MISSION_13_USABILITY_REPORT.md), [`MISSION_16_FINAL_REPORT.md`](../mission16/MISSION_16_FINAL_REPORT.md) | Automated runs mocked `getUserMedia`, Web Speech, and rendered Chromium via SwiftShader software WebGL. Real hardware/AT sessions remain unexecuted. | Frame as implemented interface support (`aria-live`, Web Speech API, keyboard controls) **awaiting physical user & AT walkthroughs**. |

---

## 3. External Research Claims *(Distinct From Signary Facts)*

| # | Exact Claim | Credible Source | Date / Publication Info | Geographic / Study Scope | Presentation Suitability |
|---|---|---|---|---|---|
| **E-1** | Over **1.5 billion people** (nearly 20% of the global population) live with some degree of hearing loss, and **430 million people** require rehabilitation for disabling hearing loss (`> 35 dB` in the better ear). | **World Health Organization (WHO)** — *Deafness and hearing loss* fact sheet ([who.int](https://www.who.int/news-room/fact-sheets/detail/deafness-and-hearing-loss)) | Revision date not returned verbatim in search summary; current WHO baseline page | **Global population** estimate | **Suitable** (Slide `02`; cite as `"Source: World Health Organization (WHO)"`). |
| **E-2** | By **2050**, over **700 million people** (or roughly **1 in every 10 people**) are projected to have disabling hearing loss globally (with nearly 2.5 billion experiencing some degree of hearing loss overall). | **World Health Organization (WHO)** — *Deafness and hearing loss* fact sheet ([who.int](https://www.who.int/news-room/fact-sheets/detail/deafness-and-hearing-loss)) | WHO 2050 global projection | **Global projection (2050)** | **Suitable** as supporting speaker-note context on Slide `02` (keep slide clean around `430M+` today to avoid clutter). |
| **E-3** | Approximately **70 to 72 million deaf people worldwide** belong to signing communities (more than **80% living in developing countries**), collectively using **more than 300 distinct sign languages**. | **World Federation of the Deaf (WFD)** cited by **United Nations** (*International Day of Sign Languages*, observed **Sept 23**; [un.org](https://www.un.org/en/observances/sign-languages-day), [wfdeaf.org](https://wfdeaf.org/our-work)) | Annual UN observance page citing WFD data | **Global deaf community** estimate | **Suitable** (Slide `02` anchor stats: `70M+` & `300+`; cite `"Source: WFD / United Nations"`). |
| **E-4** | **Around 59% of countries** still lack formal or constitutional legal recognition of national sign languages; **UN CRPD Article 21** calls on States Parties to recognize and promote sign language use. | **World Federation of the Deaf (WFD)** ([wfdeaf.org](https://wfdeaf.org/our-work)) & **United Nations CRPD** (`2006`) | CRPD adopted `2006`; current WFD metric tracking page | **Cross-national global tracking** | **Suitable** primarily for speaker notes on Slides `02`–`03` to reinforce why communication support matters globally. |
| **E-5** | Continuous sign language recognition faces key barriers including **smooth co-articulation between signs**, **high signer-to-signer anatomical & speed variance**, **grammatical non-manual facial markers**, and **scarcity of diverse annotated datasets**. | Peer-reviewed computer-vision & HCI surveys: **Rastgoo et al.** (*Expert Systems with Applications*, `2020`); **Hmar et al.** (`2025`); CVPR Open Access (*"Unraveling a Decade..."*) | `2020` – `2025` academic literature reviews | **Peer-reviewed SLR research field** | **Suitable** to explain honestly on Slides `13`–`14` why moving beyond static shapes takes real human research. |

---

## 4. Illustrative Scenarios *(Explicitly Labeled Non-Study Context)*

The following concrete situations help non-technical audiences relate to communication barriers **and must always be labeled "Illustrative everyday scenario — not an observed customer interview"**:
1. **Service counter / pharmacy glass partition:** Difficulty making quick foundational requests (*HELP*, *STOP*, *OK*, *YES*, *NO*) when background noise or masks prevent lip-reading and handing an unlocked phone back and forth feels awkward.
2. **Classroom & peer workshop learning:** Hearing classmates using flashcards, 3D models, and simple static visual cues to build comfort with foundational shapes rather than remaining passive.
3. **Reception & public community desks:** Staff encountering ambiguous gestures where receiving clear `"Uncertain — hold steady"` guidance preserves politeness instead of emitting false automated words.

---

## 5. Aspirational / Future-Vision Claims *(Never Present as Available Today)*

Must carry explicit **Future Vision / In Research** framing (Slides `14` & `15`):
- Multi-frame **temporal / dynamic motion recognition** (`WHERE`, `MORE`, `BATHROOM`, `HELP`, `PAIN`, `HOW`, `WHAT`, `WHEN`, dynamic `YES`/`NO`) trained on consented human signers.
- **Body-anchored context & facial non-manual expression modeling** (`HELLO`, `THANK YOU`, `PLEASE`, `SORRY`, facial grammar cues).
- **Continuous conversational sign-to-speech sentence translation**.
- **Client-side edge landmarking** cutting response latency below `250 ms`.
- **Full expressive 3D facial animation / lip-sync** on avatars (`0` morph targets exist today).

---

## 6. Prohibited Claims — Do NOT Include in Presentation

| Prohibited Statement | Why It Is False or Misleading |
|---|---|
| *"Signary translates full ASL / full sign language."* | **False.** Only 12 isolated static single-handshapes are active today (`1/19` unambiguous static target). |
| *"Achieves 100% recognition accuracy."* | **Misleading.** `120/120` covers synthetic geometric rule poses only; **human signer accuracy has not been measured (`0` human study participants)**. |
| *"AI temporal motion recognition is live and ready."* | **False.** `landmark_temporal` is untrained, `usable: false`, `0` sequences on disk, and fails closed. |
| *"Signary includes a working deep neural network for fingerspelling."* | **False.** `signary-cnn-v1` scored **`3.85%`** externally and is permanently blocked from promotion. |
| *"Validated in user studies / schools / hospitals."* / Fabricated testimonials | **False.** Zero real user interviews, customer deployments, or field partnerships exist today (`MISSION_13_USABILITY_REPORT.md`). |
| *"Certified HIPAA / GDPR compliant accessibility medical device."* | **False.** Explicitly documented as a non-medical research prototype without regulatory compliance certification. |
| *"All 3D avatars are fully MIT / commercially cleared today."* | **Overclaimed.** `male_presenter.glb` (Liam) is MIT-licensed, whereas **[`michelle.glb`](../../frontend/public/models/michelle.glb) requires formal Adobe Mixamo redistribution legal clearance before commercial public distribution**. |
| Legacy numbers from stale templates (`88` pytest, `338` files, Rust/WASM crates) | **False / Outdated.** Zero Rust or WASM code exists in Signary (`DOCUMENTATION_RECONCILIATION_REPORT.md`). |
| Unverified timelines or funding commitments (*"Launching Q3 2027"*) | **Invented.** Roadmap milestones are undated technical & research dependencies. |
