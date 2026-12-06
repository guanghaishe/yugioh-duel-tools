# 决斗者之路技术设计

## Architecture

- `constant/DuelistRoadConstants.py` 单一管理活动页、`Roulette Start` 等模板路径。
- `duel_module/DuelistRoadDuel.py` 继承 `BaseDuel`，仅实现活动特有的准备阶段和“返回活动页即停止”的结算阶段。
- `gui/YugiohGUI.py` 负责功能选项、调度映射和按次数循环，不承载游戏页面逻辑。
- `tests/test_duelist_road.py` 通过 mock 验证状态转移，不依赖实际桌面。

## State Flow

```text
activity page
  -> duel button already visible -> ready
  -> Roulette Start visible -> click once -> bounded wait -> ready
ready -> click duel -> advance dialog -> select Hard -> click Auto Duel
  -> BaseDuel.in_duel
duel result -> repeat Hao/dialog actions -> Roulette Start detected
  -> round complete
```

## Contracts

- `prepare()` 成功时设置初始“决斗”按钮位置，失败时设置 `runtime_context.duel_success_flag = False`。
- 准备阶段先检查决斗按钮，后检查 Start，以支持上次启动后中断的恢复场景。
- `before_duel()` 覆写通用实现，分别对“对话/困难”和“自动决斗/真正入场”设置有界等待，避免把遮罩后仍可见的初始决斗按钮误判为自动决斗。
- `after_duel()` 不能以始终在背景可见的活动页标题为终态；必须在每轮操作前检查 `Roulette Start`，未出现时优先点击“好”，再处理对话快进或普通对话。若当前帧没有识别到任何控件，则复用最近一次已识别的结算位置（初始使用决斗结束按钮位置）推进动画。该方法不提供 Back 动作。
- 所有等待循环由常量限制尝试次数，并使用现有 `duel_success_flag` 报告失败。

## Image Assets

- 从参考截图中确定性裁切原始像素，保存在 `img/guojifu/event/duelist road logos/`。
- 活动页标识使用两个截图都稳定出现的页面标题；Start 标识使用初始状态截图中的中心按钮。
- 初始决斗按钮和困难选择后出现的决斗标签均使用现有 `DuelUtils.get_duel_logo_loc()`，识别到标签即点击；对话复用 `CommonConstants`，“困难”使用新参考截图中的活动专用模板。

## Compatibility And Rollback

- 只新增模块、常量、图片和 GUI 分支，不修改现有选项的 key 和工作线程方法。
- 若活动 UI 更新导致识别失效，只需替换该活动目录下的模板图，不需改变流程代码。
