# Signary — 5–7 Minute Live Presentation & Demonstration Script

**Target Duration:** 5 minutes 30 seconds – 6 minutes 30 seconds  
**Environment Mode:** Android Emulator (`Signary_API35`, Airplane Mode enabled) + Windows Application (`[path verified once supplied]`)  
**Important Rule for Presenters:** Clearly identify Android verification as **Emulator Tested** with simulated camera feed; never present bundled photo checks or synthetic tests as real-world human signing accuracy.

---

## Pre-Presentation Checklist (2 Minutes Before Starting)

1. Confirm Android Emulator (`Signary_API35`) has Airplane Mode **ON** (`airplane_mode_on = 1`), `CAMERA` permission granted, and offline Android TTS voice ready (`System TTS ready`).
2. Keep bundled backup reference screenshots and the **Learn → Reference → Test Photo** card ready in case simulated camera frames cannot produce live multi-hand poses on stage.
3. Confirm the Windows Signary application launches cleanly `[launch path verified once .exe is supplied]`.

---

## Step-by-Step Script (11 Beats · ~6 Minutes Total)

| Beat | Time | Screen / Action | Spoken Script Summary | Expected App Response & Backup |
|---|---|---|---|---|
| **1. Intro & Objective** | `0:00–0:35` | Slide 01 / Android **Home** tab | *"Signary is an offline-first gesture recognition and sign-learning system built around communication dignity. Rather than guessing blindly in the cloud, Signary processes 21 hand landmarks locally and keeps the human in control before speaking anything."* | **Home** shows `OFFLINE-FIRST · UNIFIED RECOGNITION`, `Dual On-Device Engines: Ready`, `Camera Permission: GRANTED`, and Core 12 + MVP4 cards. |
| **2. Native Android Tour** | `0:35–1:00` | Scroll **Home**, point to 5-tab bar (`Home`, `Recognize`, `Learn`, `History`, `Settings`) | *"This Android app is built natively in Kotlin and Jetpack Compose—zero WebView wrappers and zero network permissions."* | Responsive paper/ink UI, 21-point hand previews visible cleanly; **Settings** later confirms standalone offline status. |
| **3. Single-Hand Gestures (12 Static)** | `1:00–1:45` | Tap **Recognize**, show **Mode Chips** (`Unified (1H + 2H)`, `Single-Hand (12)`) + live CameraX preview (or Web/Desktop webcam if physical hands are demonstrated live) | *"In Unified or Single-Hand mode, Signary classifies 12 stationary handshapes—such as Open Palm (`HELLO`), Thumbs Up (`YES`), OK Sign (`OK`), and Peace Sign (`PEACE`)—using scale- and rotation-invariant landmark geometry."* | CameraX stream renders `LIVE · N HAND(S)` with inference timing in `ms`. **Backup (on emulator without real hand input):** Explain simulated emulator camera shows `0 HAND(S)` honestly; switch to **Learn → Flashcards** glyphs or desktop webcam/API upload test to show active single-hand detection. |
| **4. Custom Two-Hand MVP (`G01`–`G04`)** | `1:45–2:30` | Switch chip to **Two-Hand MVP (4)** / show `G01`–`G04` geometry (`Clapping`, `Good Luck`, `Good`, `Triangle`) | *"When two hands enter frame in Unified or MVP mode, Signary evaluates custom prototype gestures: dynamic temporal Clapping (`G01`), crossed-index Good Luck (`G02`), dual Thumbs-Up Good (`G03`), and Triangle (`G04`). We explicitly note these four are custom prototype gestures, not claimed standardized ASL/ISL signs."* | Status pill switches to `TWO_HAND_MVP4`. **Backup:** Open **Learn → Reference** and tap **`Test Photo`** on `G02` (`Good Luck`), explicitly stating it is a **supplementary bundled static-image sanity check**, not a real-world camera accuracy benchmark. |
| **5. Honest Rejection** | `2:30–3:00` | Point to `IDLE` / `REJECTED` card on **Recognize** (empty emulator feed or an unsupported 2-finger pose on webcam) | *"Notice that right now on the emulator's virtual camera feed—or whenever someone makes an ambiguous shape—Signary refuses to guess. It explicitly reports `No hand detected` or `Unsupported static handshape` instead of fabricating output."* | Pipeline displays `NO_HAND` or `REJECTED` with clear reason code (`no_hand_detected` / `unsupported_or_low_confidence`), zero false TTS. |
| **6. Human Confirmation Gate** | `3:00–3:30` | Trigger a recognized pose -> stage **CONFIRMATION REQUIRED** card (show **Confirm & Speak**, **Reject**, **Retry**) | *"This confirmation gate is central to Signary's accessibility design: nothing speaks aloud or enters the transcript until the user taps Confirm. Reject logs a user rejection; Retry clears immediately without speaking."* | Orange-accented `ConfirmationGateCard` holds speech silent until `Confirm & Speak` is pressed. |
| **7. Transcript Composer & TTS** | `3:30–4:10` | Scroll **Recognize** to **Presenter & Speech** + **Transcript Composer** (`Michelle`/`Liam`, `Space`, `Undo`, `Copy`, `Speak All`) | *"Confirmed tokens append cleanly into the editable Transcript Composer (`MAX 400 chars`), where `L-Sign` inserts spaces hands-free. We can switch presenter voice profiles between Michelle and Liam, see live speech waveform activity, and tap Speak All offline."* | `SpeechWaveform` animates; Android TTS speaks confirmed phrase; switching `Michelle` (`1.04×` pitch) <-> `Liam` (`0.92×` pitch) updates active presenter metadata (honestly noting 3D `.glb` rendering runs on Web/Windows while native Android runs tuned voice + 21-pt glyphs). |
| **8. Flashcards, Quiz & Reference** | `4:10–4:50` | Tap **Learn** -> flip Card 1 -> **Quiz (12)** -> **Reference** | *"Beyond live recognition, Learn provides 12 interactive Flashcards with flip cues, a 12-question randomized Quiz with symbol + color feedback (`✓`/`✗`), and an expandable 19-Target Reference Index separating verified static signs from motion- or body-dependent targets."* | Flashcard flips cleanly to `HELLO`; Quiz tracks score across 4 choices; Reference filters all 5 capability statuses. |
| **9. Dataset Studio Privacy & Consent** | `4:50–5:20` | Open **Home → Dataset Studio** (or **Settings → Dataset Studio**) | *"To collect future validation data ethically, Dataset Studio enforces strict consent separation: camera access never implies data collection. Participant IDs reject emails/PII, lock train/val/test splits to prevent leakage, and save only 21-point JSONL landmarks locally—never photos or video."* | Shows green `Consent saved offline` banner, split lock chips, and per-participant **Withdraw & Erase** / **Purge All**. |
| **10. Zero-Network Proof** | `5:20–5:40` | Open Android quick settings badge (`Airplane` icon visible) -> tap **Settings** | *"Signary stays in Airplane Mode throughout this entire demo. The APK removes `INTERNET` and `ACCESS_NETWORK_STATE` permissions completely, proving all recognition, storage, learning, and TTS run offline on-device."* | Shows **Airplane icon** in top bar + `STANDALONE OFFLINE · NO SERVER REQUIRED` in **Settings** + persistent events in **History**. |
| **11. Windows App Brief Look** | `5:40–6:10` | Switch to Windows Signary window (`[verified once .exe supplied]`) | *"Finally, on Windows desktop, Signary delivers the unified browser/desktop Studio—including the full interactive 3D rigged WebGL presenters alongside local recognition."* | Windows app opens cleanly `[exact verified behavior appended after .exe check]`. |

---

## Backup Plan if Live Gesture Fails on Stage

1. **Do NOT retry repeatedly for >10 seconds.** State calmly: *"Under stage lighting/virtual-camera constraints, Signary is honestly rejecting uncertainty rather than guessing."*
2. Show **Learn → Reference → Test Photo** (e.g., `G02 Good Luck`), explicitly framing it as: *"A supplementary static-frame pipeline check verifying MediaPipe landmark extraction and rule evaluation on device."*
3. Continue directly to **Transcript Composer**, **Flashcards/Quiz**, and **Dataset Studio** so pacing stays inside 6 minutes.
