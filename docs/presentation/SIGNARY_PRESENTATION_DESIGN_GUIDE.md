# Signary — Presentation Visual Identity & Asset Guide

**Design Mandate:** Inherit Signary's exact editorial visual language (defined in [`frontend/tailwind.config.js`](../../frontend/tailwind.config.js) and [`frontend/src/styles/index.css`](../../frontend/src/styles/index.css)) so the flagship slide deck looks unmistakably like the product experience — warm, sculptural, restrained, accessible, and 70–80% visual.

---

## 1. Exact Color Palette

### Core Brand & Surface Tokens
| Role | Hex | Usage in Presentation |
|---|---|---|
| **Warm Ivory** (`paper`) | `#FAF7F2` | Primary light editorial slide background (`Hero`, clarity, Studio UI showcase, boundaries) |
| **Travertine** (`paper-deep`) | `#F0EAE0` | Secondary warm light surface (`Features`, `Privacy`, data callout contrast slides) |
| **Card Cream / Pure Card** (`paper-card`) | `#FFFEFA` | Floating flashcard / UI showcase elevation surface |
| **Obsidian** (`charcoal`) | `#0E0D0C` | Full-black cinematic dramatic slides (`Problem`, `Meet Signary`, `#vocabulary`, `Horizon`, `Close`) |
| **Charcoal** (`charcoal-soft`) | `#151311` / `#171513` | Deep dark stage surface (`HowItWorks` journey, dual 3D presenter stage) |
| **Ember Orange** (`signal`) | `#FF5A1F` | Fingertip keypoint highlights, active focus accents, hairline step dots, gradient start |
| **Deep Crimson** (`signal-deep` / Ember End) | `#B22214` | Gradient end (`#FF5A1F -> #B22214`), emphasis italics (`brand-600/700` `#AA2E11` / `#8A220D`) |
| **Primary Light Ink** (`ink`) | `#121110` | High-contrast serif headlines & body copy on Warm Ivory / Travertine |
| **Muted Stone** (`ink-muted`) | `#6E6860` | Supporting descriptions, technical metadata, citations |
| **Inverted Ivory Ink** (`charcoal-ink`) | `#F8F4ED` | High-contrast display & body text on Obsidian / Charcoal |
| **Muted Dark Ash** (`charcoal-muted`) | `#A39C93` | Subtle captions and footnotes on dark slides |
| **Hairline Dividers** (`line` / `line-strong`) | `#E6DFD5` / `#CEC5B9` | Thin `1px` editorial separators & table borders |

### Semantic Status Indicators *(Always Paired With Text + Icon, Never Color Alone)*
- **Verified Static (`success`):** `#157A54` on `#E8F6EE` (`✓`)
- **Awaiting Evaluation / Uncertain (`warn`):** `#B85D0E` on `#FEF2E4` (`!`)
- **Blocked / Rejected / Failed (`danger`):** `#C83232` on `#FDECEC` (`✕`)

---

## 2. Typography Direction

| Typographic Role | Font Family | Fallback Stack | Weight & Tracking Guidance |
|---|---|---|---|
| **Oversized Editorial Display** | `Instrument Serif` | `"Iowan Old Style", Palatino, Georgia, serif` | Regular (`400`) + *Italic* accents on emotional phrases (`line-height: 0.98–1.08`, tight tracking `-0.016em` to `-0.028em`) |
| **Body & UI Headings** | `Inter` | `"Segoe UI Variable Text", "Segoe UI", system-ui, sans-serif` | Regular `400`, Medium `500`, Semibold `600`; crisp short statements (`<= 45ch` measure) |
| **Spec Labels, Counters & Footnotes** | `JetBrains Mono` | `"Cascadia Mono", Consolas, ui-monospace, monospace` | Uppercase eyebrows (`0.12em–0.18em` tracking), tabular figures (`.tabular`) for `430M+`, `01 / 12`, `62%` |

---

## 3. Gradients, Diffusion & Geometric Cuts

