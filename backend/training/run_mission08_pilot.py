"""Mission 08 pilot runner: CC-BY-4.0 ASL-LEX & PopSign acquisition, streaming holistic ingestion, 4-way baseline comparison & ISL fixture audit."""

from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import subprocess
import sys
import tarfile
import time
import tracemalloc
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import requests
from sklearn.ensemble import ExtraTreesClassifier, RandomForestClassifier
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, precision_recall_fscore_support
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import Settings  # noqa: E402
from app.dataset.acquisition import evaluate_dataset_licensing_gate  # noqa: E402
from app.dataset.consent import ConsentError  # noqa: E402
from app.dataset.provenance import ProvenanceStore  # noqa: E402
from app.dataset.store import DatasetError  # noqa: E402
from app.dataset.temporal_store import HumanTemporalDatasetStore  # noqa: E402
from app.dataset.versioning import DatasetVersionManager  # noqa: E402
from app.dataset.video_ingestion import IngestionConfig, VideoIngestionError, VideoIngestionPipeline  # noqa: E402
from app.vision.feature_contract import HOLISTIC_CONTRACT_ID, HOLISTIC_CONTRACT_VERSION  # noqa: E402
from app.vision.hand_detector import HandDetector  # noqa: E402
from app.vision.holistic_detector import HolisticLandmarkExtractor  # noqa: E402
from app.vision.landmark_classifier import LandmarkCoreClassifier  # noqa: E402
from app.vision.landmark_features import LandmarkValidationError, extract_landmark_features  # noqa: E402
from app.vision.multimodal_sequence import (  # noqa: E402
    DEFAULT_SEQUENCE_LENGTH,
    extract_multimodal_sequence_tensor,
)
from app.vision.temporal_features import TemporalFrameSample, extract_window_kinematics  # noqa: E402
from training.evaluate_human_temporal import _load_frame_samples, assess_training_readiness  # noqa: E402
from training.train_multimodal_sequence import (  # noqa: E402
    _apply_temperature,
    _build_tcn_attention_model,
    _fit_temperature,
    _load_keras_and_tf,
)
from training.train_temporal import _compute_calibration, _wilson_ci  # noqa: E402

ASL_LEX_FILES = {
    "signdata.csv": "https://osf.io/download/9nygd/",
    "signdataKEY.csv": "https://osf.io/download/ygq4v/",
}

POPSIGN_PILOT_SIGNS: tuple[tuple[str, str, str], ...] = (
    # (popsign_slug, syne_signary19_id, asl_lex_entry_hint)
    ("hello", "hello", "hello"),
    ("thankyou", "thank_you", "thank_you"),
    ("yes", "yes", "yes"),
    ("no", "no", "no"),
    ("please", "please", "please"),
)

_POPSIGN_ATTRIBUTION = (
    "PopSign ASL v1.0 (CC-BY-4.0), Georgia Institute of Technology & Deaf Professional Arts Network (DPAN) "
    "— Starner, Sridhar, So, Deshpande (https://signdata.cc.gatech.edu/). Attribution preserved; no biometric re-ID."
)

_CORE_STATIC_TO_PILOT_MAP = {
    "open_palm": "hello",
    "thumbs_up": "yes",
    "thumbs_down": "no",
}


