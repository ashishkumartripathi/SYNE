"""Evidence-driven multimodal spatiotemporal training, architecture benchmark & TFLite export."""

from __future__ import annotations

import argparse
import json
import math
import time
import tracemalloc
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
from sklearn.ensemble import ExtraTreesClassifier
from sklearn.metrics import accuracy_score, f1_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from app.dataset.splitting import split_participant_dataset
from app.vision.hand_detector import DetectedHand
from app.vision.multimodal_sequence import (
    DEFAULT_SEQUENCE_LENGTH,
    MULTIMODAL_FRAME_DIM,
    MultimodalFrameSample,
    NonManualSignalObservation,
    PoseAnchorObservation,
    extract_multimodal_sequence_tensor,
    segment_continuous_signing,
)
from app.vision.temporal_features import TemporalFrameSample, extract_window_kinematics
from training.train_temporal import (
    PREDECLARED_PROMOTION_THRESHOLDS,
    _build_stationary_ood_windows,
    _compute_calibration,
    _wilson_ci,
)


def _load_keras_and_tf():
    import tensorflow as tf
    import keras

    return tf, keras


def _make_hand(
    *,
    wrist_x: float,
    wrist_y: float,
    handedness: str,
    spread: float = 1.0,
    curl: float = 0.0,
    scale: float = 1.0,
    rng: np.random.Generator,
    noise_std: float = 0.004,
) -> DetectedHand:
    """Synthesize anatomically valid 21 MediaPipe landmarks shifted cleanly around wrist."""
    # Canonical open-hand template centered at (0, 0) then shifted to (wrist_x, wrist_y)
    # curl in [0..1] curls index..pinky toward palm while spread controls abduction.
    s = 0.14 * scale
    curl_len = 1.0 - 0.65 * curl
    pts = np.zeros((21, 3), dtype=np.float32)
    pts[0] = [0.0, 0.0, 0.0]

    # Thumb (1..4)
    sign = -1.0 if handedness == "Right" else 1.0
    pts[1] = [sign * 0.25 * s, -0.15 * s, -0.01]
    pts[2] = [sign * 0.48 * s, -0.35 * s, -0.01]
    pts[3] = [sign * 0.68 * s, -0.55 * s, -0.01]
    pts[4] = [sign * (0.85 - 0.3 * curl) * s, (-0.75 + 0.25 * curl) * s, -0.01]

    finger_x = [-0.28, -0.08, 0.12, 0.30]
    finger_len = [0.95, 1.05, 0.98, 0.80]
    for idx, (fx, fl) in enumerate(zip(finger_x, finger_len)):
        base = 5 + idx * 4
        dx = fx * spread * s * (-sign if handedness == "Left" else 1.0)
        pts[base] = [dx * 0.8, -0.65 * s, 0.0]
        pts[base + 1] = [dx * 0.9, -(0.65 + 0.32 * fl * curl_len) * s, 0.0]
        pts[base + 2] = [dx * 0.95, -(0.65 + 0.60 * fl * curl_len) * s, 0.0]
        pts[base + 3] = [dx, -(0.65 + 0.88 * fl * curl_len) * s, 0.0]

    pts[:, 0] += wrist_x
    pts[:, 1] += wrist_y
    if noise_std > 0:
        pts += rng.normal(0.0, noise_std, size=pts.shape).astype(np.float32)
    pts[:, 0] = np.clip(pts[:, 0], 0.02, 0.98)
    pts[:, 1] = np.clip(pts[:, 1], 0.02, 0.98)
    px = pts[:, :2] * np.array([640.0, 480.0], dtype=np.float32)
    x1, y1 = float(np.min(px[:, 0])), float(np.min(px[:, 1]))
    x2, y2 = float(np.max(px[:, 0])), float(np.max(px[:, 1]))
    return DetectedHand(
        landmarks=pts,
        landmarks_px=px,
        handedness=handedness,
        score=float(np.clip(0.92 + rng.normal(0.0, 0.03), 0.72, 0.99)),
        bbox_px=(int(x1), int(y1), int(max(x1 + 20, x2)), int(max(y1 + 20, y2))),
        too_small=False,
    )


BENCHMARK_CLASSES_ASL = [
    "hello_wave",       # lateral oscillation upper signing zone
    "thank_you",        # starts near chin anchor moving outward/downward
    "please",           # circular rub centered on chest anchor
    "clap_congrats",    # two-hand symmetric periodic meet
    "yes_nod",          # fist + head nod NMS
    "no_shake",         # pinching tap + head shake / furrowed brow NMS
    "question_what",    # open palms dual shake + raised brow NMS
]


