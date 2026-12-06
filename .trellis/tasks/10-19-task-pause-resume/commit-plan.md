# Proposed commit plan

The feature is implemented and final independent review is complete. No code has been staged or committed by this session.

## 2026-10-20 incremental scope

The same pending work now includes the merged start/pause/resume control and periodic portal return setting (`portal_duel_return_every`). The incremental source scope is `gui/YugiohGUI.py`, `config/Config.py`, `duel_module/PortalDuel.py`, `tests/test_gui_pause.py`, `tests/test_portal_duel.py`, `tests/test_config.py`, and `README_MAIN_FILES.md`. New verification is recorded in `verification.md` and `ui-controls-smoke.json`. No staging or commit was requested for this optimization.

Independent review additionally removed unused old pause-button mocks from `tests/test_card_jewel_converter.py` and `tests/test_duelist_road.py`; no production behavior for those tasks changed.

## Proposed work commit (requires user confirmation)

Message: `新增任务暂停与继续功能`

All paths below are relative to the inner `yugioh_auto_duel/` Git repository:

- `SkillUtils.py`
- `gui/YugiohGUI.py`
- `util/TaskControl.py` (new)
- `util/ClickUtils.py`
- `util/CommonUtils.py`
- `util/DuelUtils.py`
- `util/MapPageDetector.py`
- `duel_module/BaseDuel.py`
- `duel_module/CardJewelConverter.py`
- `duel_module/PasserDuelV2.py`
- `duel_module/PortalDuel.py`
- `duel_module/SpecialEventDuel.py`
- `duel_module/DuelistKingdomDuel.py`
- `duel_module/DuelistRoadDuel.py`
- `duel_module/DuelDominationDuel.py`
- `duel_module/RescueDuel.py`
- `duel_module/WaveDuel.py`
- `duel_module/TagDuelTournamentDuel.py`
- `duel_module/RewardExtract.py`
- `service/EventDispatcherService.py` (review correction)
- `tests/test_task_control.py` (new)
- `tests/test_gui_pause.py` (new)
- `tests/test_special_event_duel.py`
- `tests/test_post_duel_results.py`
- `tests/test_portal_duel.py`
- `tests/test_duel_domination_targeting.py`
- `tests/test_passer_map_phases.py`
- `tests/test_duelist_road.py`
- `tests/test_card_jewel_converter.py`
- `tests/test_base_duel_popup.py`
- `tests/test_passer_duel_alert.py`
- `tests/test_map_page.py`

**Pre-existing work in these same files:** the inner repository was extensively dirty before implementation, including GUI, shared utilities, and card/event task modules. Whole-file staging of this list also includes their previous uncommitted content. Approving this plan must explicitly cover those existing same-file changes; otherwise retain the feature in the working tree and let the user choose the commit boundary. Do not present whole-file staging as an isolated pause-only diff.

## Existing dirty paths excluded from this commit

- `.gitIgnore` (already partly staged before this task)
- `README_MAIN_FILES.md`
- `config/Config.py`
- `config/config.txt` (credential-bearing configuration; never include in task commit)
- `constant/CommonConstants.py`
- `constant/PortalConstants.py`
- `constant/SpecialEventConstants.py`
- Existing untracked `constant/CardJewelConvertConstants.py`, `constant/DuelDominationConstants.py`, `constant/DuelistRoadConstants.py`
- Existing staged, modified, deleted or untracked files under `img/`, including map mode, event and card conversion templates
- Existing untracked `util/FeishuNotifier.py`
- Unchanged test files and live probes under `tests/`
- All `__pycache__/` directories

Some excluded files are dependencies of earlier same-file work. A commit made from this list is not claimed to be independently deployable without reviewing that earlier work. No push is proposed.

The index already contained unrelated staged entries at task start. Any approved commit must explicitly limit its paths and preserve that existing index state; never run a plain commit that silently consumes previously staged images or ignore-file edits.

## Trellis bookkeeping

Outer `.trellis/` planning, specs and verification are outside the inner Git repository. After the user chooses commit handling and the work commit stage is resolved, follow the project archive/journal steps. Keep the task active until then; do not auto-archive or accidentally auto-commit earlier work.