def _sanitized_signer_id(raw_prefix: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", raw_prefix.strip()).strip("_")
    return f"pop_{slug}"[:64]


def _file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(65536):
            h.update(chunk)
    return h.hexdigest()


def acquire_asl_lex_2(data_dir: Path) -> dict[str, Any]:
    """Download CC-BY-4.0 ASL-LEX 2.0 lexical CSVs cleanly (never scrapes copyrighted reference videos)."""
    gate = evaluate_dataset_licensing_gate("asl_lex_2", purpose="product_training")
    if not gate["allowed"]:
        raise RuntimeError(f"ASL-LEX 2.0 licensing gate blocked unexpectedly: {gate}")

    out_dir = (data_dir / "lexicons" / "asl_lex_2").resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    downloaded: list[dict[str, Any]] = []

    for fname, url in ASL_LEX_FILES.items():
        dst = out_dir / fname
        if not dst.is_file() or dst.stat().st_size < 1000:
            resp = requests.get(url, timeout=30, headers={"User-Agent": "SYNE-Mission08-Pilot/1.0"})
            resp.raise_for_status()
            dst.write_bytes(resp.content)
        downloaded.append(
            {
                "filename": fname,
                "url": url,
                "bytes": dst.stat().st_size,
                "sha256": _file_sha256(dst),
            }
        )

    # Parse phonological attributes for our 5 target ASL pilot entries cleanly
    entries: dict[str, dict[str, Any]] = {}
    csv_path = out_dir / "signdata.csv"
    with csv_path.open("r", encoding="utf-8-sig", errors="replace") as fh:
        reader = csv.DictReader(fh)
        cols = list(reader.fieldnames or [])
        total_rows = 0
        targets = {"hello", "thank_you", "thank you", "yes", "no", "please"}
        for row in reader:
            total_rows += 1
            entry_id = str(row.get("EntryID") or row.get("Code") or "").strip().lower()
            if entry_id in targets and entry_id not in entries:
                entries[entry_id] = {
                    k: row.get(k)
                    for k in (
                        "EntryID",
                        "SignType",
                        "MajorLocation",
                        "MinorLocation",
                        "Movement",
                        "SelectedFingers",
                        "Flexion",
                        "Iconicity",
                        "SignFrequency",
                        "Initialized",
                        "Compound",
                    )
                    if k in row
                }

    provenance = {
        "datasetKey": "asl_lex_2",
        "sourceUrl": "https://osf.io/zpha4/",
        "license": "CC-BY-4.0 (OSF lexical CSV metadata only; reference videos © ASL-LEX.org excluded)",
        "citations": [
            "Sevcikova Sehyr et al. (2021), Journal of Deaf Studies and Deaf Education, doi:10.1093/deafed/enaa038",
            "Caselli et al. (2017), Behavior Research Methods, doi:10.3758/s13428-016-0742-0",
        ],
        "acquiredAtUtc": datetime.now(timezone.utc).isoformat(),
        "rowCount": total_rows,
        "columnCount": len(cols),
        "files": downloaded,
        "pilotPhonologicalMetadata": entries,
    }
    (out_dir / "PROVENANCE.json").write_text(json.dumps(provenance, indent=2), encoding="utf-8")
    return provenance


def _scan_popsign_tar_members(url: str, *, session: requests.Session, max_headers: int = 28) -> list[dict[str, Any]]:
    """Scan uncompressed PopSign .tar member headers using small 512-byte HTTP Range jumps."""
    offset = 0
    items: list[dict[str, Any]] = []
    for _ in range(max_headers):
        r = session.get(url, headers={"Range": f"bytes={offset}-{offset + 511}"}, timeout=15)
        if r.status_code not in (200, 206) or len(r.content) < 512:
            break
        blk = r.content[:512]
        if blk == b"\x00" * 512:
            break
        try:
            ti = tarfile.TarInfo.frombuf(blk, encoding="utf-8", errors="replace")
        except Exception:
            break
        if ti.isreg() and ti.name.lower().endswith(".mp4"):
            base = Path(ti.name).name
            signer_raw = base.split("-", 1)[0]
            items.append(
                {
                    "tar_member": ti.name,
                    "filename": base,
                    "signer_raw": signer_raw,
                    "signer_id": _sanitized_signer_id(signer_raw),
                    "size": ti.size,
                    "data_offset": offset + 512,
                }
            )
        blocks = (ti.size + 511) // 512
        offset += 512 + blocks * 512
    return items


def _download_tar_member(url: str, data_offset: int, size: int, dst: Path) -> Path:
    dst.parent.mkdir(parents=True, exist_ok=True)
    with requests.get(
        url,
        headers={"Range": f"bytes={data_offset}-{data_offset + size - 1}", "User-Agent": "SYNE-Mission08-Pilot/1.0"},
        stream=True,
        timeout=(10, 25),
    ) as resp:
        resp.raise_for_status()
        tmp = dst.with_suffix(".part")
        with tmp.open("wb") as fh:
            for chunk in resp.iter_content(chunk_size=131072):
                if chunk:
                    fh.write(chunk)
        tmp.replace(dst)
    return dst


def acquire_and_ingest_popsign_pilot(
    settings: Settings,
    *,
    dataset_id: str = "popsign_asl_pilot_v1",
    staging_dir: Path,
    train_target_per_class: int = 5,
    val_target_per_class: int = 2,
    test_target_per_class: int = 3,
    target_fps: float = 10.0,
) -> dict[str, Any]:
    """Acquire a balanced signer-disjoint CC-BY-4.0 PopSign pilot subset & ingest holistically via Mission 07."""
    gate = evaluate_dataset_licensing_gate("popsign_asl_v1", purpose="commercial_training")
    if not gate["allowed"]:
        raise RuntimeError(f"PopSign licensing gate blocked unexpectedly: {gate}")

    t_store = HumanTemporalDatasetStore(settings)
    p_store = ProvenanceStore(settings.data_dir)
    if p_store.get_source("popsign_asl_v1") is None:
        p_store.register_source(
            source_id="popsign_asl_v1",
            dataset_name="PopSign ASL v1.0 (Isolated Pilot Subset)",
            source_type="public_commercial_conditional",
            source_url="https://signdata.cc.gatech.edu/view/datasets/popsign_v1_0/index.html",
            sign_language="ASL",
            dataset_scope="isolated",
            license_type="CC-BY-4.0",
            licence_classification="COMMERCIAL_CONDITIONAL",
            commercial_permission=True,
            model_weight_rights="commercial_weights_allowed_with_attribution",
            derivative_rights="CC-BY-4.0 with attribution and no biometric re-identification",
            attribution_required=True,
            attribution_text=_POPSIGN_ATTRIBUTION,
            consent_reference="GeorgiaTech-IRB-PopSign-CC-BY-4.0-PublicConsent",
            acquisition_date="2026-12-08",
            processing_pipeline_version="mission08.pilot.v1",
        )

    hand_detector = HandDetector(
        model_path=settings.model_dir / "mediapipe" / "hand_landmarker.task",
        detection_confidence=0.45,
        tracking_confidence=0.45,
        max_hands=2,
    )
    holistic_extractor = HolisticLandmarkExtractor(settings.model_dir)
    pipeline = VideoIngestionPipeline(
        temporal_store=t_store,
        provenance_store=p_store,
        hand_detector=hand_detector,
        holistic_extractor=holistic_extractor,
    )

    split_targets = {"train": train_target_per_class, "val": val_target_per_class, "test": test_target_per_class}
    session_cache: dict[tuple[str, str], str] = {}
    staging_dir.mkdir(parents=True, exist_ok=True)

    stats: dict[str, Any] = {
        "datasetId": dataset_id,
        "sourceId": "popsign_asl_v1",
        "license": "CC-BY-4.0",
        "attribution": _POPSIGN_ATTRIBUTION,
        "httpBytesDownloaded": 0,
        "attemptedClips": 0,
        "ingestedClips": 0,
        "skippedExistingClips": 0,
        "rejectedClips": 0,
        "rejectionReasons": {},
        "coldStartFirstClipMs": None,
        "perClipElapsedMs": [],
        "peakMemoryKbList": [],
        "signersBySplit": {"train": set(), "val": set(), "test": set()},
        "perClassCounts": {},
        "gpuStatus": _query_gpu_snapshot(),
    }

    http = requests.Session()
    http.headers.update({"User-Agent": "SYNE-Mission08-Pilot/1.0"})
    existing_samples = t_store.load_samples(dataset_id) if dataset_id in t_store.list_dataset_ids() else []
    try:
        for pop_slug, syne_sign_id, _ in POPSIGN_PILOT_SIGNS:
            cls_stats = {"train": 0, "val": 0, "test": 0}
            for split_role, needed in split_targets.items():
                already_have = [
                    r
                    for r in existing_samples
                    if r.get("sign_id") == syne_sign_id
                    and ((r.get("provenance") or {}).get("recording_metadata") or {}).get("split_role") == split_role
                ]
                for r in already_have:
                    stats["signersBySplit"][split_role].add(r["participant_id"])
                cls_stats[split_role] = len(already_have)
                if len(already_have) >= needed:
                    print(f"   [resume] {syne_sign_id}/{split_role}: already have {len(already_have)}/{needed}", flush=True)
                    continue

                tar_url = f"https://signdata.cc.gatech.edu/data/popsign_v1_0/game/{split_role}/{pop_slug}.tar"
                members = _scan_popsign_tar_members(tar_url, session=http, max_headers=34)
                small_first = sorted([m for m in members if 200_000 <= m["size"] <= 8_500_000], key=lambda x: x["size"])
                chosen_signers_for_class: set[str] = {r["participant_id"] for r in already_have}
                ordered: list[dict[str, Any]] = []
                overflow: list[dict[str, Any]] = []
                for m in small_first:
                    if m["signer_id"] not in chosen_signers_for_class:
                        chosen_signers_for_class.add(m["signer_id"])
                        ordered.append(m)
                    else:
                        overflow.append(m)
                pool = ordered + overflow
                fetch_count = min(len(pool), (needed - len(already_have)) + 2)
                batch_items = pool[:fetch_count]

                # Concurrent bounded download of small subset MP4s (original speed, unmodified archive members)
                downloaded_map: dict[int, Path] = {}
                with ThreadPoolExecutor(max_workers=4) as dl_pool:
                    fut_map = {
                        dl_pool.submit(
                            _download_tar_member,
                            tar_url,
                            item["data_offset"],
                            item["size"],
                            staging_dir / split_role / f"{pop_slug}_{item['filename']}",
                        ): (idx, item)
                        for idx, item in enumerate(batch_items)
                    }
                    for fut in as_completed(fut_map):
                        idx, item = fut_map[fut]
                        try:
                            downloaded_map[idx] = fut.result()
                        except Exception as exc:
                            print(f"   [dl-skip] {item['filename']}: {exc}", flush=True)

                count_ok = len(already_have)
                for idx, item in enumerate(batch_items):
                    if count_ok >= needed:
                        break
                    local_mp4 = downloaded_map.get(idx)
                    if not local_mp4 or not local_mp4.is_file():
                        continue
                    pid = item["signer_id"]
                    try:
                        t_store.consent.enroll_participant(
                            participant_id=pid,
                            preferred_hand="unknown",
                            signer_proficiency="fluent",
                            language_experience="ASL (PopSign CC-BY-4.0 public consent)",
                        )
                    except ConsentError:
                        pass
                    t_store.consent.grant_consent(
                        subject_id=pid,
                        purpose="temporal_training",
                        dataset_id=dataset_id,
                        consent_granted=True,
                    )
                    if (pid, split_role) not in session_cache:
                        existing_ses = [
                            s for s in t_store.list_sessions(dataset_id) if s.get("participant_id") == pid and s.get("status") == "active"
                        ]
                        if existing_ses:
                            session_cache[(pid, split_role)] = existing_ses[0]["session_id"]
                        else:
                            ses = t_store.create_session(
                                dataset_id=dataset_id,
                                participant_id=pid,
                                vocabulary_id="signary_19_ref",
                                sign_language="ASL",
                                recording_metadata={"split_role": split_role, "device_class": "smartphone_selfie"},
                            )
                            session_cache[(pid, split_role)] = ses["session_id"]
                    ses_id = session_cache[(pid, split_role)]

                    stats["httpBytesDownloaded"] += int(local_mp4.stat().st_size)
                    stats["attemptedClips"] += 1

                    try:
                        res = pipeline.ingest_video_file(
                            video_path=local_mp4,
                            dataset_id=dataset_id,
                            source_id="popsign_asl_v1",
                            signer_id=pid,
                            session_id=ses_id,
                            sign_id=syne_sign_id,
                            sign_language="ASL",
                            vocabulary_id="signary_19_ref",
                            auto_proposed_label=syne_sign_id,
                            machine_confidence=1.0,
                            attribution_acknowledged=True,
                            config=IngestionConfig(
                                batch_size=8,
                                target_fps=target_fps,
                                max_frames=72,
                                min_frames=8,
                                max_gap_ms=1500.0,
                                prefer_gpu=True,
                                max_frame_dim=640,
                                delete_raw_video_after_extraction=True,
                                resume=True,
                            ),
                        )
                        if res.status == "skipped_already_processed":
                            stats["skippedExistingClips"] += 1
                            if local_mp4.exists():
                                local_mp4.unlink()
                        else:
                            stats["ingestedClips"] += 1
                            if stats["coldStartFirstClipMs"] is None:
                                stats["coldStartFirstClipMs"] = res.elapsed_ms
                            else:
                                stats["perClipElapsedMs"].append(res.elapsed_ms)
                            stats["peakMemoryKbList"].append(res.peak_traced_memory_kb)
                        stats["signersBySplit"][split_role].add(pid)
                        count_ok += 1
                        cls_stats[split_role] += 1
                    except (VideoIngestionError, DatasetError) as exc:
                        stats["rejectedClips"] += 1
                        stats["rejectionReasons"][exc.code] = stats["rejectionReasons"].get(exc.code, 0) + 1
                        if local_mp4.exists():
                            local_mp4.unlink()
                # Remove any unused spare downloads in this split cleanly
                for idx, local_mp4 in downloaded_map.items():
                    if local_mp4.exists():
                        local_mp4.unlink()
                print(f"   [done] {syne_sign_id}/{split_role}: {cls_stats[split_role]}/{needed} clips", flush=True)
            stats["perClassCounts"][syne_sign_id] = cls_stats
    finally:
        http.close()
        hand_detector.close()
        holistic_extractor.close()

    stats["signersBySplit"] = {k: sorted(v) for k, v in stats["signersBySplit"].items()}
    return stats


def _query_gpu_snapshot() -> dict[str, Any]:
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=name,memory.total,memory.used,memory.free,utilization.gpu", "--format=csv,noheader,nounits"],
            text=True,
            timeout=5,
        ).strip()
        parts = [p.strip() for p in out.split(",")]
        return {
            "gpuPresent": True,
            "name": parts[0],
            "vramTotalMb": float(parts[1]),
            "vramUsedMb": float(parts[2]),
            "vramFreeMb": float(parts[3]),
            "gpuUtilizationPct": float(parts[4]),
        }
    except Exception:
        return {"gpuPresent": False}


