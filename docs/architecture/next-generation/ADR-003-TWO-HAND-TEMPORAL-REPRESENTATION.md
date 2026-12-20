# ADR-003: Two-Hand Spatial & Temporal Gesture Representation

- **Status:** `Proposed` *(Draft recommendation — awaiting owner approval)*

## 1. Context
[`backend/app/vision/landmark_features.py`](../../../backend/app/vision/landmark_features.py) extracts `79`-dim features solely from the primary hand (`obs.landmarks` in `services.py`), ignoring the second detected hand for static classification. Meanwhile, [`temporal_features.py`](../../../backend/app/vision/temporal_features.py) collapses dual-hand windows (`window_size=20`) into 44 aggregate scalar kinematics (`TEMPORAL_FEATURE_DIM = 44`), discarding ordered frame trajectories.

## 2. Problem
Supporting two-hand static signs, spatial inter-hand geometry, and dynamic movement trajectories requires a clean representation unifying 1-hand and 2-hand signing without degrading single-hand accuracy or overfitting to background camera aspect ratios.

## 3. Options Considered
1. **Keep 79-dim single-hand static + 44-dim aggregate stats:** Cannot represent ordered trajectories (e.g., circle vs. tap) or two-hand static poses.
2. **Raw RGB Video 3D-CNN (`ResNet3D`/`I3D`):** Heavy model weights (`> 50 MB`), hard to run offline cleanly on mobile CPUs, and overfits to skin tone/lighting/backgrounds (as failed `signary-cnn-v1` demonstrated).
3. **Canonical `DualHandFrame` (`170`-dim) + Sequence Tensor (`(T=24, D)`):** Combine invariant Right slot (`79`), invariant Left slot (`79`), and 12-dim inter-hand relative spatial/orientation geometry (`presence masks`, normalized delta `wrist_L - wrist_R`, palm dot product, fingertip contact proximities) cleanly for both static (`1×170`) and resampled sequence tensors (`24×D`, augmented with velocity channels & optional upper-body anchors in Stage 5).

## 4. Recommended Decision
Adopt **Option 3 (`DualHandFrame` + Resampled Sequence Tensor)** paired with wrist-proximity track continuity and explicit `mirroredInput` flags cleanly replacing blind handedness swapping.

## 5. Consequences
- Positive: One schema seamlessly expresses 1-hand static (`zero-padded second slot`), 2-hand static, and dynamic 1/2-hand gestures; stays tiny enough for `< 2 MB` ONNX export.
- Negative: Body-anchored signs (*THANK YOU*, *HELLO*, *SORRY*) still remain flagged out of scope until upper-body torso/face landmarks (`PoseLandmarker`) are researched cleanly.

## 6. Security Implications
- Landmark tensors carry pure anonymized geometry (zero camera pixels transmitted or persisted on live prediction).

## 7. Dependencies
- `ADR-001` (Contract), `M2` (Dual-Hand track & spatial features), `M3` (Human temporal dataset & `PREDECLARED_PROMOTION_THRESHOLDS`).

## 8. Verification Criteria
- Unchanged precision on single-hand static fixtures under zero-padding (`Gate G4`); dynamic models promoted ONLY if all held-out participant gates pass (`Gate G5`).
