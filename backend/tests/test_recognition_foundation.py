"""Tests for Mission 01: framework-independent recognition interface, contract,
LandmarkCoreAdapter parity, golden fixtures, negative validation, and runtime descriptors.
"""

from __future__ import annotations

import ast
import base64
import json
import math
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.config import Settings
from app.main import create_app
from app.recognition import (
    CONTRACT_VERSION,
    FEATURE_SCHEMA_ID,
    NORMALIZED_FEATURE_DIM,
    ContractValidationError,
    HandMetadataContract,
    LandmarkCoreAdapter,
    RecognitionEngineInterface,
    RecognitionEngineRegistry,
    RecognitionRequestContract,
)
from app.services import RecognitionService
from app.vision.hand_detector import HandObservation
from app.vision.landmark_classifier import LandmarkCoreClassifier
from app.vision.landmark_features import extract_landmark_features
from app.vocabulary import CORE_LANDMARK_MAP

FIXTURE_PATH = Path(__file__).parent / "fixtures" / "landmark_core_golden_v1.json"
RECOGNITION_PKG_DIR = Path(__file__).resolve().parents[1] / "app" / "recognition"
ROUTES_PATH = Path(__file__).resolve().parents[1] / "app" / "routes.py"


def _load_golden_cases() -> list[dict]:
    data = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    assert data["featureSchemaId"] == FEATURE_SCHEMA_ID
    assert data["contractVersion"] == CONTRACT_VERSION
    return data["cases"]


# ---------------------------------------------------------------------------
# 1. Architectural separation checks (zero FastAPI in recognition package)
# ---------------------------------------------------------------------------


def test_recognition_package_has_zero_web_framework_imports():
    py_files = sorted(RECOGNITION_PKG_DIR.glob("*.py"))
    assert len(py_files) >= 4
    forbidden = {"fastapi", "starlette", "uvicorn"}
    for path in py_files:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        imported: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imported.add(alias.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split(".")[0])
        overlap = imported & forbidden
        assert not overlap, f"{path.name} imported forbidden web packages: {overlap}"


def test_routes_do_not_access_private_recognition_internals():
    source = ROUTES_PATH.read_text(encoding="utf-8")
    for forbidden_attr in ("._landmark_core", "._registry", "._get_temporal_recognizer"):
        assert forbidden_attr not in source, (
            f"routes.py must not reach into private service attribute '{forbidden_attr}'"
        )


def test_adapter_implements_recognition_engine_protocol():
    adapter = LandmarkCoreAdapter()
    assert isinstance(adapter, RecognitionEngineInterface)
    desc = adapter.descriptor
    assert desc.engine_id == "signary-landmark_core"
    assert desc.engine_family == "landmark_core"
    assert desc.runtime_id == "python_server"
    assert desc.calibrated is False
    assert desc.trained is False
    assert desc.usable is True
    assert desc.vocabulary_size == 12
    assert desc.requires_human_confirmation is True
    assert FEATURE_SCHEMA_ID in desc.supported_schemas


