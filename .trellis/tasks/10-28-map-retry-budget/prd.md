# Network Retry Map Budget Recovery

## Follow-up: Any Two Worlds (2026-11-13)

- User explicitly replaces the fixed top-two requirement: any two DIFFERENT
  world IDs among the nine menu worlds confirm the open selector.
- Support nonadjacent rows and lower rows; no dependency on the first/second
  logo or which world is selected. Multiple appearances of one ID count once.
- Keep confidence/brightness checks and require distinct vertically separated
  matches in one menu column. Higher-priority overlays still block the menu.
- Regress current selected-second screenshot, both previous selector fixtures,
  missing top two rows, arbitrary world pairs, duplicate/single/misaligned and
  dimmed controls, and ordinary HOME/WORLD negatives.
- Print bounded menu-check progress, observation summary and elapsed time so
  a slow recognition loop is distinguishable from a frozen worker.

### Final validation (2026-11-13)

- All163 tests pass: full real-pixel vision41 (809.009 seconds, no skips),
  arbitrary-pair helper2 (all36 pairs plus negatives), existing behavior120.
- Full vision covers the new selected-second screenshot at five scales,
  all3 real menu fixtures with top2 rows removed, single-row rejection,
  background WORLD precedence, Retry precedence and original map negatives.
- Four changed Python files parse and have no trailing whitespace. Ruff/mypy
  unavailable. No live game input, actual notification, assistant restart,
  executable rebuild or commit performed. Existing working changes preserved.

### Any-two implementation and review

- Loader exposes all nine world IDs; native first/second/selected-second assets
  remain alternatives of IDs1/2. No hardcoded pair is required to succeed.
- Search extends to the bottom, normalizes logo anchors, and suppresses nearby
  duplicate peaks while retaining up to eight occurrences per model. Accept
  distinct IDs at a common scale and in aligned, nonoverlapping rows.
- Parent helper suite passes all36 distinct pairs plus single/duplicate,
  misaligned, same-row and dimmed negatives. 120 existing behavior tests pass.
- Independent review found no actionable defects and separately rejected18
  single/duplicate-ID scenes plus4 plain HOME/WORLD fixtures.
- Both start/progress and final observation+elapsed logs now bracket each menu
  check. Four observation and independent network budgets remain unchanged.

## Previous Follow-up: Visible GX World Selector (2026-11-12)

- Recognize the user's already-open GX selector without lowering the 0.82
  threshold or removing the two aligned, undimmed logo requirement.
- Support the current native logo pair alongside the legacy pair, including
  surrounding stable pixels for consistent full-frame scaling.
- A confirmed selector must override visible background HOME/WORLD HUD evidence,
  while network, reward and dialogue overlay precedence remains unchanged.
- Regress the supplied game-only screenshot at five scales and nonzero origin;
  reject missing/misaligned/dimmed logos and verify the caller continues only
  after a confirmed selector. Retain bounded retries and input-failure stops.
- Before fix: native and three scaled screenshot cases fail; a selector with
  visible WORLD HUD is incorrectly returned as a plain WORLD map.

### Validation (2026-11-12)

- Before fix, native and 0.6/0.75/1.5 current screenshot cases fail, as does
  the visible WORLD-HUD case. Old second-row score is 0.80466 (<0.82).
- Final screenshot detects world_selector with score 1.00. Native aligned
  80x60 crops avoid separate-resize sampling drift at 0.6 without relaxing
  confidence, brightness or alignment. Legacy pairs remain separate.
- 160 tests pass with outer `.venv/Scripts/python.exe` from package cwd:
  complete real-pixel vision 40 (226.639s), selector retry 13, passer phases
  18, map 36, dialogue 20, passer alerts 21, task control 12. No skips.
- Independent review found no actionable defects; five-scale helper probes
  pass and four plain HOME/WORLD fixtures reject selector classification.
- Both changed Python files parse and have no trailing whitespace. Ruff/mypy
  unavailable. No live input, notification, assistant restart or executable
  rebuild performed. Existing user changes preserved and left uncommitted.

## Goal

After a network Retry interrupts HOME/WORLD confirmation, permit fresh map
confirmation and navigation even if earlier observations exhausted the ordinary
map attempt budget.

## Requirements

