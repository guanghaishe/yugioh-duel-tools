# Quality Guidelines

> Code quality standards for backend development.

---

## Overview

<!--
Document your project's quality standards here.

Questions to answer:
- What patterns are forbidden?
- What linting rules do you enforce?
- What are your testing requirements?
- What code review standards apply?
-->

(To be filled by the team)

---

## Forbidden Patterns

<!-- Patterns that should never be used and why -->

(To be filled by the team)

---

## Required Patterns

<!-- Patterns that must always be used -->

(To be filled by the team)

---

### Visual Target Detection

- A partial-template match must not be converted into a click coordinate from
  geometry alone when visually similar non-target elements exist on the same
  screen.
- Prefer two aligned target-specific features for occluded targets. A single
  edge may be used only when an independent pixel-color check passes, known
  event targets are excluded, and the derived click point stays inside the
  expected target base.
- Click points derived from partial features must land inside a visible,
  target-specific region rather than on an occluding character or decoration.
- Candidate lists returned by image matching must be ranked explicitly using
  map semantics; never rely on library scan order. For the Duel Domination map,
  house fallbacks are tried from bottom to top so the nearby candidate is
  attempted before a visually identical distant house.
- When reachability cannot be inferred from the screenshot, click a candidate,
  detect the game's unreachable feedback, mark that location as handled, and
  continue through a bounded candidate list.
- Map state machines must attempt the primary progression target before optional
  event nodes, and every optional fallback must have bounded retries.

#### Duel Domination single-edge contract

```python
gold_ratio >= 0.20
distance_from_yellow_house > 80
click_x = edge_x + 38 if left_edge else edge_x - 38
click_y = edge_y + 8
```

- A gray base (gold ratio below `0.20`) is rejected.
- A derived target within `80` pixels of a yellow-house center is rejected as
  a house-base false positive.
- A click that produces the unreachable-area message marks that candidate as
  handled and advances to the next candidate; retry loops remain bounded.


### Lottery reward extraction after a network error

- For `reward_extract`, `BaseDuel.prepare_task()` leaves page validation to
  `RewardExtract.extractLotteryReward()`. The reward worker may start on a
  network dialog that reconnects directly to the lottery page.
- Check `MapPageDetector.detect_network_retry(frame, origin)` before reward
  controls from the same game-window capture. Only the full blue Retry
  template authorizes a Retry click. Share the 15-click network budget per
  round with the same limit used by `BaseDuel`. Allow fresh observations after
  each submitted Retry and retain the count across changes in the scene.
- Submit one draw from the freshly observed lottery-list anchor. After Retry,
  continue waiting for that draw's result. A visible result can be confirmed
  again after Retry. Count the round only after the result is gone and the
  lottery-list anchor returns. A returned list alone before result confirmation
  leaves the draw outcome unknown.
- Exhausted observations, exhausted Retry clicks and failed input raise into
  the GUI worker before it can log the round as finished or start another
  round. Use task-scoped waits and discard frames captured across a pause.
- An actionable lottery page with the grey one-draw button indicates
  insufficient coins. Require the blue list anchor and the greyscale
  one-draw label and price below and to its left in the same frame. The
  two-draw button can be unavailable while one draw is still affordable.
- `extractLotteryReward() -> bool` reports whether a round was completed.
  `insufficient_coins` reports whether the confirmed lottery page has run
  out of usable coins. If it appears after confirmation, count that last
  round and end the worker before starting another round. If it appears
  before submitting a draw, end normally with no completed round. An
  unconfirmed draw interrupted by Retry still needs its result.
- Regress the reported screenshot, Retry at startup and after draw and
  confirmation input, a restored list with an unknown draw outcome, the
  fifteenth Retry, failed input, and cancellation. Also cover the actual
  grey button, dimmed page, coloured one-draw panel, and final-round counting.

### Visual State Progression

- Duelist Road can show a large `完成区域` reward banner after a round has
  seemingly returned to Roulette Start, including during the next round's
  preparation. Detect this overlay before accepting the activity title, Start,
  or duel button. Click its observed banner location and capture again; a
  dimmed activity title may not match at all. Keep the recovery attempts
  bounded and never use a stale settlement coordinate to click through it.
- Advancing that banner can open the Duelist Road area list. Detect the list
  from its header and aligned bottom-left Back button, then click Back and
  reobserve the previous area's activity page before starting another round.
  A wide letterboxed game window can place the activity title near the left
  edge, so its title search must include the full header width.

