"""Confidentiality and internal-documentation isolation tests (PROD-006 / PRIV-004)."""

from __future__ import annotations

import shutil
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


class _MinimalStubService:
    def start(self) -> None:
        return None

    def stop(self) -> None:
        return None

    def health(self) -> dict:
        return {"status": "ok"}


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def test_internal_product_and_identity_docs_not_exposed_via_fastapi_docs_routes(tmp_path: Path):
    repo = _repo_root()
    src_models = repo / "backend" / "models"
    dst_models = tmp_path / "models"
    shutil.copytree(src_models, dst_models)

    cfg = Settings(
        model_dir=dst_models,
        data_dir=tmp_path / "data",
        docs_dir=repo / "docs",
        static_dir=repo / "backend" / "frontend_dist",
        auth_jwt_secret="super-secret-jwt-key-must-never-leak-32bytes",
        smtp_password="super-secret-smtp-password",
        operator_token="super-secret-operator-token",
        inference_workers=1,
    )
    app = create_app(settings=cfg, service=_MinimalStubService())  # type: ignore[arg-type]

    # Bypass lifespan DB ping by testing routes cleanly without starting PostgreSQL
    with TestClient(app) as client:
        idx = client.get("/docs")
        assert idx.status_code == 200
        doc_names = idx.json()["documents"]
        for internal_name in (
            "ENVISION_OF_SYNE.md",
            "SIGNARY_PRODUCT_CONSTITUTION.md",
            "PRODUCT_REQUIREMENTS_CATALOG.md",
            "PRODUCT_ROADMAP.md",
            "REQUIREMENTS_TRACEABILITY.md",
            "AUTONOMOUS_ENGINEERING_GOVERNANCE.md",
            "PRODUCT_BASELINE_AND_GAP_ANALYSIS.md",
            "MISSION_01_AUTHENTICATION_AUDIT.md",
            "POSTGRESQL_PROVISIONING_GUIDE.md",
            "K_DRIVE_RUNTIME_PLAN.md",
        ):
            assert internal_name not in doc_names

        for blocked_path in (
            "/docs/product/ENVISION_OF_SYNE.md",
            "/docs/product/SIGNARY_PRODUCT_CONSTITUTION.md",
            "/docs/identity/MISSION_01_AUTHENTICATION_AUDIT.md",
            "/docs/identity/POSTGRESQL_PROVISIONING_GUIDE.md",
            "/docs/..%2Fproduct%2FENVISION_OF_SYNE.md",
            "/docs/..%2Fproduct%2FSIGNARY_PRODUCT_CONSTITUTION.md",
            "/docs/ENVISION_OF_SYNE.md",
            "/docs/SIGNARY_PRODUCT_CONSTITUTION.md",
            "/docs/POSTGRESQL_PROVISIONING_GUIDE.md",
        ):
            r = client.get(blocked_path)
            assert r.status_code == 404, f"Expected 404 for {blocked_path}, got {r.status_code}"

        # Public top-level docs must not reference private internal docs directories
        for fname in doc_names:
            body = client.get(f"/docs/{fname}")
            assert body.status_code == 200
            assert "docs/product/" not in body.text
            assert "docs/identity/" not in body.text
            assert "ENVISION_OF_SYNE" not in body.text
            assert "INTERNAL-ONLY CONFIDENTIAL" not in body.text

        # Secrets must never leak through meta/auth endpoints
        for meta_path in ("/api/v1/health", "/api/v1/auth/status", "/api/openapi.json"):
            txt = client.get(meta_path).text
            assert "super-secret-jwt-key" not in txt
            assert "super-secret-smtp-password" not in txt
            assert "super-secret-operator-token" not in txt


def test_internal_docs_absent_from_client_public_and_built_assets():
    repo = _repo_root()
    forbidden_stems = {
        "ENVISION_OF_SYNE.md",
        "SIGNARY_PRODUCT_CONSTITUTION.md",
        "PRODUCT_REQUIREMENTS_CATALOG.md",
        "PRODUCT_ROADMAP.md",
        "REQUIREMENTS_TRACEABILITY.md",
        "AUTONOMOUS_ENGINEERING_GOVERNANCE.md",
        "PRODUCT_BASELINE_AND_GAP_ANALYSIS.md",
        "MISSION_01_AUTHENTICATION_AUDIT.md",
        "MISSION_01_AUTHENTICATION_ARCHITECTURE.md",
        "MISSION_01_1_ENVIRONMENT_REPORT.md",
        "MISSION_01_2_READINESS_REPORT.md",
        "MISSION_01_3_PYTHON_INSTALLATION_REPORT.md",
        "POSTGRESQL_PROVISIONING_GUIDE.md",
        "K_DRIVE_RUNTIME_PLAN.md",
    }
    asset_roots = [
        repo / "frontend" / "public",
        repo / "backend" / "frontend_dist",
        repo / "android" / "app" / "src" / "main" / "assets",
    ]
    for root in asset_roots:
        if not root.exists():
            continue
        found = {p.name for p in root.rglob("*") if p.is_file()}
        assert not (found & forbidden_stems), f"Internal doc leaked into {root}: {found & forbidden_stems}"
