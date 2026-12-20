# Signary — Complete Product Intelligence Report
## Single Source of Truth for Flagship Storytelling & Presentation Design

**Document Purpose:** Narrative and factual foundation for an audience-facing Signary flagship presentation tailored to ordinary, non-technical audiences (accessibility advocates, educators, service leaders, partners, and reviewers).  
**Evidence Baseline:** Grounded directly in the active repository state on branch `feature/signary-3d-experience` (`K:\All Project - One Place\SIGN LANGUAGE\Sign Language Gesture Recognition Prototype`), reconciled product/architecture documentation, live UI inspection, and verified external accessibility statistics (WHO, UN, World Federation of the Deaf, and peer-reviewed sign-language recognition literature).  
**Supporting Companion Documents:**
- [`SIGNARY_FLAGSHIP_PRESENTATION_STORYBOARD.md`](SIGNARY_FLAGSHIP_PRESENTATION_STORYBOARD.md) — Slide-by-slide 16-slide narrative, visual direction, and pacing.
- [`SIGNARY_PRESENTATION_DESIGN_GUIDE.md`](SIGNARY_PRESENTATION_DESIGN_GUIDE.md) — Exact design tokens, light/dark rhythm, 3D/motion language, and inspected visual asset inventory.
- [`SIGNARY_PRESENTATION_EVIDENCE_REGISTER.md`](SIGNARY_PRESENTATION_EVIDENCE_REGISTER.md) — Claim verification register separating proven facts, external citations, illustrative scenarios, and prohibited overclaims.

---

## 1. Executive Product Summary

**Signary** is a local-first interactive sign recognition and communication prototype that turns recognized hand shapes into confirmable text and optional spoken output, while teaching everyday users through interactive 3D human demonstrations, tactile flashcards, and self-check quizzes. Named after the linguistic word *signary* — a finite, clearly defined set of signs — Signary rejects vague "black-box AI magic" promises. Instead of guessing wildly or hiding failures behind fake demos, Signary inspects real camera frames or uploaded images locally, checks clear certainty rules before suggesting a word, lets the human user confirm, reject, or retry before anything is spoken aloud, and draws a transparent line between what works today and what still requires real human research.

---

## 2. The Real-World Communication Problem

### Why This Barrier Exists
Human conversation relies on effortless, shared comprehension — yet millions of everyday encounters break down simply because two people do not share the same communication modality:

- According to the **World Health Organization (WHO)**, more than **1.5 billion people globally** live with some degree of hearing loss, and **430 million people** live with disabling hearing loss requiring rehabilitation (projected to exceed **700 million**, or roughly 1 in 10 people worldwide, by 2050).
- According to the **World Federation of the Deaf (WFD)** and the **United Nations** (highlighted for the International Day of Sign Languages), roughly **70 to 72 million deaf people worldwide** use more than **300 distinct national sign languages** — independent, fully structured visual languages with their own grammar, timing, facial expressions, and spatial meaning.

Everyday communication tools fail across this divide for a simple reason: voice assistants, phone menus, intercoms, classroom lectures, and spoken customer counters assume hearing and speech. Meanwhile, most hearing members of society have never learned even basic signs, leaving interactions slowed down by improvised pointing, scribbled phone notes, or social avoidance.

### Why Accessibility Is More Than a Translation App
True accessibility is not just dropping an automated guessing box onto a camera feed:
1. **Confidence matters in human conversation:** An inaccurate "guess" spoken aloud in a clinic, classroom, or reception desk can cause worse confusion — and frustration — than asking a person to clarify or show a sign again.
2. **Respect and agency belong to the human signer:** Deaf and hard-of-hearing signers are fluent communicators within visual languages; communication fails when environments and tools exclude visual communication, not because signers lack agency.
3. **Reciprocal learning lowers everyday friction:** A tool that also helps non-signers visually see, learn, and recognize key hand shapes builds shared readiness before urgent moments happen.

