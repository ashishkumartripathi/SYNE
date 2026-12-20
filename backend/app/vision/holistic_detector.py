"""Server-side MediaPipe PoseLandmarker + FaceLandmarker holistic extractor for Dataset Studio."""

from __future__ import annotations

import math
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np


@dataclass(frozen=True, slots=True)
class HolisticExtractionResult:
    pose: dict[str, Any] | None
    non_manual: dict[str, Any] | None
    pose_latency_ms: float
    face_latency_ms: float
    pose_model_loaded: bool
    face_model_loaded: bool


class HolisticLandmarkExtractor:
    """Lazy thread-safe MediaPipe PoseLandmarker + FaceLandmarker runner on K:-local models."""

    def __init__(self, model_dir: Path) -> None:
        self._model_dir = Path(model_dir)
        self._lock = threading.Lock()
        self._pose_lock = threading.Lock()
        self._face_lock = threading.Lock()
        self._pose: Any | None = None
        self._face: Any | None = None
        self._pose_failed = False
        self._face_failed = False
        self._prev_head: dict[str, tuple[float, float, float]] = {}  # session_key -> (nose_x, nose_y, ts_ms)
        self._pool: ThreadPoolExecutor | None = None

    def _ensure_pose(self) -> Any | None:
        if self._pose is not None:
            return self._pose
        if self._pose_failed:
            return None
        path = self._model_dir / "mediapipe" / "pose_landmarker_lite.task"
        if not path.exists():
            self._pose_failed = True
            return None
        try:
            from mediapipe.tasks import python as mp_tasks
            from mediapipe.tasks.python import vision

            opts = vision.PoseLandmarkerOptions(
                base_options=mp_tasks.BaseOptions(model_asset_path=str(path)),
                running_mode=vision.RunningMode.IMAGE,
                num_poses=1,
                min_pose_detection_confidence=0.5,
                min_pose_presence_confidence=0.5,
            )
            self._pose = vision.PoseLandmarker.create_from_options(opts)
        except Exception:
            self._pose_failed = True
            return None
        return self._pose

    def _ensure_face(self) -> Any | None:
        if self._face is not None:
            return self._face
        if self._face_failed:
            return None
        path = self._model_dir / "mediapipe" / "face_landmarker.task"
        if not path.exists():
            self._face_failed = True
            return None
        try:
            from mediapipe.tasks import python as mp_tasks
            from mediapipe.tasks.python import vision

            opts = vision.FaceLandmarkerOptions(
                base_options=mp_tasks.BaseOptions(model_asset_path=str(path)),
                running_mode=vision.RunningMode.IMAGE,
                num_faces=1,
                output_face_blendshapes=True,
                min_face_detection_confidence=0.5,
                min_face_presence_confidence=0.5,
            )
            self._face = vision.FaceLandmarker.create_from_options(opts)
        except Exception:
            self._face_failed = True
            return None
        return self._face

    def close(self) -> None:
        with self._lock:
            if self._pool is not None:
                try:
                    self._pool.shutdown(wait=False, cancel_futures=True)
                except Exception:
                    pass
                self._pool = None
            for attr in ("_pose", "_face"):
                obj = getattr(self, attr, None)
                if obj is not None:
                    try:
                        obj.close()
                    except Exception:
                        pass
                    setattr(self, attr, None)

    def detect_rgb(
        self,
        rgb: np.ndarray,
        *,
        timestamp_ms: float | None = None,
        session_key: str = "default",
        parallel: bool = False,
    ) -> HolisticExtractionResult:
        import mediapipe as mp

        mp_img = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        with self._lock:
            pose_lm = self._ensure_pose()
            face_lm = self._ensure_face()

        def _run_pose() -> tuple[list[Any], float]:
            t_p0 = time.perf_counter()
            pose_lms: list[Any] = []
            if pose_lm is not None:
                try:
                    with self._pose_lock:
                        p_res = pose_lm.detect(mp_img)
                    if getattr(p_res, "pose_landmarks", None):
                        pose_lms = p_res.pose_landmarks[0]
                except Exception:
                    pose_lms = []
            return pose_lms, (time.perf_counter() - t_p0) * 1000.0

        def _run_face() -> tuple[list[Any], list[Any], float]:
            t_f0 = time.perf_counter()
            face_lms: list[Any] = []
            blendshapes: list[Any] = []
            if face_lm is not None:
                try:
                    with self._face_lock:
                        f_res = face_lm.detect(mp_img)
                    if getattr(f_res, "face_landmarks", None):
                        face_lms = f_res.face_landmarks[0]
                    if getattr(f_res, "face_blendshapes", None):
                        blendshapes = f_res.face_blendshapes[0]
                except Exception:
                    face_lms = []
                    blendshapes = []
            return face_lms, blendshapes, (time.perf_counter() - t_f0) * 1000.0

        if parallel and pose_lm is not None and face_lm is not None:
            if self._pool is None:
                self._pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="syne-holistic")
            f_pose = self._pool.submit(_run_pose)
            f_face = self._pool.submit(_run_face)
            pose_lms, pose_ms = f_pose.result()
            face_lms, blendshapes, face_ms = f_face.result()
        else:
            pose_lms, pose_ms = _run_pose()
            face_lms, blendshapes, face_ms = _run_face()

        with self._lock:
            pose_payload = _build_pose_payload(pose_lms, face_lms)
            nms_payload = self._build_nms_payload(
                face_lms,
                blendshapes,
                timestamp_ms=timestamp_ms,
                session_key=session_key,
            )

        return HolisticExtractionResult(
            pose=pose_payload,
            non_manual=nms_payload,
            pose_latency_ms=round(pose_ms, 2),
            face_latency_ms=round(face_ms, 2),
            pose_model_loaded=pose_lm is not None,
            face_model_loaded=face_lm is not None,
        )

    def _build_nms_payload(
        self,
        face_lms: list[Any],
        blendshapes: list[Any],
        *,
        timestamp_ms: float | None,
        session_key: str,
    ) -> dict[str, Any] | None:
        if len(face_lms) <= 263:
            return None
        nose, left_eye, right_eye = face_lms[1], face_lms[33], face_lms[263]
        if not all(
            math.isfinite(pt.x) and math.isfinite(pt.y) for pt in (nose, left_eye, right_eye)
        ):
            return None

        eye_dist = max(0.02, math.hypot(right_eye.x - left_eye.x, right_eye.y - left_eye.y))
        nose_rel_x = (nose.x - 0.5 * (left_eye.x + right_eye.x)) / eye_dist
        nose_rel_y = (nose.y - 0.5 * (left_eye.y + right_eye.y)) / eye_dist

        nod_vel = 0.0
        shake_vel = 0.0
        if timestamp_ms is not None and math.isfinite(timestamp_ms):
            prev = self._prev_head.get(session_key)
            if prev is not None and timestamp_ms > prev[2]:
                dt_sec = max(0.01, (timestamp_ms - prev[2]) / 1000.0)
                nod_vel = max(-3.0, min(3.0, (nose_rel_y - prev[1]) / dt_sec))
                shake_vel = max(-3.0, min(3.0, (nose_rel_x - prev[0]) / dt_sec))
            self._prev_head[session_key] = (nose_rel_x, nose_rel_y, float(timestamp_ms))

        bs = {
            getattr(c, "category_name", ""): float(getattr(c, "score", 0.0))
            for c in blendshapes
            if getattr(c, "category_name", None)
        }
        if "browInnerUp" in bs or "browDownLeft" in bs:
            up = 0.5 * bs.get("browInnerUp", 0.0) + 0.25 * bs.get("browOuterUpLeft", 0.0) + 0.25 * bs.get("browOuterUpRight", 0.0)
            down = 0.5 * (bs.get("browDownLeft", 0.0) + bs.get("browDownRight", 0.0))
            brow_raise = max(-1.0, min(1.0, (up - down) * 1.4))
        elif len(face_lms) > 159:
            span = abs(face_lms[159].y - face_lms[65].y) / eye_dist
            brow_raise = max(-1.0, min(1.0, (span - 0.19) * 6.0))
        else:
            brow_raise = 0.0

        if "jawOpen" in bs:
            mouth_open = max(0.0, min(1.0, bs["jawOpen"]))
        else:
            lip_gap = math.hypot(face_lms[14].x - face_lms[13].x, face_lms[14].y - face_lms[13].y) / eye_dist
            mouth_open = max(0.0, min(1.0, lip_gap * 2.5))

        return {
            "brow_raise": round(brow_raise, 4),
            "head_nod_vel": round(nod_vel, 4),
            "head_shake_vel": round(shake_vel, 4),
            "mouth_open": round(mouth_open, 4),
            "confidence": 0.9,
        }


