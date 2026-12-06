# Returning to a Configured World

## 1. Scope
Use for `DuelUtils.change_world` and passer cleanup/special-event returns. A
HOME/WORLD mode identifies the map view, not the DM/GX/etc. world identity.

## 2. Signatures
`MapPageDetector.read_world_selection() -> WorldSelectionObservation` contains
`page`, `worlds: dict[int, WorldLogoMatch]`, and `selected_world: int | None`.
`MapPageObservation.world_menu` is the origin-aware stage offset (-43,+50).
`read_world_selection(target_world_id: int | None = None)` forwards the optional
target to `detect_world_selection(frame, origin, target_world_id)`. A target
lets the scale sweep stop once a coherent, high-confidence group contains it.
`change_world(world_idx: int) -> bool` returns literal True only after selected
row proof and a subsequent usable map with the selector closed.

## 3. Contracts
- IDs 1..9: DM, DSOD, GX, 5Ds, ZEXAL, ARC_V, VRAINS, SEVENS, GO RUSH.
- Supplement legacy small logos with native and compact real-menu crops. Match
  at a shared scale, require >=0.82 and bright pixels plus two IDs in one
  column at the correct ordered row spacing. Preserve desktop origin.
- Target clicks require the target's own accepted logo. Selection proof uses
  both long white row-outline edges. A grid established by >=2 other logos
  may identify an outlined row whose own logo is obscured. Multiple bright
  rows are ambiguous. Never infer selection from a submitted click alone.
- When the foreground page detector confirms HOME or WORLD with no overlay,
  skip the nine-world logo scan; those logos are only actionable in a menu.
- A readable stage HUD supplies the selector's UI scale. The page detector
  still checks all selector IDs at that scale before accepting the background
  HOME/WORLD badge; only an unreadable HUD requires the broad scale sweep.
  A menu may leave the WORLD badge visible, so returning from badge evidence
  without checking the foreground selector is unsafe.
- Use grayscale to propose selector logo positions, then check the original
  color patch at the existing logo threshold before it can count as a row.
- For the map badge, the normal thresholds are 0.70 and a 0.15 score margin.
  With an undimmed stage score of at least 0.95 and a margin of at least 0.20,
  accept an adjacent badge that scores at least 0.66. Foreground overlays take
  precedence for both rules.
- During a targeted world change, stop the scale sweep once the target logo
  appears in a geometrically valid menu column. Other world logos need not
  be present. Continue across scales when the target is absent. Selection
  outline and closed-map proof are still required before returning True.
- An unknown transition frame does not expose actionable selector evidence.
  Skip the full world-logo sweep until the foreground classifier sees a menu.
- Once the selected target is confirmed, close the selector by clicking its
  observed bottom menu button (or the button remembered from opening it), then
  confirm a usable map. This game does not close that selector with Esc.
- Network Retry and other recognized modals take priority. Missing/unknown
  controls authorize waits, not background clicks. Preserve cancellation.
- Four ordinary observations per phase; <=15 network Retry clicks per
  operation, resetting only the ordinary phase budget after Retry.
- Log target ID/name, phase, attempt, page and every world's score/miss.
  Failure returns False with a reason. No silent success/fallthrough.
- Per user direction, passer return failure is nonfatal: log it and send one
  best-effort `send_feishu_alert` with target/stage/time through existing
  `yugioh_auto_duel_feishu_webhook_url`, then recover the map and continue.
  Notification failures also continue. Do not log webhook credentials.

## 4. Error Matrix
| Condition | Behavior |
| --- | --- |
| Target missing | Log, bounded wait/retry, no click |
| Selected target and closed map confirmed | Return True |
| Network retry | Click observed blue Retry, reobserve, invalidate old proof |
| Unknown ID/capture/input error/exhaustion | Log reason, return False |
| Passer return False | One alert, ordinary map recovery, continue |
| Map recovery itself fails | Existing MapPageError policy applies |
| TaskCancelled | Propagate without converting to alert/success |

## 5. Examples
Good: clicked GX, reopens selector, observes its white border, closes and
confirms map. Base: GX already selected, close and verify. Bad: print return
success after failing to find `03.png`, or stop cleanup solely for that miss.
Bad: treat a readable WORLD badge underneath an open selector as a usable map.

## 6. Required Tests
Regress actual DM/GX/DSOD menu screenshots, all nine IDs and their coordinate
order, five scales and nonzero origins. Cover absent logos, missing/ambiguous
outlines, dimmed/blank frames and foreground Retry. State tests cover delayed
loading, last retry success, failed input, all IDs, cancellation, one alert,
alert failure and continuation into keys. No real webhook sends in tests.
Also assert that a known target in a valid column stops after its first
scale when an unrelated logo is absent, while missing targets retain the full
sweep. Assert selector precedence when the background WORLD badge is readable,
and that an unknown transition does not trigger the full world-logo sweep.

## 7. Wrong vs Correct
Wrong: screen-wide one-shot logo search, ignore False, assume clicked == selected.
Correct: inspect game-window foreground and menu geometry, verify selection,
log every miss; caller alerts and continues after map recovery on failure.