### Illustrative Everyday Scenarios *(Not Documented User Interviews)*
Because Signary has not yet conducted formal external user interviews or field studies, the following examples are **clearly labeled illustrative scenarios** reflecting everyday barriers documented in accessibility literature:
- **A basic quick request:** At a busy help desk or pharmacy counter where glass dividers or masks limit lip-reading, a signer wants to express immediate intent (*HELP*, *STOP*, *OK*, *YES*, *NO*, *THANK YOU*) clearly without holding up the queue or handing an unlocked phone back and forth.
- **Classroom inclusion:** A hearing student or teaching assistant wants to recognize foundational attention/response cues and practice hand shapes visually alongside a Deaf classmate rather than relying solely on delayed schedules or note-taking.
- **Service counter clarity:** A front-desk receptionist at a transit hub, library, or community office encounters someone signing a straightforward request and needs an honest prompt that shows *when* a hand gesture is clear versus *uncertain*, rather than guessing a wrong phrase.
- **Unfamiliar public settings:** In transit terminals, civic buildings, or emergency waiting areas where background noise or masks hinder spoken conversation, both parties need local, camera-private visual communication tools that work without uploading video to external servers.

---

## 3. Who Signary Is For

Signary is designed as an inclusive bridge between people who communicate differently, serving distinct needs across five primary groups:

| Audience Group | What They Need | How Signary Relates Today |
|---|---|---|
| **Deaf & hard-of-hearing signers** | Dignity, accurate acknowledgment of uncertainty, zero unwanted spoken errors, and private camera handling | Enforces explicit **Confirm / Reject / Retry** control before speech, keeps live camera frames in local memory, and honestly flags unsupported dynamic signs |
| **Non-signing family, peers & everyday communicators** | A low-stress, visual way to understand common hand shapes and practice recognizing them without intimidation | Offers interactive **3D demonstrations (Michelle & Liam)**, **Explore Cards** flashcards, and a **Test Yourself** quiz |
| **Schools, colleges & educational workshops** | Interactive teaching aids that pair real hand geometry with human 3D modeling and honest capability scope | Combines the landing learning studio with a live Recognition Studio and structured Vocabulary Reference |
| **Public-facing teams & service desks** | A privacy-conscious local browser/desk tool requiring no third-party video cloud for basic visual prompts | Runs from one local application origin (`/` & `/app`) supporting camera feed or image upload and spoken readout on confirmation |
| **Accessibility researchers & ethical dataset builders** | Clean separation between unvalidated prototypes and human-verified models, plus consent-first governance | Includes an operator-locked `/dataset` workspace enforcing consent separation, zero PII, distinct verification, and strict promotion gates |

---

## 4. The Signary Solution

**Signary** pairs an approachable visual learning experience with an honest, human-in-the-loop gesture recognizer running locally on standard hardware. Instead of framing artificial intelligence as an effortless magic translator, Signary treats every camera frame transparently: capturing hand landmarks on the local machine, measuring how sure the system actually is, handing control back to the user before speaking a single word, and visually demonstrating supported gestures through interactive 3D characters **Michelle** and **Liam**.

### The Six-Step User Experience
1. **Present:** A person shows a hand gesture to their webcam or uploads an image — locally in memory, with zero cloud video uploads.
2. **Observe:** Signary locates the hand and tracks **21 three-dimensional hand points** (wrist, knuckles, finger joints, and fingertips) normalized for hand size and camera framing.
3. **Interpret:** Signary evaluates supported static hand shapes using transparent geometric rules (with a separate experimental research track locked fail-closed until validated on real human video).
4. **Preview:** The user sees the proposed gesture name alongside live confidence, runner-up margin, and clear uncertainty feedback if the hand is missing, too small, dim, or ambiguous.
5. **Confirm or Reject:** Nothing enters the conversation transcript or speaks aloud automatically. Stable matches stage a dedicated confirmation prompt (**Confirm & speak**, **Reject**, or **Retry**).
6. **Communicate:** Upon confirmation, the word appends to the editable message composer and can be spoken clearly via browser speech synthesis — or paused, edited, and replayed anytime.

