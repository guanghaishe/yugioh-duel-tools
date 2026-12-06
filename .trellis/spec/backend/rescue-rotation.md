# Rescue Activity Rotation

## 1. Scope / Trigger

Apply to the GUI rescue worker and changes to its activity observation, own-boss
summoning, assistance matchmaking, settlement, or X setting. Generic SpecialEvent
calls retain their existing entry policy unless explicitly opting into rotation.

## 2. Signatures

`Observation.summon_unavailable: bool` identifies the confirmed unmet-condition
page. `Observation.activity_state_known` includes this state, an own entry, or a
summon entry; callers still require ownership, clear activity and no overlay.
The instruction template is139x27 native pixels. Its search band is190x75 at
`(section.left+75, section.top-245)` or, for the legacy owner,
`(owner.left-160, owner.top-330)`. Clip the band and reject dimensions smaller
than the template; require its own undimmed brightness check too.

`Observation.battle_end: Point | None` carries a positively paired finished
battle control, not a success count. The replay template is178x40 native pixels;
after its match, search the clipped end-control band at
`(replay.left+280, replay.top+80, replay.left+560, replay.top+200)`.
Reject bands smaller than the89x31 end template and require both controls
undimmed. Matching, participants/Next and explicit raid-result banners take
priority; only the generic result-confirmation classification is superseded by
the proven completed-battle pair. Origin translation applies to the returned
Point. This detection is enabled by rescue observation and does not relax
unknown-startup or summon-input rules.

```python
Config.rescue_duel_summons_per_rescue: int = 1
Config.parse_rescue_summons(value) -> int
RescueDuel(config, runtime_context)
RescueDuel.work()  # at most one successfully settled battle per normal return
observe_rescue_page() -> Observation
observe_rescue_activity(duel, *, stable_polls=1) -> Observation
summon_own_boss(duel) -> Observation | None
_summon_own_boss(*, allow_high_level=False) -> Observation | None
wait_for_rescue_entry(duel, *, confirmed_request=False) -> bool
# False: dialogue/ready; True: positively confirmed completed battle in this request
wait_for_matching_overlay(duel) -> bool  # whether a positive matching panel was waited out
SettlementProgress(actions=0)  # one result-input budget per battle
settle_rescue_results(duel, progress, *, wait_for_completion=False) -> Observation
select_rescue_entry(duel, *, required=False, summon_if_absent=True, use_duel_disk=False) -> bool
YugiohGUI.worker_rescue_duel(name, duel_times)
```

Persist `rescue_duel_summons_per_rescue` under `[Settings]` in the existing UTF-8
INI. The Tk setting uses the same field name. Freeze X in each new RescueDuel
instance; saving new UI values during a run affects the next run.

`RescueDuel.rotation_phase` is `startup_owned`, `rescue`, `owned_batch`, or `rescue_only`;
`completed_summons` counts this batch's completed new bosses and `completed_duels`
counts settled battles. `work()` enables rotation; EventDispatcher's `.duel()`
path does not. The scheduler uses `summon_if_absent=False`, which returns false
on a positively identified no-boss page even for a required call; default callers
retain automatic summon behavior.

## 3. Contracts

- A clear owned activity can also show the aligned instruction to find a boss
  and its link meter without either an own-boss duel or immediate-summon
  control. The 2026-10-25 user request authorizes continuous assistance for
  this unmet-condition state. Require a specific native instruction cue in its
  expected position above the rescue section or legacy specific rescue control,
  same-frame undimmed activity,
  no blocking/progress overlay and no own/summon control. Missing controls
  alone, scrolling, unknown frames or dimmed backgrounds do not establish it.
  Accept this state through the existing stable settlement/activity gates.
  The GUI enters run-scoped `rescue_only` on startup, pre-battle observation,
  or settled completion in this state, without summoning or resource input.
  It keeps the existing successful-only total and cooperative rescue wait;
  a new instance reobserves. An existing own boss retains priority. Default
  SpecialEvent callers do not gain this continuous-assistance policy.

- Startup completes an existing own boss first, then assists once. No own boss
  means assistance first. The initial existing boss does not consume X.
- After assistance, summon and complete X new own bosses, then assist once and
  repeat. Multiple battles against one boss do not count as multiple summons.
  Commit a completed boss only after successful settlement and positive evidence
  of the next summon state. Observation predicates never increment counters.
