# 卡片转换：固定坐标选择提交

GUI 的“卡片转换”默认使用无视觉模板的 `CardJewelConverter.run_selection()`。

使用前先打开目标卡片的**详情页**，保持游戏窗口为 **1099×648**，完整位于主屏幕范围内且没有遮挡。功能会点击底部转换进入副本页、下滚 5 次、点击 30 个固定位置，再点击转换后停止。每次固定 1 批；运行次数会调整为 1。

固定窗口内像素由常量模块维护：

- 入口/提交按钮：`(549,624)`。
- 网格横坐标：`413,468,522,576,630,684`。
- 网格纵坐标：`155,240,325,410,494`。
- 先把指针移入 `(549,400)`，再执行 5 次独立 `scroll(-5)`。

窗口移动时，点击位置以当前窗口左上角平移；不会随窗口大小缩放。尺寸不符、窗口失去前台、输入失败或停止事件会结束当前批次，中途失败后不点击提交。

代码调用（沿用项目模块导入路径）：

```python
from duel_module.CardJewelConverter import CardJewelConverter

result = CardJewelConverter().run_selection(stop_event)
# 已经位于副本选择页时：
result = CardJewelConverter().run_selection(stop_event, start_on_selection=True)
```

`result.submitted` 只表示已发出最后的转换点击，不证明选中了 30 张或宝玉到账。功能不处理后续确认和“好”，不自动返回列表。稀有度、目标卡和初始页面由用户准备；固定位置操作不会检查卡片加工类型。

## 可选旧视觉接口

旧 `run(rarity, rounds, stop_event)` 保留筛选、排序和成功检测等行为，只有该接口要求 `TEMPLATE_FILES` 的完整资源。GUI 默认入口不调用 `ready()`、截图、模板匹配或 OpenCV，缺少此目录下的 PNG 不影响默认功能。

`captures/13_copy_selection_30_selected.png` 至 `captures/17_returned_list_after_success.png` 是此前实机校准来源；本次代码改动只经过 mock 测试，未再次执行实时游戏转换。