# ---------------------------------------------------------------------------
# 2. Golden fixtures & exact behavioral/numeric parity
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("case", _load_golden_cases(), ids=lambda c: c["caseId"])
def test_golden_raw_landmarks_parity(case: dict):
    registry = RecognitionEngineRegistry()
    registry.register_engine(LandmarkCoreAdapter(), aliases=("landmark_core",))

    req = RecognitionRequestContract(
        requestId=f"golden-raw-{case['caseId']}",
        contractVersion=CONTRACT_VERSION,
        inputType="raw_landmarks",
        featureSchemaId=FEATURE_SCHEMA_ID,
        rawLandmarks=case["rawLandmarks"],
        handMetadata=HandMetadataContract(
            present=True,
            handedness=case["handedness"],
            aspectRatio=case["aspectRatio"],
            tooSmall=case["tooSmall"],
        ),
        requestedEngine="landmark_core",
    )
    resp = registry.predict(req)

    # Compare both against frozen fixture AND live direct LandmarkCoreClassifier call.
    expected = case["expected"]
    assert resp.status == expected["status"]
    assert resp.predicted_label == expected["gestureId"]
    assert resp.rejection_reason == expected["rejectionReason"]
    assert abs(resp.score - expected["score"]) < 1e-6
    assert abs(resp.confidence - expected["score"]) < 1e-6
    assert abs(resp.margin - expected["margin"]) < 1e-6

    feats = extract_landmark_features(
        np.asarray(case["rawLandmarks"], dtype=np.float32),
        handedness=case["handedness"],
        aspect_ratio=case["aspectRatio"],
    )
    direct = LandmarkCoreClassifier().predict(feats)
    assert abs(resp.score - round(float(direct.confidence), 4)) < 1e-6
    assert abs(resp.margin - round(float(direct.margin), 4)) < 1e-6

    assert resp.requires_human_confirmation is True
    assert resp.score_semantics.calibrated is False
    assert abs(resp.score_semantics.ood_anchor_logit - 0.55) < 1e-6
    assert resp.engine_id == "signary-landmark_core"
    assert resp.runtime_id == "python_server"
    assert resp.feature_schema_id == FEATURE_SCHEMA_ID
    assert len(resp.warnings) >= 1

    if expected["gestureId"] is not None:
        assert resp.display_label == CORE_LANDMARK_MAP[expected["gestureId"]].display


@pytest.mark.parametrize("case", _load_golden_cases(), ids=lambda c: c["caseId"])
def test_golden_normalized_features_parity(case: dict):
    adapter = LandmarkCoreAdapter()
    assert len(case["normalizedFeatures"]) == NORMALIZED_FEATURE_DIM

    req = RecognitionRequestContract(
        requestId=f"golden-norm-{case['caseId']}",
        inputType="normalized_features",
        normalizedFeatures=case["normalizedFeatures"],
        handMetadata=HandMetadataContract(
            present=True,
            handedness=case["handedness"],
            aspectRatio=case["aspectRatio"],
            tooSmall=case["tooSmall"],
        ),
        requestedEngine="landmark_core",
    )
    resp = adapter.predict(req)
    expected = case["expected"]
    assert resp.status == expected["status"]
    assert resp.predicted_label == expected["gestureId"]
    assert resp.rejection_reason == expected["rejectionReason"]
    assert abs(resp.score - expected["score"]) < 1e-6
    assert abs(resp.margin - expected["margin"]) < 1e-6


def test_no_hand_and_collapsed_landmarks_states():
    registry = RecognitionEngineRegistry()
    registry.register_engine(LandmarkCoreAdapter(), aliases=("landmark_core",))

    no_hand_req = RecognitionRequestContract(inputType="no_hand", requestedEngine="landmark_core")
    no_hand_resp = registry.predict(no_hand_req)
    assert no_hand_resp.status == "no_hand"
    assert no_hand_resp.predicted_label is None
    assert no_hand_resp.score == 0.0
    assert no_hand_resp.rejection_reason == "no_hand_detected"
    assert no_hand_resp.requires_human_confirmation is True

    # Finite 21x3 zeroed/collapsed hand fails LandmarkValidationError inside adapter -> unknown
    collapsed_req = RecognitionRequestContract(
        inputType="raw_landmarks",
        rawLandmarks=[[0.5, 0.5, 0.0] for _ in range(21)],
        handMetadata=HandMetadataContract(present=True, handedness="Right"),
        requestedEngine="landmark_core",
    )
    collapsed_resp = registry.predict(collapsed_req)
    assert collapsed_resp.status == "unknown"
    assert collapsed_resp.predicted_label is None
    assert collapsed_resp.score == 0.0
    assert collapsed_resp.rejection_reason is not None


# ---------------------------------------------------------------------------
# 3. Negative contract & validation tests
# ---------------------------------------------------------------------------