- The dedicated GUI summon uses ordinary permits first, then the upper item
  when the ordinary button is positively disabled. The 2026-10-25 user request
  authorizes high-level summoning for this path. A submitted Use is never retried or replaced
  with another item while waiting for appearance or recovering late results.
  The aligned generic 高等级 description identifies the upper item, regardless
  of event-specific item title or icon. Both explicitly disabled buttons and
  this generic cue permit one fresh Close input followed by
  stable undimmed no-boss confirmation. This completed path returns None;
  the dedicated helper also returns None for the positively confirmed
  unmet-summon-condition page described above. Neither result proves a summon;
  unknown/missing controls, capture/input errors and failed transitions raise.
  Require the support title, aligned taller Close and both Use labels; their
  horizontal offset differs by at most30 native pixels and row separation is
  130..180. `_summon_button_state` samples x=Use.left-70..-25 and
  y=Use.top+3..Use.bottom-3 in the original frame. At least85% must satisfy
  blue (B>=70, B-R>=45, B-G>=35) for enabled, or neutral gray
  (max-min<=12, mean45..150) for disabled; otherwise unknown. The changing
  counts are excluded. Nonzero capture origins affect returned points only.
  `permit_use` is enabled ordinary input; `permit_disabled` is positive gray
  evidence; `high_level_use` requires gray ordinary and blue high-level buttons plus the generic cue;
  `high_level_summon_img` contains only the common 高等级 text; require its
  match within x=upperUse.left-180..-50 and y=upperUse.top-65..-15. Item
  names/icons do not authorize input. Missing/misaligned generic text blocks
  high-level input and exhaustion, but not positively enabled ordinary input.
  A clipped generic-text ROI smaller than its template is unknown; never call
  the matcher with an oversized needle and fail an otherwise usable ordinary row.
  `summon_items_exhausted` requires both gray plus this cue. Item actions stay exclusive to
  summoning context; ordinary observation may expose the taller Close only.
- An initially open, rescue-owned support popup may be closed once by
  `observe_rescue_activity`, with the generation guard and at least3 subsequent
  clean activity observations. A persistent popup cannot cause repeated Close
  input or background activity actions. One-row disks use the separate
  [optional panel policy](./rescue-duel-disk.md), never the summon-item policy.
- None from the dedicated summon (confirmed exhaustion or an unmet summon
  condition) switches this instance to `rescue_only`.
  Finish one assistance battle per work call and retain that phase, including
  recovery of pending matchmaking. Do not retry summon each battle or count
  exhaustion as a summon/battle. Total successful-battle limit, pause/stop and
  settlement gates still apply; a new instance resets the phase.
- The GUI total is successfully completed battle count, including both types.
  Matching waits and input attempts do not consume it; a total ending mid-batch
  does not force extra battles. Failed stages raise/stop before normal return.
- Assistance is exactly one battle per phase. Reobserve and click its confirmed
  rescue-section button until progression. After a confirmed entry attempt,
  matchmaking may wait indefinitely; never skip assistance, time out that wait,
  or summon a boss as a fallback. Valid captures without an actionable control
  may wait in this established assistance context; capture/detection errors stop.
- A positively detected `正在寻找能够救援的决斗` overlay is a normal matching
  state even when it covers visible dialogue and ordinary/auto-duel options.
  It can appear after the final option was clicked, or already be open when the
  user restarts the task. Wait cooperatively in that frame without background
  clicks or entry-retry consumption, then discard old coordinates and observe
  the continuation. Unknown frames alone are not this positive matching state.
  `BaseDuel.prepare_task` carries an already submitted request through the
  transient `RuntimeContext.rescue_matching_pending` flag. `RescueDuel.work`
  consumes it once and resumes rescue preparation rather than observing or
  summoning an own boss. This flag is never persisted in INI.
  If the panel returns to a positively identified activity page, freshly locate
  its rescue control and resume entry; do not mistake that page for battle loading.