def _generate_signer_sequence(
    *,
    label: str,
    participant_id: str,
    signer_scale: float,
    signer_speed: float,
    rng: np.random.Generator,
    n_frames: int = 20,
    start_ts: float = 0.0,
) -> list[MultimodalFrameSample]:
    """Generate realistic noisy kinematic & multimodal trajectory for architecture ablation.

    Strictly synthetic signer variations (bone scale, speed warp, phase shift, jitter,
    occasional dropped frame); never substitutes for human linguistic signer cohorts.
    """
    cx = 0.50 + float(rng.normal(0.0, 0.02))
    cy = 0.42 + float(rng.normal(0.0, 0.02))
    pose = PoseAnchorObservation(
        shoulder_center=(cx, cy + 0.14),
        shoulder_width=0.34 * signer_scale,
        chin=(cx, cy - 0.10),
        chest=(cx, cy + 0.18),
        forehead=(cx, cy - 0.22),
        confidence=0.94,
    )

    dt_ms = 55.0 / signer_speed
    phase = float(rng.uniform(-0.35, 0.35))
    samples: list[MultimodalFrameSample] = []

    for i in range(n_frames):
        u = i / max(1, n_frames - 1)
        jitter = float(rng.uniform(-2.0, 2.0)) if i > 0 else float(rng.uniform(0.5, 4.0))
        ts = max(0.0, start_ts + i * dt_ms + jitter)
        # Simulate realistic 3% detection dropout on intermediate frames
        drop = (2 < i < n_frames - 2) and (rng.random() < 0.03)
        hands: tuple[DetectedHand, ...] = ()
        nms = NonManualSignalObservation(confidence=0.9)

        if label == "hello_wave":
            wx = cx + 0.16 * signer_scale + 0.08 * math.sin(2.5 * math.pi * u + phase)
            wy = cy - 0.16 * signer_scale + 0.01 * math.cos(2.5 * math.pi * u)
            if not drop:
                hands = (
                    _make_hand(
                        wrist_x=wx, wrist_y=wy, handedness="Right", spread=1.1, curl=0.05, scale=signer_scale, rng=rng
                    ),
                )
        elif label == "thank_you":
            # Anchored at chin (cx, cy-0.10) then sweeping forward/downward toward chest
            wx = cx + 0.02 * math.sin(math.pi * u)
            wy = (cy - 0.09) + 0.24 * signer_scale * u
            if not drop:
                hands = (
                    _make_hand(
                        wrist_x=wx, wrist_y=wy, handedness="Right", spread=0.75, curl=0.05, scale=signer_scale, rng=rng
                    ),
                )
        elif label == "please":
            # Circular trajectory anchored at chest
            wx = cx + 0.07 * signer_scale * math.cos(2.0 * math.pi * u + phase)
            wy = (cy + 0.17) + 0.055 * signer_scale * math.sin(2.0 * math.pi * u + phase)
            if not drop:
                hands = (
                    _make_hand(
                        wrist_x=wx, wrist_y=wy, handedness="Right", spread=0.72, curl=0.08, scale=signer_scale, rng=rng
                    ),
                )
        elif label == "clap_congrats":
            gap = 0.13 * signer_scale * abs(math.cos(2.0 * math.pi * u + phase)) + 0.03
            if not drop:
                r_hand = _make_hand(
                    wrist_x=cx + gap, wrist_y=cy + 0.06, handedness="Right", spread=0.95, curl=0.08, scale=signer_scale, rng=rng
                )
                l_hand = _make_hand(
                    wrist_x=cx - gap, wrist_y=cy + 0.06, handedness="Left", spread=0.95, curl=0.08, scale=signer_scale, rng=rng
                )
                hands = (r_hand, l_hand)
        elif label == "yes_nod":
            # Compact fist at upper chest + periodic vertical nod velocity
            wx = cx + 0.14 * signer_scale
            wy = cy + 0.02 + 0.035 * math.sin(3.0 * math.pi * u + phase)
            nms = NonManualSignalObservation(
                brow_raise=0.1,
                head_nod_vel=0.85 * math.cos(3.0 * math.pi * u),
                head_shake_vel=float(rng.normal(0.0, 0.05)),
                confidence=0.91,
            )
            if not drop:
                hands = (
                    _make_hand(
                        wrist_x=wx, wrist_y=wy, handedness="Right", spread=0.8, curl=0.85, scale=signer_scale, rng=rng
                    ),
                )
        elif label == "no_shake":
            # Half-pinched hand + horizontal head shake + slightly furrowed brow NMS
            wx = cx + 0.14 * signer_scale + 0.02 * math.sin(2.0 * math.pi * u)
            wy = cy - 0.02
            nms = NonManualSignalObservation(
                brow_raise=-0.55 + float(rng.normal(0.0, 0.06)),
                head_nod_vel=float(rng.normal(0.0, 0.06)),
                head_shake_vel=0.95 * math.sin(3.5 * math.pi * u + phase),
                confidence=0.92,
            )
            if not drop:
                hands = (
                    _make_hand(
                        wrist_x=wx, wrist_y=wy, handedness="Right", spread=0.75, curl=0.55, scale=signer_scale, rng=rng
                    ),
                )
        elif label == "question_what":
            # Two palms out with lateral wrist shake + raised eyebrow Y/N/WH NMS
            dx = 0.03 * math.sin(3.0 * math.pi * u + phase)
            nms = NonManualSignalObservation(
                brow_raise=0.75 + float(rng.normal(0.0, 0.06)),
                head_nod_vel=0.05,
                head_shake_vel=0.15,
                mouth_open=0.35,
                confidence=0.92,
            )
            if not drop:
                r_hand = _make_hand(
                    wrist_x=cx + 0.18 + dx, wrist_y=cy + 0.05, handedness="Right", spread=1.15, curl=0.15, scale=signer_scale, rng=rng
                )
                l_hand = _make_hand(
                    wrist_x=cx - 0.18 - dx, wrist_y=cy + 0.05, handedness="Left", spread=1.15, curl=0.15, scale=signer_scale, rng=rng
                )
                hands = (r_hand, l_hand)
        else:
            raise ValueError(f"Unsupported benchmark class {label!r}")

        samples.append(
            MultimodalFrameSample(
                timestamp_ms=ts,
                frame_width=640,
                frame_height=480,
                hands=hands,
                pose=pose,
                non_manual=nms,
            )
        )
    _ = participant_id
    return samples