---

## 5. Complete User-Facing Product Experience

### 1. Interactive 3D Demonstration (Michelle & Liam)
- Visitors immediately encounter dual humanoid 3D presenters on the landing page (`/`): **Michelle** and **Liam**, rendered in interactive WebGL (or a matched warm architectural 2D vector illustration if WebGL is unavailable).
- Viewers can switch freely between Michelle and Liam, trigger example signs (`HELLO`, `YES`, `OK`, `PEACE`, `I LOVE YOU`), toggle **`0.5x Slow`** cadence to inspect exact finger placement, **Pause**, and **Replay**.
- Crucially, unsupported dynamic phrases (`THANK YOU`) are visibly labeled **`Unavail.`** right inside the demonstration selector so users see the real boundary before trying the live tool.

### 2. Live Recognition & Confirmation Studio (`/app`)
- Clean, calm studio layout uniting live **Camera (`4 fps`)** capture or **Drag-and-Drop / File Upload** on the left, **3D Presenter** feedback and **Confirm → Speak** gate on the upper right, and **Recognition Output** plus an editable **Transcript Composer** below.
- Clear human-readable states replace technical ambiguity: small or poorly lit hands prompt the user gently (*"Hand small or dim · move closer & check front light"*), rejected frames stay out of the transcript, and **Reject** or **Retry** immediately dismisses misreads without speaking.
- Viewers can also step through a labeled **Evaluator Walkthrough** safely without polluting their live spoken transcript.

### 3. Interactive Vocabulary Learning (`/`)
- **Learn through play (`Vocabulary Studio`):** A dark charcoal centerpiece spotlighting physical warm-ivory flashcards (**Explore Cards**) with tactile flip reveals and a 12-question **Test Yourself** quiz (*"What does this gesture mean?"*).
- Each card and quiz explanation pairs clean **21-point hand landmark illustrations** with anatomical hand-shape notes and clear labels showing whether a gesture is **Static · Verified** or a **Static shortcut** representing only a stationary trigger for a larger real-world sign.
- **Compact Gesture Reference:** Tucked neatly beneath the quiz in a collapsed warm-ivory drawer (**Browse all gestures**), expanding into compact grouped rows across all **12 active static shapes** and **19 vocabulary targets** — preserving honest distinctions without overwhelming visitors.

### 4. Accessibility & Privacy
- **Privacy by default:** Live camera and uploaded-image classification happens strictly in working RAM and discards frame bytes immediately upon response; no live inference images are saved to disk or sent to third-party clouds.
- **Consent separation:** Data collection routes are completely locked off (`HTTP 403`) by default unless an operator explicitly enables local collection mode, and live everyday app consent never grants permission for research training.
- **Accessible interaction design:** Warm ivory paper background with high-contrast dark obsidian ink (`#121110` on `#FAF7F2`), visible focus outlines, live screen-reader announcements (`aria-live`), non-color-only state cues (`✓`, `✕`, `!`, icons + text labels), full keyboard support, and automatic support for reduced-motion preferences (`prefers-reduced-motion`) and 2D WebGL fallbacks.

### 5. Honest Evaluation & Research Governance (`/dataset`)
- Signary avoids pretending untested capabilities are already working: dynamic sequence training (`landmark_temporal`) and an inherited neural-network classifier (`asl_cnn`) are visibly quarantined rather than hidden or disguised.
- Behind `/dataset`, researchers have infrastructure to register pseudonymous human participants with purpose-specific consent, capture multi-frame signing sessions, enforce independent second-person verification before acceptance, purge expired recordings, and enforce strict 10-point held-out testing gates before any future motion model can go live.

---

## 6. What Makes Signary Distinctive

