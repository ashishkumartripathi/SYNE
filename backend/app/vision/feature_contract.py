"""Versioned holistic feature and modality contracts for SYNE temporal modeling."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

HOLISTIC_CONTRACT_ID = "syne.holistic_48d"
HOLISTIC_CONTRACT_VERSION = "1.1.0"
HOLISTIC_TENSOR_LEN = 24
HOLISTIC_FEATURE_DIM = 48

PROPOSED_V2_CONTRACT_ID = "syne.holistic_56d"
PROPOSED_V2_CONTRACT_VERSION = "2.0.0-draft"
PROPOSED_V2_FEATURE_DIM = 56


@dataclass(frozen=True, slots=True)
class FeatureDimSpec:
    """Self-documenting metadata for one coordinate of the holistic sequence tensor."""

    index: int
    name: str
    group: str  # "primary_hand" | "secondary_hand" | "two_hand_coupling" | "pose_anchors" | "non_manual"
    source: str
    unit: str
    normalization_rule: str
    missing_data_semantics: str
    compatible_models: tuple[str, ...] = (
        "syne-tcn-attention-v1",
        "syne-human-eval-extratrees-48d",
        "syne-human-eval-rf-48d",
    )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _hand_group_specs(prefix: str, group: str, start_idx: int) -> list[FeatureDimSpec]:
    src = "MediaPipe HandLandmarker (21 3D landmarks, aspect-ratio corrected)"
    miss = "0.0 whenever this hand slot is absent on the resampled frame; interpolation never smears missing hands across gaps"
    return [
        FeatureDimSpec(start_idx + 0, f"{prefix}_present", group, src, "binary {0,1}", "Nearest-frame discrete presence indicator", "0.0 = hand absent", ("syne-tcn-attention-v1", "syne-human-eval-extratrees-48d")),
        FeatureDimSpec(start_idx + 1, f"{prefix}_wrist_rel_x", group, src, "normalized_scale_units", "(wrist.x*AR - origin.x) / scale (shoulder_width*0.45 if pose else mean_palm)", miss),
        FeatureDimSpec(start_idx + 2, f"{prefix}_wrist_rel_y", group, src, "normalized_scale_units", "(wrist.y - origin.y) / scale, clipped [-10, 10]", miss),
        FeatureDimSpec(start_idx + 3, f"{prefix}_vel_x", group, src, "scale_units/sec", "dx/dt clipped [-15, 15]", miss),
        FeatureDimSpec(start_idx + 4, f"{prefix}_vel_y", group, src, "scale_units/sec", "dy/dt clipped [-15, 15]", miss),
        FeatureDimSpec(start_idx + 5, f"{prefix}_speed", group, src, "scale_units/sec", "hypot(vel_x, vel_y)", miss),
        FeatureDimSpec(start_idx + 6, f"{prefix}_palm_normal_x", group, src, "unit_vector", "Cross-product handedness-consistent palm normal X", miss),
        FeatureDimSpec(start_idx + 7, f"{prefix}_palm_normal_y", group, src, "unit_vector", "Cross-product handedness-consistent palm normal Y", miss),
        FeatureDimSpec(start_idx + 8, f"{prefix}_palm_normal_z", group, src, "unit_vector", "Cross-product handedness-consistent palm normal Z", miss),
        FeatureDimSpec(start_idx + 9, f"{prefix}_ext_thumb", group, src, "ratio [0..1+]", "Thumb tip-to-wrist / CMC extension ratio", miss),
        FeatureDimSpec(start_idx + 10, f"{prefix}_ext_index", group, src, "ratio [0..1+]", "Index finger tip-to-MCP normalized extension", miss),
        FeatureDimSpec(start_idx + 11, f"{prefix}_ext_middle", group, src, "ratio [0..1+]", "Middle finger tip-to-MCP normalized extension", miss),
        FeatureDimSpec(start_idx + 12, f"{prefix}_ext_ring", group, src, "ratio [0..1+]", "Ring finger tip-to-MCP normalized extension", miss),
        FeatureDimSpec(start_idx + 13, f"{prefix}_ext_pinky", group, src, "ratio [0..1+]", "Pinky finger tip-to-MCP normalized extension", miss),
        FeatureDimSpec(start_idx + 14, f"{prefix}_thumb_index_pinch", group, src, "palm_ratio", "Thumb-tip to index-tip distance / palm_size, clipped [0, 4]", miss),
        FeatureDimSpec(start_idx + 15, f"{prefix}_confidence", group, src, "score [0..1]", "MediaPipe handedness detection score", miss),
    ]


HOLISTIC_48D_CONTRACT: tuple[FeatureDimSpec, ...] = tuple(
    _hand_group_specs("primary", "primary_hand", 0)
    + _hand_group_specs("secondary", "secondary_hand", 16)
    + [
        FeatureDimSpec(32, "two_hand_present", "two_hand_coupling", "Paired MediaPipe hands", "binary {0,1}", "1.0 iff both primary and secondary hands present", "0.0 unless both hands present"),
        FeatureDimSpec(33, "inter_hand_dx", "two_hand_coupling", "Primary vs secondary wrists", "scale_units", "primary_wrist_rel_x - secondary_wrist_rel_x", "0.0 unless both hands present"),
        FeatureDimSpec(34, "inter_hand_dy", "two_hand_coupling", "Primary vs secondary wrists", "scale_units", "primary_wrist_rel_y - secondary_wrist_rel_y", "0.0 unless both hands present"),
        FeatureDimSpec(35, "inter_hand_dist", "two_hand_coupling", "Primary vs secondary wrists", "scale_units", "hypot(dx, dy)", "0.0 unless both hands present"),
        FeatureDimSpec(36, "inter_hand_dist_vel", "two_hand_coupling", "Temporal distance delta", "scale_units/sec", "d(inter_hand_dist)/dt clipped [-15, 15]", "0.0 unless consecutive two-hand frames"),
        FeatureDimSpec(37, "two_hand_articulation_symmetry", "two_hand_coupling", "5-finger extension vectors", "similarity [0..1]", "1 - min(1, mean(|primary_ext - secondary_ext|))", "0.0 unless both hands present"),
        FeatureDimSpec(38, "pose_available", "pose_anchors", "MediaPipe PoseLandmarker Lite (33 landmarks)", "binary {0,1}", "1.0 iff shoulder anchors observed on frame", "0.0 = PoseLandmarker not captured or no person detected"),
        FeatureDimSpec(39, "primary_to_chin_dist", "pose_anchors", "Pose/Face chin + primary wrist", "shoulder_width_units", "hypot(wrist_iso - chin_iso) / shoulder_width_iso clipped [0, 4]", "0.0 when pose absent; 2.0 default sentinel when pose present without chin"),
        FeatureDimSpec(40, "primary_to_chest_dist", "pose_anchors", "Pose mid-shoulder-hip chest + primary wrist", "shoulder_width_units", "hypot(wrist_iso - chest_iso) / shoulder_width_iso clipped [0, 4]", "0.0 when pose absent; 2.0 sentinel if chest missing"),
        FeatureDimSpec(41, "primary_to_forehead_dist", "pose_anchors", "Pose/Face forehead + primary wrist", "shoulder_width_units", "hypot(wrist_iso - forehead_iso) / shoulder_width_iso clipped [0, 4]", "0.0 when pose absent; 2.0 sentinel if forehead missing"),
        FeatureDimSpec(42, "wrist_above_shoulder_offset", "pose_anchors", "Pose shoulder_center vs primary wrist", "shoulder_width_units", "(shoulder_center.y - wrist.y) / shoulder_width clipped [-2, 2]", "0.0 when pose absent"),
        FeatureDimSpec(43, "nms_available", "non_manual", "MediaPipe FaceLandmarker (468/478 landmarks + blendshapes)", "binary {0,1}", "1.0 iff facial non-manual cues genuinely measured with confidence > 0", "0.0 = FaceLandmarker not captured or face occluded"),
        FeatureDimSpec(44, "brow_raise", "non_manual", "FaceLandmarker blendshapes / brow-eye span", "normalized [-1..+1]", "Mean browInnerUp/browOuterUp minus browDown, clipped [-1, 1]", "0.0 when FaceLandmarker absent or neutral"),
        FeatureDimSpec(45, "head_nod_vel", "non_manual", "FaceLandmarker nose pitch rate", "norm_units/sec", "Temporal d(vertical nose-to-eye-mid offset)/dt clipped [-3, 3]", "0.0 on single frame or FaceLandmarker absent"),
        FeatureDimSpec(46, "head_shake_vel", "non_manual", "FaceLandmarker nose yaw rate", "norm_units/sec", "Temporal d(horizontal nose-to-eye-mid offset)/dt clipped [-3, 3]", "0.0 on single frame or FaceLandmarker absent"),
        FeatureDimSpec(47, "mouth_open", "non_manual", "FaceLandmarker jawOpen blendshape / lip ratio", "ratio [0..1]", "jawOpen score or inner-lip gap / inter-ocular width clipped [0, 1]", "0.0 when FaceLandmarker absent"),
    ]
)

assert len(HOLISTIC_48D_CONTRACT) == HOLISTIC_FEATURE_DIM, "Contract must specify all 48 dimensions exactly."


PROPOSED_V2_EXTENSIONS: tuple[dict[str, Any], ...] = (
    {"indices": "48..50", "names": ("secondary_to_chin_dist", "secondary_to_chest_dist", "secondary_to_forehead_dist"), "reason": "Capture asymmetric two-hand signs where left hand touches body anchors while right signs in space."},
    {"indices": "51..52", "names": ("head_pitch_state", "head_yaw_state"), "reason": "Separate sustained head tilt/turn posture states from transient nod/shake angular velocities."},
    {"indices": "53..55", "names": ("shoulder_tilt_angle", "chin_present_mask", "face_confidence"), "reason": "Disambiguate neutral posture zeros from missing-chin sentinel values and track torso lean."},
)


def describe_holistic_contract() -> dict[str, Any]:
    """Return machine-readable audit specification for SYNE's 48D holistic contract and v2 proposal."""
    return {
        "contractId": HOLISTIC_CONTRACT_ID,
        "version": HOLISTIC_CONTRACT_VERSION,
        "sequenceLength": HOLISTIC_TENSOR_LEN,
        "featureDim": HOLISTIC_FEATURE_DIM,
        "dimensions": [d.to_dict() for d in HOLISTIC_48D_CONTRACT],
        "auditFindings": {
            "preservesHandConfiguration": True,
            "preservesTwoHandInteraction": True,
            "preservesMovementTrajectories": True,
            "preservesBodyRelativePosition": "Primary hand anchored when PoseLandmarker present; frame-0 wrist fallback when pose absent.",
            "preservesFacialNonManualSignals": "Brow raise, head nod velocity, head shake velocity, mouth aperture + explicit nms_available gate.",
            "knownV1Limitations": [
                "Body-anchor distances (dims 39..41) track only the primary high-energy hand, not secondary hand anchors.",
                "Velocity channels (dims 45..46) encode head nod/shake rate without sustained pitch/yaw posture angle state.",
            ],
        },
        "proposedV2Extension": {
            "contractId": PROPOSED_V2_CONTRACT_ID,
            "version": PROPOSED_V2_CONTRACT_VERSION,
            "featureDim": PROPOSED_V2_FEATURE_DIM,
            "additionalChannels": list(PROPOSED_V2_EXTENSIONS),
            "backwardCompatibility": "Channels [0..47] remain bit-identical to holistic_48d_v1; existing 48D bundles unaffected.",
        },
    }
