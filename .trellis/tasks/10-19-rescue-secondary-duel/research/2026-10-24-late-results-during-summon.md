# Late participants results during an already started summon

## Evidence

- User attachment: `C:/Users/Administrator/AppData/Local/Temp/codex-clipboard-82b5e3e1-7eec-4dd2-93d8-e5b8cb9284db.png`, native size 2509x1089. Keep a game-only unscaled fixture, excluding the assistant/log panel.
- Log completes battle 1, starts battle 2 and `召唤新副本 1/10`, then reports `召唤中出现未完成结算，停止当前任务`. Participants/Next is still visible.
- The current production detector on the original attachment returns `results=True, result_action=Point(426,1041)` in both summoning and rescuing modes. Background actions are correctly suppressed. This is not a missing-template problem or a one-battle limit.
- `util/RescueDuelEntry.py:_summon_own_boss` uses foreground-aware `_owned_observation` only in stage `open`; subsequent stages use `_stable_observation` and explicitly raise on results. A result can arrive after the summon click and bypass the preflight's three clean frames.

## Required recovery

The user clarified that the root failure is unfinished post-rescue settlement being counted as complete, followed by clicking summon, which reveals/returns to participants. Fix the settlement completion predicate first; summon-stage recovery is only a backup. A transient background match must not commit battle counters or phase.

- Handle positively detected late results in every summon stage, advance only their freshly observed Next/OK controls, and reobserve the actual continuation before further input.
- Preserve stage/resource submission history. Before permit use, reopening summon is allowed only after positive clean no-boss/summon evidence proves the first open did not progress. Bound these recovery attempts.
- After permit use or appeared confirmation, never restart or repeat resource input. Accept the known continuation/own boss, or fail boundedly on an inconsistent state.
- Header-only/persistent results, capture/input failure, pause across result location, stop and exhausted recovery must remain safe. Do not advance counts on failed work.
- Keep the X=10 rotation behavior, one rescue battle per phase, positive matching infinite waits, ordinary-permit-only rule, and non-rotation callers.

## Bug analysis

1. Category C/D/E: recovery was propagated to preflight and own entry but not every summon transition; tests assumed delayed results arrive before the first summon input.
2. The earlier three-frame gate reduces a race but cannot eliminate asynchronous result arrival after input. Explicitly detecting a known recoverable result is insufficient when the next branch still aborts it.
3. Add failing regressions with the new real frame after open, after permit use and after confirmation; exercise stateful actual summon flow and exact resource input counts.
4. Audit matching and assistance entry boundaries for the same pattern, while keeping this patch focused on the demonstrated summon failure.
5. Record the stage-aware recovery contract in rescue-rotation and task verification after independent review. No commits/staging or unrelated WIP changes.

## Further discriminating evidence

- A stateful old-code regression with 12 background observations followed by participants/chests/points returns `completed_duels=1` with zero result actions. This proves the early-return settlement hook, independent of the summon error.
- The normalized grayscale matcher accepts dimming: the prior participants fixture's summon template mean is103.21 versus observed22.46, intensity slope0.218, despite correlation0.984. Thus three matching background frames do not prove that the result mask has gone away.
- Investigate an evidence-derived undimmed check for the existing ordinary/summon control, preserving all restrictions on the variable lower own-boss entry. Validate native clear and dimmed fixtures before choosing a rule. Do not invent a mandatory result-page count or assume all battles end with the same OK page.
- Live observation confirmed the reported participants page and idle assistant with X=10. Two screenshot-targeted Next input attempts returned the same page; no continuation was established and no permits were used. Do not label these attempts completed live settlement or automatic-cycle validation.

## User-confirmed final transition

The user answered: `点击最后一个“下一步”后直接回活动页`, then reinforced `你要让他无遮挡后才行`. No mandatory final OK or fixed result-page count is authorized. Complete all observed result pages and require positive undimmed activity evidence before counting the battle or acting on summon/rescue controls. A matching dimmed button is not an unobstructed activity page.

The user also explicitly accepted the backup: `或者你可以尝试点击让它出现，如果有好，或者下一步，你要点击，而不是直接报错`. Complete those positively recognized controls after summon input and continue the stage without replaying resource spending.

## Final result, 2026-10-25

- Primary cause fixed: normalized correlation accepted dimmed rescue structures as completed activity. `activity_clear` checks existing aligned heading/legacy owner bright pixels, requiring0.65 of reference intensity for reference pixels>=170. No recognition of the variable lower entry was introduced.
- Per-battle `SettlementProgress` shares the result action budget across hooks and the final completion gate. Last Next may return directly to undimmed activity; no mandatory OK or fixed result-page chain.
- The backup drains Next/OK in every summon stage, shares its bounded result budget and preserves submitted permit/appeared actions. Up to3 open inputs are allowed only before spending and after positive no-boss recovery.
- Independent production-locator check returns results/action4261041 on the new native fixture; masked title/Next leaves ownerTrue but activity_clearFalse. Both clear native layouts remain valid.
- Independent reviewer found no product defect and added the twelve-work X=10 combination case. Final308 tests across15 modules pass;6 Python compile and targeted whitespace checks pass. Lint/type-check unavailable. Idle GUI restarted to526884, X10/1000 preserved, no task started. Full automatic live game validation remains unperformed.