- `BaseDuel.after_duel()` must drain late result controls after each story
  dialogue and before event detection, ready-page acceptance, or background
  cancel/close/back actions. Rescue results can include participants, chest
  rewards and activity points, with Next/OK controls; completion of the ordinary
  reward loop does not imply these overlays have finished. The user confirmed
  that the last Next can return directly to activity. Do not require a fixed
  page count or mandatory final OK.
- `_dismiss_post_duel_results()` prioritizes `CommonConstants.next_step_img`
  over `DuelUtils.get_hao_loc(raise_on_error=True)`, clicks the observed location,
  and rechecks after each action. Allow ten clicks and verify disappearance after
  the tenth. Detection errors, failed clicks, and exhaustion set
  `duel_success_flag = False` and raise before any underlying action.
- Recheck late results after the exit delay as well as before it. Regression
  coverage must include results after the final dialogue, during that delay,
  simultaneous background back/ready controls, persistent overlays, failed
  detection/clicks, and disappearance on the last allowed click.
- Rescue activity background controls can still match through participant/chest
  result layers. Gate those controls with same-frame result title/action checks
  and stable clean-page confirmation, including summon preflight. On the supplied
  2026-10-24 screenshot, Next scores 0.965326 while background summon scores
  0.984033; do not lower thresholds or infer permits are insufficient from the
  later failed click. Regress the real frame and asynchronous late arrival.
- Normalized correlation accepts a darkened background. Require same-frame
  `activity_clear` evidence from the existing aligned rescue heading (or legacy
  specific rescue owner), never the variable lower entry. Native clear owners
  retain roughly0.85 or more of the template's bright-pixel intensity while
  participant backgrounds retain about0.21; the current gate requires0.65 on
  pixels with template intensity at least170. Mask the result title/action in
  native regressions and prove that dimmed owner matches still cannot finish
  settlement, scroll, summon or rescue. Keep result-action progress for the whole
  battle, recheck after each input, and finish only on stable undimmed activity.
- Next/OK after summon-open is a recoverable result sequence. Complete it and
  reobserve the continuation; preserve submitted ordinary-permit and appeared
  actions so recovery cannot repeat spending. Reopen is bounded and only allowed
  before spending on a positively confirmed no-boss page.
- The green completed-rescue banner requires input before participants/Next
  appears (confirmed live2026-10-25). Regress this as a state that never advances
  from polling alone; clicking its specific cue must precede subsequent Next
  pages and all counters/summon input. Give the banner priority over background
  Next, retain the shared action budget, shifted origins and fresh pause guards.
- Exercise free summon directly from open to appeared (no Use) and the owned
  blue completed-raid banner, in addition to the rescue green banner. Actual
  smoke on2026-10-25 exposed both paths absent from earlier mocks. Native cues
  must be mutually exclusive; X10 combined tests include10owned blue banners
  and2rescue green banners, each requiring input before subsequent Next/count.
- Diagnosis on the supplied 2026-10-18 native screenshot: existing nextStep.png
  matches at 0.96563 (top-left 420, 1242); end-reward templates score 0.33823 and
  0.63251. The existing next template is valid; fix phase ordering rather than
  reducing its confidence threshold or weakening WORLD verification.

- Portal readiness and final duel options must be matched only within the
  lower button band of the exact game window, never the whole desktop.
  `duel 03.png` also matches the reward-page heading `决斗评价` at 0.90448;
  accepting that heading ends the first round early and sends the next round
  into preparation on the old reward page. Keep native-pixel coverage for
  this false positive and for a real ready-page button.
- Before passing a window-relative search band to `locateCenterOnScreen`,
  intersect its desktop coordinates with the primary screenshot bounds.
  A real portal window at `(-395, 170, 1944, 1144)` exposed negative NumPy
  indexing: the untrimmed band sliced to an empty image and raised
  `ValueError: needle dimension(s) exceed the haystack image or region dimensions`.
  Reject an empty intersection explicitly, preserve desktop click coordinates,
  and test a partially off-screen native frame on a full primary-screen canvas.
  Unexpected worker exceptions must be printed in the GUI log before stopping.
- A final auto-duel option must not count as return to the portal ready page,
  even when an ordinary duel label is visible simultaneously. Preparation
  handles final options before dialogue/background controls, has bounded
  retries, and re-observes its click target on every attempt.

- When templates from adjacent UI states can remain visible at the same time,
  actions that advance to the later state must be checked before controls from
  the earlier state if the handler returns after one action.