- Confirmed-request history survives a nested entry wait. When matching returns
  through a transient activity page, reentering the rescue selector must inherit
  that request rather than reenable the initial4-poll missing-button limit.
  A long period without forward controls may wait indefinitely only in this
  established request. Unknown startup without such history remains bounded.
  Preserve preparation-versus-battle handoff: an actual already-finished duel
  must reach the existing battle-end/settlement handling, not be rejected as a
  missing entry or an old result. Require specific battle evidence; generic
  endDuel/hao is only the common confirmation label and does not prove battle.
  Pause/stop and capture/input errors retain their existing behavior.
  The inherited request is explicit (`confirmed_request=True`); the boolean
  handoff distinguishes ready/dialogue from already-completed battle. The
  latter requires the native Save Replay result control paired geometrically
  with the existing endDuel button, both undimmed. A generic Hao, a replay cue
  alone, or a stale result without any confirmed request does not authorize a
  new rescue completion. Use the existing in_duel/after_duel path rather than
  incrementing counts in the selector. GUI rescue has no external watchdog;
  passer/portal timers must remain unrelated.
- `BaseDuel.before_duel()` retains confirmed matching through a transient ready
  frame in `_rescue_request_confirmed`, including matching handled inside
  `_wait_for_duel_prompt()`. Reset that flag at each new preparation call;
  `_refresh_after_matching()` establishes it only for an inherited/observed
  request. If the next option scan is empty, only a confirmed rescue request
  may call `wait_for_rescue_entry(confirmed_request=True)` and wait for fresh
  dialogue/ready or the positive replay/end pair. Empty options alone prove
  neither failure nor success. Unconfirmed rescue and unrelated tasks retain
  their bounded failure behavior. `in_duel()` returning to preparation after
  matching transfers that same request via `_resume_matching_request=True`
  before calling `before_duel()`; a fresh battle must not inherit old history.
  Recovery never counts a battle or clicks an unknown frame.
- Dialogue/final duel options take priority over background assistance controls.
  No arbitrary input on unknown frames. The variable-name additional own-boss
  duel entry is distinct from the rescue-section assistance button.
- While activity ownership remains visible, only explicit auto-duel templates
  can establish final preparation. Generic ordinary duel text can occur in the
  lower rescue row and must not override the owning page. Match the rescue row
  below the aligned section heading, within its native `(x+100,y+45,x+450,y+360)`
  clipped band; preserve origin translation in returned coordinates.
- Pause retains stage/counters and blocks input; resume reobserves. Stop must
  interrupt indefinite waits, including while paused. A new instance resets
  runtime progress. Use TaskControl waits, not global sleep monkeypatching.
  A final-option list also belongs to its capture generation. If an intervening
  foreground check crosses pause/resume, discard the entire list and relocate
  before input, even when that check reports no matching panel.
- Clear result overlays before accepting an activity page in settlement. Keep
  the positively confirmed activity page rather than clicking its background
  Back. Do not accept it through dialogue, support items or result overlays.
- Inspect result actions/known result titles in the same captured frame before
  exposing any underlying own/rescue/summon controls. The 2026-10-24 failure
  has both Next at 0.965326 and the background summon at 0.984033; a stronger
  background match does not prove the activity is usable. Require a stable
  clean activity after asynchronous result transitions, and recover late results
  again before summon inputs. Phase and completion counters remain uncommitted
  until that settlement gate succeeds.
  The settlement/summon preflight requires `SETTLEMENT_CLEAN_POLLS=3` clean
  observations; each late result resets the streak. Result actions are bounded
  by `RESULT_MAX_ACTIONS=10` and must be freshly observed after pause/resume.
  Rescue rotation creates one `SettlementProgress` in `after_duel` and retains
  its action budget across generic reward/story hooks and the final gate.
- A normalized template match is invariant to dimming and is not foreground
  proof. Settlement must drain the last Next and positively confirm an undimmed
  owning activity in the same frame before returning, counting or summoning.
  `Observation.activity_clear` checks the existing aligned rescue heading (or
  legacy specific owner) against its template: bright pixels with reference
  intensity>=170 must retain>=0.65 of total reference intensity. Native clear
  evidence is>=0.85 versus about0.21 through participants. This is a foreground
  test, not recognition of the variable lower entry or its enabled state.
  The user confirmed last Next directly returns to activity: do not require a
  mandatory final OK or a fixed number of result pages. Keep the settlement gate
  across result transitions rather than forgetting progress at a missing button.
- Known Next/OK results after a summon attempt are recoverable. Drain them and
  resume from a freshly observed continuation, preserving whether ordinary
  permit use and appeared confirmation were submitted. Reopen only before
  spending and only with positive no-boss evidence and a bounded retry budget;
  never replay a permit use to dismiss a result or bypass a real capture error.
