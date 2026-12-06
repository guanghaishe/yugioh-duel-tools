# 固定坐标选择提交实施记录

2026-10-13 按用户最新要求缩小默认流程范围。

## Changes

- 常量模块集中固定窗口尺寸、30 个像素位置、滚轮步长、入口/提交位置及短等待时间。
- `run_selection()` 从卡详情页进入副本页，5 次独立下滚、30 次像素点击、点击转换后返回 `SelectionResult`；支持副本页直接开始。
- 桌面适配器加入无截图、无模板的窗口检查、像素点击、指针移动、滚轮输入。
- GUI 删除默认流程的稀有度控件及验证，强制单批并提示页面和尺寸前提；日志只报告选择提交。
- 旧视觉 `run()` 保留，已有历史流程测试继续通过。
- README、PRD 和设计同步为最新固定坐标契约。

## Verification

```powershell
.venv/Scripts/python.exe -m unittest yugioh_auto_duel.tests.test_config yugioh_auto_duel.tests.test_card_jewel_converter
.venv/Scripts/python.exe -m compileall -q yugioh_auto_duel/constant/CardJewelConvertConstants.py yugioh_auto_duel/duel_module/CardJewelConverter.py yugioh_auto_duel/gui/YugiohGUI.py yugioh_auto_duel/tests/test_card_jewel_converter.py
.venv/Scripts/python.exe .trellis/scripts/task.py validate 10-10-duel-links-r-card-exchange-skill
```

聚焦测试 55/55 通过，编译检查及任务上下文校验通过。覆盖无模板启动、精确动作顺序、5 次滚动和 30 点、当前窗口原点平移、不支持尺寸或可见范围、跳过入口、输入失败、停止事件及 GUI 单批提交语义。测试不点击真实桌面；未运行会访问真实桌面的已知问题全量测试集。

## Remaining Limits

本次未进行实时游戏运行。固定坐标不确认用户页面、卡片加工类型、选中数量或转换结果；末尾点击转换后不处理后续确认。