- A negative visual gate must distinguish a confirmed absent template from an
  unavailable screenshot or failed detector.  Detection failure is unknown,
  not proof that an overlay or destructive confirmation has disappeared.
- Text that authorizes a destructive workflow must be matched inside its
  owning UI region.  A duplicate label in a menu or background layer is not a
  valid substitute for the required summary/status text.
- State-action regression tests must cover simultaneous template matches and
  assert that only the forward-progress action is clicked.

### Map gift confirmation before key scanning

- A key pickup's received-item dialog is a normal map overlay. Classify it as
  `gift_received` before accepting HOME/WORLD or treating a dimmed HUD as unknown.
  Require the `领取礼物 / 已领取物品` header and the full blue `好` button below
  that same header at a common scale before returning `overlay_action`.
- Event milestone rewards use the alternative `收取奖励` title bar in
  `map_mode/event_reward.png`. Reuse `gift_received` recovery with the existing
  full blue OK template, searched within that title's horizontal span and
  at most 400 scaled pixels below it. The variable milestone row is excluded
  from the title template. Require the button's maximum brightness >=180 so
  a dimmed control beneath another modal cannot authorize input.
- `tests/fixtures/event_reward_native.png` is the game-only crop from the
  2026-10-30 screenshot. The old gift header scores 0.81657 and fails the
  unchanged 0.90 threshold; the existing full OK scores 0.97606 at `(365, 686)`.
  Cover five scales, desktop offsets, missing/misplaced controls and WORLD
  reobservation after repeated confirmation inputs.
- A gift discarded at the inventory limit can show `领取礼物 / 领取物品失败`.
  Use `map_mode/gift_claim_failed.png` for the stable header and the same
  400-pixel scaled button depth as event rewards. The fixture
  `tests/fixtures/gift_claim_failed_native.png` covers the notice and its OK.
- An identified gift header without a usable button permits a nearby scale
  check one HUD search step (0.025) on either side. Require both the header
  and the full, undimmed OK at the same refined scale. If pairing still fails,
  return `gift_received` without an action and let map recovery wait.
- Do not lower the map brightness/confidence gates to accept the HUD beneath
  a reward. Header-only detection must wait without clicking a background control.
- `BaseDuel._ensure_map_page()` confirms only the observed gift button, then
  captures again. Three unsuccessful confirmations stop the task. Startup must
  also recover an already-open gift before resuming WORLD.
- `PasserDuelV2.run()` must check key/confirmation input failures, propagate
  screenshot failures, wait between confirmation polls, and verify HOME after
  confirmation before counting the pickup or scanning/turning the map again.
- Regression coverage includes native/remote/scaled reward frames, coordinate
  origins, title-only/button-only false positives, repeated confirmation inputs,
  persistent dialogs, failed input/capture, and a complete key phase that resumes
  after the first confirmation input leaves the dialog visible.
- Evidence from the 2026-10-19 failure frame: the ordinary `hao logos/01.png`
  matches at 1.00000 while the dimmed map remains unknown with stage score 1.00.
  The dedicated full gift button also identifies the remote screenshot at its
  proper scale; the legacy unscaled text matcher scores only 0.40278 there.

### Network retry during map confirmation

- `detect_map_page()` classifies the full blue network Retry button as
  `network_retry` before any HOME/WORLD acceptance. Match within the captured
  game window at supported scales and preserve the desktop origin in
  `overlay_action`. The existing text-only retry template is insufficient for
  this gate; a label alone or the adjacent red Restart must never authorize input.
- `BaseDuel._ensure_map_page()` clicks only the observed Retry action, waits
  three cooperative seconds, and captures again. A successful click is not
  proof of reconnection or HOME/WORLD. Keep a separate 15-click retry bound
  (`BaseDuel.NETWORK_RETRY_MAX_ATTEMPTS`), independent of map/menu attempts;
  persistent overlays, failed clicks and capture errors stop through MapPageError.
- Startup also recovers an already-open network dialog through the same map
  gate. Key-phase entry, key scanning and post-reward map checks all use this
  gate, so none may bypass it on the assumption that the map is already open.
- Cover native/scaled failure pixels with origin offsets, Retry-only targeting,
  text-only and Restart-only rejection, overlay priority, retry-then-map-switch,
  startup recovery, persistence, failed input/capture, and resumed HOME key scans.
- Evidence: supplied 2026-10-21 failure frame matches the legacy Retry text at
  0.97061 (top-left 610, 618), while its black map background cannot identify
  HOME/WORLD. Use the full blue button crop `(535, 603, 786, 683)` as the dedicated
  map-overlay template; do not lower the map confidence threshold.