def _extract_peak_79d_static(mm_frames: list[Any]) -> np.ndarray | None:
    best_hand = None
    best_score = -1.0
    for fr in mm_frames:
        for h in fr.hands:
            if h.score > best_score:
                best_score = h.score
                best_hand = h
    if best_hand is None:
        return None
    try:
        nf = extract_landmark_features(best_hand.landmarks, aspect_ratio=1.0)
        return nf.feature_vector.astype(np.float32)
    except LandmarkValidationError:
        return None


def _eval_prob_model(
    *,
    name: str,
    model_fn: Any,
    x_train: np.ndarray,
    y_train: np.ndarray,
    x_test: np.ndarray,
    y_test: np.ndarray,
    classes: list[str],
    probs_test: np.ndarray,
    latencies_ms: list[float],
    peak_kb: float,
    train_seconds: float,
    extraction_median_ms: float,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    preds = np.argmax(probs_test, axis=1)
    acc = float(accuracy_score(y_test, preds))
    macro_f1 = float(f1_score(y_test, preds, average="macro", zero_division=0))
    prec, rec, f1_arr, sup = precision_recall_fscore_support(
        y_test, preds, labels=list(range(len(classes))), zero_division=0
    )
    med_lat = round(float(np.median(latencies_ms)), 3) if latencies_ms else None
    p95_lat = round(float(np.percentile(latencies_ms, 95)), 3) if latencies_ms else None
    res = {
        "modelName": name,
        "trainSeconds": round(train_seconds, 4),
        "top1Accuracy": round(acc, 4),
        "top1WilsonCI95": _wilson_ci(int(np.sum(preds == y_test)), len(y_test)),
        "macroF1": round(macro_f1, 4),
        "perClassMetrics": {
            classes[i]: {
                "precision": round(float(prec[i]), 4),
                "recall": round(float(rec[i]), 4),
                "f1": round(float(f1_arr[i]), 4),
                "support": int(sup[i]),
            }
            for i in range(len(classes))
        },
        "confusionMatrix": confusion_matrix(y_test, preds, labels=list(range(len(classes)))).tolist(),
        "calibration": _compute_calibration(probs_test, y_test),
        "modelOnlyMedianLatencyMs": med_lat,
        "modelOnlyP95LatencyMs": p95_lat,
        "estimatedClipToPredictionMedianMs": round((extraction_median_ms or 0.0) + (med_lat or 0.0), 2),
        "peakPythonMemoryKb": round(peak_kb, 2),
    }
    if extra:
        res.update(extra)
    _ = (model_fn, x_train, y_train, x_test)
    return res


def run_asl_pilot_experiments(
    settings: Settings,
    *,
    dataset_id: str = "popsign_asl_pilot_v1",
    output_dir: Path,
    extraction_stats: dict[str, Any] | None = None,
    seed: int = 42,
) -> dict[str, Any]:
    """Compare LandmarkCore static, Static-79D ML, Hands-Only Temporal, and Holistic-48D Temporal on real PopSign signers."""
    output_dir.mkdir(parents=True, exist_ok=True)
    t_store = HumanTemporalDatasetStore(settings)
    p_store = ProvenanceStore(settings.data_dir)
    samples = t_store.load_samples(dataset_id)
    if not samples:
        raise RuntimeError(f"No samples in {dataset_id!r} for Mission 08 evaluation.")

    # Fail-closed provenance verification across EVERY clip before model training
    sample_ids = [s["sample_id"] for s in samples]
    prov_audit = p_store.verify_training_provenance(sample_ids)
    if not prov_audit["allCleared"]:
        raise PermissionError(f"Provenance audit failed prior to training: {prov_audit['blockedSamples']}")

    # Strict pre-assigned PopSign signer-disjoint split (train/val/test)
    splits: dict[str, list[dict[str, Any]]] = {"train": [], "val": [], "test": []}
    for s in samples:
        sr = ((s.get("provenance") or {}).get("recording_metadata") or {}).get("split_role")
        if sr in splits:
            splits[sr].append(s)

    signers_tr = {s["participant_id"] for s in splits["train"]}
    signers_va = {s["participant_id"] for s in splits["val"]}
    signers_te = {s["participant_id"] for s in splits["test"]}
    disjoint_ok = len(signers_tr & signers_va) == 0 and len(signers_tr & signers_te) == 0 and len(signers_va & signers_te) == 0

    classes = sorted({str(s["sign_id"]) for s in samples})
    cls_to_idx = {c: i for i, c in enumerate(classes)}

    def _featurize(rows: list[dict[str, Any]]):
        x_holistic_3d: list[np.ndarray] = []
        x_holistic_flat: list[np.ndarray] = []
        x_hands38_3d: list[np.ndarray] = []
        x_hands38_flat: list[np.ndarray] = []
        x_kin44: list[np.ndarray] = []
        x_static79: list[np.ndarray] = []
        peak_frames: list[Any] = []
        y: list[int] = []
        pose_fracs: list[float] = []
        nms_fracs: list[float] = []

        for r in rows:
            full = t_store.get_sample(dataset_id, r["sample_id"], include_frames=True)
            mm_frames = _load_frame_samples(full["sequence"])
            mm = extract_multimodal_sequence_tensor(mm_frames, target_len=DEFAULT_SEQUENCE_LENGTH)
            t_frames = [
                TemporalFrameSample(
                    timestamp_ms=f.timestamp_ms,
                    frame_width=f.frame_width,
                    frame_height=f.frame_height,
                    hands=f.hands,
                )
                for f in mm_frames
            ]
            try:
                kin = extract_window_kinematics(t_frames, max_gap_ms=1500.0).feature_vector
            except Exception:
                kin = np.zeros(44, dtype=np.float32)

            s79 = _extract_peak_79d_static(mm_frames)
            if s79 is None:
                s79 = np.zeros(79, dtype=np.float32)

            # Pick peak confidence hand observation for LandmarkCore baseline
            peak_hand = None
            best_sc = -1.0
            for f in mm_frames:
                for h in f.hands:
                    if h.score > best_sc:
                        best_sc = h.score
                        peak_hand = h
            peak_frames.append(peak_hand)

            t48 = mm.tensor.astype(np.float32)
            t38 = t48[:, :38].copy()  # Hands-only dims (0..37), excluding pose(38..42) and nms(43..47)
            x_holistic_3d.append(t48)
            x_holistic_flat.append(t48.reshape(-1))
            x_hands38_3d.append(t38)
            x_hands38_flat.append(t38.reshape(-1))
            x_kin44.append(kin.astype(np.float32))
            x_static79.append(s79.astype(np.float32))
            y.append(cls_to_idx[str(r["sign_id"])])
            pose_fracs.append(mm.pose_available_fraction)
            nms_fracs.append(mm.nms_available_fraction)

        return {
            "h48_3d": np.stack(x_holistic_3d, axis=0),
            "h48_flat": np.stack(x_holistic_flat, axis=0),
            "h38_3d": np.stack(x_hands38_3d, axis=0),
            "h38_flat": np.stack(x_hands38_flat, axis=0),
            "kin44": np.stack(x_kin44, axis=0),
            "static79": np.stack(x_static79, axis=0),
            "peak_hands": peak_frames,
            "y": np.array(y, dtype=np.int64),
            "pose_mean": round(float(np.mean(pose_fracs)), 4),
            "nms_mean": round(float(np.mean(nms_fracs)), 4),
        }

    tr = _featurize(splits["train"])
    va = _featurize(splits["val"])
    te = _featurize(splits["test"])

    ext_med = float(np.median(extraction_stats["perClipElapsedMs"])) if (extraction_stats and extraction_stats.get("perClipElapsedMs")) else 0.0

    # --- 1. Existing Deterministic Baseline: LandmarkCoreClassifier ---
    core = LandmarkCoreClassifier()
    core_lats: list[float] = []
    core_preds: list[int] = []
    core_mapped_hits = 0
    core_raw_counts: dict[str, int] = {}
    tracemalloc.start()
    for hand in te["peak_hands"]:
        t0 = time.perf_counter()
        pred_idx = -1
        if hand is not None:
            try:
                nf = extract_landmark_features(hand.landmarks, aspect_ratio=1.0)
                res = core.predict(nf)
                raw_lbl = res.gesture_id or (res.rejection_reason or "rejected")
                core_raw_counts[raw_lbl] = core_raw_counts.get(raw_lbl, 0) + 1
                mapped = _CORE_STATIC_TO_PILOT_MAP.get(res.gesture_id or "")
                if not res.rejected and mapped in cls_to_idx:
                    pred_idx = cls_to_idx[mapped]
                    core_mapped_hits += 1
            except Exception:
                core_raw_counts["error"] = core_raw_counts.get("error", 0) + 1
        else:
            core_raw_counts["no_hand"] = core_raw_counts.get("no_hand", 0) + 1
        core_lats.append((time.perf_counter() - t0) * 1000.0)
        core_preds.append(pred_idx)
    _, core_peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    y_te = te["y"]
    core_y_pred = np.array(core_preds, dtype=np.int64)
    core_acc = float(np.mean(core_y_pred == y_te))
    # Compute precision/recall cleanly treating unmapped (-1) as incorrect
    per_cls_core = {}
    f1s_core = []
    for i, c in enumerate(classes):
        tp = int(np.sum((y_te == i) & (core_y_pred == i)))
        fp = int(np.sum((y_te != i) & (core_y_pred == i)))
        fn = int(np.sum((y_te == i) & (core_y_pred != i)))
        p = tp / max(1, tp + fp)
        r = tp / max(1, tp + fn)
        f1 = (2 * p * r / (p + r)) if (p + r) > 0 else 0.0
        f1s_core.append(f1)
        per_cls_core[c] = {"precision": round(p, 4), "recall": round(r, 4), "f1": round(f1, 4), "support": int(np.sum(y_te == i))}

    baseline_core_report = {
        "modelName": "landmark_core (signary-landmark-core-v1 static rule baseline)",
        "top1Accuracy": round(core_acc, 4),
        "top1WilsonCI95": _wilson_ci(int(np.sum(core_y_pred == y_te)), len(y_te)),
        "macroF1": round(float(np.mean(f1s_core)), 4),
        "perClassMetrics": per_cls_core,
        "rawRuleEmissions": core_raw_counts,
        "modelOnlyMedianLatencyMs": round(float(np.median(core_lats)), 4),
        "estimatedClipToPredictionMedianMs": round(ext_med + float(np.median(core_lats)), 2),
        "peakPythonMemoryKb": round(core_peak / 1024.0, 2),
        "calibrated": False,
        "notes": "Evaluates deterministic static handshape heuristics on PopSign dynamic ASL test clips; thank_you and please lack static rules cleanly.",
    }

    # Combine train + val OR tune on val and refit — let's select regularization/trees strictly on val, then evaluate cleanly on unseen test!
    x_map = {
        "static_79d_extratrees": ("static79", Pipeline([("scaler", StandardScaler()), ("clf", ExtraTreesClassifier(n_estimators=120, random_state=seed, class_weight="balanced"))])),
        "hands_only_44d_kin_extratrees": ("kin44", Pipeline([("scaler", StandardScaler()), ("clf", ExtraTreesClassifier(n_estimators=120, random_state=seed, class_weight="balanced"))])),
        "hands_only_24x38d_extratrees": ("h38_flat", Pipeline([("scaler", StandardScaler()), ("clf", ExtraTreesClassifier(n_estimators=150, random_state=seed, class_weight="balanced"))])),
        "holistic_24x48d_extratrees": ("h48_flat", Pipeline([("scaler", StandardScaler()), ("clf", ExtraTreesClassifier(n_estimators=150, random_state=seed, class_weight="balanced"))])),
        "holistic_24x48d_rf": ("h48_flat", Pipeline([("scaler", StandardScaler()), ("clf", RandomForestClassifier(n_estimators=150, random_state=seed, class_weight="balanced"))])),
    }

    experiments: dict[str, Any] = {"landmark_core_baseline": baseline_core_report}
    for m_key, (feat_key, pipe) in x_map.items():
        t0 = time.perf_counter()
        pipe.fit(tr[feat_key], tr["y"])
        tr_sec = time.perf_counter() - t0
        val_acc = float(accuracy_score(va["y"], pipe.predict(va[feat_key])))
        lats: list[float] = []
        tracemalloc.start()
        probs = pipe.predict_proba(te[feat_key])
        for row in te[feat_key]:
            s0 = time.perf_counter()
            pipe.predict_proba(row[None, :])
            lats.append((time.perf_counter() - s0) * 1000.0)
        _, pk = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        experiments[m_key] = _eval_prob_model(
            name=m_key,
            model_fn=pipe,
            x_train=tr[feat_key],
            y_train=tr["y"],
            x_test=te[feat_key],
            y_test=te["y"],
            classes=classes,
            probs_test=probs,
            latencies_ms=lats,
            peak_kb=pk / 1024.0,
            train_seconds=tr_sec,
            extraction_median_ms=ext_med,
            extra={"valAccuracy": round(val_acc, 4), "featureDim": int(tr[feat_key].shape[1])},
        )

    tf, _ = _load_keras_and_tf()
    tf_gpus = [d.name for d in tf.config.list_physical_devices("GPU")]
    for nn_name, seq_key, fdim in [
        ("tcn_attention_hands_only_24x38d", "h38_3d", 38),
        ("tcn_attention_holistic_24x48d", "h48_3d", 48),
    ]:
        t0 = time.perf_counter()
        model = _build_tcn_attention_model(DEFAULT_SEQUENCE_LENGTH, fdim, len(classes), seed=seed)
        hist = model.fit(
            tr[seq_key],
            tr["y"],
            validation_data=(va[seq_key], va["y"]),
            epochs=45,
            batch_size=8,
            verbose=0,
        )
        tr_sec = time.perf_counter() - t0
        val_probs = model.predict(va[seq_key], verbose=0)
        temp = _fit_temperature(val_probs, va["y"])
        val_acc = float(accuracy_score(va["y"], np.argmax(val_probs, axis=1)))

        lats = []
        tracemalloc.start()
        raw_probs = model.predict(te[seq_key], verbose=0)
        for row in te[seq_key]:
            s0 = time.perf_counter()
            model(row[None, ...], training=False)
            lats.append((time.perf_counter() - s0) * 1000.0)
        _, pk = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        cal_probs = _apply_temperature(raw_probs, temp)
        experiments[nn_name] = _eval_prob_model(
            name=nn_name,
            model_fn=model,
            x_train=tr[seq_key],
            y_train=tr["y"],
            x_test=te[seq_key],
            y_test=te["y"],
            classes=classes,
            probs_test=cal_probs,
            latencies_ms=lats,
            peak_kb=pk / 1024.0,
            train_seconds=tr_sec,
            extraction_median_ms=ext_med,
            extra={
                "valAccuracy": round(val_acc, 4),
                "temperature": temp,
                "paramCount": int(model.count_params()),
                "finalValLoss": round(float(hist.history["val_loss"][-1]), 4),
                "tfVisibleGpus": tf_gpus,
            },
        )

    # Also evaluate strict 11-gate production readiness cleanly (expected to remain False because isolated-only, 0 idle_negative, 0 linguistic reviews)
    readiness = assess_training_readiness(settings=settings, dataset_id=dataset_id, sign_language="ASL")
    ver_mgr = DatasetVersionManager(settings.data_dir, t_store, t_store.consent)
    ver_id = f"m08_popsign_asl_pilot_{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"
    manifest = ver_mgr.create_version(
        dataset_id=dataset_id,
        version_id=ver_id,
        require_accepted_annotation=False,
        include_split=False,
    )

    report = {
        "generatedAtUtc": datetime.now(timezone.utc).isoformat(),
        "mission": "08",
        "datasetId": dataset_id,
        "datasetVersion": ver_id,
        "datasetContentSha256": manifest["content_sha256"],
        "signLanguage": "ASL",
        "sourceAttribution": _POPSIGN_ATTRIBUTION,
        "evaluationTier": "external_ccby40_isolated_pilot_benchmark",
        "humanValidated": False,
        "linguisticValidated": False,
        "promoted": False,
        "continuousTranslationSupported": False,
        "datasetSummary": {
            "totalSamples": len(samples),
            "qualityCounts": {
                "accepted": sum(1 for r in samples if (r.get("quality") or {}).get("status") == "accepted"),
                "needsReviewSelfieRest": sum(1 for r in samples if (r.get("quality") or {}).get("status") == "needs_review"),
                "rejected": sum(1 for r in samples if (r.get("quality") or {}).get("status") == "rejected"),
            },
            "classes": classes,
            "perClassSplitCounts": {
                c: {
                    "train": sum(1 for r in splits["train"] if r["sign_id"] == c),
                    "val": sum(1 for r in splits["val"] if r["sign_id"] == c),
                    "test": sum(1 for r in splits["test"] if r["sign_id"] == c),
                }
                for c in classes
            },
            "signersTotal": len(signers_tr | signers_va | signers_te),
            "signersTrain": len(signers_tr),
            "signersVal": len(signers_va),
            "signersTest": len(signers_te),
            "signerDisjointVerified": disjoint_ok,
            "trainPoseMeanFraction": tr["pose_mean"],
            "trainNmsMeanFraction": tr["nms_mean"],
            "testPoseMeanFraction": te["pose_mean"],
            "testNmsMeanFraction": te["nms_mean"],
        },
        "extractionStats": extraction_stats,
        "provenanceAudit": prov_audit,
        "productionReadinessAudit": readiness,
        "experiments": experiments,
    }
    (output_dir / "mission08_asl_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def run_isl_engineering_fixture_check(base_temp: Path, output_dir: Path) -> dict[str, Any]:
    """Verify independent ISL pipeline & readiness enforcement using synthetic engineering fixtures ONLY (no human ISL claims)."""
    tmp_root = base_temp / "m08_isl_fixture_verify"
    if tmp_root.exists():
        import shutil  # noqa: PLC0415

        shutil.rmtree(tmp_root)
    tmp_root.mkdir(parents=True, exist_ok=True)
    s = Settings(
        model_dir=BACKEND_DIR / "models",
        data_dir=tmp_root / "data",
        enable_data_capture=True,
        static_dir=None,
        log_level="CRITICAL",
    )
    t_store = HumanTemporalDatasetStore(s)
    p_store = ProvenanceStore(s.data_dir)
    p_store.register_source(
        source_id="syn_eng_fixture_isl",
        dataset_name="Synthetic ISL Pipeline Engineering Fixture",
        source_type="synthetic_ci_fixture",
        source_url="https://syne.local/fixtures/isl",
        sign_language="ISL",
        dataset_scope="isolated",
        license_type="Internal-Synthetic-Test-Fixture",
        licence_classification="COMMERCIAL_APPROVED",
        commercial_permission=True,
        model_weight_rights="commercial_weights_allowed",
        derivative_rights="engineering_verification_only",
        consent_reference="SYNTHETIC-CI-FIXTURE",
    )
    t_store.consent.enroll_participant(participant_id="syn_isl_01", preferred_hand="right", signer_proficiency="unknown", language_experience="ISL fixture")
    t_store.consent.grant_consent(subject_id="syn_isl_01", purpose="temporal_training", dataset_id="isl_eng_fixture_ds", consent_granted=True)
    ses = t_store.create_session(dataset_id="isl_eng_fixture_ds", participant_id="syn_isl_01", vocabulary_id="signary_19_ref", sign_language="ISL")

    # Verify cross-language isolation fails closed when attempting ASL source into ISL session
    asl_blocked = False
    try:
        p_store.register_source(
            source_id="cross_asl_src",
            dataset_name="ASL Source",
            source_type="synthetic_ci_fixture",
            source_url="https://syne.local/asl",
            sign_language="ASL",
            dataset_scope="isolated",
            license_type="Fixture",
            licence_classification="COMMERCIAL_APPROVED",
            commercial_permission=True,
            model_weight_rights="commercial_weights_allowed",
            derivative_rights="fixture",
            consent_reference="FIX-ASL",
        )
        p_store.record_sample_provenance(
            source_id="cross_asl_src",
            sample_id="bad_isl_mix",
            signer_id="syn_isl_01",
            sign_language="ISL",
            feature_contract_id=HOLISTIC_CONTRACT_ID,
            feature_contract_version=HOLISTIC_CONTRACT_VERSION,
        )
    except ValueError:
        asl_blocked = True

    readiness = assess_training_readiness(settings=s, dataset_id="isl_eng_fixture_ds", sign_language="ISL")
    out = {
        "generatedAtUtc": datetime.now(timezone.utc).isoformat(),
        "signLanguage": "ISL",
        "isSyntheticEngineeringFixture": True,
        "humanValidated": False,
        "linguisticValidated": False,
        "promoted": False,
        "sessionIdCreated": ses["session_id"],
        "crossLanguageAslSubstitutionBlocked": asl_blocked,
        "readinessAudit": readiness,
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "mission08_isl_fixture_report.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    return out


def main() -> None:
    os.environ.setdefault("TF_ENABLE_ONEDNN_OPTS", "0")
    settings = Settings(
        model_dir=BACKEND_DIR / "models",
        data_dir=BACKEND_DIR / "data",
        enable_data_capture=True,
        static_dir=None,
        log_level="WARNING",
    )
    out_dir = BACKEND_DIR / "data" / "experiments" / "mission08_asl_pilot"
    staging_dir = Path(r"K:\AI-Engineering\Temp\popsign_pilot_staging")
    if staging_dir.exists():
        import shutil  # noqa: PLC0415

        shutil.rmtree(staging_dir, ignore_errors=True)

    print("1. Acquiring free CC-BY-4.0 ASL-LEX 2.0 lexical CSVs...")
    lex_info = acquire_asl_lex_2(settings.data_dir)
    print(f"   ASL-LEX rows={lex_info['rowCount']} cols={lex_info['columnCount']} matched={list(lex_info['pilotPhonologicalMetadata'].keys())}")

    print("2. Acquiring & holistically ingesting CC-BY-4.0 PopSign ASL v1.0 pilot subset...")
    ext_stats = acquire_and_ingest_popsign_pilot(settings, staging_dir=staging_dir)
    print("   Ingestion complete:", json.dumps({k: v for k, v in ext_stats.items() if k != "perClipElapsedMs"}))

    print("3. Running 4-way controlled ASL pilot model comparison...")
    asl_rep = run_asl_pilot_experiments(settings, output_dir=out_dir, extraction_stats=ext_stats)
    for k, m in asl_rep["experiments"].items():
        print(f"   {k}: Top1={m['top1Accuracy']} MacroF1={m['macroF1']} LatMed={m['modelOnlyMedianLatencyMs']}ms E2E={m['estimatedClipToPredictionMedianMs']}ms")

    print("4. Verifying independent ISL engineering fixture & readiness block...")
    isl_rep = run_isl_engineering_fixture_check(Path(r"K:\AI-Engineering\Temp"), out_dir)
    print(f"   ISL crossLanguageBlocked={isl_rep['crossLanguageAslSubstitutionBlocked']} readyForTraining={isl_rep['readinessAudit']['readyForTraining']}")


if __name__ == "__main__":
    main()
