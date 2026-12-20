"""Mission 06 tests for live holistic PoseLandmarker + FaceLandmarker capture & 48D contract."""

from __future__ import annotations

import shutil
from types import SimpleNamespace
from pathlib import Path

import numpy as np
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.vision.feature_contract import (
    HOLISTIC_48D_CONTRACT,
    HOLISTIC_FEATURE_DIM,
    describe_holistic_contract,
)
from app.vision.holistic_detector import HolisticLandmarkExtractor, _build_pose_payload
from test_temporal_foundation import _png_b64


def _isolated_settings(tmp_path: Path) -> Settings:
    src_models = Path(__file__).resolve().parent.parent / "models"
    dst_models = tmp_path / "models"
    if not dst_models.exists():
        shutil.copytree(src_models, dst_models)
    return Settings(
        model_dir=dst_models,
        data_dir=tmp_path / "data",
        enable_data_capture=True,
        operator_token="mission06-op-token",
        static_dir=None,
        log_json=False,
        log_level="CRITICAL",
        inference_workers=1,
    )


def test_holistic_feature_contract_documents_every_48_dim_and_api_endpoint(tmp_path: Path):
    spec = describe_holistic_contract()
    assert spec["featureDim"] == HOLISTIC_FEATURE_DIM == 48
    assert len(HOLISTIC_48D_CONTRACT) == 48
    assert [d["index"] for d in spec["dimensions"]] == list(range(48))
    for dim in spec["dimensions"]:
        assert dim["name"]
        assert dim["source"]
        assert dim["normalization_rule"]
        assert dim["missing_data_semantics"]
    assert spec["proposedV2Extension"]["featureDim"] == 56

    app = create_app(_isolated_settings(tmp_path))
    with TestClient(app) as client:
        res = client.get("/api/v1/model/holistic-contract")
        assert res.status_code == 200
        body = res.json()
        assert body["contractId"] == "syne.holistic_48d"
        assert len(body["dimensions"]) == 48


def test_holistic_extractor_synthesizes_pose_and_face_nms_with_velocities():
    model_dir = Path(__file__).resolve().parent.parent / "models"
    extractor = HolisticLandmarkExtractor(model_dir)
    try:
        # 1. Verify genuine .task models initialize & return honest empty on blank RGB
        blank = np.zeros((256, 256, 3), dtype=np.uint8)
        empty_res = extractor.detect_rgb(blank, timestamp_ms=100.0, session_key="test_blank")
        assert empty_res.pose_model_loaded is True
        assert empty_res.face_model_loaded is True
        assert empty_res.pose is None
        assert empty_res.non_manual is None
        assert empty_res.pose_latency_ms >= 0.0
        assert empty_res.face_latency_ms >= 0.0

        # 2. Verify pose & face geometry math + head nod/shake velocities across timestamps
        pose_lms = [SimpleNamespace(x=0.5, y=0.5, visibility=0.9) for _ in range(33)]
        pose_lms[0] = SimpleNamespace(x=0.50, y=0.24, visibility=0.95)
        pose_lms[11] = SimpleNamespace(x=0.64, y=0.44, visibility=0.94)
        pose_lms[12] = SimpleNamespace(x=0.36, y=0.44, visibility=0.92)
        pose_lms[23] = SimpleNamespace(x=0.60, y=0.78, visibility=0.88)
        pose_lms[24] = SimpleNamespace(x=0.40, y=0.78, visibility=0.88)

        def _make_face(nx: float, ny: float):
            pts = [SimpleNamespace(x=0.5, y=0.24) for _ in range(468)]
            pts[1] = SimpleNamespace(x=nx, y=ny)
            pts[10] = SimpleNamespace(x=0.50, y=0.14)
            pts[152] = SimpleNamespace(x=0.50, y=0.33)
            pts[33] = SimpleNamespace(x=0.44, y=0.21)
            pts[263] = SimpleNamespace(x=0.56, y=0.21)
            pts[65] = SimpleNamespace(x=0.46, y=0.175)
            pts[159] = SimpleNamespace(x=0.46, y=0.21)
            pts[13] = SimpleNamespace(x=0.50, y=0.27)
            pts[14] = SimpleNamespace(x=0.50, y=0.285)
            return pts

        pose_payload = _build_pose_payload(pose_lms, _make_face(0.5, 0.24))
        assert pose_payload is not None
        assert pose_payload["chin"] == [0.5, 0.33]
        assert pose_payload["forehead"] == [0.5, 0.14]
        assert pose_payload["shoulder_center"] == [0.5, 0.44]

        bs = [
            SimpleNamespace(category_name="browInnerUp", score=0.7),
            SimpleNamespace(category_name="jawOpen", score=0.4),
        ]
        n1 = extractor._build_nms_payload(_make_face(0.50, 0.24), bs, timestamp_ms=1000.0, session_key="vel_s")
        n2 = extractor._build_nms_payload(_make_face(0.53, 0.24), bs, timestamp_ms=1200.0, session_key="vel_s")
        assert n1 is not None and n2 is not None
        assert n1["brow_raise"] > 0.3
        assert n1["mouth_open"] == 0.4
        assert n1["head_shake_vel"] == 0.0
        assert n2["head_shake_vel"] > 0.5
    finally:
        extractor.close()


def test_dataset_detect_temporal_frame_returns_holistic_audit(tmp_path: Path):
    app = create_app(_isolated_settings(tmp_path))
    headers = {"Authorization": "Bearer mission06-op-token"}
    with TestClient(app) as client:
        res = client.post(
            "/api/v1/dataset/temporal/detect-frame",
            json={
                "image_base64": _png_b64(),
                "timestamp_ms": 1200.0,
                "session_id": "holistic_probe",
                "include_holistic": True,
            },
            headers=headers,
        )
        assert res.status_code == 200
        data = res.json()
        assert data["detected"] is False
        assert data["pose"] is None
        assert data["non_manual"] is None
        assert data["modality_audit"]["poseObserved"] is False
        assert data["modality_audit"]["faceObserved"] is False
        assert data["modality_audit"]["combinedLatencyMs"] >= 0.0