- An open input is an attempt, not proof that the item dialog opened. Before
  any Use has been submitted, a stable clean activity with the immediate-summon
  control still visible permits a fresh bounded open retry, even without a prior
  results overlay. Require3 consecutive positive unchanged-activity observations;
  reset on unknown, foreground, dimming or a generation change. Reuse the
  existing total budget of3 open inputs for both result recovery and ordinary
  nonprogression. Prefer a positively observed item dialog/appeared/own-boss
  state over any retry. Capture/input errors still fail; never retry Use or
  confirmation, nor reopen after a Use. Distinguish failure to open the dialog
  from unknown resource availability inside an observed dialog. Remember a
  positively observed popup even if a later frame returns to the activity;
  that history must not be reported as a popup that never opened.
- The green `完成救援！` result is interactive: click its specific observed
  cue to reach participants/Next. It takes priority over a simultaneously visible
  Next/background, shares the result action budget, and must be reobserved after
  pause. Passive waiting on this known state cannot complete settlement.
- Own-boss victory uses a distinct blue `完成讨伐！` cue. Both specific cues
  are optional interactive result states before Next and share the same budget
  and generation guard. Keep separate kinds/templates; the green cue must not
  be treated as recognition of the blue one, or vice versa.
- Own-boss entry keeps the historical single native +90-pixel probe, ordinary
  fallback and no extra-entry OCR/template/color recognition. Item availability
  recognition applies to aligned summon dialogs and the independently identified
  [one-row disk popup](./rescue-duel-disk.md). It does not inspect the variable
  extra duel entry. The disk is closed unless the panel explicitly opts in.
  Default SpecialEvent entry retains ordinary-only
  summoning and does not opt into high-level summoning or continuous rescue.
- A free summon (`出现时不消耗物品`) can skip the permit dialog and show the
  existing appeared cue immediately after open. Accept that positive later state,
  confirm once, and await the own-boss page without forcing a Use or reopening.
  Absence of the permit dialog alone never proves success; retain the explicit
  appeared/own-page evidence and generation guard.

## 4. Validation & Error Matrix

| Condition | Required behavior |
| --- | --- |
| Old/missing/invalid persisted X | Load 1 |
| Empty/noninteger/zero/negative X at save or start | Show error; no save/start |
| Switch feature and return to rescue | Preserve X input and rescue-only display |
| Waiting longer than old STATE_POLLS limits | Continue assistance waiting |
| Stop during matching or paused matching | Cancel promptly, no later input |
| Own boss survives a battle | Continue same boss, no extra summon count |
| Settlement/capture/input fails | Stop, no phase/count advancement |
| Ordinary permit disabled, high-level summon item enabled in GUI summon | Use the observed upper high-level summon item once |
| Both summon items explicitly disabled | Close, confirm clean no-boss page, remain in rescue_only |
| Clear aligned find-boss instruction with no own/summon controls | Confirm stable activity/settlement, continue in rescue_only |
| Find-boss cue missing, misaligned, dimmed or without activity ownership | Unknown; never infer unmet conditions from absent controls |
| Availability unknown or summon fails after Use | Stop with reason, no alternate spend/fallback |
| Existing own boss at startup | Complete it outside the new-summon batch |
| New GUI task after prior run | New counters and startup observation |
| Positive searching overlay above final options | Wait without clicking/retry expiry; reobserve after disappearance |
| Searching already open at startup | Recover its pending rescue without a new summon/input |
| Known match -> transient activity -> long missing-controls interval | Keep request context and wait; never apply initial entry deadline |
| Actual duel end while recovering confirmed request | Hand off to existing end/settlement with positive battle evidence |
| Result layer returns after a temporarily clean frame | Drain it and restart clean-page confirmation; do not commit |
| Dimmed background matches without a result button | Await/drain foreground; no early battle count, scroll or summon |
| Last Next returns directly to unobstructed activity | Finish normally without requiring OK |
| Next/OK after summon-open input | Complete results, reobserve continuation, preserve resource history |
| First open input leaves a stable clear summon-ready activity | Fresh bounded entry retry before any Use; total3 open inputs |
| Use submitted but activity returns without confirmed appearance | Stop without reopening or another spend |
| Green completed-rescue result with no Next | Click the specific banner, then drain following result pages |

## 5. Good / Base / Bad Cases

- Good: X=3, no initial boss: assist -> own1 -> own2 -> own3 -> assist,
  repeating across at least two cycles; a surviving own2 gets another battle
  without consuming another summon slot.
