# 轮换实施计划（2026-10-23已批准）

## 2026-10-26 可选决斗盘实施

1. 保存本轮前目标源码快照；本轮需求已明确，沿用进行中任务，不创建新任务。
2. 实现代理仅负责Config、Tk开关及其往返/真实Tk回归；主会话负责单行物品识别、入口策略、实例冻结、原生截图与状态化测试。保留其他WIP。
3. 新增开关默认关/开启一次使用/明确不可用回退/未知停止/不重复使用/暂停停止/默认事件及两行资源隔离回归。
4. 执行Trellis独立检查、救援相关测试、编译与本轮差异空白检查，同步规格及验证边界；不操作实机游戏或提交既有WIP。

本轮完成：面板开关/配置/实例冻结及原生单行物品策略已实现。22模块446项通过，独立复查另跑41项通过且无功能缺陷；11文件编译及目标空白通过。已用实际生产locator离线验证新旧单行弹窗与两行资源隔离。没有实机输入、消耗、重启、可执行文件重建或提交；重启源码助手加载，完整实机高级副本尚未验收。详细记录见verification.md。

## 2026-10-26 准备页到决斗状态的漏接

1. 对本次原生胜利附件离线执行生产检测，确认现有专属结束证据，无需改变模板与阈值。
2. 先用匹配→短暂准备→选项消失→长等待/胜利的状态化测试复现“未能进入决斗”，再保留本次准备调用内的已确认匹配请求，复用已有入口等待进行交接。
3. 验证嵌套对话等待、重新准备的坐标、无请求历史/其他类型负例、暂停停止和错误边界；执行相关完整回归并独立复查。更新规范与验证记录，不操作游戏、不重启助手、不提交既有 WIP。

完成：修复前两项回归复现相同误报，新增9项全部通过；最终21模块421项通过（111.050秒），独立复查无缺陷并另跑4模块69项通过。两个Python文件编译及目标空白检查通过。原生附件生产检测确认结束状态；未进行实机输入/重启/提交，运行版需重启加载，具体中间帧未记录。详见verification.md及本轮research。

## 已发起匹配长等待修复

1. 从日志定位matching->activity交接后的request context丢失，用状态化回归复现旧4次定位异常；保留最新胜利图原生游戏区域，核对已有识别结果。
2. 传递本次已发起请求并保持无超时等待；正向识别已进入/结束决斗并正确交接，保留未知启动和旧结算限制。避免增加全局无条件等待或盲点。
3. 验证长等待、准备和胜利两种后继、暂停重定位/停止、异常和未发起未知负例，独立复查后执行相关全量回归并更新规格。

本轮完成：修复前组合测试复现4次初始查找错误；显式继承已发起请求，等待无时限，原生完成页配对识别后交给既有战斗/结算流程。新增18项交接回归，独立复查无功能缺陷。最终20模块412项通过（64.711秒），5文件编译/空白检查通过；生产locator离线核对原生图成功。无实机输入/消耗/重启/提交，助手重启加载，完整实机长匹配仍未验收。详情见verification.md与research/2026-10-25-matching-context-handoff.md。

## 首次召唤点击未推进修复

1. 保留2334×1176原始失败截图的游戏区域，并用生产检测确认实际仍是待召唤活动页，无物品弹窗。
2. 先增加忽略第一次入口点击的失败回归；实现仅在使用资源前、正向稳定活动页上的有界入口重试和准确错误原因。
3. 覆盖正常/免费出现、延迟结果、未知/遮挡、资源使用后禁止重试、暂停重定位/停止、未知状态不降级持续救援；独立复查和相关全量测试，记录本次缺陷与既有验证缺口。

本轮完成：修复前状态化回归复现首击未推进错误；实现Use前三帧稳定页确认、最多3次入口尝试及准确错误原因。新增16项重试测试，独立复查修正popup历史诊断；旧横幅回归改成等待真实重开输入的状态化测试。最终19模块394项通过（33.671秒）、4文件编译/空白通过，生产locator离线验证通过。本轮未进行实机输入/消耗/重启/提交，需重启助手加载。详情见verification.md和research/2026-10-25-summon-open-no-progress.md。

## 2026-10-25 无立即召唤入口修复

