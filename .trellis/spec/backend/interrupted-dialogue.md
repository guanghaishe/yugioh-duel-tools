# Interrupted Dialogue and Pending Duel Recovery

## 1. Scope / Trigger

Ordinary passer dialogue interrupted by network Retry, map validation after a
failed duel, and startup of any GUI task on an old dialogue/auto-duel screen.

## 2. Signatures

```python
MapPageObservation(overlay="dialogue" | "duel_prompt", overlay_action=ScreenPoint(...) | None)
BaseDuel._ensure_map_page(target)
BaseDuel._resume_interrupted_duel(duel_loc)
PasserDuelV2._complete_passer_duel()
```

## 3. Contracts

- Detect the exact game-window frame, preserving desktop origin. Dialogue needs
  the lower name-bar pattern and its undimmed Next triangle below and to the
  right, at a common scale. Header-only detection waits without clicking.
- Only explicit auto-duel labels in the lower 25% identify `duel_prompt`.
  Ordinary `决斗` can match reward headings and is insufficient. Network Retry
  and gift overlays take priority over dialogue/options.
- A final auto-duel option takes priority over a remaining dialogue panel from
  the previous state; do not keep clicking dialogue after the final option opens.
- Map recovery allows 60 observed dialogue actions and only one pending-duel
  resume. Dialogue may return directly to a map; then no duel should start.
  When final options appear, finish that existing duel through the ordinary
  BaseDuel before/in/after lifecycle, skipping task-specific prepare/finish.
  Reobserve the map after settlement; input success is not map proof.
- Fifteen network clicks (`BaseDuel.NETWORK_RETRY_MAX_ATTEMPTS`) have an independent budget from three ordinary map
  attempts. The final successful retry must leave room to switch WORLD->HOME.
  After each successfully submitted Retry, reset only the ordinary `attempt`
  counter to zero before reobserving; retain `network_attempts` for the whole
  map check. Earlier unknown frames or navigation attempts must not make the
  first recovered map frame hit the exhausted-budget guard before navigation.
  Submission alone still does not prove reconnection or arrival at the target.
- `before_duel` processes Retry before counting missing dialogue, accepts an
  already-visible duel option when dialogue is absent, and resets the missing
  streak after valid dialogue. Failed clicks must not continue the phase.
- After the first click on a current-world passer, allow one repeat click if
  dialogue and duel options are still absent after network and appearance
  recovery. A fresh observation must confirm an unobstructed WORLD page, and
  a fresh passer scan must match the original location before repeating it.
- After clicking a final option, recheck dialogue as well as the duel label.
  A return to dialogue after Retry resumes preparation up to three times;
  it is not evidence that battle started. Ordinary dialogue is also bounded
  at 60 actions, preventing a permanently visible marker from looping forever.
- A new `duel()` clears stale duel coordinates. Failure must stop later
  lifecycle stages, including a misleading finish log.
  The legacy `finish()` resets success to True, so it must never run after a
  failed earlier stage; otherwise the caller loses the interruption signal.
- Both passer branches use `_complete_passer_duel`: a failed duel must recover
  its pending state and confirm WORLD before clearing the failure flag or
  proceeding. Failed recovery propagates before key scanning.
- `prepare_task` recovers old dialogue/options before resetting runtime and
  invoking any new GUI worker. All waits retain TaskControl cancellation.
- `BaseDuel._dismiss_appearance_popup()` recognizes both
  `SpecialEventConstants.goto_activity_img` and the fallback
  `goto_appearance_location_img`. Both are appearance-popup entry variants;
  neither authorizes entering the event during cleanup. Require a separately
  observed Close to the left, within 30 pixels vertically, click only Close,
  and reobserve after every click (at most three). Run this guard before each
  HOME/WORLD observation as well as ordinary dialogue/result handling.
  Capture errors, missing/misaligned Close, failed clicks and persistent
  popups retain `AppearancePopupError` and set `duel_success_flag = False`.

## 4. Validation / Error Matrix

### World selector recognition (2026-11-13, user-directed any-two rule)

- Any two DIFFERENT world IDs among the nine menu worlds confirm the selector;
  the first two rows have no special role. Search to the bottom of the frame,
  including nonadjacent and lower rows. Recognize all existing `world logos`
  01..09 and assign native/selected variants to their original world ID.
- Matches must share a UI scale, each score at least 0.82, and each have max
  brightness at least 180. Normalized logo centers must align within 14*scale
  pixels horizontally, with vertical separation at least 65*scale and no
  overlapping row patches. Two appearances/variants of one ID count once.
- Native 80x60 crops carry margins and use an x anchor 48 pixels from their
  left edge; small templates use their center. This normalizes template layout
  without requiring a fixed world pair. Keep up to eight distinct match peaks
  per model so a stronger background badge cannot hide a valid menu match.
- After higher-priority modal checks, check the selector even if the background
  HOME/WORLD HUD is readable. A selector observation has no mode or toggle.
