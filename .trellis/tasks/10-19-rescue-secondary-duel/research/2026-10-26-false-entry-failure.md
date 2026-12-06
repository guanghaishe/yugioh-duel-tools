# 决斗已胜利但入口阶段报失败

## 本轮证据

- 用户附件 `codex-clipboard-edeb74d1-7cb7-45e5-a0d2-4caff2bb6d30.png` 原生尺寸 2464×1117。游戏显示胜利、保存重放与好；助手日志顺序为最终决斗选项点击、正常寻找等待、`未能进入决斗`，最后 `RescueEntryError: 救援决斗未完成，轮换进度未计入`。
- 该错误文字来自 `BaseDuel.before_duel` 的选项循环结束分支。`RescueDuel.work` 在成功标记为 False 时抛出后一个异常，因此未执行战斗结束和结算阶段，也未计入成功场数。游戏自身可在助手停止后继续自动决斗。
- 使用项目虚拟环境、真实生产 `_locate` 对附件游戏区域 `(0,0,1443,1117)` 离线执行 `detect_entry(rescuing=True)`：`battle_end=Point(475,1064)`，`ready=None`、`results=False`、`owner=False`。截图识别本身无需新素材或降低阈值。
- 原生灰度模板分数：保存重放 `0.9999979138374329`，位置 `(92,913)`、尺寸 178×40；结束按钮 `0.9999998807907104`，位置 `(431,1049)`、尺寸 89×31。
- 附件是报错后的静态状态，没有报错瞬间的连续帧，不能据此断言当时每次识别结果。进程版本/启动时间读取因 CIM 权限不可用，未确认运行中的助手是否加载当前源码。

## 验证边界

本轮只进行源码、离线图片及自动化测试；不执行游戏输入、资源使用、助手重启或提交。源码缺陷需先以状态化测试复现，再记录最小修复和回归结果。

## Bug Analysis

### 1. Root Cause Category

**B/D/E：请求交接、测试缺口与隐含假设。** 已确认匹配后 `_refresh_after_matching` 允许返回准备状态；此后 `before_duel` 重新扫描选项时，游戏可能已经进入战斗。旧实现把空列表直接解释为进入失败，且 `_wait_for_duel_prompt` 内部的匹配历史也不会传给这个分支。

### 2. Why Fixes Failed

此前测试覆盖匹配直接转入无控件加载、短暂活动页和最终胜利，但没有覆盖“匹配→短暂准备→下一次选项扫描为空”。因此单个 helper 的长等待修复未覆盖准备返回后的时间窗口。

### 3. Prevention Mechanisms

- `before_duel` 每次调用初始化 `_rescue_request_confirmed=False`，由 `_refresh_after_matching` 标记本次确认。仅已确认救援请求的空选项列表进入已有 `wait_for_rescue_entry(confirmed_request=True)`；未知帧不会直接成功，也不会盲点。
- `in_duel` 因匹配返回准备时，用已有 `_resume_matching_request=True` 显式交接，避免新准备调用重置同一请求。
- 两项新增状态化测试在修改代码前失败，日志包含尝试点击、正常匹配、未能进入决斗：`test_final_click_matching_transient_ready_then_long_loading_reaches_positive_end` 和 `test_matching_inside_prompt_wait_retains_request_after_ready_disappears`。修改后通过。

### 4. Systematic Expansion

九项新增测试覆盖超过旧限额的未知帧后正向结束、重新出现的准备坐标、嵌套对话等待、战斗中重新准备、单场结算后才计数、新调用不继承历史、无请求/其他任务负例、截图异常、暂停恢复及暂停中停止。完整相关回归及独立审查的最终结果另记验证记录。

### 5. Knowledge Capture

同步 `prd.md`、`design.md`、`implement.md` 和 `.trellis/spec/backend/rescue-rotation.md`；不引入模板或阈值变化。附件结束状态能识别，仍不能据此复原未记录的运行中间帧，亦不声称真实长匹配/完整轮换已验收。

## 最终验证

21模块421项回归通过（111.050秒），新模块9项全部通过；两个变更Python文件编译和目标空白检查通过。独立复查无可操作缺陷，并另行运行4个聚焦模块69项通过（14.258秒）。完整测试日志为 `2026-10-26-ready-transition-suite.log`。lint/type-check 工具及项目命令不可用，不计通过。未执行真实游戏输入、重启、暂存或提交。