def test_contract_rejects_invalid_dimensions_and_non_finite_values():
    valid_pts = [[0.5, 0.5, 0.0] for _ in range(21)]

    with pytest.raises((ContractValidationError, ValidationError), match="invalid_input_dimensions"):
        RecognitionRequestContract(
            inputType="raw_landmarks",
            rawLandmarks=valid_pts[:20],
            handMetadata=HandMetadataContract(present=True, handedness="Right"),
        )

    bad_cols = [row[:2] for row in valid_pts]
    with pytest.raises((ContractValidationError, ValidationError), match="invalid_input_dimensions"):
        RecognitionRequestContract(
            inputType="raw_landmarks",
            rawLandmarks=bad_cols,
            handMetadata=HandMetadataContract(present=True, handedness="Right"),
        )

    with pytest.raises((ContractValidationError, ValidationError), match="invalid_input_dimensions"):
        RecognitionRequestContract(
            inputType="normalized_features",
            normalizedFeatures=[0.0] * (NORMALIZED_FEATURE_DIM - 1),
            handMetadata=HandMetadataContract(present=True, handedness="Right"),
        )

    nan_pts = [list(r) for r in valid_pts]
    nan_pts[3][1] = math.nan
    with pytest.raises((ContractValidationError, ValidationError), match="non_finite_input"):
        RecognitionRequestContract(
            inputType="raw_landmarks",
            rawLandmarks=nan_pts,
            handMetadata=HandMetadataContract(present=True, handedness="Right"),
        )

    inf_feats = [0.0] * NORMALIZED_FEATURE_DIM
    inf_feats[12] = math.inf
    with pytest.raises((ContractValidationError, ValidationError), match="non_finite_input"):
        RecognitionRequestContract(
            inputType="normalized_features",
            normalizedFeatures=inf_feats,
            handMetadata=HandMetadataContract(present=True, handedness="Right"),
        )


def test_contract_rejects_bad_version_schema_metadata_and_unknown_engine():
    valid_pts = [[0.5, 0.5, 0.0] for _ in range(21)]

    with pytest.raises((ContractValidationError, ValidationError), match="invalid_contract_version"):
        RecognitionRequestContract(
            contractVersion="9.9.9",
            inputType="no_hand",
        )

    with pytest.raises((ContractValidationError, ValidationError), match="incompatible_feature_schema"):
        RecognitionRequestContract(
            featureSchemaId="unknown.schema.v9",
            inputType="no_hand",
        )

    with pytest.raises((ContractValidationError, ValidationError), match="missing_hand_metadata"):
        RecognitionRequestContract(
            inputType="raw_landmarks",
            rawLandmarks=valid_pts,
            handMetadata=None,
        )

    registry = RecognitionEngineRegistry()
    registry.register_engine(LandmarkCoreAdapter(), aliases=("landmark_core",))

    unknown_engine_req = RecognitionRequestContract(
        inputType="no_hand",
        requestedEngine="does_not_exist",
    )
    with pytest.raises(ContractValidationError, match="unsupported_engine"):
        registry.predict(unknown_engine_req)


# ---------------------------------------------------------------------------
# 4. Future runtime compatibility descriptors & Service wiring
# ---------------------------------------------------------------------------


def test_future_runtime_descriptors_cover_all_target_platforms():
    registry = RecognitionEngineRegistry()
    runtimes = {r.runtime_id: r for r in registry.list_runtimes()}
    assert set(runtimes.keys()) == {
        "python_server",
        "typescript_browser",
        "onnx_runtime",
        "android_local",
    }
    assert runtimes["python_server"].status == "active"
    for future_id in ("typescript_browser", "onnx_runtime", "android_local"):
        assert runtimes[future_id].status == "planned"
        assert runtimes[future_id].execution_mode == "planned_descriptor"
        assert FEATURE_SCHEMA_ID in runtimes[future_id].supported_schemas