- **Brand Accent Gradient:** `linear-gradient(90deg, #FF5A1F 0%, #E24115 55%, #B22214 100%)` — apply to primary action visuals, progress meters, and selective *italic* key display phrases only.
- **Controlled Ember Diffusion:** On dark Obsidian `#0E0D0C` slides (`03`, `05`, `11`, `14`, `16`), anchor a single large blurry radial halo (`rgba(255,90,31,0.28)` -> `rgba(163,28,20,0.12)` -> `transparent`) behind the hero hand/3D subject; on light `#FAF7F2` slides, keep glows under `18–22%` opacity in corners.
- **Polygonal Section Cuts:** Use asymmetrical low-angle SVG diagonals (`polygon` cuts transitioning between `#FAF7F2`/`#F0EAE0` and `#0E0D0C`, as seen in `Hero.tsx` -> `Problem.tsx` and `FinalCTA.tsx`) as signature slide-to-slide transition cues.
- **Faint Hairline Grid:** Light `#FAF7F2` architectural slides may carry an ultra-faint `96px × 96px` line grid at ~`3%` ink opacity (`rgba(18,17,16,0.032)`) fading cleanly near focal subjects.
- **What to Avoid:** Rainbow gradients, glossy neon glows, glassmorphism blurs over busy content, multiple heavy drop shadows on one slide, or stock clipart hand vectors.

---

## 4. Light & Dark Cadence + Layout Rules

- **Rhythm Ratio (`10` Light / `6` Dark across 16 slides = `62.5%` / `37.5%`):**
  - Open light (`01–02`), strike emotionally dark (`03`), return light for contrast (`04`), pivot dramatically full-black (`05`), explain product clearly in light (`06–07`), showcase living 3D characters dark (`08`), detail live Studio & Confirmation agency cleanly in light (`09–10`), spotlight tactile interactive vocabulary out of pitch-black (`11`), ground ethics & verified reality in light (`12–13`), project long-term horizon darkly (`14`), close grounded roadmap light (`15`), and end with high-drama obsidian horizon (`16`).
- **Layout Diversity:** Vary slide anchors across full-bleed split photography (`03`), typographic giant numerals (`02`), symmetric horizontal 4-beat divider band (`06`), dual floating elevation (`10`, `11`), and clean three-lane matrix (`13`). Never repeat identical two-column templates consecutively.
- **Visual-First Restraint:** Maintain `~70–80%` visual/whitespace area and `~20–30%` text; max ~`25–45` words per slide outside footnoted citation captions.

---

## 5. 3D Visual Language & Motion Principles

- **Recurring Visual Protagonists:** **Michelle** (`michelle.glb`) and **Liam** (`male_presenter.glb`) serve as calm, dignified human anchors demonstrating handshape clarity at `1.0x` and `0.5x` slow speeds cleanly grounded on subtle rimmed circular plinths.
- **Landmark Constellation Art:** Transform Signary's 21-point wrist-normalized geometry ([`HandGlyphSvg.tsx`](../../frontend/src/components/HandGlyphSvg.tsx)) — terracotta bone lines `#8A220D`, muted joints `#9E9488`, glowing Ember fingertips `#FF5A1F` — into kinetic hero motifs linking real human photography (`sign-ok-hand-studio.webp`) to 3D avatars.
- **Motion Curve & Accessibility:** Smooth, weighty deceleration (`cubic-bezier(0.22, 1, 0.36, 1)`); zero jittery spring bounces; zero infinite background noise loops; strictly prepare a static high-contrast reduced-motion fallback for every animated sequence.

---

## 6. Visual Asset Inventory (Exact Inspected Repository & Verification Paths)