def _build_pose_payload(pose_lms: list[Any], face_lms: list[Any]) -> dict[str, Any] | None:
    if len(pose_lms) < 25:
        return None
    l_sh, r_sh = pose_lms[11], pose_lms[12]
    if not all(math.isfinite(pt.x) and math.isfinite(pt.y) for pt in (l_sh, r_sh)):
        return None
    shoulder_width = math.hypot(l_sh.x - r_sh.x, l_sh.y - r_sh.y)
    if not math.isfinite(shoulder_width) or shoulder_width <= 0.02:
        return None

    sc_x = 0.5 * (l_sh.x + r_sh.x)
    sc_y = 0.5 * (l_sh.y + r_sh.y)
    l_hip, r_hip = pose_lms[23], pose_lms[24]
    if math.isfinite(l_hip.x) and math.isfinite(r_hip.x) and math.isfinite(l_hip.y) and math.isfinite(r_hip.y):
        chest = [
            round(sc_x + 0.32 * (0.5 * (l_hip.x + r_hip.x) - sc_x), 6),
            round(sc_y + 0.32 * (0.5 * (l_hip.y + r_hip.y) - sc_y), 6),
        ]
    else:
        chest = [round(sc_x, 6), round(max(0.0, min(1.0, sc_y + 0.22 * shoulder_width)), 6)]

    chin = (
        [round(float(face_lms[152].x), 6), round(float(face_lms[152].y), 6)]
        if len(face_lms) > 152 and math.isfinite(face_lms[152].x)
        else [round(float(pose_lms[0].x), 6), round(max(0.0, min(1.0, float(pose_lms[0].y) + 0.18 * shoulder_width)), 6)]
        if math.isfinite(pose_lms[0].x)
        else None
    )
    forehead = (
        [round(float(face_lms[10].x), 6), round(float(face_lms[10].y), 6)]
        if len(face_lms) > 10 and math.isfinite(face_lms[10].x)
        else [round(float(pose_lms[0].x), 6), round(max(0.0, min(1.0, float(pose_lms[0].y) - 0.28 * shoulder_width)), 6)]
        if math.isfinite(pose_lms[0].x)
        else None
    )
    vis_l = float(getattr(l_sh, "visibility", 0.85) or 0.85)
    vis_r = float(getattr(r_sh, "visibility", 0.85) or 0.85)
    return {
        "shoulder_center": [round(sc_x, 6), round(sc_y, 6)],
        "shoulder_width": round(shoulder_width, 6),
        "chin": chin,
        "chest": chest,
        "forehead": forehead,
        "confidence": round(max(0.0, min(1.0, 0.5 * (vis_l + vis_r))), 4),
    }
