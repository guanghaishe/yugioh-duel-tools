# 实施与验证计划

## 开始门槛

- [x] 用户同意创建任务并规划。
- [x] 已检查 GUI、停止事件、普通等待、卡片转换等待和超时监控。
- [x] PRD、设计、实施计划已完成，供用户审阅。
- [x] 用户在最终规划摘要之后回复“开始”批准实现；已执行 `task.py start`，任务状态为 in_progress。

## 实施顺序

### 2026-10-20 增量实施

1. 合并 GUI 控件并调整所有开始、暂停、继续、停止、正常/异常完成回调，保留线程身份检查。
2. 接入返回次数配置、条件启用输入与校验/保存，扩展 PortalDuel 结算策略和成功计数。
3. 更新行为回归、用户说明和规范；运行 GUI/控制器/传送门/配置及关联结算测试；模拟任务验证真实 Tk 控件。
4. 不提交、不暂存、不归档既有待确认的工作。

1. 按 trellis-before-dev 加载适用规范和复用指南；查看内层仓库 Git 状态，保护既有改动。根据 Trellis 执行路由加载实现/检查上下文。
2. 检索 11 个 GUI 入口的实际调用路径，列出 sleep、Event.wait、识图和直接输入位置。实现独立控制器、有效运行时钟、线程绑定、暂停等待及停止唤醒，并先测试其行为。
3. 接入 GUI 暂停/继续按钮、任务开始/结束状态及主线程状态更新，移除工作线程全局替换 time.sleep 的控制方式。
4. 迁移 GUI 可达普通等待和输入控制点，覆盖卡片转换的事件等待、技能获取直接滚动及轮次间等待。保留独立调用的原有默认行为。
5. 接入暂停感知的单轮超时监控，保留原预算及完成/超时锁契约；更新相关规范中计时实现和旧 sleep 恢复约定。
6. 编写行为测试：阻止后续输入且原进度恢复、多轮切换、暂停中停止、等待剩余量、异常结束、新任务重置和旧回调隔离、无关线程不受影响、监控暂停与完成竞态。
7. 执行 trellis-check；运行相关回归；用 mock 任务进行真实 Tk 界面冒烟验证并检查按钮布局。记录结果和未进行的游戏内验证，完成收尾。

## 验证方法

从内层 `yugioh_auto_duel/` 运行现有 unittest；先确认解释器及依赖可用。新增测试文件暂定 `tests/test_task_control.py` 和 `tests/test_gui_pause.py`。

```powershell
python -m unittest discover -s tests -p 'test_task_control.py'
python -m unittest discover -s tests -p 'test_gui_pause.py'
python -m unittest discover -s tests -p 'test_passer_duel_alert.py'
python -m unittest discover -s tests -p 'test_portal_duel.py'
python -m unittest discover -s tests -p 'test_card_jewel_converter.py'
python -m unittest discover -s tests -p 'test_base_duel_popup.py'
python -m unittest discover -s tests -p 'test_map_page.py'
python -m unittest discover -s tests
```

优先用可注入时钟和 Event 同步验证预算和线程先后关系，不使用长时间 sleep 或真实 45 分钟等待。完整回归只在迁移完成后执行；既有失败单独记录并判断是否相关。真实 UI 验证使用模拟任务，不触发实际游戏输入、卡片转换或飞书消息。

## 重点审查与回滚点

- GUI 状态只由主线程更新；结束通知与任务身份绑定。
- 停止必须唤醒所有暂停等待；取消异常不会被通用异常捕获吞掉。
- 任何直接输入或独立 Event.wait 遗漏均不满足全入口暂停验收。
- 完成、暂停、停止及超时回调竞争不重复告警，不进入下一轮。
- 若迁移造成回归，将控制器、调用点和 GUI 作为整体修复/回滚，不撤销无关的既有用户改动。
