"""Hardware-aware, streaming, resumable video-to-holistic ingestion pipeline for SYNE Mission 07."""

from __future__ import annotations

import hashlib
import json
import os
import time
import tracemalloc
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from ..vision.feature_contract import HOLISTIC_CONTRACT_ID, HOLISTIC_CONTRACT_VERSION
from ..vision.hand_detector import HandDetector
from ..vision.holistic_detector import HolisticLandmarkExtractor
from ..vision.multimodal_sequence import (
    MultimodalFrameSample,
    NonManualSignalObservation,
    PoseAnchorObservation,
    extract_multimodal_sequence_tensor,
)
from .provenance import ProvenanceStore
from .quality import QualityConfig
from .store import DatasetError, validate_safe_identifier
from .temporal_store import HumanTemporalDatasetStore

INGESTION_PIPELINE_VERSION = "0.7.0"
ALLOWED_VIDEO_EXTENSIONS: frozenset[str] = frozenset({".mp4", ".mov", ".webm", ".mkv", ".avi"})


class VideoIngestionError(ValueError):
    """Structured fail-closed ingestion error with machine-readable code."""

    def __init__(self, code: str, message: str, status_code: int = 422) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


@dataclass(frozen=True, slots=True)
class IngestionConfig:
    batch_size: int = 16
    target_fps: float | None = None
    max_frames: int = 300
    min_frames: int = 8
    max_gap_ms: float = 1500.0
    prefer_gpu: bool = True
    max_frame_dim: int | None = 640
    feature_contract_id: str = HOLISTIC_CONTRACT_ID
    feature_contract_version: str = HOLISTIC_CONTRACT_VERSION
    delete_raw_video_after_extraction: bool = False
    resume: bool = True


@dataclass(frozen=True, slots=True)
class IngestionResult:
    status: str  # "ingested" | "skipped_already_processed"
    dataset_id: str
    source_id: str
    signer_id: str
    sample_id: str | None
    provenance_id: str | None
    video_sha256: str
    sign_language: str
    frames_decoded: int
    frames_sampled: int
    valid_hand_frames: int
    two_hand_frames: int
    pose_frames: int
    nms_frames: int
    execution_mode: str
    batch_size: int
    peak_traced_memory_kb: float
    elapsed_ms: float
    annotation_status: str
    feature_contract_id: str
    feature_contract_version: str
    raw_video_deleted: bool

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _compute_file_sha256_streaming(path: Path, chunk_bytes: int = 65536) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            buf = fh.read(chunk_bytes)
            if not buf:
                break
            h.update(buf)
    return h.hexdigest()


