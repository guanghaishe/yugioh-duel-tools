# 待确认的提交计划

状态：实现和测试完成后供用户确认；尚未暂存或提交本次修改。

## Final live-smoke increments

- `util/RescueDuelEntry.py`: free summon can reach appeared directly after open; distinct green/blue completion cues share existing result handling.
- `constant/RescueDuelConstants.py` and `completed_raid_banner.png`: blue own-boss result cue.
- `tests/test_rescue_completed_banner.py`, `tests/test_rescue_late_settlement.py`, fixtures `rescue_direct_summon_appeared_native.png` and `rescue_completed_raid_native.png`.
- Final326tests/16modules and independent review pass. Exactly2 actual battles won; split-run/manual/settlement-only verification details in verification.md. User local settings restored1000/X10; local config is not a product-code commit candidate. No staging/commits.

## Completed-rescue banner increment

- Product: `util/RescueDuelEntry.py`, `constant/RescueDuelConstants.py`, new specific `img/guojifu/event/rescue duel logos/completed_rescue_banner.png`.
- Tests: `tests/test_rescue_completed_banner.py`, banner transitions in `tests/test_rescue_late_settlement.py`, native fixture `tests/fixtures/rescue_completed_banner_native.png`.
- No unrelated Base/GUI/config changes.318 related tests and independent check pass; retain earlier WIP and select only the appropriate delta if a future commit is requested.

## 2026-10-25 完整结算增量

- 产品差异仅 `util/RescueDuelEntry.py`、`duel_module/RescueDuel.py`：同帧无遮挡归属校验、持续结算门槛及召唤阶段Next/好恢复，防止重复使用许可。
- 测试增量：`tests/test_rescue_duel.py`、`tests/test_rescue_rotation.py`、`tests/test_rescue_overlays.py`、新增 `tests/test_rescue_late_settlement.py` 及原生夹具 `tests/fixtures/rescue_participants_after_rescue_native.png`。
- 本轮没有修改BaseDuel、GUI、Config产品代码。上述文件仍含前置WIP，不能整体暂存；本地配置不属于代码提交范围。未暂存/提交。

## 2026-10-24 覆盖层修复增量

- `util/RescueDuelEntry.py`、`duel_module/BaseDuel.py`、`duel_module/RescueDuel.py`：寻找覆盖层持续等待和恢复、同帧结果优先、延迟结算稳定确认及输入前复查。
- `constant/RescueDuelConstants.py` 及素材 `matching_text.png`、`matching_panel_corner.png`、`participants_header.png`。
- `tests/test_rescue_overlays.py`、既有 `tests/test_rescue_duel.py` 和 `tests/test_rescue_rotation.py` 增量，以及不缩放的游戏区域夹具 `rescue_matching_overlay_native.png`、`rescue_participants_late_native.png`。
- 本次仍未暂存或提交。共享BaseDuel已含早于本修复的WIP，必须选取对应增量；不纳入未修改的本地 `config/config.txt` 及其已有EOF空行。

2026-10-19 弹窗修复补充范围：`constant/RescueDuelConstants.py`、
`img/guojifu/event/rescue duel logos/support_items_header.png`、
`tests/fixtures/rescue_support_items_native.jpg`，以及以下入口工具/测试中的对应补充差异。
最终 115 项相关回归通过；本轮仍未暂存或提交。

## 2026-10-22 补充范围

- `util/RescueDuelEntry.py`、`constant/RescueDuelConstants.py`、`tests/test_rescue_duel.py` 中增加救援按钮未露出时的页面归属识别及回归。
- 新增栏目素材 `rescue_section_header.png`、`rescue_section_description.png` 和夹具 `tests/fixtures/rescue_visible_section_native.png`。
- 实现及独立复查的 121 项相关测试通过，实际图片匹配库离线验证、编译和目标空白检查通过；未进行实机点击，未暂存或提交。
- 既有无关工作区及暂存内容继续保留，本次修复未改变其提交范围。

## 建议的工作提交

2026-10-23 当前轮换增量建议使用标题：`救援活动按可配置副本次数轮换单场救援`。

- Config与面板：`config/Config.py`、`gui/YugiohGUI.py`、`tests/test_config.py`、`tests/test_rescue_gui.py`。
- 运行与入口：`duel_module/RescueDuel.py`、`util/RescueDuelEntry.py`、`tests/test_rescue_duel.py`、`tests/test_rescue_rotation.py`。
- 最小测试夹具同步：`tests/test_gui_pause.py`、`tests/test_portal_duel.py`。
- 新原生截图测试夹具：`tests/fixtures/rescue_rotation_physical.png`、`tests/fixtures/rescue_dialogue_physical.png`。