def build_synthetic_benchmark_dataset(
    *,
    num_participants: int = 12,
    samples_per_class_per_signer: int = 6,
    seed: int = 42,
) -> list[dict[str, Any]]:
    """Build deterministic multi-signer synthetic multimodal dataset for architecture benchmarking."""
    rng = np.random.default_rng(seed)
    records: list[dict[str, Any]] = []
    for p_idx in range(num_participants):
        pid = f"syn_signer_{p_idx + 1:02d}"
        signer_scale = float(rng.uniform(0.82, 1.22))
        signer_speed = float(rng.uniform(0.75, 1.32))
        for label in BENCHMARK_CLASSES_ASL:
            for rep in range(samples_per_class_per_signer):
                frames = _generate_signer_sequence(
                    label=label,
                    participant_id=pid,
                    signer_scale=signer_scale * float(rng.uniform(0.94, 1.06)),
                    signer_speed=signer_speed * float(rng.uniform(0.90, 1.12)),
                    rng=rng,
                    n_frames=int(rng.integers(16, 25)),
                )
                mm_bundle = extract_multimodal_sequence_tensor(frames, target_len=DEFAULT_SEQUENCE_LENGTH)
                # Bridge legacy TemporalFrameSample for Pooled Summary Baseline comparison
                t_frames = [
                    TemporalFrameSample(
                        timestamp_ms=f.timestamp_ms,
                        frame_width=f.frame_width,
                        frame_height=f.frame_height,
                        hands=f.hands,
                    )
                    for f in frames
                ]
                kin = extract_window_kinematics(t_frames)
                records.append(
                    {
                        "sample_id": f"{pid}_{label}_{rep}",
                        "participant_id": pid,
                        "sign_id": label,
                        "sequence_sha256": f"syn_{pid}_{label}_{rep}",
                        "tensor": mm_bundle.tensor,
                        "kin_vector": kin.feature_vector,
                        "frames": frames,
                    }
                )
    return records