| Differentiator | Evidence-Backed Basis in Signary | Comparison Guardrail |
|---|---|---|
| **Learning + Recognition in One Product** | Combines interactive 3D playback, flashcards, quiz, and live camera/upload studio inside one app | Compare against single-purpose demo viewers; do not claim "the first ever" |
| **Mandatory Confirmation Before Speech** | Confirmation card enforces explicit user approval (`Confirm & speak`, `Reject`, `Retry`) before spoken output | Protects social dignity vs. noisy auto-speaking argmax demos |
| **Honesty Built Into the Interface** | Shows `Unavail.` dynamic tags, marks temporal engine `Experimental / Untrained`, blocks `3.85%` failed CNN, and separates 5 capability tiers | Contrasts sharply with prototypes claiming "full ASL translation" over static frames |
| **3D Visual Symmetry (Michelle & Liam)** | Dual rigged humanoid presenters demonstrate signs at normal or `0.5x` speed across Landing and Studio | Both currently convey hands/arms without facial expressions (`0` facial morphs) |
| **Privacy-First Local Design & Consent Hygiene** | RAM-only live inference; operator-locked `/dataset` requiring explicit consent separation & PII checks | Verified in implementation and backend test suite; legal compliance audits have not been externally certified |

---

## 7. Current MVP vs. Awaiting Validation vs. Future Vision

Keeping these three buckets razor-sharp protects credibility with both technical reviewers and everyday audiences:

### A. Available & Implemented Today (Demonstrably Works)
- Live webcam (`~1` to `4 fps` depending on host CPU) and uploaded-image recognition for **12 isolated static single-hand shapes** via deterministic 21-landmark geometry (`landmark_core`).
- Open-set rejection when no hand, a very small hand, blurry/invalid detection, or low confidence/narrow margin occurs.
- Complete Landing experience (`/`) featuring interactive 3D demonstrations (Michelle & Liam, `0.5x` slow/pause/replay), interactive **Explore Cards** flashcards, 12-question **Test Yourself** quiz, and collapsed-by-default **Gesture Reference** index.
- Complete Recognition Studio (`/app`) with camera/upload switching, confidence/margin gauges, 3-frame lock confirmation gate, editable transcript, and browser speech synthesis.
- Responsive desktop, tablet (`768px`), and mobile (`390px`, `360px`) layouts verified cleanly with zero overflow plus WebGL 2D fallback and reduced-motion support.

### B. Implemented in Software, Awaiting Real-World Human Validation
- **Human-corpus validation of the 12 static handshapes:** Verified `120/120` on synthetic geometric test poses, **not yet measured across a diverse cohort of real human signers** (`humanCorpusEvaluation: null`).
- **Temporal motion-recognition scaffold (`landmark_temporal`):** Sliding sequence buffers, 44-feature trajectory extraction, participant-disjoint splitting, calibration checks, and fail-closed UI states are built, **but `0` consented human sequences have been collected** (`usable: false`, `0` promoted motion classes).
- **Local ML fine-tuning pipeline (`landmark_ml`) & `/dataset` Studio:** Functional behind operator lock and verified in automated tests, awaiting real participant recording sessions.
- **Physical assistive-tech, live camera, and hardware GPU validation:** Verified via `56/56` frontend DOM tests and headless Chromium software WebGL, awaiting live webcam, audio output, and human screen-reader walkthroughs.