def test_service_routes_landmark_core_through_interface_and_preserves_v1_shape(tmp_path):
    golden = {c["caseId"]: c for c in _load_golden_cases()}
    case = golden["open_palm_right"]
    lm_arr = np.asarray(case["rawLandmarks"], dtype=np.float32)

    settings = Settings(
        model_dir=tmp_path / "models",
        data_dir=tmp_path / "data",
        hand_model_path=tmp_path / "hand_landmarker.task",
    )
    service = RecognitionService(settings)
    service._model = SimpleNamespace(
        id="signary-landmark_core",
        version="1.0.0",
        usable=True,
        engine_type="deterministic_geometric_rules",
        public_info=lambda: {"id": "signary-landmark_core", "version": "1.0.0", "usable": True},
        mapping={},
    )  # type: ignore[assignment]

    obs = HandObservation(
        present=True,
        hand_count=1,
        landmarks=lm_arr,
        landmarks_px=lm_arr[:, :2] * 320.0,
        handedness=case["handedness"],
        score=0.98,
        bbox_px=(60, 40, 260, 280),
        too_small=False,
    )

    class _FakeDetector:
        def detect(self, _rgb):
            return obs

    fake_engine = SimpleNamespace(detector=_FakeDetector())
    rgb = np.zeros((320, 320, 3), dtype=np.uint8)

    calls: list[str] = []
    original_predict = service.predict_contract

    def _spy(req: RecognitionRequestContract):
        calls.append(req.requested_engine)
        return original_predict(req)

    service.predict_contract = _spy  # type: ignore[method-assign]
    v1_payload = service._run_landmark(
        "landmark_core",
        fake_engine,
        rgb,
        source="frame",
        include_preview=False,
        confidence_threshold=None,
        margin_threshold=None,
    )

    assert calls == ["landmark_core"]
    assert v1_payload["status"] == "recognized"
    assert v1_payload["gesture"]["id"] == "open_palm"
    assert v1_payload["gesture"]["display"] == "HELLO"
    assert v1_payload["confidence"] == case["expected"]["score"]
    assert v1_payload["margin"] == case["expected"]["margin"]
    assert v1_payload["rejection"] == {"reason": None, "confidenceAccepted": True}
    assert v1_payload["model"]["engine"] == "landmark_core"
    assert v1_payload["model"]["calibrated"] is False

    info = service.get_model_info()
    assert info["recognitionContract"]["contractVersion"] == CONTRACT_VERSION
    assert {r["runtimeId"] for r in info["recognitionContract"]["runtimes"]} == {
        "python_server",
        "typescript_browser",
        "onnx_runtime",
        "android_local",
    }


def test_planned_runtime_and_mismatched_model_id_are_rejected():
    registry = RecognitionEngineRegistry()
    adapter = LandmarkCoreAdapter()
    registry.register_engine(adapter, aliases=("landmark_core",))

    for future_runtime in ("typescript_browser", "onnx_runtime", "android_local"):
        req = RecognitionRequestContract(
            inputType="no_hand",
            requestedEngine="landmark_core",
            runtimeId=future_runtime,
        )
        with pytest.raises(ContractValidationError, match="unsupported_runtime"):
            registry.predict(req)
        with pytest.raises(ContractValidationError, match="unsupported_runtime"):
            adapter.validate_request(req)

    mismatch_req = RecognitionRequestContract(
        inputType="no_hand",
        requestedEngine="landmark_core",
        requestedModelId="signary-other-model-v9",
        runtimeId="python_server",
    )
    with pytest.raises(ContractValidationError, match="unsupported_engine"):
        registry.predict(mismatch_req)
    with pytest.raises(ContractValidationError, match="unsupported_engine"):
        adapter.validate_request(mismatch_req)