- Base: X=1, initial boss: finish it -> assist -> new own1 -> assist.
- Bad: a generic selector auto-summons before the scheduler chooses assistance,
  or a missing assistance button is interpreted as permission to skip that phase.

## 6. Tests Required

- Native unmet-condition page with multiple rescue rows and nonzero origin;
  masked/misaligned/dimmed cue, missing first row, section and legacy anchors,
  foreground/own/summon priority. Stable and interrupted settlement, repeated
  fresh rescue inputs, pause-generation relocation and stop. Startup and batch
  fallback, successful-only counts, completed new boss once, startup boss zero,
  new-instance reset, default event compatibility and no resource replay.
- Stateful first-open nonprogression then success, persistent nonprogression,
  delayed dialog, results between attempts sharing the same budget, relocated
  coordinates and pause/stop. Assert clean consecutive evidence before retry,
  no background retry on dim/unknown/dialogue/matching, one Use/confirmation,
  and separate entry-not-open versus observed-dialog-unknown errors.

- Config default, invalid/legacy file, UTF-8 roundtrip; real Tk conditional X
  setting, save/start rejection, persistence and no worker on invalid input.
- Two cycles for X=1/3, both startup paths, multi-battle boss, mid-batch total,
  frozen X, fresh-instance reset, failed/cancelled stages not counted.
- Native upper-blue/lower-gray popup, both enabled ordinary priority, both
  disabled, unknown/missing/misaligned rows, one-row disk rejection, shifted
  origins, pause/stop, late results without duplicate resource use, close failure,
  stable no-boss confirmation and multiple rescue_only battles with one summon
  attempt. Replace/remove event-specific names/icons and retain recognition;
  remove/misalign generic text and reject high-level input/exhaustion while
  preserving an enabled ordinary button, including a clipped generic-text ROI
  smaller than its native66x25 template. Default SpecialEvent must not use high-level summoning.
- Rescue-section positive/negative targeting on native pixels and nonzero
  origins; no confusion with ordinary/variable own entry or footer controls.
- Repeated rescue clicks, matching beyond old bounds, dialogue/ready priority,
  blocked overlays, pause across detection/input, waiting-stop and paused-stop.
- Result overlays before activity acceptance, failed settlement confirmation,
  old SpecialEvent defaults and historical one-probe/item safety regressions.
- Native 2026-10-24 participants and matching captures, result control/title
  priority over same-frame summon, delayed clean->participants->chests->points,
  matching above ready/dialogue before and after final input, restart on a
  pending match, wait beyond old limits, and pause/stop without background input.
- Report synthetic/offline, real Tk and automatic live-game evidence separately.
- Cross-helper matching -> transient activity ->100+ empty observations ->ready
  or positive native duel end. Assert no timeout/background inputs/early count;
  initial unknown still errors; generic confirmation and old raid results do
  not become finished-battle evidence. Include fresh coordinates after pause,
  paused-stop, capture failures and single successful settlement accounting.
- Final-option input ->matching ->transient ready ->empty options ->100+ unknown
  observations ->positive battle end, and the same matching inside the nested
  prompt wait or battle re-preparation. Assert fresh options are used if ready
  returns, no second input on unknown frames, and exactly one count only after
  end input and successful settlement. Cover new-call history reset, unconfirmed
  and unrelated empty-option failures, pause/resume, paused-stop and capture
  exceptions. Use stateful transitions so the regression fails on the original
  unconditional empty-option error rather than mocking away the lifecycle.

## 7. Wrong vs Correct

Wrong: any missing summon button means resources or conditions are exhausted.
Correct: require the positive aligned undimmed instruction state or the specific
two-disabled-resource flow, then continue assistance with the existing gates.

Wrong: increment X on a template match, every battle, or a submitted summon click;
fall back to summoning when assistance matchmaking lasts too long.

Wrong: interpret a matching Use label as an enabled button, or a missing label
as proof that both items are exhausted. Correct: classify the aligned summon
buttons positively; only confirmed double exhaustion may enter rescue_only.

Correct: dispatch the explicit phase, wait cooperatively for its progression,
finish one battle, and commit runtime state only after confirmed settlement.

Related contracts: [Task Control](./task-control.md),
[Quality Guidelines](./quality-guidelines.md), and
[Portal Return Interval](./portal-return-interval.md) for the established
instance-counter and persisted-interval conventions.