- Reconnection can restore a pending conversation. Recover the observed dialogue
  and final auto-duel option before map navigation; see
  [Interrupted Dialogue](./interrupted-dialogue.md). Network clicks and dialogue
  progress must not exhaust the ordinary map-switch budget.
- Opening the world selector is another Retry boundary: the network dialog may
  arrive after WORLD was confirmed. Handle it before scanning menu candidates,
  and confirm the restored selector or freshly reopen it from verified WORLD.
  Keep the shared 15-click network budget and bounded post-retry menu confirmation;
  see the selector contract in [Interrupted Dialogue](./interrupted-dialogue.md).

## Testing Requirements

### Rescue event: one lower-entry probe without lower-button recognition

1. **Scope / trigger:** Rescue activity pages, including those reached through
   `SpecialEventDuel`, prefer the additional entry below ordinary `决斗`.
   The user approved one relative-position probe on 2026-10-19 and explicitly
   prohibited recognizing that lower entry by template, OCR, or pixel/color
   state. Other activities retain their normal selection behavior.
2. **Signature:** `util.RescueDuelEntry.select_rescue_entry(duel, *, required=False, summon_if_absent=True)
   -> bool` selects the rescue entry, returning false only when an optional
   call confirms it is not on the owning rescue page. Errors mark
   `runtime_context.duel_success_flag = False` and raise.
3. **Contract:** Observe existing upper `RescueDuelConstants.duel_img` and a
   rescue page owner in one game-window frame with aligned geometry. The legacy
   owner is `rescue_duel_img`; a clipped rescue section may instead be confirmed
   by its aligned section heading and rescue-specific explanatory text.
   The upper search excludes the additional entry. Probe once at the observed
   upper center plus `(0, 90)` native pixels; never inspect the additional
   entry's name, image, brightness, or availability. This geometry is supported
   by the supplied native-scale screenshot, not an arbitrary scalable layout.
4. **Validation / error matrix:** A positive dialogue/ready state with the
   owning page gone confirms progress. A confirmed original page after bounded
   observation allows one freshly located ordinary-entry fallback. Missing
   anchors alone, capture/detection failures, failed clicks, unexpected page
   states, or exhausted transition checks stop the task. Pause crossing an
   observation/input guard requires re-observation; an already submitted lower
   click must never be repeated because of that pause.
5. **Cases:** Good: lower probe opens dialogue and ordinary entry is untouched.
   Base: lower probe has no effect, original page is confirmed, ordinary entry
   opens dialogue. Bad: both page and progress controls vanish; do not infer
   success or click an old fallback coordinate.
6. **Tests required:** Cover priority, bounded fallback, unknown states, failed
   capture/detection/input, non-rescue behavior, supplied screenshot geometry,
   and re-observation after pause. Cover RescueDuel's preparation/work/clear-copy
   entry paths and SpecialEventDuel delegation. SpecialEventDuel must recheck
   rescue before generic duel-label clicks after dialogue, and must observe once
   after its final allowed event-entry click before declaring exhaustion; the
   final observation must not issue another generic entry click. Disclose
   mock/offline versus live-game verification separately.
7. **Wrong / correct:** Wrong: match the additional entry's changing text, sample
   its yellow border, repeatedly click the same offset, or treat absent upper
   text as success. Correct: confirm page ownership, probe once, observe
   positive progression, and only then continue normal duel preparation.

Evidence: task `10-19-rescue-secondary-duel/research/screenshot-evidence.md`.

The dedicated GUI rotation scheduler opts out of implicit summon and selects
the assistance phase explicitly. Its infinite matching wait is authorized by
the user and remains cancellable; see [Rescue Rotation](./rescue-rotation.md).
This does not relax the bounded own-entry probe or unknown-input safety rules.

#### Rescue section visible while its owner button is clipped

- Do not assume the `救援决斗` owner button remains visible when the ordinary
  entry is visible. Additional activity rows can push it below the viewport.
- Accept an alternative owner only from the aligned rescue-section heading
  and its specific explanatory text in the same frame. A heading alone, text
  alone, generic `决斗`, or inconsistent geometry must not authorize input.
- Anchor the ordinary-entry search to the detected layout, excluding the
  additional entry's shared `决斗` suffix. Do not reuse the legacy owner's
  vertical offset for the section heading or derive native scale from the
  window width (which includes side panels).