1. 保留用户截图原生游戏区域，复现现有结算不接受该页面的问题；增加正向召唤条件未满足识别及负例。
2. 将该状态接入活动/结算的稳定页确认及面板 rescue_only 调度；保持资源输入、暂停重定位、匹配等待、成功计数和默认事件约束。
3. 执行原生离线、结算和多场调度回归，再做 trellis-check 及相关全量回归；更新规格和验证边界。不操作游戏，不提交既有 WIP。

本轮完成：新增正常无法召唤状态及持续救援分支，20项新回归覆盖原生失败图和状态转换。18模块377项全量通过，独立复查仅修正说明及增加1项测试，最终相关2模块47项通过；5文件编译/空白检查通过。原生production locator离线确认识别和偏移坐标正确。无实机输入/重启/提交，源码需重启助手加载。详细边界见verification.md。

## Gate

2026-10-23 用户在最终方案后回复“开始”，已批准执行；已加载trellis-before-dev并启动任务。保留所有既有无关工作区差异。

## Ordered Work

1. 快照工作区；读backend/frontend索引、task-control、portal-return-interval、quality及跨层指南，保留全部已有WIP。
2. 加Config/Tk X设置、正整数保存/启动校验、UTF-8持久化、旧配置兼容和实例冻结值，补往返/异常输入/真实Tk测试。
3. 加栏目内救援按钮定位和推进策略；分离观察与自动召唤，保留SpecialEvent默认语义，补误匹配/暂停重定位回归。
4. 实现startup_owned/rescue/owned_batch状态、对应副本完成后计数、一场work的成功/失败返回约定及总场数上限。
5. 实现持续点击/匹配等待、对话/准备优先及局部活动页结算保留；补等待超过旧轮数、暂停/继续/停止回归。
6. 验证X=1、X=3至少两个循环；已有副本、多场同一副本、总场数中途停止、新实例、资源不足和截图/输入失败。
7. 独立trellis-check复查修复，更新规格/验证记录并区分模拟、Tk、实机。提交另经确认，不纳入无关差异。

## Checks

从内层代码仓库运行：

```powershell
../.venv/Scripts/python.exe -m unittest tests.test_rescue_duel tests.test_special_event_duel tests.test_config tests.test_gui_pause tests.test_event_utils tests.test_task_control tests.test_base_duel_popup tests.test_post_duel_results -q
```

新GUI测试模块加入同组；变更Python编译、目标差异及空白检查。lint/type-check仅按项目配置及可用工具运行，不可用不算通过。

## Review / Rollback Points

- X字段贯通面板、Config、实例、INI；旧配置回归。
- 特殊事件默认兼容，救援栏目按钮不违反自己的可变名称额外入口禁止识别约定。
- 先结算覆盖层后活动页；重复观察不增加计数，取消/异常不进下一轮、不重复消耗。
- 回退仅本轮增量，不重置现有脏工作区；保留历史需求和证据。

## Completion

2026-10-23 实现与独立复查完成。224项相关测试通过，含7项真实Tk测试且无跳过；10个Python文件编译及差异/空白检查通过。已重启空闲助手并观察到新面板。完整自动实机轮换未验收；详细边界见verification.md。尚未暂存/提交，提交需另行确认，不自动纳入原有WIP。

## 2026-10-24 失败截图修复实施

1. 使用两张原生游戏区域夹具复现覆盖层与后台控件同时匹配，不降低阈值。
2. 识别正常寻找面板和参战者结果层，遮挡所有底层动作；追加原生/负例/优先级测试。
3. 覆盖Base启动恢复、最终选项点击前后及对话等待，匹配不超时消耗重试；结束后重新定位。检查匹配退回选项和转入加载两种路径。
4. 完善延迟结果层和稳定活动页确认，召唤前/实际入口输入前再次拦截迟到结果，验证计数不提前提交。
5. 保留暂停/停止、其他活动默认流程和物品限制。原11模块回归之外增加test_rescue_overlays、test_dialogue_recovery、test_map_page，独立复查后更新实测边界。

2026-10-24 完成：实现及独立复查通过；检查者额外修复最终选项列表跨暂停的旧坐标问题。14模块294项通过（含7项真实Tk、无跳过），9文件编译及目标空白检查通过。生产识图函数在独立进程核对两张原生失败帧通过。已用项目虚拟环境重启空闲助手，切到救援面板X=1，未点击开始、未实机完成自动对局。详见verification.md；未暂存/提交，保留既有WIP。

