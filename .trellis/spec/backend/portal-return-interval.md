# Portal Return Interval

## 1. Scope / Trigger

Apply when changing portal GUI settings, configuration persistence or post-duel page handling.

## 2. Signatures

```python
Config.portal_duel_return_to_world: bool = True
Config.portal_duel_return_every: int = 1
PortalDuel.after_duel()
PortalDuel._keep_post_duel_page() -> bool
PortalDuel._has_insufficient_items() -> bool
PortalDuel.PORTAL_ENTRY_MAX_ATTEMPTS = 20
PortalDuel.PORTAL_RETURN_MAX_ATTEMPTS = 30
```

Configuration keys live under `[Settings]` in the UTF-8 INI file. A missing interval in an old configuration means 1.

## 3. Contracts

- Checkbox on: enable the interval entry and require a positive integer at save/start. Checkbox off: disable it, ignore invalid disabled text and retain the last valid interval. Persist the checkbox and interval for restoration on next launch.
- For N=3, successful portal rounds 1/2 stay, 3 returns, 4/5 stay, 6 returns. A task ending after round 4 stays at the portal. N=1 preserves the original every-round return behavior. Checkbox off always stays regardless of interval.
- Count only successfully completed portal settlements on the same PortalDuel instance. Insufficient items, failed rounds, raised errors and special-event duels do not add to this count. A new GUI task creates a new instance and resets it; pause/resume keeps it.
- Freeze the current round's return decision before invoking BaseDuel.after_duel. The shared settlement routine calls `_keep_post_duel_page` repeatedly, so this predicate must not advance the count.
- Stay rounds require positive confirmation of a normal portal duel button, with no unfinished dialogue or final auto-duel option. The disabled insufficient-items button is a separate terminal state, checked before return-mode decisions and background controls. Unknown detection is an error. Return rounds retain existing back-button and special-event behavior.
- After shared settlement returns, a transient blank/loading frame must not immediately fail a stay round. Check immediately, then allow 30 retries separated by `TaskControl.sleep(1)`, including a final check after the last wait. Only the existing network Retry handler may submit input while waiting; do not click Back or a background coordinate. Keep exhaustion detection active on every observation. Persistent absence sets the failure flag and raises an explicit return-page timeout; capture errors propagate immediately. Cancellation must unwind without incrementing the round count and always clear the frozen return decision.
- Preserve 300-second portal watchdogs. As of 2026-10-27, insufficient items end the entire worker without passer cleanup, regardless of the legacy cleanup setting. Keep the old configuration key readable for compatibility; do not expose its checkbox.
- Preparation permits 20 entry retries for transient loading/network delays, reobserving after each wait and checking once more after the final wait before stopping. Keep the separate settlement return budget at 30.

## 4. Validation & Error Matrix

| Condition | Required behavior |
| --- | --- |
| Old configuration without interval | Load 1 |
| Enabled interval empty, non-integer, zero or negative | Show validation error; do not start or save |
| Disabled interval contains invalid text | Save/start with checkbox off and last valid interval |
| Stay round returns slowly after shared settlement | Wait and reobserve; count once only after positive confirmation |
| Stay round cannot confirm portal after 30 retries | Mark unsuccessful and raise timeout; do not increment |
| Settlement raises or worker is cancelled | Do not increment |
| Insufficient portal items during prepare or settlement | Set insufficient_items, clear duel_success_flag, stop before further clicks, cancel the watchdog and end the worker; send one best-effort Feishu notification after requesting stop; do not increment |

## 5. Good / Base / Bad Cases

- Good: interval 3, pause after round 2, resume and return after round 3 with the same task progress.
- Base: old configuration loads interval 1 and continues returning after every successful duel.
- Bad: deriving the interval from `_keep_post_duel_page` call count causes returns in the middle of reward processing.

## 6. Tests Required

- Real merged Tk controls: start, pause with frozen progress, resume without another worker, paused-stop, normal and exceptional completion.
- GUI conditional entry state, enabled input rejection before worker launch, disabled invalid input ignored, settings round trip.
- Portal intervals 1 and 3 across at least two cycles, disabled return, incomplete final batch and new instance reset.
- Failed and insufficient rounds do not count; repeated page checks in one settlement do not advance the decision; positive portal confirmation still applies.
- Simulate ready pages after 0, 1, 12 and 30 one-second waits, persistent absence, delayed exhaustion, cancellation during the wait and a capture error after the first wait. Assert no Back/background input while waiting, exactly one count after confirmation, no count on errors/exhaustion, and cleanup of `_return_this_round`.
- Exhaustion detection searches the exact game window lower button region with raise_on_error=True. Unknown detection remains an error, not exhaustion. The supplied native screenshot matches the unchanged insufficient-items template at 1.0, top-left (253, 904) on the full desktop; fixture crop origin is (23, 0).
- Regress prepare and settlement (return on/off, reward loop and late final confirmation), no background/back input, no passer fallback under either legacy setting, notification failure preserving stop, and late watchdog silence. Notifications include task name/type, reason, round and occurrence time through the existing notifier.
- Simulate game input and notifications. Disclose live-game verification separately.

## 7. Wrong vs Correct

```python
# Wrong: a predicate invoked several times per duel mutates progress.
def _keep_post_duel_page(self):
    self.completed += 1
    return self.completed % interval != 0
```

```python
# Correct: decide once before shared settlement; count only after success.
return_this_round = enabled and (completed + 1) % interval == 0
super().after_duel()
if runtime_context.duel_success_flag:
    completed += 1
```

Exhaustion detection belongs before the return-mode branch in
`_keep_post_duel_page`; returning `True` there stops shared settlement while
`duel_success_flag = False` prevents later stages and successful-round counting.
