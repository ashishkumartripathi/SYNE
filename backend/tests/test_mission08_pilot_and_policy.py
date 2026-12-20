"""Mission 08 verification suite: free dataset acquisition gates, cross-language isolation, synthetic ISL fixture & report integrity."""

from __future__ import annotations

import shutil
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.dataset.acquisition import evaluate_dataset_licensing_gate, list_candidate_datasets
from app.main import create_app
from training.run_mission08_pilot import run_isl_engineering_fixture_check


def _app_settings(tmp_path: Path) -> Settings:
    src_models = Path(__file__).resolve().parent.parent / "models"
    dst_models = tmp_path / "models"
    if not dst_models.exists():
        shutil.copytree(src_models, dst_models)
    docs_dir = Path(__file__).resolve().parent.parent.parent / "docs"
    return Settings(
        model_dir=dst_models,
        data_dir=tmp_path / "data",
        docs_dir=docs_dir if docs_dir.is_dir() else None,
        enable_data_capture=True,
        operator_token="mission08-operator-secret",
        static_dir=None,
        log_json=False,
        log_level="CRITICAL",
        inference_workers=1,
    )


def test_mission08_dataset_catalog_decisions_fail_closed() -> None:
    catalog = {row["dataset_key"]: row for row in list_candidate_datasets()}

    assert catalog["popsign_asl_v1"]["commercial_classification"] == "COMMERCIAL_CONDITIONAL"
    assert catalog["asl_lex_2"]["commercial_classification"] == "COMMERCIAL_CONDITIONAL"
    assert catalog["nvidia_trustworthy_ai_asl"]["commercial_classification"] == "RESTRICTED_ACCESS"
    assert catalog["clerc_epee"]["commercial_classification"] == "NON_COMMERCIAL"
    assert catalog["fdmse_isl"]["commercial_classification"] == "RESTRICTED_ACCESS"
    assert catalog["isl_csltr"]["commercial_classification"] == "RESEARCH_ONLY"
    assert catalog["include_isl"]["commercial_classification"] == "PROVENANCE_INSUFFICIENT"
    assert catalog["realsign_isl"]["commercial_classification"] == "PROVENANCE_INSUFFICIENT"

    for key in (
        "nvidia_trustworthy_ai_asl",
        "clerc_epee",
        "fdmse_isl",
        "isl_csltr",
        "include_isl",
        "realsign_isl",
        "how2sign",
        "wlasl",
        "ms_asl",
        "asl_citizen",
        "isign_isl",
        "cislr_isl",
    ):
        gate = evaluate_dataset_licensing_gate(key, purpose="commercial_training")
        assert gate["allowed"] is False, f"{key} must fail closed for commercial weights"

    pop_gate = evaluate_dataset_licensing_gate("popsign_asl_v1", purpose="commercial_training")
    assert pop_gate["allowed"] is True
    assert pop_gate["requiresAttribution"] is True
    assert pop_gate["hasContinuousSentences"] is False

    lex_gate = evaluate_dataset_licensing_gate("asl_lex_2", purpose="commercial_training")
    assert lex_gate["allowed"] is True
    assert lex_gate["requiresAttribution"] is True
    assert lex_gate["hasContinuousSentences"] is False


def test_mission08_isl_engineering_fixture_isolation_and_honesty(tmp_path: Path) -> None:
    out_dir = tmp_path / "isl_out"
    rep = run_isl_engineering_fixture_check(tmp_path, out_dir)
    assert rep["signLanguage"] == "ISL"
    assert rep["isSyntheticEngineeringFixture"] is True
    assert rep["humanValidated"] is False
    assert rep["linguisticValidated"] is False
    assert rep["promoted"] is False
    assert rep["crossLanguageAslSubstitutionBlocked"] is True
    assert rep["readinessAudit"]["readyForTraining"] is False
    assert (out_dir / "mission08_isl_fixture_report.json").is_file()


def test_mission08_internal_docs_confidential_on_public_api(tmp_path: Path) -> None:
    app = create_app(_app_settings(tmp_path))
    with TestClient(app) as client:
        for path in (
            "/docs/mission08/MISSION_08_FINAL_REPORT.md",
            "/docs/mission08/FREE_DATASET_ACQUISITION_REPORT.md",
            "/docs/mission08/ASL_BASELINE_EVALUATION.md",
            "/docs/mission08/ISL_ACQUISITION_STATUS.md",
        ):
            res = client.get(path)
            assert res.status_code == 404, f"{path} must remain hidden from public /docs routes"