## Follow-up: late results inside summon

1. Reproduce the new participants frame with the production detector and retain an unscaled game-only fixture.
2. Add a failing post-open result regression, then recover results within each summon stage while preserving submitted resource actions and bounded retries.
3. Cover post-permit/post-confirmation results, persistent/header-only overlays, pause/stop and errors; verify X=10 rotation continuation without duplicate permit input.
4. Run the existing 14-module regression suite and independent trellis-check; update evidence and reload only an idle assistant if appropriate.

2026-10-25 complete: the primary completion gate now requires same-frame undimmed activity; it drains optional Next/OK pages and supports last Next directly returning to activity. Summon recovery preserves resource history. Independent review added an X=10 twelve-work/after_duel regression including intercepted first open, proving two rescue phases and exactly ten permit uses. Final15 modules308 tests pass;6 changed Python files compile and targeted whitespace checks pass. Native production-locator verification passes for the latest result, masked dim background and both clear layouts. Restarted idle assistant via project venv, preserved X=10/1000, did not start a task; no full automatic live-cycle verification. No staging/commits.

## Interactive completed-rescue banner

1. Reproduce the new native green banner result and retain a game-only fixture/specific cue; record the confirmed manual banner-to-participants transition.
2. Integrate its positive forward action into shared rescue result observation/drain, with fresh coordinates, existing budget and no background input.
3. Stateful regression must remain on the banner until clicked, then finish participants/Next before count or summon. Include pause/stop/errors/persistent banner and X10 combinations.
4. Run prior308 regressions plus new cases, independent review, native production-locator check and an appropriately bounded live continuation when feasible. Preserve all other WIP.

## Live direct summon progress

The user authorized the two-battle smoke. First rescue completed automatically and summon produced a level1000 appeared prompt, but permit stage ignored that success and stopped. Add a failing direct-progress regression using the native runtime frame, accept appeared after submitted open without repeating resource input, independently review and rerun relevant tests. Parent owns manual dismissal/current-boss continuation; only one real own battle remains in the approved quota, then restore1000/X10.

## Owned-raid blue completion banner

Both actual battles are now won. Add the blue completed-raid positive cue from the native runtime frame, click-required settlement and X10 own-boss regressions, independent checks. Parent finishes only the currently pending second settlement after review (no third battle/summon), then restores1000/X10. Keep green rescue cue, resource history, budgets and unknown safety intact.

Final2026-10-25: free summon and blue owned result fixes independently checked,326tests pass with4compile/targetwhitespace. Actual1rescue+1owned battle won; current blue settlement completed through the guarded existing production result helper(5actions,clearTrue,no battle/summon calls). Manual appeared acknowledgement and split runs disclosed; no uninterrupted2-work or12-battle live claim. Permits7263unchanged. Restored/persisted1000/X10 and reloaded idle GUI920084. No further live quota, no staging/commits. Detailed evidence in verification.md.

## 2026-10-25 本轮召唤物品回退实施

1. 使用既有进行中任务；保留当前 WIP 快照。实现代理负责入口检测/资源状态机及对应离线原生和行为测试；主会话负责调度、连续救援测试、GUI 说明和任务文档。
2. 原生失败图保留游戏区域并量测两行按钮；实现普通优先/高等级召唤回退/双禁用关闭并确认页面，未知与错误不能转耗尽。默认事件兼容。
3. 增加 rescue_only 调度与多场连续救援、新实例重置、不误计场次/召唤、错误保持停止验证。
4. 独立 trellis-check 审阅，执行救援及相关回归、编译/目标空白检查，更新规格和验证记录。无需提交或执行真实消耗/对局。

5. 用户澄清后统一高等级命名，新增说明中“高等级”通用素材；验证更换活动物品名称/图标不影响识别，通用说明缺失/错位拒绝高等级回退与耗尽，补生产离线图验证并重跑完整回归。

2026-10-25本轮完成：高等级通用特征与普通优先/资源耗尽持续救援已实现并独立复查。最终17模块358项通过、7文件编译/目标空白通过；生产离线原生图检查通过。复查修复耗尽关闭最终观察及裁切高等级cue尺寸边界。助手仍有运行任务，未重启、无游戏输入；停止后重启加载新版。未暂存提交。
