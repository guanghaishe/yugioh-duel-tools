# Optional Duel Disk in Advanced Owned Raids

## 1. Scope / Trigger

Apply to the dedicated rescue panel's owned-boss extra entry and its one-row
support-item dialog. The 2026-10-26 user request supersedes the former blanket
ban on disk use. Generic SpecialEvent callers and other-player assistance
retain their existing policies. This setting never authorizes summon items.

## 2. Signatures

```python
Config.rescue_duel_use_duel_disk: bool = False
RescueDuel.use_duel_disk: bool  # frozen in __init__
Observation.duel_disk: bool
Observation.duel_disk_use: Point | None
Observation.duel_disk_disabled: bool
select_rescue_entry(duel, *, required=False, summon_if_absent=True,
                    use_duel_disk=False) -> bool
_handle_support_items(*, use_duel_disk=False, rescue_confirmed=False) -> Observation
```

## 3. Contracts

- Rescue-only Tk checkbox `高级副本使用决斗盘` defaults off. Save, launch and
  close write the BooleanVar to the same-name `[Settings]` UTF-8 INI key.
  Switching panels retains the edit; missing or invalid persisted booleans
  load False. Each new RescueDuel freezes the flag; saving during a run only
  affects the next instance. Only its `work` own-entry call passes the flag.
- Retain the single native +90-pixel extra-entry probe without recognizing
  that variable entry's text, color or availability.
- The shared support title blocks all background controls. In the one-row
  layout, require the aligned Close, the fixed disk-name template and an
  aligned Use. Name search is `(header_cx-155, header_cy+20,
  header_cx-20, header_cy+85)`, clipped and at least75x25. Require undimmed
  name pixels. Use search is `(close_cx-30, close_cy-115,
  close_cx+170, close_cy-45)`, at least43x22. Translate capture origin.
- Reuse `_summon_button_state` on the popup Use body: blue permits input,
  explicit gray permits close/fallback, unknown permits neither. This reads
  the popup button, never the extra entry or changing inventory count.
- Disabled setting closes once then uses the ordinary fallback. Enabled,
  positively available disk submits one fresh Use and requires dialogue or
  ready progression. A persistent popup, unknown state, or unchanged activity
  after Use fails; no Use replay or ordinary fallback after spending.
- An already-open owned popup passed directly to the selector follows the
  same policy. Work's earlier activity recovery can first close a startup
  popup; its subsequent once-only extra-entry probe still applies the policy.
- Keep checkpoint-generation guards, cooperative waits and cancellation.
  Pause across observation/input requires a new observation. Two-row summon
  items never expose a disk action. Default selector calls never spend disks.

## 4. Validation & Error Matrix

| State | Action |
| --- | --- |
| Flag off / missing / invalid | Close the support dialog, ordinary fallback |
| Flag on, owned one-row disk with blue Use | Submit Use once, verify progress |
| Flag on, positively gray disk Use | Close once, verify page, ordinary fallback |
| Missing/misaligned name, Use or Close; unknown button body | Bounded wait then fail |
| Persistent popup or activity/unknown after Use | Fail, no second resource input |
| Capture/detection/input exception | Mark unsuccessful and raise |
| Pause then resume | Discard captured position, observe again |
| Stop while paused or after Use | Propagate TaskCancelled, no further input |

## 5. Good / Base / Bad Cases

- Good: extra probe -> verified disk -> one Use -> ready option.
- Base: unchecked -> Close -> freshly observed ordinary entry -> dialogue.
- Bad: infer availability from matching white Use text on a gray button.

## 6. Tests Required

`tests.test_rescue_duel_disk` covers supplied/prior native frames, capture
origin, blue/gray/unknown, missing/misaligned cues, two-row isolation, one Use,
default compatibility, no replay/fallback after spending, errors and actual
TaskControl pause/stop. Config and real Tk tests cover load/save, invalid
values, switch/reopen/close/start; instance tests prove next-run semantics.
Disclose offline/mock/Tk checks separately from live-game verification.

## 7. Wrong vs Correct

Wrong: click any support dialog's Use when the checkbox is enabled, or repeat
Use until the popup disappears. Correct: identify the one-row disk, require
positive availability, submit one fresh input and verify later progression.