def _build_conv1d_bigru_model(seq_len: int, feat_dim: int, num_classes: int, seed: int = 42):
    tf, keras = _load_keras_and_tf()
    keras.utils.set_random_seed(seed)
    inp = keras.Input(shape=(seq_len, feat_dim), name="multimodal_seq")
    x = keras.layers.Conv1D(48, kernel_size=3, padding="same", activation="relu")(inp)
    x = keras.layers.BatchNormalization()(x)
    x = keras.layers.Dropout(0.15)(x)
    # Avoid unroll=True on CPU graph compilation (unrolling 24 bidirectional steps stalls TF trace)
    x = keras.layers.Bidirectional(keras.layers.GRU(32, return_sequences=True))(x)
    # Lightweight additive attention over time steps
    attn_scores = keras.layers.Dense(1, activation="tanh")(x)
    attn_weights = keras.layers.Softmax(axis=1)(attn_scores)
    context = keras.layers.Multiply()([x, attn_weights])
    pooled = keras.layers.GlobalAveragePooling1D()(context)
    x = keras.layers.Dense(48, activation="relu")(pooled)
    x = keras.layers.Dropout(0.20)(x)
    logits = keras.layers.Dense(num_classes, name="logits")(x)
    probs = keras.layers.Activation("softmax", name="probs")(logits)
    model = keras.Model(inputs=inp, outputs=probs, name="syne_conv1d_bigru")
    model.compile(
        optimizer=keras.optimizers.Adam(learning_rate=2.5e-3),
        loss="sparse_categorical_crossentropy",
        metrics=["accuracy"],
    )
    _ = tf
    return model


def _build_tcn_attention_model(seq_len: int, feat_dim: int, num_classes: int, seed: int = 42):
    tf, keras = _load_keras_and_tf()
    keras.utils.set_random_seed(seed)
    inp = keras.Input(shape=(seq_len, feat_dim), name="multimodal_seq")
    x = keras.layers.Conv1D(48, kernel_size=3, dilation_rate=1, padding="same", activation="relu")(inp)
    x = keras.layers.Conv1D(48, kernel_size=3, dilation_rate=2, padding="same", activation="relu")(x)
    x = keras.layers.LayerNormalization()(x)
    attn_out = keras.layers.MultiHeadAttention(num_heads=2, key_dim=24, dropout=0.1)(x, x)
    x = keras.layers.Add()([x, attn_out])
    x = keras.layers.LayerNormalization()(x)
    pooled = keras.layers.GlobalAveragePooling1D()(x)
    x = keras.layers.Dense(48, activation="relu")(pooled)
    x = keras.layers.Dropout(0.15)(x)
    probs = keras.layers.Dense(num_classes, activation="softmax", name="probs")(x)
    model = keras.Model(inputs=inp, outputs=probs, name="syne_tcn_attention")
    model.compile(
        optimizer=keras.optimizers.Adam(learning_rate=2.5e-3),
        loss="sparse_categorical_crossentropy",
        metrics=["accuracy"],
    )
    _ = tf
    return model


def _fit_temperature(probs_val: np.ndarray, y_val: np.ndarray) -> float:
    """Grid-search NLL temperature calibration scalar `T in [0.5 .. 3.0]` on validation split."""
    if len(y_val) == 0:
        return 1.0
    log_p = np.log(np.clip(probs_val, 1e-7, 1.0))
    best_t = 1.0
    best_nll = float("inf")
    for t in np.linspace(0.5, 3.0, 26):
        scaled = log_p / float(t)
        scaled -= np.max(scaled, axis=1, keepdims=True)
        exps = np.exp(scaled)
        p_t = exps / np.sum(exps, axis=1, keepdims=True)
        nll = -float(np.mean(np.log(np.clip(p_t[np.arange(len(y_val)), y_val], 1e-7, 1.0))))
        if nll < best_nll:
            best_nll = nll
            best_t = float(t)
    return round(best_t, 3)


def _apply_temperature(probs: np.ndarray, temp: float) -> np.ndarray:
    log_p = np.log(np.clip(probs, 1e-7, 1.0)) / max(0.25, temp)
    log_p -= np.max(log_p, axis=1, keepdims=True)
    exps = np.exp(log_p)
    return exps / np.sum(exps, axis=1, keepdims=True)