- Real fixtures: original `map_world_selector.png`, `world_selector_gx_native.png`
  and `world_selector_second_selected_native.png`. Test five scales, desktop
  origins, all three with top two rows hidden, one remaining row, dimming, Retry
  precedence and visible background WORLD. Helper regressions cover all 36
  distinct-ID pairs and single/duplicate/misaligned/same-row/dimmed negatives.
- `_find_passer_in_world_selector` prints attempt progress before capture and
  observation summary plus elapsed seconds after capture. Keep the bounded
  four observations, cancellation and independent network retry budget.
- Root cause (E/D): a fixed first/second-row pair assumed stable selection
  backgrounds. The 2026-11-13 selected-second crop scored only 0.52162 against
  the unselected native template. User replaced that fixed-pair contract with
  any-two; adding more fixed pairs alone is insufficient. Tests must remove
  obsolete expectations that hiding a top row makes the whole menu unknown.

| Condition | Behavior |
| --- | --- |
| Retry -> dialogue -> final options -> battle/results -> WORLD | Finish old flow and verify map before continuing |
| Dialogue -> WORLD directly | Verify target map; do not start another duel |
| Header without Next | Wait without background input; bounded failure |
| Persistent dialogue or repeated final options after recovery | Stop with MapPageError |
| Failed input/capture | Stop before map/key/background actions |
| New task with an old failure flag and visible dialogue | Normalize old flow, reset runtime, start new worker |
| Unknown page | Bounded failure; do not infer an empty map or completed work |

## 5. Good / Base / Bad Cases

- Good: Retry returns to Kaito's dialogue; Next reaches auto-duel, the duel and
  settlement finish, WORLD is confirmed, and keys are scanned on HOME.
- Base: an ordinary conversation ends directly on WORLD with no duel.
- Bad: failed dialogue falls through to 'all worlds cleared' and then HOME
  detection on a character portrait while the original work remains unfinished.

## 6. Tests and Evidence

- `tests/fixtures/interrupted_dialogue_native.png` is the supplied 2026-10-21
  game-only failure crop. `dialogMark.png` scores 1.00000 at `(592, 845)`;
  its threshold does not need lowering.
- Next crop: `(814, 1066, 846, 1115)`. Resampling at 0.6/0.75 gives scores
  0.88302/0.89016: require the independent header >=0.90 and arrow >=0.85.
  Map HUD thresholds remain unchanged.
- Cover scaled/origin-aware pixels; header-only, triangle-only, misaligned and
  dimmed negatives; auto-label band scoping and ordinary-duel/reward rejection.
- Cover missing-streak reset, readiness without dialogue, retry-before-dialogue,
  retry -> long dialogue -> pending duel -> map -> HOME, failed passer recovery
  blocking keys, and a new GUI worker after the old runtime failure flag.
- Exhaust three unknown observations before each Retry, then verify both map
  directions after the first, third and fifteenth Retry. Interleaved unknown frames must
  never permit a sixteenth network click. Unknown or unchanged maps after Retry
  still exhaust their refreshed ordinary budget and raise MapPageError.
- State tests mock battle/settlement; disclose live-game operation separately.
- `tests/fixtures/appearance_destination_native.png` is the game-only crop
  from the 2026-10-28 HOME failure. The old activity template scores 0.52687,
  destination variant 1.00000, and Close 0.99628 at center `(282, 735)`.
  Keep the 0.90 matching threshold. Cover the actual pixels, a missing Close,
  and a destination popup appearing immediately after WORLD->HOME input.

## Bug Analysis: Appearance Popup Button Variant

- Root cause (C/E): the event-entry workflow already supported the destination
  button, but shared popup cleanup assumed only the activity button existed.
  The dimmed HUD correctly remained unknown; increasing map retries would
  leave the obstruction in place.
- Coverage gap (D): old cleanup tests modeled only the activity button.
- Prevention: reuse the existing destination template in shared cleanup,
  retain the aligned-Close gate, and regress the real screenshot plus the
  map-transition sequence. No map thresholds or retry budgets change.

## 7. Wrong vs Correct

Wrong: click Retry, assume a map, exhaust HOME detection and stop; or let a
failed duel fall through to the key phase.

Correct: identify the returned state, advance only its observed controls, finish
an existing duel when appropriate, and confirm the map before scanning.

## Bug Analysis: Incomplete Network Recovery

### 1. Root Cause Category

E: an implicit assumption that reconnect restores the map. B: duel failure did
not stop the caller's next phase. D: tests omitted the combined recovery flow.

### 2. Why the Previous Fix Was Incomplete

The prior fix correctly clicked Retry but tested returns only to HOME/WORLD.
This screenshot proves it can return to pending character dialogue instead.

### 3. Prevention Mechanisms

| Priority | Mechanism | Status |
| --- | --- | --- |
| P0 | Recognize and resume the actual post-retry state | Implemented |
| P0 | Gate passer progression on verified recovery | Implemented |
| P1 | Regress the combined flow and a fresh GUI launch | Added |

### 4. Systematic Expansion

All workers share startup normalization. The ordinary pending-duel lifecycle
prevents a newly selected feature's own preparation from running on old dialogue.

