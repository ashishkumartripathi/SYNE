# Signary — Verification Gates & Empirical Benchmarking Strategy (Mission 00 · §13)

**Core Rule:** *Do NOT invent target accuracy percentages for human signers before establishing a baseline on real consented multi-participant recordings.* Where Signary already declares hard operational safety thresholds (e.g., `PREDECLARED_PROMOTION_THRESHOLDS` in [`train_temporal.py`](../../../backend/training/train_temporal.py)), those are explicitly cited as existing baselines alongside the methodology for validating new gates honestly.

---

## 1. Methodology for Establishing Empirical Baselines & Thresholds

Before setting release claims for any new static (`landmark_ml`), two-hand, or temporal model family:
1. **Collect Baseline Real Human Corpus First (`Cohort Size Protocol`):**
   - Enroll `>= 6` distinct consented signers (`recommended >= 12–15`) across varied lighting (`bright`, `dim`, `backlit`), backgrounds, handedness (`left`, `right`), camera heights, and speeds via `/dataset` consent ledger.
   - Partition deterministically via `split_participant_dataset()` (`train / val / test` disjoint by `participant_id`). Never inspect held-out `test` sets during hyperparameter/feature tuning!
2. **Establish Un-tuned Reference Floors:**
   - Measure deterministic `landmark_core` (`static`) precision, recall, F1 (with **95% Wilson confidence intervals**), per-participant minimum accuracy, and false-acceptance rate on non-sign stationary + random OOD frames across the real human `val` split.
3. **Pre-Declare Acceptance Gates Before Test Run:**
   - Lock acceptance floors (Macro-F1, minimum per-class F1, subgroup worst-participant floor, stationary & OOD FAR, Expected Calibration Error `ECE`, and p95 latency) in versioned metadata **prior** to running final held-out `test` evaluation (`no post-hoc threshold relaxation`).
4. **Cross-Runtime Numerical & End-to-End Parity Verification:**
   - Verify `.onnx` predictions executed on Python ORT, Web (`onnxruntime-web`), and Android (`onnxruntime-android`) match training teacher outputs within floating-point tolerance (`<= 1e-4` probability delta).

---

## 2. Measurable Verification Gates (`G1`–`G10`)

| Gate | Focus Area | Measurable Pass Criteria (`MUST ALL PASS`) | Required Automated / Empirical Evidence |
|---|---|---|---|
| **G1 · Baseline Integrity** | Code & data preservation prior to migration | Zero unintended mutations on `v1` endpoints; resolved `REC-01`/`ARC-06`/timestamp collision; SQLite/Alembic schema clean up/down; green unit suites | Full uncontended `backend` `pytest`, `frontend` `tsc` + `vitest` + `vite build`, zero broken migrations |
| **G2 · Contract Compatibility** | Shared `v2` envelope & `v1` backward compatibility | 100% of golden `(21, 3)` R/L/mirror vectors deserialize and validate identically across Pydantic v2 & TypeScript contract tests; `v1` tests unchanged | Cross-language JSON schema contract suite running identically in CI across Python & TS |
| **G3 · Online / Offline Parity** | `landmark_features`, `landmark_core` & `.onnx` equivalence | Feature extraction L2 difference `< 1e-5` between Python & TS across golden vectors; `.onnx` vs Python `sklearn`/teacher probability delta `< 1e-4`; 100% classification & rejection parity | Automated fixture parity suite + Playwright `context.setOffline(true)` offline prediction test |
| **G4 · Two-Hand Detection & Tracking** | Slot stability, missing-hand & inter-hand geometry | Tracking preserves R/L identity continuously during 2-hand motion & temporary single-frame dropouts (`0` false identity swaps on uncrossed test sequences); 1-hand zero-padding leaves single-hand precision unchanged vs `M1` | Dual-hand kinematic suite (`Pytest` + `Vitest`) + human dual-hand diagnostic benchmark report |
| **G5 · Temporal Recognition** | Human sequence accuracy, OOD & stationary safety | Enforces [`train_temporal.py#L51`](../../../backend/training/train_temporal.py) floors (`minParticipantsTotal >= 6` disjoint, `minTestMacroF1 >= 0.75`, `minClassF1 >= 0.70`, `OOD FAR <= 0.25`, `Stationary FAR <= 0.15`, `ECE <= 0.25`, `minParticipantAcc >= 0.55`, median classify latency `<= 100 ms` — **or higher if calibrated baseline demands**) | Held-out test manifest signed & archived + human corpus evaluation card published (`zero synthetic-only promotion!`) |
| **G6 · Personal Model Isolation** | Multi-tenant security, async workers & sandbox | `0` cross-user reads/writes/train triggers (`HTTP 403/404` on all cross-tenant attempts); API response time stays `< 150 ms` while worker trains; killing/timing-out runaway job preserves API health; personal models absent from `/catalog` | Security IDOR integration tests + worker crash/quota chaos test + Playwright Personal Studio test |
| **G7 · Model Publication Security** | Reviewer RBAC, `.onnx` checker & Ed25519 verification | Self-approval strictly blocked (`reviewer_id != submitter_id`); forged `.onnx` / `.pkl` / invalid opset rejected before review; client-supplied metric spoofing ignored; tampered artifact fails Ed25519 verification cleanly; `/revoke` drops public visibility immediately | Negative security test suite (forged sig, zip-slip, opset inject, self-approve, expired revocation check) |
| **G8 · Offline Functionality** | End-to-end airplane mode & reconnect sync correctness | App cold-starts with zero internet (`0` failed requests to CDNs, all WASM/task/GLBs local); camera -> local landmark -> offline ONNX inference -> Confirm -> local Speech succeeds cleanly; reconnect sync clears outbox & honors server consent withdrawals / model revocations monotonically | Playwright airplane-mode suite + offline delta/withdrawal conflict test suite |
| **G9 · Windows & Android Compatibility** | Physical OS permissions, native TTS, storage & lifecycle | **Windows (Tauri 2):** Installs cleanly via `.msi`/`.exe`; camera denial recovery works; local encryption & keyring pass; WinRT fallback speaks when Web Speech absent.<br>**Android (Capacitor):** Installs cleanly via signed `.aab`; CameraX permission & `never_ask_again` flow works; background/lock stops camera cleanly (`0` wakes/leaks); native `TextToSpeech` speaks; zero mid-range UI freeze or WebGL crash | Real physical Windows 10/11 & Android device test checklists executed and signed |
| **G10 · Final Release Readiness** | Legal, privacy, accessibility & external audit sign-off | `michelle.glb` Mixamo legal clearance or replacement verified; keyboard + screen reader (`NVDA` / `TalkBack`) pass all core flows (`ConfirmationCard`, `VocabularyShowcase`, `/app`); security headers (`CSP`, HSTS) verified; no `P0/P1` open bugs in risk register | Third-party license compliance audit, signed AT walkthrough log, external human evaluation summary & security penetration summary |