- For the native section heading at `(x, y)`, require its description inside
  `(x + 320, y - 4, x + 590, y + 42)` and search ordinary `duel_img` only inside
  `(x + 180, y - 320, x + 380, y - 230)`, clipped to the capture bounds. These
  offsets describe this measured native layout; keep origin translation when
  returning a screen point. Confirmed section ownership with no upper match
  still returns `Observation(owner=True, upper=None)` and blocks input.
- Check the support-item overlay before permitting underlying page actions.
  A missing upper entry on a confirmed page remains an error, not progress.
- Native screenshot regressions must cover the clipped-button layout with
  nonzero capture origin, isolated owner features, mismatched alignment,
  absent ordinary entry with the lower suffix still visible, and the existing
  legacy/overlay fixtures. Keep the 0.9 template confidence and existing once
  only lower probe; never weaken ownership to avoid `RescueEntryError`.
- Evidence: 2026-10-22 native attachment ordinary label score 0.98577 at
  (427, 677), while the legacy owner scores only 0.58000. See task research
  `2026-10-22-owner-analysis.md` and `visible-rescue-section.md`.

#### Rescue support-item overlay after the lower probe

- The lower probe may open `支持物品 / 决斗盘` instead of dialogue. This is a
  separate overlay state and takes priority over the dimmed rescue owner,
  ordinary entry, dialogue, or ready controls beneath it.
- Recognize the specific overlay and its aligned Close control in the same
  frame. A generic Close match alone must not authorize recovery; a partial
  overlay with no confirmed Close must block background input.
- Scope recovery to an owning rescue page confirmed in this invocation, or
  the rescue owner visible in the same frame as an initially-open overlay.
  The shared support-item title alone must not activate rescue recovery for
  another activity. After confirmed rescue ownership, an overlay that obscures
  that owner remains blocking and may use the established rescue context.
- Without authorization to spend the item, close this overlay once, observe
  again until the original rescue page or positive progression is confirmed,
  and then allow the ordinary fallback. Never repeat the lower probe, click
  Use, or fall back while the overlay is still visible or the state is unknown.
- Apply the same recovery to an already-open overlay. Re-observe the Close
  target if a pause crosses detection; propagate cancellation. Persistent
  overlays, failed input/capture, and a reopened overlay after ordinary fallback
  must stop within bounded checks.
- Regression coverage includes the supplied native failure frame, title-only,
  Close-only and inconsistent geometry, overlay priority, close-then-fallback,
  initially-open recovery, persistent/unknown states, and pause/stop handling.

#### Rescue page without an active owned boss

- A rescue-owned page with no ordinary entry can be a normal summon page.
  Require its existing `appear_immediately_img` in the same frame before
  classifying that summon-ready state. The dedicated GUI also accepts the
  positively identified unmet-summon-condition page described in
  [Rescue Rotation](./rescue-rotation.md), then continuously assists. Missing
  `upper` alone must still stop with an error; neither state follows merely
  from the absence of controls.
- The shared entry selector must handle this state before rejecting a missing
  ordinary entry, including optional calls from `SpecialEventDuel`. Summon the
  boss, confirm the appearance, then re-observe and apply the existing one-probe
  entry policy. An already-active boss never triggers another summon.
- A summon opens a two-item support popup: high-level item above, ordinary permits
  below. Permit use requires established summon context, the support header,
  and an aligned lower-row `use_img` in the same frame. The default event
  selector never uses the top high-level row or a generic Use elsewhere. The dedicated
  GUI rotation additionally allows high-level summoning when ordinary permits are disabled,
  under the user-authorized availability contract in
  [Rescue Rotation](./rescue-rotation.md). This differs from the one-item duel-disk
  popup, whose opt-in policy is specified in [Optional Duel Disk](./rescue-duel-disk.md).
- The two-row popup is taller than the duel-disk popup; give it separately
  measured header/Close geometry. A Close offset by itself must not authorize
  a permit click. Header-only and misaligned/absent lower-row controls block
  further input.
- Summon, permit use and appearance confirmation each submit at most one
  freshly observed input, with bounded state checks. The summon-open input has
  a bounded exception: before any Use,3 consecutive clear unchanged summon-page
  observations allow a fresh entry retry, at most3 opens total including result
  recovery. Input submission alone does not prove a page transition. Use and
  appearance confirmation retain their one-input limits. Fail before battle on
  unknown/capture/input failures, persistent overlays, or absent appearance
  confirmation. Preserve TaskControl pause-generation and cancellation rules.