### 5. Knowledge Capture

The backend index and map-network contract reference this document.

## Opponent Deck Review Popup

- The post-duel `要查看对手的卡组吗？` modal can remain when event discovery
  returns early. Its dimmed stage bar still matches at 1.00; that is not a
  usable map. Recognize `overlay="deck_review"` before dialogue or map HUDs,
  retaining network Retry priority. Do not weaken map brightness checks.
- Match the specific question plus its full red Cancel at the same scale,
  below and left of the title. Only the aligned, undimmed Cancel authorizes
  input. Title-only, misplaced/missing Cancel and dimmed controls block
  background navigation without clicking Confirm or using Esc.
- `prepare_task` routes this overlay through `_ensure_map_page`. Cancel at most
  three times using the ordinary map budget; reobserve after each input.
  Failed input/capture or a persistent popup stops with `MapPageError` and
  clears `duel_success_flag`. A submitted Cancel alone never proves WORLD.
- Evidence: `tests/fixtures/deck_review_native.png` is the game-only crop of
  the 2026-11-01 attachment. Both question and Cancel score 1.00; Cancel center
  is `(289.5, 610.5)`. Regress native and 0.6/0.75/1.25/1.5 scales with desktop
  origin translation, missing features, inconsistent geometry, foreground
  priority, startup recovery, persistent overlays and failed operations.

## Rescue Matching Foreground Exception

For `config.duel_type == "rescue_duel"`, startup must inspect the specific
`正在寻找能够救援的决斗` panel before map/dialogue normalization. Its visible
character dialogue and duel options are background content. Wait cooperatively
until the panel clears, carry the pending request to the rescue worker, and
reobserve the continuation instead of completing it through map recovery.
Final-option and dialogue-delay boundaries repeat this check; a returned known
activity resumes its rescue control, while returned options are freshly located.
See [Rescue Rotation](./rescue-rotation.md) for foreground detection and the
transient request contract. Other task startup policies remain unchanged.

## Network Retry While Opening the World Selector

- `PasserDuelV2._find_passer_in_world_selector()` is a foreground transition
  boundary. A network dialog can appear after the preceding WORLD confirmation
  and menu-open input; that prior map proof does not authorize scanning through
  the new overlay. Process the observed full blue Retry control first.
- Limit Retry clicks to 15 for the selector operation, using the inherited
  `NETWORK_RETRY_MAX_ATTEMPTS` rather than the ordinary menu budget. After each successful
  Retry, refresh the ordinary menu-confirmation budget, wait cooperatively and
  capture again. Earlier unknown/loading observations cannot consume this fresh
  budget; retry counts must survive intervening unknown or WORLD observations.
- If reconnection restores the selector, scan it directly without toggling it
  closed. If it restores WORLD, locate the menu opener again from the current
  screen, reopen and confirm the actual selector before scanning candidates.
  Do not reuse the pre-disconnect opener or infer an empty menu from WORLD.
- Confirm WORLD before initially locating its menu opener. After scanning a
  positively observed empty selector, close it with `ClickUtils.press_key("esc")`
  and verify WORLD again; the caller's old opener may have moved during recovery.
  Failed Esc input must stop before the key phase.
- Without a preceding Retry, a menu-open input that leaves WORLD unchanged
  retains its bounded failure behavior. Retry followed by persistent unknown,
  missing actions/openers, failed input, capture errors or cancellation must
  stop before candidate/key scanning. Never click the red Restart.

After a **character click** in the selector, plain WORLD can mean the game
switched worlds without opening dialogue. Within the ordinary observation
budget, locate a passer on that map and retry at its current position. If none
is visible, locate the selector opener again. Confirm the reopened selector
before scanning its characters. A dialogue mark appearing during the scan
ends the pending character retry. Unknown pages only consume the wait budget.
If attempts end on confirmed WORLD or the selector without dialogue, exclude
the unresponsive position from that phase for the current sweep and search
again. Scan additional matches of the same template. Count only completed
duel flows. Network recovery failures and persistent unknown pages still stop
the selector flow.
- Pixel evidence: `tests/fixtures/network_retry_world_selector_native.png` is
  the game-only crop supplied on 2026-10-28. Existing full-button matching scores
  0.99999994 at center `(674, 621)`; keep image thresholds unchanged. Test native
  and 0.6/0.75/1.25/1.5 scaling with a nonzero desktop origin.

### Bug Analysis: Missed Menu Transition Boundary

1. Root cause (C/E): the menu confirmation loop assumed an earlier map check
   covered network failures throughout opening the selector.
2. Previous fixes covered map recovery and its retry budget, but not a new
   overlay appearing after menu-open input. Image matching already succeeds.
3. Prevention: recover the foreground state at this boundary and regress the
   whole operation, including reconnect-to-selector and reconnect-to-WORLD.
4. Expansion: retain existing map/key/startup guards and cancellation; avoid
   weakening map verification or adding blind background input.
5. Knowledge capture: this contract and the quality guideline explicitly cover
   selector opening as well as ordinary map confirmation.