*(All relative paths resolve from `K:\All Project - One Place\SIGN LANGUAGE\` unless noted under repo `Sign Language Gesture Recognition Prototype\`)*

### A. Production Models, Photographs & Vector Marks Inside Repository
| Asset Path (inside repo root) | Type & Specs | What It Depicts | Target Slide(s) | Presentation Readiness & Caveat |
|---|---|---|---|---|
| `frontend/public/models/male_presenter.glb` | glTF 2.0 (`3,711,360` B, MIT License) | **Liam** adult male 3D presenter (`42,601` tris, Mixamo rig, `0` facial morphs) | `01`, `08`, `10`, `16` | **Ready for dedicated renders.** Clear MIT attribution (`Tiffany Do / VALID`). Render bespoke high-DPI transparent turntable stills/clips in Blender/WebGL rather than relying solely on browser viewport grabs. |
| `frontend/public/models/michelle.glb` | glTF 2.0 (`3,276,888` B, Mixamo/Three.js origin) | **Michelle** female 3D presenter (yellow trousers, headphones, `0` facial morphs) | `01`, `08`, `16` | **Usable internally; Legal Review Required before external public distribution.** Adobe Mixamo standalone distribution rights require formal legal verification or asset swap prior to public launch. |
| `frontend/public/images/sign-language-hands-studio.webp` | WebP (`1024×683`, `18,242` B, **CC0 1.0**) | Dramatic dark-backdrop photo of two human hands signing | `03` | **Direct use ready** on dark Obsidian slides (`03`); crop/scale proportionally (`<= 1024px` wide max native — do not stretch past ~65% slide width without upscaling). |
| `frontend/public/images/sign-ok-hand-studio.webp` | WebP (`683×1024`, `13,156` B, **CC0 1.0**) | Studio portrait frame of human hand forming the `OK` sign on soft ivory | `07` | **Direct use ready** on Light Travertine / Ivory slides (`07`); pair cleanly next to `ok_sign` 21-point SVG diagram. |
| `frontend/src/components/Logo.tsx` | Inline React SVG (`Mark` + `Signary` wordmark) | **Current Signary Mark:** `#121110` rounded square, `#FAF7F2` palm, `#FF5A1F` ember fingertip | `01`, `05`, `16`, corner bug | **Authoritative Logo.** Re-export SVG path verbatim from `Logo.tsx` lines `14–34` (`tone="dark"` or `"light"`). |
| `frontend/public/favicon.svg` | Static SVG (`670` B) | **Legacy Navy Mark** (`#174574` square, `#F28C28` dot) | **DO NOT USE** | **Stale asset mismatch** — uses pre-redesign navy theme instead of `#121110` Obsidian / `#FF5A1F` Ember. |
| `frontend/src/components/HandGlyphSvg.tsx` | Parametric SVG (`12` verified poses) | Architectural 21-point hand landmark diagrams (`#FAF4EC` pill, `#8A220D` / `#FF5A1F`) | `05`, `07`, `11` | **Ready to export.** Export crisp infinite-resolution SVGs of `open_palm`, `ok_sign`, `peace_sign`, `i_love_you`, `l_sign`. |
| `frontend/src/landing/HeroSceneWrapper.tsx` (`HeroFallbackGraphic`) | Embedded SVG illustration | 2D warm-ivory/ember architectural presenter silhouette (`#FAF4EC`, `#FF5A1F`) | `12` | Clean visual proof of 2D non-WebGL resilience; export or screenshot cleanly. |

### B. Inspected Screenshots in Scratch Folder (`..\_tmp_signary_flagship\pw\`)
*(Inspected via headless Chromium SwiftShader software WebGL — suitable directly for mockups/layout reference or clean WebGL cards, **except where flagged below**)*

| Exact Path (under `K:\All Project - One Place\SIGN LANGUAGE\`) | Dimensions / Subject | Slide Use | Visual Quality & Suitability Note |
|---|---|---|---|
| `_tmp_signary_flagship\pw\m16_final_shots\m16_01_hero_michelle_1440.png` | `1440×900` Hero + Michelle (`HELLO`) + Ember Glow | `01` (ref / frame) | **Suitable for UI mockup** (crisp Ember/Ivory palette, intact Michelle arms). Crop or mask browser top nav if placing inside device bezel. |
| `_tmp_signary_flagship\pw\screenshots_v2\v2_hero_liam_1440.png` | `1440×900` Hero + Liam (`PEACE`) | `08` (ref) | **Suitable for UI reference** showing Liam signing `PEACE` cleanly in current Ember/Ivory theme. |
| `_tmp_signary_flagship\pw\m16_final_shots\m16_02_hero_michelle_peace.png` | `1440×900` Hero + Michelle (`PEACE`) | `08` | **Suitable** showing Michelle `PEACE` contrast against light card. |
| `_tmp_signary_flagship\pw\m16_final_shots\m16_04b_studio_michelle_signing.png` & `m16_06_studio_liam.png` | `1440×900` Recognition Studio `/app` (Michelle & Liam variants) | `09`, `10` | **Direct UI showcase candidates.** Note left camera box shows Playwright headless `Camera error` notice — **retake on live machine with a sample hand image uploaded** before final keynote! |
| `_tmp_signary_flagship\pw\screenshots_v2\v2_problem_dark.png`, `v2_solution_ivory.png`, `v2_journey_charcoal.png`, `v2_features.png`, `v2_cta_footer.png` | `1440×900` Sections (`01`, `02`, `03`, `05`, `FinalCTA`) | Design moodboard | **Clean theme reference** confirming palette and typography spacing (note `v2_solution_ivory.png` frames `OK` photo + glyph card cleanly). |
| `_tmp_signary_flagship\pw\m16_final_shots\m16_07_vocab_deck_front.png` & `m16_08_vocab_deck_back.png` | `1440×900` Obsidian Flashcard front (`01/12`) & flipped `HELLO` back | `11` | **Ready for direct cropped card composition** (both front mystery prompt and flipped explanation look balanced and ultra-sharp). |
| `_tmp_signary_flagship\pw\m16_final_shots\m16_09_quiz_feedback.png` & `m16_10_quiz_complete.png` | `1440×900` Quiz `✓`/`✕`/`!` feedback & completion card | `11` | **Ready for direct use** on dark Slide `11`. |
| `_tmp_signary_flagship\pw\m16_1_shots\m16_1_collapsed_1440.png` & `m16_1_expanded_1440.png` | `1440×900` Compact collapsed & expanded **Gesture Reference** drawer | `11`, `13` | **Ready for direct use** showcasing collapsed compact pill and crisp row typography. |
| `_tmp_signary_flagship\pw\m16_final_shots\m16_11_tablet_768.png`..`m16_16_studio_mobile_360.png` | `768×1024`, `390×844`, `360×800` responsive checks | Appendix / Mobile cue | Clean responsive proofs (`0` clipping). |
| `_tmp_signary_flagship\pw\screenshots_v2\v2_studio_1440.png` | `1440×900` Studio (Liam box **blank** mid-load) | **EXCLUDE** | Liam WebGL canvas had not finished loading; use `m16_06_studio_liam.png` instead. |
| `_tmp_signary_flagship\pw\screenshots\*` | Old Navy/Blue UI Screenshots (`#174574` / `#2463A6`) | **EXCLUDE** | Pre-redesign color system — clashes visually with Warm Ivory / Ember / Obsidian deck. |
| `_tmp_signary_flagship\audit_m16_diag\*` | Pre-fix Michelle bug reproductions (`spa_02`, `spa_03`) | **EXCLUDE** | Diagnostic failure captures of broken bone quaternions fixed later in Mission 16. |

---

## 7. Missing Visuals to Produce Before Deck Finalization

1. **Active Live Recognition Studio Screenshot (`/app`) With Classified Hand Upload:** Capture a `2880×1800` Retina screenshot of Recognition Studio while a real CC0/consented sample hand image (`OK` or `PEACE`) is classified showing `STATUS: RECOGNIZED`, active landmark skeleton overlay, filled confidence gauge, active **ConfirmationCard (`Confirm & speak`)**, and spoken output (`m16_04b` / `m16_06` currently show `"The camera could not be started"` from headless testing).
2. **Isolated Transparent 3D Renders / Turntable Clips (`Michelle` & `Liam`):** Render high-resolution (`>= 2048px` alpha-PNG stills or smooth ProRes/WebM transparent overlays) directly from `male_presenter.glb` and `michelle.glb` (after legal clearance) so slides can float large 3D figures cleanly without rectangular browser frames.
3. **Standalone SVG Logo Export (`Obsidian` & `Ivory` variants):** Save [`Logo.tsx`](../../frontend/src/components/Logo.tsx) geometry into clean vector `.svg` files replacing the outdated navy `favicon.svg`.
4. **Dataset & Evaluation Studio Screenshot (`/dataset`):** No presentation screenshot of `/dataset` exists in `pw/` today; capture a clean `1440×900` screenshot if adding an appendix slide on research consent & governance.
5. **High-Resolution Human Environment Photos (Optional Slides `03` & `15`):** Check licensing cleanly before sourcing optional editorial photography of public-facing service counters or inclusive classrooms (zero generic corporate stock smiles).