### C. Future Product Vision (Planned / Proposed Beyond Current Scope)
- **Validated dynamic and two-handed sign vocabulary:** Expanding cleanly into motion-defined everyday words (e.g., *WHERE*, *MORE*, *BATHROOM*, *HELP*, *HOW*, *WHAT*, *WHEN*, dynamic *YES*/*NO*) once consented multi-signer data passes all promotion gates.
- **Body-anchored & facial context modeling:** Adding upper-body/face spatial landmarks to support body-anchored signs (*HELLO* temple wave, *THANK YOU* chin trajectory, *PLEASE* / *SORRY* chest motion, *EAT* / *DRINK*) and grammatical non-manual facial markers.
- **Continuous sentence phrasing & real-time latency optimization:** Moving beyond isolated single-hand stops via client-side edge landmarking (addressing current `~1.0–1.2 s` server CPU MediaPipe frame latency) and co-articulated sequence models.
- **Facial blendshapes & richer signing animation on 3D avatars:** Upgrading Michelle and Liam beyond hand/arm keyframe interpolation once linguistic non-manual expression modeling is ready.

---

## 8. Potential Real-World Impact (Distinct From Measured Impact)

- **Measured Impact Today:** **None claimed.** No public deployments, partner trials, or user-study accuracy/satisfaction figures exist yet.
- **Potential Impact If Validated & Expanded:**
  - Smoother, calmer first-contact interactions at clinics, municipal counters, libraries, transit hubs, and retail desks where brief visual prompts reduce misunderstanding without surrendering privacy.
  - Accessible visual onboarding that empowers curious hearing colleagues, family members, and students to learn accurate hand shapes alongside respectful awareness of sign language complexity.
  - A trustworthy engineering template for accessibility AI — showing how assistive tools can remain safe and humble by surfacing uncertainty and requiring user confirmation.

---

## 9. Honest Challenges, Risks & Constraints

1. **Vocabulary & Linguistic Ceiling:** Static single-handshapes cover only `12` isolated shapes (`1` unambiguous match in the `19`-target vocabulary). Full sign languages involve motion, two-hand symmetry, space, and facial grammar that static geometry cannot capture.
2. **Real Signer & Environmental Variability:** Hand size, skin tone, camera backlighting, motion blur, partial occlusion, and regional signing differences require substantial real participant data before any accuracy claims can be generalized.
3. **CPU Latency Bottleneck on Single-Frame HTTP Upload:** Server-side MediaPipe single-image inference measures roughly `1,028–1,176 ms` per frame on host CPU in baseline checks, constraining continuous high-speed live capture.
4. **Trust Risk of Misclassification:** Showing a confident wrong word — or auto-speaking without confirmation — breaks communication trust; hence Signary's strict rejection & confirmation gates must never be weakened for flashy demos.
5. **Visual & Asset Governance Caveats:** Neither 3D presenter supports facial expressions (`0` morph targets); additionally, **[`michelle.glb`](../../frontend/public/models/michelle.glb) requires formal Adobe Mixamo redistribution legal clearance or swap** before external commercial release, whereas **Liam ([`male_presenter.glb`](../../frontend/public/models/male_presenter.glb)) is clear under MIT License**.

---

## 10. Realistic Product Roadmap *(No Unverified Dates or Funding Claims)*

1. **Immediate Engineering & Hygiene Fixes**
   - Sync documented confidence/margin figures across landing copy (`0.55/+0.20` display vs `0.62/+0.14` default registry policy), resolve minor API schema/status edge cases (`ARC-06` `/gestures?engine=landmark_ml`, dormant `enrollParticipant` `notes?` field, security header doc sync), and resolve legal review or replacement of `michelle.glb`.
2. **Human Evaluation & Assistive Testing**
   - Conduct physical webcam, OS speech, and assistive screen-reader walkthroughs; run balanced multi-signer benchmark evaluation of `landmark_core` to measure real-world precision/recall and subgroup parity.
3. **Consented Human Data Cohort for Dynamic Signs**
   - Enroll `>= 12–15` consented human signers under `/dataset` governance to record verified non-body-anchored dynamic & two-handed vocabulary and test `train_temporal.py` against all 10 held-out promotion gates.
4. **Learning Studio & Real-Time Usability Enhancements**
   - Expand guided interactive quizzes, camera framing coach cues, and evaluate client-side browser landmark extraction to cut live latency below `250 ms`.
5. **Long-Term Multi-Cue Sign Language Research**
   - Research pose + face landmark fusion for body-anchored signs, facial grammar cues, and eventual continuous phrase recognition — promoting new capabilities strictly one verified milestone at a time.
