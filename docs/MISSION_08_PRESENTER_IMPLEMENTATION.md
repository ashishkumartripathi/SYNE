# Mission 08 — Flagship Presenter Implementation

## 1. Dual-Presenter System ([`presenter.tsx`](file:///k:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/frontend/src/lib/presenter.tsx), [`PresenterSwitcher.tsx`](file:///k:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/frontend/src/components/PresenterSwitcher.tsx))

- **Michelle (`female`):** Active via `frontend/public/models/michelle.glb` (Mixamo rig, 67 nodes / 42 hand-finger bones, `0` facial morph targets).
- **Liam (`male`):** Probed at `/models/male_presenter.glb` (filtering non-binary HTML SPA fallback responses). Because no compatible adult-proportioned casual male Mixamo GLB exists in the repository or reachable sources, Liam displays an explicit asset-dependency notice with a one-click switch back to Michelle — never substituting Michelle's model or a stylized/armored placeholder.
- **Persistence:** `signary.presenter.v1` in `localStorage` keeps presenter choice synced across `/` and `/app`.

## 2. Expressive Vitality, Transitions & Studio Controls ([`HeroHumanModel.tsx`](file:///k:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/frontend/src/landing/HeroHumanModel.tsx), [`PresenterViewport.tsx`](file:///k:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/frontend/src/components/PresenterViewport.tsx))

- **Natural idle & weight:** Standing chest breathing, asymmetric hip/spine figure-8 weight distribution, micro head gaze motion, and pointer body parallax on a grounded tonal plinth disc with cast shadow.
- **Sign demonstration & smooth blending:** Supports validated static hand/finger poses (`signAnimations.ts`) with smoothstep rise/hold/return transitions; `THANK YOU` and `MY NAME IS` stay blocked from fake animation until human temporal verification.
- **Restrained speaking state:** Drives attentive conversational head nod, subtle chest lean, and welcoming left-arm beat while speaking (`speaking={true}`), with zero fabricated lip sync (`0` morph targets).
- **Accessible Studio Controls:** Added `Pause / Play`, `Replay`, and `0.5x` slow playback controls plus explicit non-color state indicators (`○ Idle · Attentive`, `▶ Signing · <SIGN>`, `❚❚ Paused`, `◉ Speaking · "<WORD>"`) inside `/app`.

## 3. Confirmation-Gated Speech & Accessibility ([`RecognitionApp.tsx`](file:///k:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/frontend/src/app/RecognitionApp.tsx), [`ConfirmationCard.tsx`](file:///k:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/frontend/src/app/ConfirmationCard.tsx), [`StatusChip.tsx`](file:///k:/All%20Project%20-%20One%20Place/SIGN%20LANGUAGE/Sign%20Language%20Gesture%20Recognition%20Prototype/frontend/src/components/StatusChip.tsx))

- High-confidence, margin-verified, and stability-gated signs queue into `pendingConfirm` without auto-speaking or auto-writing.
- Users control **`Confirm & speak`**, **`Reject`**, **`Retry`**, **`Replay last`**, Speech mute/unmute, Voice selector, Speed (`0.75×`, `1.0×`, `1.2×`), and direct textarea transcript editing.
- Status badges include shape icons (`✓`, `◐`, `!`, `○`), `:focus-visible` outlines are active globally, `prefers-reduced-motion` is honored, and an `aria-live="polite"` announcer communicates state transitions to screen readers.
