# Bug Analysis: 匹配请求跨等待helper丢失

## 1. Root Cause Category

- **B/E: Cross-Layer Contract / Implicit Assumption.** BaseDuel匹配交接重新进入入口helper，局部started重置为False，使本次已发起的请求重新受到初次查找的4次限额约束。
- 用户日志依次为尝试最终决斗选项、正向匹配等待、入口查找失败。截图2449×1121中游戏已胜利，助手停止。原始过渡帧未保留，不能断言具体哪一帧错误分类；已识别匹配后仍走入未发起查找是可由代码复现的缺口。
- 路径：`BaseDuel._refresh_after_matching` 看见owner活动页，调用 `wait_for_rescue_entry(self)`；该方法每次初始化started=False，后续无按钮/加载帧累计initial_polls并抛出截图中的错误。
- 原生离线裁剪(0,0,1394,1121)生产检测返回owner=False、results=True、result_kind=confirm、result_action=(427,1066)。现有end_duel模板匹配Box(380,1051,89,31)，但模板仅通用“好”，不能独自证明战斗完成。胜利页被一般确认识别解释，说明等待和实际战斗结束交接也需要正向专属证据。

## 2. Why Fixes Failed

既有无限等待只保存在单次helper内部；调用者此前等待过匹配，却未把已提交请求传给新helper。先前匹配->活动页回归立刻提供新救援按钮和READY，绕过了“活动页瞬时露出后长期无控件”的情况。之前召唤和未满足条件修复不覆盖这个生命周期边界。

## 3. Prevention Mechanisms

| Priority | Mechanism | Specific Action | Status |
|---|---|---|---|
| P0 | Contract | 在交接中显式传递本次已确认请求，无限等待范围不能被局部变量重置 | 已实现 |
| P0 | Forward state | 正向区分准备、已进入/结束战斗，交给原战斗和结算阶段 | 已实现 |
| P0 | Test Coverage | matching->短暂活动页->超旧限额空帧->READY/原生胜利，跨真实helper组合 | 修复前复现同样错误，修复后通过 |
| P0 | Safety | 未发起未知页仍有界；未知帧不盲点，错误不冒充等待，通用好不证明结束 | 保留并回归 |
| P1 | Control | 长等待及暂停中停止即时退出，不推进计数 | 保留并回归 |

## 4. Systematic Expansion

请求生命周期跨启动恢复、对话、最终选项、匹配和战斗；等待状态不能只在一个函数内成立。返回值需区分需要继续准备和已能进入战斗结束处理，避免既等待又漏接已完成的真实决斗。仅实际结算成功提交场数，不在看到匹配、失去控件或看到任意确认按钮时计数。

## 5. Knowledge Capture

更新rescue-rotation及相关quality约定，记录当前请求继承、状态交接和长等待组合测试。继续现有任务，不增加物品使用、不执行实机输入/助手重启、不提交既有WIP。

## 实现契约

GUI.worker_rescue_duel没有外部watchdog/超时，其他任务的定时器不影响救援。本轮采用显式 `wait_for_rescue_entry(..., confirmed_request=True)` 传递历史，返回False表示准备/对话，True表示本次已确认请求中的正向战斗结束，继续原before/in/after链且仅成功结算后计数。完成证据采用截图保存重放完整按钮178×40、原生框(41,915,219,955)，与既有好按钮配对、均要求无遮挡；不单靠通用好或侧栏推断战斗结束。

原生游戏夹具1394×1121未缩放，replay相关分数0.999999821。生产locator输出battle_end=(424,1066)、results=False；origin=(37,52)时为(461,1118)。新字段Observation.battle_end仅表示阶段交接，不计成功。独立复查未发现功能缺陷，增加结束控件变暗和配对搜索区裁切负例，最终新模块18项通过；其他活动默认行为保留。

最终完整20模块412项通过（64.711秒），0失败/错误/跳过；日志matching-handoff-full-suite.log。5文件编译及空白检查通过。无实机游戏输入、消耗或重启，源码需重启助手加载；未声称真实长时间匹配或完整轮换验收。