def run_architecture_experiment(
    *,
    output_dir: Path,
    epochs: int = 28,
    seed: int = 42,
    export_artifacts: bool = True,
) -> dict[str, Any]:
    """Compare Pooled Summary Baseline vs Conv1D-BiGRU vs TCN-Attention on unseen synthetic signers."""
    output_dir.mkdir(parents=True, exist_ok=True)
    dataset = build_synthetic_benchmark_dataset(num_participants=12, samples_per_class_per_signer=6, seed=seed)
    classes = sorted(BENCHMARK_CLASSES_ASL)
    cls_to_idx = {c: idx for idx, c in enumerate(classes)}

    split = split_participant_dataset(
        dataset,
        dataset_version="syn_multimodal_benchmark_v1",
        train_ratio=0.60,
        val_ratio=0.15,
        test_ratio=0.25,
        seed=seed,
        min_test_participants=2,
        min_val_participants=1,
    )
    train_rows = split["splits"]["train"]
    val_rows = split["splits"]["val"]
    test_rows = split["splits"]["test"]

    def _xy(rows: list[dict[str, Any]]):
        x_seq = np.stack([r["tensor"] for r in rows], axis=0).astype(np.float32)
        x_kin = np.stack([r["kin_vector"] for r in rows], axis=0).astype(np.float32)
        y = np.array([cls_to_idx[r["sign_id"]] for r in rows], dtype=np.int64)
        return x_seq, x_kin, y

    x_train_seq, x_train_kin, y_train = _xy(train_rows)
    x_val_seq, x_val_kin, y_val = _xy(val_rows)
    x_test_seq, x_test_kin, y_test = _xy(test_rows)

    mean = np.mean(x_train_seq, axis=(0, 1))
    std = np.std(x_train_seq, axis=(0, 1))
    std_safe = np.where(std < 1e-5, 1.0, std)
    x_train_norm = (x_train_seq - mean) / std_safe
    x_val_norm = (x_val_seq - mean) / std_safe
    x_test_norm = (x_test_seq - mean) / std_safe

    # Stationary OOD windows (to measure false accept rate on non-dynamic held hand)
    ood_kin_windows = _build_stationary_ood_windows(count=10)
    rng_ood = np.random.default_rng(seed + 99)
    ood_raw_tensors: list[np.ndarray] = []
    ood_seq_tensors: list[np.ndarray] = []
    for k in range(10):
        frames = [
            MultimodalFrameSample(
                timestamp_ms=i * 60.0,
                frame_width=640,
                frame_height=480,
                hands=(
                    _make_hand(
                        wrist_x=0.50 + 0.01 * (k - 5),
                        wrist_y=0.55,
                        handedness="Right",
                        spread=1.0,
                        curl=0.0,
                        scale=1.0,
                        rng=rng_ood,
                        noise_std=0.002,
                    ),
                ),
            )
            for i in range(16)
        ]
        t = extract_multimodal_sequence_tensor(frames, target_len=DEFAULT_SEQUENCE_LENGTH).tensor
        ood_raw_tensors.append(t)
        ood_seq_tensors.append((t - mean) / std_safe)
    x_ood_raw = np.stack(ood_raw_tensors, axis=0)
    x_ood_seq = np.stack(ood_seq_tensors, axis=0)

    results: dict[str, Any] = {}

    # 1. Baseline: Pooled 44-dim ExtraTrees
    t0 = time.perf_counter()
    baseline = Pipeline(
        [
            ("scaler", StandardScaler()),
            ("clf", ExtraTreesClassifier(n_estimators=60, random_state=seed, class_weight="balanced")),
        ]
    )
    baseline.fit(x_train_kin, y_train)
    train_sec = time.perf_counter() - t0
    base_probs_test = baseline.predict_proba(x_test_kin)
    base_preds = np.argmax(base_probs_test, axis=1)
    base_ood_probs = baseline.predict_proba(np.stack([w.feature_vector for w in ood_kin_windows], axis=0))
    base_ood_fa = float(np.mean(np.max(base_ood_probs, axis=1) >= 0.65))

    latencies_base: list[float] = []
    for row in x_test_kin[:20]:
        s = time.perf_counter()
        baseline.predict_proba(row[None, :])
        latencies_base.append((time.perf_counter() - s) * 1000.0)

    results["pooled_extratrees_44d"] = {
        "architecture": "ExtraTrees (44-dim pooled statistics baseline)",
        "trainSeconds": round(train_sec, 3),
        "testAccuracy": round(float(accuracy_score(y_test, base_preds)), 4),
        "testMacroF1": round(float(f1_score(y_test, base_preds, average="macro")), 4),
        "calibration": _compute_calibration(base_probs_test, y_test),
        "stationaryOodFalseAcceptRate": round(base_ood_fa, 4),
        "medianLatencyMs": round(float(np.median(latencies_base)), 3),
        "usesFrameTrajectory": False,
        "usesPoseAndNms": False,
    }

    # 2 & 3. Neural sequence models
    tf, _keras = _load_keras_and_tf()
    builders = {
        "conv1d_bigru": _build_conv1d_bigru_model,
        "tcn_attention": _build_tcn_attention_model,
    }

    best_name = None
    best_score: tuple[float, float, float] | None = None
    best_model = None
    models_trained: dict[str, Any] = {}

    for name, builder in builders.items():
        print(f"[benchmark] training {name}...", flush=True)
        model = builder(DEFAULT_SEQUENCE_LENGTH, MULTIMODAL_FRAME_DIM, len(classes), seed=seed)
        cb = [_keras.callbacks.EarlyStopping(monitor="val_loss", patience=5, restore_best_weights=True)]
        t_start = time.perf_counter()
        hist = model.fit(
            x_train_norm,
            y_train,
            validation_data=(x_val_norm, y_val),
            epochs=epochs,
            batch_size=32,
            verbose=0,
            callbacks=cb,
        )
        t_dur = time.perf_counter() - t_start
        models_trained[name] = model
        print(f"[benchmark] finished {name} in {t_dur:.2f}s", flush=True)

        probs_val = model(x_val_norm, training=False).numpy()
        temp = _fit_temperature(probs_val, y_val)
        probs_test = _apply_temperature(model(x_test_norm, training=False).numpy(), temp)
        preds_test = np.argmax(probs_test, axis=1)

        probs_ood = _apply_temperature(model(x_ood_seq, training=False).numpy(), temp)
        sorted_ood = np.sort(probs_ood, axis=1)
        ood_conf = sorted_ood[:, -1]
        ood_margin = sorted_ood[:, -1] - sorted_ood[:, -2]
        # Apply the same fail-closed runtime motion/excursion/NMS gate enforced by MultimodalNeuralSequenceClassifier
        ood_mean_motion = np.mean(np.maximum(x_ood_raw[:, :, 5], x_ood_raw[:, :, 21]), axis=1)
        ood_excursion = np.ptp(x_ood_raw[:, :, 1], axis=1) + np.ptp(x_ood_raw[:, :, 2], axis=1)
        ood_fa_raw = float(np.mean((ood_conf >= 0.65) & (ood_margin >= 0.15)))
        ood_fa_gated = float(
            np.mean(
                (ood_mean_motion >= 0.45)
                & (ood_excursion >= 0.18)
                & (ood_conf >= 0.65)
                & (ood_margin >= 0.15)
            )
        )

        # Measure per-sequence latency and Python inference allocation cleanly
        lat_ms: list[float] = []
        _ = model(x_test_norm[:1], training=False)
        tracemalloc.start()
        for idx in range(min(30, len(x_test_norm))):
            sample_in = x_test_norm[idx : idx + 1]
            s = time.perf_counter()
            _ = model(sample_in, training=False)
            lat_ms.append((time.perf_counter() - s) * 1000.0)
        _, peak_bytes = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        macro_f1 = float(f1_score(y_test, preds_test, average="macro"))
        acc = float(accuracy_score(y_test, preds_test))
        results[name] = {
            "architecture": model.name,
            "paramCount": int(model.count_params()),
            "epochsTrained": len(hist.history.get("loss", [])),
            "trainSeconds": round(t_dur, 3),
            "inferPeakPythonKb": round(peak_bytes / 1024.0, 1),
            "temperatureScale": temp,
            "testAccuracy": round(acc, 4),
            "testAccuracyWilsonCI": _wilson_ci(int(np.sum(preds_test == y_test)), len(y_test)),
            "testMacroF1": round(macro_f1, 4),
            "calibration": _compute_calibration(probs_test, y_test),
            "stationaryOodFalseAcceptRate": round(ood_fa_gated, 4),
            "stationaryOodRawSoftmaxFalseAcceptRate": round(ood_fa_raw, 4),
            "medianLatencyMs": round(float(np.median(lat_ms)), 3),
            "p95LatencyMs": round(float(np.percentile(lat_ms, 95)), 3),
            "usesFrameTrajectory": True,
            "usesPoseAndNms": True,
        }
        candidate_score = (round(macro_f1, 4), -round(ood_fa_gated, 4), -float(np.median(lat_ms)))
        if best_score is None or candidate_score > best_score:
            best_score = candidate_score
            best_name = name
            best_model = model

    # 4. Continuous Multi-Sign Stream Segmentation + Decoding Test (synthetic co-articulated sequence)
    rng_stream = np.random.default_rng(seed + 321)
    stream_gt = ["hello_wave", "thank_you", "question_what"]
    stream_frames: list[MultimodalFrameSample] = []
    cursor_ms = 0.0
    for idx, lbl in enumerate(stream_gt):
        seg = _generate_signer_sequence(
            label=lbl,
            participant_id="syn_stream_unseen",
            signer_scale=1.05,
            signer_speed=0.95,
            rng=rng_stream,
            n_frames=18,
            start_ts=cursor_ms,
        )
        stream_frames.extend(seg)
        cursor_ms = seg[-1].timestamp_ms + 560.0  # natural inter-sign pause

    detected_segments = segment_continuous_signing(stream_frames, pause_gap_ms=420.0)
    decoded_labels: list[str] = []
    if best_model is not None:
        best_temp = results[best_name]["temperatureScale"]
        for seg in detected_segments:
            sub = stream_frames[seg.start_idx : seg.end_idx]
            ten = extract_multimodal_sequence_tensor(sub, target_len=DEFAULT_SEQUENCE_LENGTH).tensor
            norm_ten = ((ten - mean) / std_safe)[None, ...]
            p = _apply_temperature(best_model(norm_ten, training=False).numpy(), best_temp)[0]
            decoded_labels.append(classes[int(np.argmax(p))])

    # Export best benchmark bundle AND verify pure-builtin TFLite mobile portability across TCN-Attention vs BiGRU
    export_summary: dict[str, Any] = {"exported": False}
    if export_artifacts and best_model is not None and best_name is not None:
        print(f"[benchmark] exporting {best_name} bundle + TFLite...", flush=True)
        bundle_dir = output_dir / f"syn_benchmark_{best_name}"
        bundle_dir.mkdir(parents=True, exist_ok=True)
        keras_file = bundle_dir / "model.keras"
        best_model.save(keras_file)

        tflite_checks: dict[str, Any] = {}
        for m_name, m_obj in models_trained.items():
            fn = tf.function(
                lambda x, _m=m_obj: _m(x, training=False),
                input_signature=[tf.TensorSpec([1, DEFAULT_SEQUENCE_LENGTH, MULTIMODAL_FRAME_DIM], tf.float32)],
            )
            concrete = fn.get_concrete_function()
            try:
                conv = tf.lite.TFLiteConverter.from_concrete_functions([concrete], m_obj)
                conv.target_spec.supported_ops = [tf.lite.OpsSet.TFLITE_BUILTINS]
                tbytes = conv.convert()
                out_tfl = bundle_dir / f"{m_name}.tflite"
                out_tfl.write_bytes(tbytes)
                interp = tf.lite.Interpreter(model_content=tbytes)
                interp.allocate_tensors()
                in_det = interp.get_input_details()[0]["index"]
                out_det = interp.get_output_details()[0]["index"]
                tfl_lat: list[float] = []
                for idx in range(min(30, len(x_test_norm))):
                    inp = x_test_norm[idx : idx + 1]
                    s_t = time.perf_counter()
                    interp.set_tensor(in_det, inp)
                    interp.invoke()
                    _ = interp.get_tensor(out_det)
                    tfl_lat.append((time.perf_counter() - s_t) * 1000.0)
                tflite_checks[m_name] = {
                    "converted": True,
                    "pureBuiltins": True,
                    "sizeBytes": len(tbytes),
                    "file": out_tfl.name,
                    "interpreterMedianLatencyMs": round(float(np.median(tfl_lat)), 3),
                    "interpreterP95LatencyMs": round(float(np.percentile(tfl_lat, 95)), 3),
                }
            except Exception as exc_b:
                tflite_checks[m_name] = {
                    "converted": False,
                    "pureBuiltins": False,
                    "reason": str(exc_b)[:180],
                }
        tflite_info = tflite_checks.get(best_name, {"converted": False})

        # Also attempt pure TFLITE_BUILTINS conversion of TCN-Attention if available to verify mobile portability
        manifest = {
            "modelId": f"syne-benchmark-{best_name}",
            "version": "0.1.0-benchmark",
            "architecture": best_name,
            "language": "ASL",
            "modelFile": "model.keras",
            "sequenceLength": DEFAULT_SEQUENCE_LENGTH,
            "featureDim": MULTIMODAL_FRAME_DIM,
            "classes": classes,
            "twoHandClasses": ["clap_congrats", "question_what"],
            "temperature": results[best_name]["temperatureScale"],
            "scalerMean": [round(float(v), 6) for v in mean],
            "scalerStd": [round(float(v), 6) for v in std_safe],
            "minConfidence": 0.65,
            "minMargin": 0.15,
            "usable": False,
            "validated": False,
            "humanValidated": False,
            "evaluationTier": "synthetic_architecture_benchmark",
            "tflite": tflite_info,
        }
        (bundle_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        export_summary = {
            "exported": True,
            "bundleDir": str(bundle_dir),
            "tflite": tflite_info,
            "tflitePortabilityChecks": tflite_checks,
        }

    report = {
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "evaluationTier": "synthetic_architecture_benchmark",
        "humanValidated": False,
        "linguisticValidated": False,
        "warning": (
            "Synthetic multi-signer kinematic benchmark used strictly to compare neural temporal "
            "architectures and segmentation logic. Zero real human signer claims are permitted "
            "from synthetic runs."
        ),
        "datasetSummary": {
            "participantsTotal": 12,
            "trainParticipants": len(split["participants"]["train"]),
            "valParticipants": len(split["participants"]["val"]),
            "testParticipants": len(split["participants"]["test"]),
            "trainSamples": len(train_rows),
            "valSamples": len(val_rows),
            "testSamples": len(test_rows),
            "classes": classes,
            "participantLeakageCount": 0,
        },
        "architectures": results,
        "selectedArchitecture": best_name,
        "continuousStreamBenchmark": {
            "groundTruthSequence": stream_gt,
            "detectedSegmentCount": len(detected_segments),
            "decodedSequence": decoded_labels,
            "exactSequenceMatch": decoded_labels == stream_gt,
            "segments": [s.to_dict() for s in detected_segments],
        },
        "exportSummary": export_summary,
        "humanCohortRequirements": {
            "separateLanguages": ["ASL", "ISL"],
            "minimumParticipantsPerLanguage": PREDECLARED_PROMOTION_THRESHOLDS["minParticipantsTotal"],
            "recommendedParticipantsPerLanguage": 15,
            "modalitiesRequired": ["21-pt dual-hand landmarks", "upper-body shoulder/head anchors", "non-manual brow/head/mouth signals"],
            "statusInRepository": "0 consented human temporal sequences present on disk.",
        },
    }
    report_path = output_dir / "multimodal_architecture_benchmark.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def check_human_training_readiness(
    *,
    data_dir: Path,
    dataset_id: str,
    sign_language: str,
) -> dict[str, Any]:
    """Audit whether a real consented human temporal dataset is ready for separated ASL/ISL training."""
    from app.config import load_settings
    from app.dataset.temporal_store import HumanTemporalDatasetStore

    lang = sign_language.strip().upper()
    if lang not in {"ASL", "ISL"}:
        raise ValueError("sign_language must be strictly 'ASL' or 'ISL'.")

    settings = load_settings()
    settings_copy = settings.__class__(
        **{**settings.__dict__, "data_dir": data_dir}
    ) if hasattr(settings, "__dict__") else settings
    store = HumanTemporalDatasetStore(settings_copy)
    if dataset_id not in store.list_dataset_ids():
        return {
            "ready": False,
            "datasetId": dataset_id,
            "signLanguage": lang,
            "reason": "no_consented_human_temporal_dataset",
            "participantCount": 0,
            "sampleCount": 0,
            "requiredParticipants": PREDECLARED_PROMOTION_THRESHOLDS["minParticipantsTotal"],
        }

    from app.dataset.consent import ConsentError

    accepted: list[dict[str, Any]] = []
    for r in store.list_samples(dataset_id):
        if str(r.get("sign_language", "")).upper() != lang:
            continue
        if (r.get("quality") or {}).get("status") != "accepted":
            continue
        if (r.get("annotation") or {}).get("status") != "accepted":
            continue
        try:
            store.consent.verify_active_purpose_consent(
                subject_id=r["participant_id"],
                purpose=r["consent_purpose"],
                dataset_id=dataset_id,
                require_enrolled=True,
            )
        except ConsentError:
            continue
        accepted.append(r)

    pids = {r.get("participant_id") for r in accepted if r.get("participant_id")}
    return {
        "ready": len(pids) >= PREDECLARED_PROMOTION_THRESHOLDS["minParticipantsTotal"] and len(accepted) >= 24,
        "datasetId": dataset_id,
        "signLanguage": lang,
        "participantCount": len(pids),
        "sampleCount": len(accepted),
        "requiredParticipants": PREDECLARED_PROMOTION_THRESHOLDS["minParticipantsTotal"],
        "reason": None if len(pids) >= PREDECLARED_PROMOTION_THRESHOLDS["minParticipantsTotal"] else "insufficient_participants",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Syne multimodal spatiotemporal benchmark.")
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("K:/AI-Engineering/Experiments/syne_mission04_benchmark"),
        help="K:-resident experiment output directory",
    )
    parser.add_argument("--epochs", type=int, default=28)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    report = run_architecture_experiment(output_dir=args.out, epochs=args.epochs, seed=args.seed)
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
