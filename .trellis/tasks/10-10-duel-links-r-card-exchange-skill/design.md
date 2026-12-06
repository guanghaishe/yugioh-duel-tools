# 固定坐标选择提交设计

## Default Path

`YugiohGUI.worker_card_convert` → `CardJewelConverter.run_selection(stop_event)` → `DesktopCardJewelAdapter` 的几何检查和像素输入方法。

GUI 先将运行次数归一为 1；后台只运行一批。用户已打开目标卡详情页，入口点击转换按钮后等待加载；调用者可用 `start_on_selection=True` 从副本页开始。

依次移动指针、下滚 5 次、点击 6×5 网格、点击转换，然后返回 `SelectionResult`。没有视觉检测，也不执行任何后续确认。

## Coordinate Contract

- 必须是完整可见、前台的 1099×648 游戏窗口。
- 所有固定点是窗口内像素；绝对桌面坐标由当前窗口左上角加像素计算。
- 每次输入前重新检查窗口标题、最小化状态、前台状态、尺寸及桌面可见边界。
- 网格横坐标 `(413,468,522,576,630,684)`，纵坐标 `(155,240,325,410,494)`，按行点击。
- 入口及末尾转换位置均为 `(549,624)`；滚动区域指针位置为 `(549,400)`。
- 仅支持主屏幕可见范围，不按比例缩放，不自动更改窗口大小。

## Cancellation and Result

每个输入前检查 `stop_event`；等待通过 `stop_event.wait(seconds)` 执行，取消可立即结束。适配器输入函数失败返回 `False`，流程记录当前步骤并停止，不在中途失败后提交。

`SelectionResult.submitted` 只表示末尾转换点击已发出；`clicked_copies`、`scrolls` 只统计成功发出的输入。它没有“宝玉转换成功”含义，也不会依据次数驱动下一批。

## Compatibility

旧 `run(rarity, rounds, stop_event)` 视觉状态机及配置稀有度字段保留，供明确需要该接口的调用者使用；它仍要求视觉资源。默认 GUI 完全不依赖视觉状态机或模板文件。现有兑换技能和 `CardTraderExchange` 保持原状。
