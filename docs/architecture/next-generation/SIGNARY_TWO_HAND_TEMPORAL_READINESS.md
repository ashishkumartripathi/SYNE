# Signary — Two-Hand & Temporal Recognition Readiness Audit (Mission 00 · Phase D)

**Critical Principle:** *Detecting two hands in an image is NOT equivalent to understanding two-hand spatial relationships, cross-hand occlusion, or temporal signed language syntax.*

---

## 1. Line-by-Line Audit of Existing Pipeline Capabilities

| Capability Checklist Item | Current Status | Exact Implementation Evidence | Technical Gap for Next-Gen Platform |
|---|---|---|---|
| **Configurable max hand count** | `VERIFIED CURRENT IMPLEMENTATION` | `Settings.max_hands = 2` (`SIGNARY_MAX_HANDS`, [`config.py`](../../../backend/app/config.py#L88)); passed as `num_hands=max_hands` to `HandDetector` ([`hand_detector.py`](../../../backend/app/vision/hand_detector.py#L186)). | Frontend & API do not expose per-request `numHands` configuration or single vs. dual-hand pack hints. |
| **Left / right handedness** | `VERIFIED CURRENT IMPLEMENTATION` (with caveat) | `HandDetector._swap_label()` maps MediaPipe `Left`/`Right` assuming unmirrored RGB frames (`hand_detector.py#L218-L228`); `compute_palm_orientation` flips cross-product for `Left`. | Still uploads/mirrored screenshots already flipped on disk invert chirality! Client should pass explicit `mirrored: boolean` flag rather than blind server swapping. |
| **Stable tracking across frames** | `NOT IMPLEMENTED` | `HandDetector` runs stateless `RunningMode.IMAGE` (`hand_detector.py#L185`). `_extract_rl_pair` (`temporal_features.py#L78-L104`) pairs by handedness label (`R` / `L`) per frame with zero optical-flow or Kalman track IDs. | Ambiguous when two hands overlap/cross and MediaPipe flips `Left`/`Right` handedness mid-trajectory; client `VIDEO` tracking mode needed. |
| **Missing-hand handling** | `VERIFIED CURRENT IMPLEMENTATION` (sequence path) | `temporal_features.py` represents missing slots via `_empty_slot()`, computes `dropout_fraction` & `max_consecutive_dropout`, and `TemporalFoundationRecognizer` rejects `< 0.60` `valid_hand_fraction` (`interrupted_hand_dropout`). | `extract_window_kinematics` fills empty slots with zeros on single frames without temporal interpolation or mask bitflags cleanly encoded in tensor inputs. |
| **Hand crossing & self-occlusion** | `NOT IMPLEMENTED` | `HandDetector` treats each MediaPipe detection independently; `_extract_rl_pair` drops excess ambiguous labels without spatial continuity disambiguation. | Crossing hands (`MY NAME IS`, `HELP`, `WHEN`) frequently cause MediaPipe identity swaps (`L <-> R`) and collapsed/jittery Z depths (`UNKNOWN` real-world false-accept behavior — `REQUIRES INVESTIGATION`). |
| **Partial occlusion** | `PARTIALLY IMPLEMENTED` | `landmark_features.py#L131-L133` computes `edge_clipped`; `hand_detector.py#L251` sets `too_small` (`< 40px`). `_extract_slot` drops any hand triggering `LandmarkValidationError` silently to `_empty_slot()`. | No per-landmark visibility/occlusion confidence vector preserved; MediaPipe `HandLandmarker` world vs normalized keypoints partially hallucinate occluded fingers (`REQUIRES EXTERNAL VALIDATION`). |
| **Relative hand positions & inter-hand relationships** | `PARTIALLY IMPLEMENTED` | `temporal_features.py#L149-L165` computes `inter_hand_dist_mean`, `inter_hand_dist_min`, `inter_hand_dist_std`, `inter_hand_delta`, and secondary hand `palm_normal_mean`. Static path (`services.py::_run_landmark`) **discards secondary hand completely** (`obs.landmarks` only). | Relative 3D signed vector (`wrist_left - wrist_right` scaled by mean palm size), finger-tip-to-palm contact vectors (`HELP`, `MORE`), and static two-hand geometry are absent. |
| **Sequence capture** | `VERIFIED CURRENT IMPLEMENTATION` (infra only) | `SessionBufferStore` (`temporal_buffer.py`), `POST /api/v1/predict/sequence` (`routes.py#L365`), `useRecognition.ts`, `temporalCommitter.ts`, and `HumanTemporalDatasetStore` (`/dataset/temporal/*`). | Streaming sequence path disabled by default UX; sends full base64 JPEGs sequentially at server CPU speed (~`1s` per frame!). Zero real consented samples on disk. |
| **Temporal feature extraction** | `PARTIALLY IMPLEMENTED` | `extract_window_kinematics()` (`temporal_features.py`) emits fixed `44`-dim aggregate stats (`TEMPORAL_FEATURE_DIM = 44`) over `(T, hands)`. | Aggregate summary drops ordered frame sequence `(T, F)` needed by GRU/TCN/Transformer models (distinguishing forward-then-down vs circle-then-stop trajectories). |
| **Gesture segmentation & co-articulation** | `PARTIALLY IMPLEMENTED` | Energy-based `onset_frame_index` / `peak_frame_index` / `offset_frame_index` in `temporal_features.py`; `temporalCommitter.ts` handles isolated gesture cooldown + `requireNeutralReturn`. | **Only supports isolated gestures separated by neutral pauses** — sliding-window frame drops or continuous signing transitions without neutral return remain `NOT IMPLEMENTED`. |

---

## 2. Five-Stage Technical Progression Roadmap (`PROPOSED DESIGN`)

### Stage 1 -> Clean Two-Hand Detection & Continuous Tracking
- Move live video stream detection to **client-side MediaPipe `HandLandmarker` in `RunningMode.VIDEO`** so tracking continuity uses MediaPipe's native temporal ROI tracker (`<= 33 ms/frame` target vs server `~1s`), passing explicit `mirroredInput` metadata rather than guessing image orientation.
- Add Hungarian / minimum-displacement track association (`wrist_t-1 -> wrist_t` matching in `core/`) so transient `Left`/`Right` classifier flickers during fast motion do not swap hand slots mid-sign.

### Stage 2 -> Two-Hand Static Handshape Classification (`79 + 79 + 12 = 170 dims`)
- Update `_run_landmark` / client `landmarkRuntime` from primary-hand-only (`obs.landmarks`) to canonical **`DualHandFrame` (`left_slot`, `right_slot`)**:
  - Slot `A` (Right, normalized `79`-dim + presence flag `1.0/0.0`)
  - Slot `B` (Left, normalized `79`-dim + presence flag `1.0/0.0`)
  - Canonical inter-hand static vector (**`12`-dim**): normalized 3D vector `(wrist_L - wrist_R) / mean_palm`, palm-normal dot product, pinch/contact proximity between `thumb/index tips` across hands (`MORE`, balanced symmetry metrics).
- Supports zero-padding (`presence = 0.0`) seamlessly so **both 1-hand (`l_sign`) and 2-hand static signs train and evaluate in one unified schema**!

### Stage 3 -> Two-Hand Spatial Gesture Recognition
- Incorporate relational anchor features (which hand is active vs passive base, vertical stacking `Left/Right` offset as in `HELP`, palmar alignment vs mirror symmetry).
- **Body/Face Anchor Boundary Awareness (`NOT IMPLEMENTED TODAY`):** Signs anchored to chin/temple/chest (`THANK YOU`, `HELLO`, `PLEASE`, `SORRY`, `EAT`, `DRINK`) cannot be distinguished accurately using MediaPipe HandLandmarker alone because hand boxes have no torso/face reference! Supporting Stage 3 spatial signs reliably across backgrounds requires optional lightweight **`PoseLandmarker` / `Face` upper-body anchor keypoints** (`nose`, `chin`, `left/right shoulder`, `torso midpoint` — `REQUIRES INVESTIGATION` on mobile WebGL overhead).

### Stage 4 -> Two-Hand Temporal Sequence Recognition
- Evolve temporal input representation cleanly from `44`-dim scalar summary (`temporal_features.py`) to **Resampled Fixed-Length Sequence Tensors `(T=24, D)`** alongside summary kinematics:
  - Per timestep `t in [0..23]`: `(canonical_right_features + velocity_dx_dy_dz, canonical_left_features + velocity, inter_hand_rel_vector, presence_masks)` exported to compact ONNX sequence classifiers (`1D-TCN` or lightweight `GRU`), alongside existing `44`-dim baseline for `sklearn -> ONNX` comparison.
  - Validate strictly under `train_temporal.py`'s existing 10 participant-disjoint promotion gates + stationary false-acceptance probes (`maxStationaryFalseAcceptRate <= 0.15`).

### Stage 5 -> Continuous Signing Segmentation *(Long-Term Horizon — `PROPOSED DESIGN`)*
- Transition from isolated fixed-window classification + `requireNeutralReturn` to **CTC / Sliding Connectionist Temporal Classification or boundary-aware Action Segmentation heads** capable of decoding fluent multi-sign strings without forced pauses between signs.
- Explicitly depends on multi-participant continuous sentence corpora, non-manual facial markers, and language-specific grammar models (`REQUIRES EXTERNAL VALIDATION`).