- Regress the complete no-boss -> permit popup -> appearance -> owned entry
  flow, required and optional callers, active-boss no-summon behavior, false
  missing-entry states, failed operations and pause/stop boundaries. Native
  templates in constructed frames and logical Computer Use screenshots are
  different evidence sources; do not enlarge logical captures and label them
  native fixtures. Disclose manual versus automated live verification.
- For the dedicated GUI, require positive button-state evidence beyond the
  correlated Use label: blue enables input, explicitly gray disables it,
  unknown blocks any exhaustion decision. Both disabled inputs authorize only
  a fresh Close and stable clean no-boss confirmation before continuous rescue.
  Never infer exhaustion from missing appearance after an already submitted
  Use, and never repeat resource input to dismiss late settlement overlays.
- Evidence: task research `no-active-boss.md`. The 2026-10-23 manual flow used
  100 permits (6635 -> 6535), summoned a level-1000 boss, and restored both
  ordinary and additional entry controls.

<!-- What level of testing is expected -->

(To be filled by the team)

---

- Template-targeting fixes require regression tests for the valid match, a
  single-feature false positive, inconsistent feature geometry, and action
  priority in the surrounding state flow.
- Single-edge fallbacks require regression tests proving that a gray base fails
  the color gate, a gold character base passes it, and a yellow house base is
  excluded from character-node targeting.
- Candidate-ordering tests must provide matches in an unfavorable scan order
  and assert the semantic order used for clicking.
- Overlay-exit tests must cover the overlay remaining visible and the detector
  returning an unknown result; neither case may advance to the underlying UI.
- Region-scoped text gates must assert the detector receives the required
  relative region rather than searching the whole window.
- When a real failure screenshot is available, record the observed match scores
  and coordinates during diagnosis so thresholds and geometry come from
  evidence rather than guessed offsets.

## Code Review Checklist

<!-- What reviewers should check -->

(To be filled by the team)

## Special event discovery during passer cleanup

- In both passer loops, `PasserDuelV2._handle_special_event()` refreshes `runtime_context.special_event_file_name` from `EventUtils.get_activity_file_name()` after dismissing appearance popups with known close controls. Dispatch the visible event before requiring WORLD. The `决斗者出现` notice dims the HUD and can leave map detection unknown until the event entry is advanced. Confirm WORLD after event handling, before searching for passers or the world selector opener.
- Refresh on each loop iteration because an event can appear after a duel or a world change. A missing current match clears a stale filename. Run the event scan only when event handling is enabled.
- Event templates in `img/guojifu/event/event logos/` must retain the `event` prefix for dispatcher compatibility. `event_06.png` covers the gold EVENT badge; its center plus the existing 20-pixel vertical click offset remains within the character entry.
- Validate real pixels in both BGR and grayscale: the old templates miss the reported gold badge in BGR (best score 0.688), while an old template can match in grayscale. Do not infer the production matching mode from a color-only diagnostic. Keep the 0.9 threshold.
- `tests/test_event_vision.py` uses `event_gold_native.png`, cropped to exclude the assistant window. Removing only the character badge must leave no event match despite the cyan activity banner and news text. `tests/test_passer_map_phases.py` covers dispatch before WORLD confirmation at startup, after a passer duel, and before opening the world selector.

## Duelist Road area rotation

- When automatic area switching is enabled, read the in-game current lap label once Roulette Start or the pending duel button is visible. `read_current_lap(area)` returns the displayed lap number, or `None` for an unreadable or conflicting label. See [Duelist Road Area Unlock](./duelist-road-area-unlock.md) for the configured threshold. The check uses the Simplified Chinese recognition language in Windows OCR.
- The area menu orders adjacent areas from bottom to top. Match the current area's badge, including its number, before selecting the adjacent unlocked badge above it. Confirm the selected badge and a ready roulette or pending duel on the destination page before starting another duel.
- A first visit can show a chapter title card before the dialogue skip controls appear. Confirm both title card corners and advance the card during the bounded area transition. Restore the current area when no unlocked successor is available and check again on a later lap.
- Refine the area menu scale around the HUD estimate. A one-pixel capture offset in the native Area 1 → Area 2 replay dropped the old edge correlation from 0.929 to 0.792. Confirm the adjacent badge edge and aligned area text together. An unrecognized card requires another observation. Click Back only after matching the expected row's lock or observing the current card remain at the top after an upward scroll. Stop after bounded checks if the menu is still inconclusive.