上述文件部分包含早于本轮的WIP/前置功能；仍必须按本轮增量选择，不能整体暂存已有脏文件。224项相关测试与编译/差异检查通过；尚未暂存或提交。当前桌面助手已重启到新面板，用户配置仍视为现有本地配置，不作为代码提交的一部分。外层规格/记录不在内层代码仓库中。

2026-10-23 本轮增量为 `util/RescueDuelEntry.py`、`duel_module/RescueDuel.py`、`tests/test_rescue_duel.py`：无副本时先召唤，普通许可行定位替代盲偏移点击，增加完整召唤及失败/暂停回归。实现阶段137项相关回归通过。人工截图证据仅保留在外层 `.trellis/tasks/10-19-rescue-secondary-duel/research/screenshots/`，不作为新增代码素材。未暂存或提交；下述既有未识别差异及前置依赖约束仍适用。

`救援决斗优先尝试下方额外入口`

仅纳入本次入口选择及回归测试的差异：

- `util/RescueDuelEntry.py`（新增）
- `duel_module/RescueDuel.py`（本次入口接入差异）
- `duel_module/SpecialEventDuel.py`（本次救援分流差异）
- `tests/test_rescue_duel.py`（新增）
- `tests/test_special_event_duel.py`（本次新增救援回归差异）

`RescueDuel.py`、`SpecialEventDuel.py` 和特殊事件测试中已有此前的修改；提交时需要按本次差异选择，不能直接把整个工作区或暂存区一起提交。

## 原有修改与前置依赖

下面清单除上述本次差异外均保留，不自动包含在工作提交中。已有暂存图片等也不应被本次提交带入。

本次代码复用了工作区已有的 `util/TaskControl.py` 等尚未提交的前置改动。只提交本次差异不会形成一个与这些前置改动无关的独立版本；如需完整可独立运行的提交，需另行确认前置改动的提交范围，不能静默纳入。

```text
AM .gitIgnore
 M README_MAIN_FILES.md
 M SkillUtils.py
 M config/Config.py
 M config/config.txt
 M constant/CommonConstants.py
 M constant/PortalConstants.py
 M constant/SpecialEventConstants.py
 M duel_module/BaseDuel.py
 M duel_module/DuelistKingdomDuel.py
 M duel_module/PasserDuelV2.py
 M duel_module/PortalDuel.py
 M duel_module/RescueDuel.py
 M duel_module/RewardExtract.py
 M duel_module/SpecialEventDuel.py
 M duel_module/TagDuelTournamentDuel.py
 M duel_module/WaveDuel.py
 M gui/YugiohGUI.py
AD img/guojifu/common/Snipaste_2026-05-22_19-14-38.png
A  img/guojifu/common/double_level_up.png
A  img/guojifu/common/duel_orb.png
AM img/guojifu/common/juedouzhu.png
 M service/EventDispatcherService.py
 M util/ClickUtils.py
 M util/CommonUtils.py
 M util/DuelUtils.py
 M util/EventUtils.py
?? __pycache__/
?? config/__pycache__/
?? constant/CardJewelConvertConstants.py
?? constant/DuelDominationConstants.py
?? constant/DuelistRoadConstants.py
?? constant/__pycache__/
?? duel_module/CardJewelConverter.py
?? duel_module/DuelDominationDuel.py
?? duel_module/DuelistRoadDuel.py
?? duel_module/__pycache__/
?? gui/__pycache__/
?? img/guofu/card_convert/
?? img/guojifu/common/map_mode/
?? "img/guojifu/duel/portal logos/insufficient_items.png"
?? "img/guojifu/event/duel domination logos/"
?? "img/guojifu/event/duelist road logos/"
?? "img/guojifu/event/special event logos/goto_appearance_location.png"
?? service/__pycache__/
?? tests/
?? util/FeishuNotifier.py
?? util/MapPageDetector.py
?? util/RescueDuelEntry.py
?? util/TaskControl.py
?? util/__pycache__/
```

## Trellis 记录

任务需求、离线证据和代码约定已保存在外层工作区的 `.trellis/`。外层目录当前不是 Git 仓库，这些记录不在上述内层代码仓库提交范围内。

## 确认后操作

仅执行用户确认的工作提交，不推送；保留不属于本次任务的修改和原有暂存内容。提交确认来自 `.trellis/workflow.md` 的 3.4 步骤，要求先展示计划并取得一次确认。