- A successfully submitted Retry restores the ordinary map attempt budget.
- Keep an independent limit of 15 network Retry clicks per map check and
  world-selector operation (updated at the user's request on 2026-10-30).
- Accept success only after observing the requested map without an overlay.
- Unknown pages, unchanged maps, failed input and capture errors still stop
  through the existing bounded MapPageError path.
- Preserve existing user changes, image thresholds and task cancellation.

## Acceptance Criteria

- [x] Three unknown observations followed by Retry, WORLD, HOME succeed with
  exactly one Retry click followed by one map toggle.
- [x] The fifteenth allowed Retry still leaves a fresh map navigation budget.
- [x] Interleaved unknown observations never reset the 15-click network limit.
- [x] Retry followed by a persistently unknown map stops without background input.
- [x] Existing map, dialogue recovery and passer phase tests pass.

## Scope

Small fix in BaseDuel._ensure_map_page, regression tests in test_map_page.py,
and clarification of the interrupted-dialogue recovery contract.

## Follow-up: Network Failure While Opening the World Selector

The 2026-10-28 screenshot shows a network Retry dialog and the terminal log
`未能确认世界选择菜单已打开`. Recovery must also cover this menu-opening boundary.

- Handle the recognized network Retry before attempting any menu candidate scan.
- Reobserve after Retry: accept an already-open selector, or reopen it only from
  a freshly confirmed WORLD page using a freshly located menu control.
- Keep network retries bounded at 15 for this selector operation; earlier
  unknown/loading observations must not consume the post-retry menu budget.
- Persistent unknown screens, unchanged maps without a preceding Retry, capture
  errors, failed input, missing menu controls and exhausted Retry stop safely.
- Do not scan menu candidates or enter the key phase until recovery succeeds.
- Preserve cancellation, existing map thresholds and unrelated working changes.
- Add failing-before/passing-after behavioral regressions and verify the supplied
  screenshot's Retry control using the existing detector before changing vision.

### Follow-up Validation

- Existing detector identifies the supplied screenshot's full blue Retry at
  score 0.99999994 and center `(674, 621)`; no threshold or template change.
- Saved game-only fixture `network_retry_world_selector_native.png`. All 28
  `test_map_page_vision.py` tests pass with project `.venv`, including native and
  five-scale origin-aware regression for this screenshot (150.241 seconds).
- New behavioral regressions reproduced the old implementation's failure:
  9 failures and 2 errors. After independent review, 113 behavioral tests pass:
  selector recovery 13, passer phases 15, passer alerts 21, map 32, dialogue
  recovery 20, and task control 12. Combined with vision, 141 tests pass.
- Independent review found no production defect and added the combined
  Retry -> restored empty selector -> Esc -> keys regression. Failed Esc stops
  before keys; neither outcome reuses the old opener coordinate.
- AST parsing and changed-file diff whitespace checks pass. Ruff and mypy are
  absent; no lint/type-check pass is claimed. No live game input, actual
  notifications or executable rebuild was performed.

## Validation

- Before fix: all four new regression methods fail; the success matrix raises
  MapPageError after the recovered WORLD/HOME frame before navigation.
- After fix: 76 tests pass using `python -B -m unittest discover -s
  yugioh_auto_duel/tests -p <pattern> -q -b` with patterns `test_map_page.py`
  (32), `test_dialogue_recovery.py` (20), `test_passer_map_phases.py` (12),
  and `test_task_control.py` (12).
- No game input, live-game validation or executable rebuild performed.
- Existing working tree contains extensive staged/unstaged user changes;
  changes from this task remain uncommitted for review.

## Follow-up: Event Reward Overlay and 15 Retries (2026-10-30)

- Allow recovery on the fifteenth network click, stop before a sixteenth,
  and preserve the count across unknown/loading/map observations.
- Keep ordinary map/menu budgets, cancellation and input-failure handling.
- Recognize the supplied event `收取奖励` dialog as a received-item overlay.
  Require its title and its own full blue OK button at the same scale before
  clicking; reobserve and confirm WORLD before continuing passer cleanup.
- Retain existing key-gift recognition, confidence thresholds and modal gates.
- Verify real native/scaled pixels and desktop origins, reject a missing title,
  missing/misplaced button and dimmed controls, and regress the recovery flow.

### Validation (2026-10-30)

- The updated retry regressions fail against the previous three-click logic;
  the supplied event reward fails all five scale cases before the detector fix.
- 180 tests pass: map 32, selector retry 13, dialogue recovery 20, passer phases
  18, task control 12, passer alerts 21, appearance popup logic 22, post-duel
  results 11, and full real-pixel map vision 31 (384.433 seconds; no skips).
- Run popup and post-duel tests from the package working directory because
  their existing asset lookup uses relative paths. An initial popup run from
  the workspace root failed two cases on asset lookup; package-cwd rerun passes.
- AST parsing and whitespace checks pass. Ruff/mypy are unavailable. No live
  game input, actual notifications, assistant restart or executable rebuild.
- Existing user modifications are preserved; code remains uncommitted.