def test_http_v1_backward_compatibility_across_outcomes(tmp_path):
    from conftest import encode, make_image

    golden = {c["caseId"]: c for c in _load_golden_cases()}
    settings = Settings(
        model_dir=tmp_path / "models",
        data_dir=tmp_path / "data",
        hand_model_path=tmp_path / "hand_landmarker.task",
        static_dir=None,
        log_json=False,
        log_level="CRITICAL",
    )
    service = RecognitionService(settings)
    service.start = lambda: None  # type: ignore[method-assign]
    service.status.registry = "ok"
    service.status.detector = "ok"
    service.status.engines = 1
    service._model = SimpleNamespace(
        id="signary-landmark_core",
        version="1.0.0",
        usable=True,
        engine_type="deterministic_geometric_rules",
        public_info=lambda: {"id": "signary-landmark_core", "version": "1.0.0", "usable": True},
        mapping={},
    )  # type: ignore[assignment]

    current_obs: dict[str, HandObservation] = {"obs": HandObservation(present=False)}

    class _SwitchableDetector:
        def detect(self, _rgb):
            return current_obs["obs"]

    class _FakePool:
        def acquire(self):
            return SimpleNamespace(detector=_SwitchableDetector())

        def release(self, _eng):
            pass

        def close(self) -> None:
            pass

    service._pool = _FakePool()  # type: ignore[assignment]
    app = create_app(settings=settings, service=service)
    png_bytes = encode(make_image(240, 240))
    frame_b64 = "data:image/png;base64," + base64.b64encode(png_bytes).decode("ascii")

    with TestClient(app) as client:
        # 1. /api/v1/model/info + /api/v1/gestures shape
        r_info = client.get("/api/v1/model/info")
        assert r_info.status_code == 200
        info = r_info.json()
        assert info["defaultEngine"] == "landmark_core"
        assert info["engines"]["landmark_core"]["usable"] is True
        assert info["engines"]["landmark_core"]["calibrated"] is False
        assert info["decisionPolicy"]["confidenceThreshold"] == service._landmark_core.min_confidence
        assert info["decisionPolicy"]["marginThreshold"] == service._landmark_core.min_margin

        r_vocab = client.get("/api/v1/gestures?engine=landmark_core")
        assert r_vocab.status_code == 200
        vocab = r_vocab.json()
        assert vocab["schemaVersion"] == 2
        assert vocab["counts"]["total"] == 12

        # 2. no_hand via /api/v1/predict/frame
        current_obs["obs"] = HandObservation(present=False)
        r_no = client.post("/api/v1/predict/frame", json={"image": frame_b64})
        assert r_no.status_code == 200
        p_no = r_no.json()
        assert p_no["status"] == "no_hand"
        assert p_no["gesture"] is None
        assert p_no["rejection"] == {"reason": "no_hand_detected", "confidenceAccepted": False}
        assert p_no["hand"]["detected"] is False
        assert p_no["frame"] == {"width": 240, "height": 240}

        # 3. recognized, uncertain, unknown, tooSmall
        scenarios = [
            ("open_palm_right", "recognized", True),
            ("ood_sideways_thumb", "uncertain", False),
            ("ood_ring_only", "unknown", False),
            ("edge_too_small_open_palm", "unknown", False),
        ]
        for case_id, expected_status, expected_accepted in scenarios:
            case = golden[case_id]
            lm = np.asarray(case["rawLandmarks"], dtype=np.float32)
            current_obs["obs"] = HandObservation(
                present=True,
                hand_count=1,
                landmarks=lm,
                landmarks_px=lm[:, :2] * np.array([240.0, 240.0], dtype=np.float32),
                handedness=case["handedness"],
                score=0.97,
                bbox_px=(40, 20, 200, 160),
                too_small=case["tooSmall"],
            )
            r_fr = client.post("/api/v1/predict/frame", json={"image": frame_b64})
            assert r_fr.status_code == 200
            pred = r_fr.json()
            assert pred["status"] == expected_status
            assert pred["rejection"]["confidenceAccepted"] is expected_accepted
            assert pred["rejection"]["reason"] == case["expected"]["rejectionReason"]
            assert pred["source"] == "frame"
            assert pred["model"]["engine"] == "landmark_core"
            assert pred["model"]["calibrated"] is False
            if expected_accepted:
                assert pred["gesture"]["id"] == case["expected"]["gestureId"]
            else:
                assert pred["gesture"] is None

        # 4. /api/v1/predict/image multipart preserves source="image" and recognized contract
        case = golden["ok_sign_right"]
        lm = np.asarray(case["rawLandmarks"], dtype=np.float32)
        current_obs["obs"] = HandObservation(
            present=True,
            hand_count=1,
            landmarks=lm,
            landmarks_px=lm[:, :2] * np.array([240.0, 240.0], dtype=np.float32),
            handedness="Right",
            score=0.99,
            bbox_px=(40, 20, 200, 160),
            too_small=False,
        )
        r_img = client.post(
            "/api/v1/predict/image",
            files={"file": ("hand.png", png_bytes, "image/png")},
        )
        assert r_img.status_code == 200
        img_pred = r_img.json()
        assert img_pred["source"] == "image"
        assert img_pred["status"] == "recognized"
        assert img_pred["gesture"]["id"] == "ok_sign"
        assert img_pred["gesture"]["display"] == "OK"