class VideoIngestionPipeline:
    """Streams commercial-cleared videos into timestamped holistic landmark sequences without full-corpus RAM load."""

    def __init__(
        self,
        *,
        temporal_store: HumanTemporalDatasetStore,
        provenance_store: ProvenanceStore,
        hand_detector: HandDetector | None = None,
        holistic_extractor: HolisticLandmarkExtractor | None = None,
    ) -> None:
        self.temporal_store = temporal_store
        self.provenance_store = provenance_store
        self.settings = temporal_store.settings
        self.hand_detector = hand_detector or HandDetector(
            model_path=self.settings.hand_model_path
            if getattr(self.settings, "hand_model_path", None) and Path(self.settings.hand_model_path).exists()
            else (self.settings.model_dir / "mediapipe" / "hand_landmarker.task"),
            detection_confidence=float(getattr(self.settings, "hand_detection_confidence", 0.5)),
            tracking_confidence=float(getattr(self.settings, "hand_tracking_confidence", 0.5)),
            max_hands=2,
        )
        self.holistic_extractor = holistic_extractor or HolisticLandmarkExtractor(self.settings.model_dir)
        self.checkpoint_dir = (self.settings.data_dir / "ingestion_state").resolve()
        self.checkpoint_dir.mkdir(parents=True, exist_ok=True)

    def _checkpoint_path(self, dataset_id: str) -> Path:
        safe_ds = validate_safe_identifier(dataset_id, "dataset_id")
        return self.checkpoint_dir / f"{safe_ds}.jsonl"

    def _read_checkpoints(self, dataset_id: str) -> dict[str, dict[str, Any]]:
        path = self._checkpoint_path(dataset_id)
        if not path.is_file():
            return {}
        done: dict[str, dict[str, Any]] = {}
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            sha = row.get("video_sha256")
            if sha:
                done[sha] = row
        return done

    def _write_checkpoint(self, dataset_id: str, row: dict[str, Any]) -> None:
        path = self._checkpoint_path(dataset_id)
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")

    @staticmethod
    def _resolve_execution_mode(prefer_gpu: bool) -> str:
        # MediaPipe Tasks Python CPU delegates run reliably offline; PyTorch CUDA accelerates model training.
        if not prefer_gpu:
            return "cpu_explicit"
        try:
            import torch  # noqa: PLC0415

            if torch.cuda.is_available():
                return "cpu_mediapipe_extraction_with_cuda_host"
        except Exception:
            pass
        return "cpu_fallback_mediapipe"

    def ingest_video_file(
        self,
        *,
        video_path: Path,
        dataset_id: str,
        source_id: str,
        signer_id: str,
        session_id: str,
        sign_id: str,
        sign_language: str,
        vocabulary_id: str = "signary_19_ref",
        auto_proposed_label: str | None = None,
        machine_confidence: float | None = None,
        attribution_acknowledged: bool = False,
        sample_id: str | None = None,
        config: IngestionConfig | None = None,
        sequence_type: str = "isolated",
        consent_purpose: str = "temporal_training",
        allow_duplicate_sequence: bool = False,
    ) -> IngestionResult:
        """Execute full 10-stage fail-closed ingestion from local video file into SYNE temporal dataset."""
        cfg = config or IngestionConfig()
        if cfg.batch_size < 1 or cfg.batch_size > 128:
            raise VideoIngestionError("invalid_batch_size", "batch_size must be between 1 and 128.")
        if (
            cfg.feature_contract_id != HOLISTIC_CONTRACT_ID
            or cfg.feature_contract_version != HOLISTIC_CONTRACT_VERSION
        ):
            raise VideoIngestionError(
                "feature_contract_mismatch",
                (
                    f"Ingestion feature contract {cfg.feature_contract_id}@{cfg.feature_contract_version} "
                    f"does not match runtime training contract {HOLISTIC_CONTRACT_ID}@{HOLISTIC_CONTRACT_VERSION}."
                ),
                422,
            )

        safe_ds = validate_safe_identifier(dataset_id, "dataset_id")
        lang = sign_language.strip().upper()

        # Stage 1 & 2: Source registration & commercial licence / provenance admission gate
        admission = self.provenance_store.evaluate_admission(
            source_id,
            signer_id=signer_id,
            purpose="commercial_training",
            attribution_acknowledged=attribution_acknowledged,
        )
        if not admission["allowed"]:
            raise VideoIngestionError("provenance_or_licence_blocked", admission["message"], 403)

        source = self.provenance_store.get_source(source_id)
        if source is not None and source.sign_language != lang:
            raise VideoIngestionError(
                "sign_language_mismatch",
                f"Video sign_language={lang!r} mismatches registered source={source.sign_language!r} (ASL/ISL separation enforced).",
                422,
            )

        # Stage 3 & 4: Import path validation & extension check
        path = Path(video_path)
        if not path.is_file():
            raise VideoIngestionError("video_not_found", "Target video file does not exist.", 404)
        if path.suffix.lower() not in ALLOWED_VIDEO_EXTENSIONS:
            raise VideoIngestionError(
                "invalid_video_format",
                f"Unsupported video extension {path.suffix!r}; allowed: {sorted(ALLOWED_VIDEO_EXTENSIONS)}.",
                422,
            )
        if path.stat().st_size < 128:
            raise VideoIngestionError("corrupt_video_container", "Video container is too small or empty.", 422)

        video_sha256 = _compute_file_sha256_streaming(path)

        # Stage 4b: Resumable checkpoint + deduplication check
        checkpoints = self._read_checkpoints(safe_ds)
        prev_ckpt = checkpoints.get(video_sha256)
        if prev_ckpt and prev_ckpt.get("status") == "completed":
            if cfg.resume:
                return IngestionResult(
                    status="skipped_already_processed",
                    dataset_id=safe_ds,
                    source_id=source_id,
                    signer_id=signer_id,
                    sample_id=prev_ckpt.get("sample_id"),
                    provenance_id=prev_ckpt.get("provenance_id"),
                    video_sha256=video_sha256,
                    sign_language=lang,
                    frames_decoded=int(prev_ckpt.get("frames_decoded", 0)),
                    frames_sampled=int(prev_ckpt.get("frames_sampled", 0)),
                    valid_hand_frames=int(prev_ckpt.get("valid_hand_frames", 0)),
                    two_hand_frames=int(prev_ckpt.get("two_hand_frames", 0)),
                    pose_frames=int(prev_ckpt.get("pose_frames", 0)),
                    nms_frames=int(prev_ckpt.get("nms_frames", 0)),
                    execution_mode=str(prev_ckpt.get("execution_mode", "checkpoint_resume")),
                    batch_size=cfg.batch_size,
                    peak_traced_memory_kb=0.0,
                    elapsed_ms=0.0,
                    annotation_status=str(prev_ckpt.get("annotation_status", "unannotated")),
                    feature_contract_id=cfg.feature_contract_id,
                    feature_contract_version=cfg.feature_contract_version,
                    raw_video_deleted=False,
                )
            raise VideoIngestionError(
                "duplicate_video_content",
                f"Video SHA-256 {video_sha256[:12]}... was already ingested into '{safe_ds}'.",
                409,
            )

        # Stage 5 & 6 & 7: Streaming frame decode + batched holistic detection + timestamped observation assembly
        execution_mode = self._resolve_execution_mode(cfg.prefer_gpu)
        started = time.perf_counter()
        tracing_started_here = not tracemalloc.is_tracing()
        if tracing_started_here:
            tracemalloc.start()
        else:
            tracemalloc.reset_peak()

        cap = cv2.VideoCapture(str(path))
        if not cap.isOpened():
            if tracing_started_here:
                tracemalloc.stop()
            raise VideoIngestionError("corrupt_video_container", "OpenCV could not open video stream.", 422)

        try:
            native_fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
            if not np.isfinite(native_fps) or native_fps <= 0.1:
                native_fps = 30.0
            sample_stride = 1
            if cfg.target_fps and cfg.target_fps > 0 and native_fps > cfg.target_fps:
                sample_stride = max(1, int(round(native_fps / cfg.target_fps)))

            frames_decoded = 0
            extracted_frames: list[dict[str, Any]] = []
            mm_samples: list[MultimodalFrameSample] = []
            last_ts_ms: float | None = None
            batch_frames: list[tuple[int, float, np.ndarray]] = []
            session_key = f"ingest_{uuid.uuid4().hex[:8]}"

            def _flush_batch() -> None:
                nonlocal last_ts_ms
                for frame_idx, ts_ms, bgr in batch_frames:
                    if last_ts_ms is not None:
                        if ts_ms < last_ts_ms:
                            raise VideoIngestionError(
                                "timestamp_discontinuity",
                                f"Non-monotonic timestamp {ts_ms} ms < previous {last_ts_ms} ms at frame {frame_idx}.",
                                422,
                            )
                        if (ts_ms - last_ts_ms) > cfg.max_gap_ms:
                            raise VideoIngestionError(
                                "timestamp_discontinuity",
                                f"Frame timestamp gap {ts_ms - last_ts_ms:.1f} ms exceeded max_gap_ms={cfg.max_gap_ms}.",
                                422,
                            )
                    last_ts_ms = ts_ms

                    if cfg.max_frame_dim and max(bgr.shape[0], bgr.shape[1]) > cfg.max_frame_dim:
                        scale = float(cfg.max_frame_dim) / float(max(bgr.shape[0], bgr.shape[1]))
                        bgr = cv2.resize(
                            bgr,
                            (max(1, int(round(bgr.shape[1] * scale))), max(1, int(round(bgr.shape[0] * scale)))),
                            interpolation=cv2.INTER_AREA,
                        )
                    h, w = bgr.shape[:2]
                    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
                    try:
                        hand_obs = self.hand_detector.detect(rgb)
                        holistic = self.holistic_extractor.detect_rgb(
                            rgb,
                            timestamp_ms=ts_ms,
                            session_key=session_key,
                        )
                    except Exception as exc:
                        raise VideoIngestionError(
                            "landmark_extraction_failed",
                            f"Landmark extraction failed at frame {frame_idx}: {exc}",
                            500,
                        ) from exc

                    hands_payload: list[dict[str, Any]] = []
                    for hand in hand_obs.hands:
                        arr = np.asarray(hand.landmarks, dtype=np.float32)
                        if arr.shape != (21, 3) or not np.all(np.isfinite(arr)):
                            raise VideoIngestionError(
                                "landmark_extraction_failed",
                                f"Malformed hand landmark array shape={arr.shape} at frame {frame_idx}.",
                                422,
                            )
                        hands_payload.append(
                            {
                                "handedness": hand.handedness,
                                "score": round(float(hand.score), 4),
                                "landmarks": [[round(float(c), 5) for c in pt] for pt in arr],
                            }
                        )

                    extracted_frames.append(
                        {
                            "timestamp_ms": round(float(ts_ms), 3),
                            "frame_width": int(w),
                            "frame_height": int(h),
                            "hands": hands_payload,
                            "pose": holistic.pose,
                            "non_manual": holistic.non_manual,
                        }
                    )

                    pose_obj = None
                    if isinstance(holistic.pose, dict):
                        rp = holistic.pose
                        pose_obj = PoseAnchorObservation(
                            shoulder_center=(float(rp["shoulder_center"][0]), float(rp["shoulder_center"][1])),
                            shoulder_width=float(rp["shoulder_width"]),
                            chin=(float(rp["chin"][0]), float(rp["chin"][1])) if rp.get("chin") else None,
                            chest=(float(rp["chest"][0]), float(rp["chest"][1])) if rp.get("chest") else None,
                            forehead=(float(rp["forehead"][0]), float(rp["forehead"][1])) if rp.get("forehead") else None,
                            confidence=float(rp.get("confidence", 0.0)),
                        )
                    nms_obj = None
                    if isinstance(holistic.non_manual, dict):
                        rn = holistic.non_manual
                        nms_obj = NonManualSignalObservation(
                            brow_raise=float(rn.get("brow_raise", 0.0)),
                            head_nod_vel=float(rn.get("head_nod_vel", 0.0)),
                            head_shake_vel=float(rn.get("head_shake_vel", 0.0)),
                            mouth_open=float(rn.get("mouth_open", 0.0)),
                            confidence=float(rn.get("confidence", 0.0)),
                        )
                    mm_samples.append(
                        MultimodalFrameSample(
                            timestamp_ms=float(ts_ms),
                            frame_width=int(w),
                            frame_height=int(h),
                            hands=hand_obs.hands,
                            pose=pose_obj,
                            non_manual=nms_obj,
                        )
                    )
                batch_frames.clear()

            while len(extracted_frames) + len(batch_frames) < cfg.max_frames:
                ok, frame_bgr = cap.read()
                if not ok or frame_bgr is None:
                    break
                if frames_decoded % sample_stride == 0:
                    pos_msec = float(cap.get(cv2.CAP_PROP_POS_MSEC) or 0.0)
                    ts = pos_msec if (frames_decoded > 0 and pos_msec > 0.0 and np.isfinite(pos_msec)) else (frames_decoded * (1000.0 / native_fps))
                    batch_frames.append((frames_decoded, ts, frame_bgr))
                    if len(batch_frames) >= cfg.batch_size:
                        _flush_batch()
                frames_decoded += 1

            if batch_frames:
                _flush_batch()
        finally:
            cap.release()
            _, peak_bytes = tracemalloc.get_traced_memory()
            if tracing_started_here:
                tracemalloc.stop()

        if frames_decoded == 0 or not extracted_frames:
            raise VideoIngestionError("corrupt_video_container", "Video contained zero readable frames.", 422)
        if len(extracted_frames) < cfg.min_frames:
            raise VideoIngestionError(
                "insufficient_frames",
                f"Sampled {len(extracted_frames)} frames < min_frames={cfg.min_frames}.",
                422,
            )

        # Contract verification against syne.holistic_48d (never writes incompatible feature layout)
        tensor_bundle = extract_multimodal_sequence_tensor(mm_samples)
        if tuple(tensor_bundle.tensor.shape) != (24, 48) or not np.all(np.isfinite(tensor_bundle.tensor)):
            raise VideoIngestionError(
                "feature_contract_mismatch",
                f"Extracted tensor shape={tensor_bundle.tensor.shape} failed finite (24, 48) contract verification.",
                422,
            )

        # Stage 8, 9 & 10: Temporal Store QC + Unreviewed/Auto-Proposal Attachment + Immutable Provenance
        q_cfg = QualityConfig(min_frames=cfg.min_frames, max_frames=cfg.max_frames, max_gap_ms=cfg.max_gap_ms)
        sample_rec = self.temporal_store.add_temporal_sample(
            dataset_id=safe_ds,
            session_id=session_id,
            participant_id=signer_id,
            sign_id=sign_id,
            frames=extracted_frames,
            vocabulary_id=vocabulary_id,
            sign_language=lang,
            consent_purpose=consent_purpose,
            capture_protocol_version=f"video_ingest_{INGESTION_PIPELINE_VERSION}",
            sample_id=sample_id,
            quality_config=q_cfg,
            allow_duplicate_sequence=allow_duplicate_sequence,
            recording_metadata={
                "source_id": source_id,
                "execution_mode": execution_mode,
                "feature_contract": f"{cfg.feature_contract_id}:{cfg.feature_contract_version}",
            },
            sequence_type=sequence_type,
        )

        # Attach machine auto-proposal cleanly WITHOUT altering human verification status
        if auto_proposed_label is not None or machine_confidence is not None:
            self.temporal_store.attach_auto_proposal(
                dataset_id=safe_ds,
                sample_id=sample_rec["sample_id"],
                auto_proposed_label=auto_proposed_label or sign_id,
                machine_confidence=machine_confidence,
                feature_contract=f"{cfg.feature_contract_id}:{cfg.feature_contract_version}",
            )

        prov_rec = self.provenance_store.record_sample_provenance(
            source_id=source_id,
            sample_id=sample_rec["sample_id"],
            signer_id=signer_id,
            sign_language=lang,
            feature_contract_id=cfg.feature_contract_id,
            feature_contract_version=cfg.feature_contract_version,
            attribution_acknowledged=attribution_acknowledged,
            source_media_sha256=video_sha256,
            purpose="commercial_training",
        )

        valid_hands = sum(1 for f in extracted_frames if len(f["hands"]) > 0)
        two_hands = sum(1 for f in extracted_frames if len(f["hands"]) >= 2)
        pose_frames = sum(1 for f in extracted_frames if f.get("pose") is not None)
        nms_frames = sum(1 for f in extracted_frames if f.get("non_manual") is not None)
        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
        peak_kb = round(peak_bytes / 1024.0, 2)

        raw_deleted = False
        if cfg.delete_raw_video_after_extraction:
            try:
                os.unlink(path)
                raw_deleted = True
            except OSError:
                raw_deleted = False

        self._write_checkpoint(
            safe_ds,
            {
                "video_sha256": video_sha256,
                "status": "completed",
                "sample_id": sample_rec["sample_id"],
                "provenance_id": prov_rec.provenance_id,
                "source_id": source_id,
                "signer_id": signer_id,
                "sign_language": lang,
                "frames_decoded": frames_decoded,
                "frames_sampled": len(extracted_frames),
                "valid_hand_frames": valid_hands,
                "two_hand_frames": two_hands,
                "pose_frames": pose_frames,
                "nms_frames": nms_frames,
                "execution_mode": execution_mode,
                "annotation_status": "unannotated",
                "completed_at_utc": datetime.now(timezone.utc).isoformat(),
            },
        )

        return IngestionResult(
            status="ingested",
            dataset_id=safe_ds,
            source_id=source_id,
            signer_id=signer_id,
            sample_id=sample_rec["sample_id"],
            provenance_id=prov_rec.provenance_id,
            video_sha256=video_sha256,
            sign_language=lang,
            frames_decoded=frames_decoded,
            frames_sampled=len(extracted_frames),
            valid_hand_frames=valid_hands,
            two_hand_frames=two_hands,
            pose_frames=pose_frames,
            nms_frames=nms_frames,
            execution_mode=execution_mode,
            batch_size=cfg.batch_size,
            peak_traced_memory_kb=peak_kb,
            elapsed_ms=elapsed_ms,
            annotation_status="unannotated",
            feature_contract_id=cfg.feature_contract_id,
            feature_contract_version=cfg.feature_contract_version,
            raw_video_deleted=raw_deleted,
        )
