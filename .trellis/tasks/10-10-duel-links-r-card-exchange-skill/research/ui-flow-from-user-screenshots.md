# 用户截图确认的卡片转换界面流程

## Evidence

用户于 2026-10-10 提供 5 张国服中文界面截图，确认以下交互顺序：

1. 卡片一览页顶部左侧的大箭头用于展开筛选/排序区域。
2. 展开后点击“筛选条件”进入“详细筛选”。
3. “稀有度”区域位于详细筛选弹窗较下方，初始视口不一定可见；必须在弹窗内向下滚动后再选。
4. 稀有度选项布局为：左上 `UR`、右上 `SR`、左下 `R`、右下 `N`；本功能只支持前三者。
5. 排序菜单中选择“排序：拥有数量”。
6. 排序菜单旁边还有独立的降序按钮，选择排序字段后仍需点击该按钮。
7. 完成后顶部摘要显示“排序：拥有数量（降序/仅拥有的卡片）”且“筛选：开启”。
8. 新增截图确认顶部摘要会明确显示“升序”或“降序”。排序方向按钮位于最右侧白色方块按钮的左边；若摘要不是降序，应点击该方向按钮并反复复查，直到文字变为“降序”。

## Design Consequences

- “进入详细筛选后直接点击固定稀有度坐标”不成立；流程必须先滚动并检测稀有度区域。
- “选择拥有数量”与“切换降序”是两个独立动作，不能合并为一次假设。
- 排序方向以顶部文字为准，不从卡片数量、列表外观或按钮图标推测；已经是降序时不应额外点击。
- 截图尺寸和裁剪范围不一致，整图绝对坐标不可直接用于实际窗口；应裁剪小模板并结合当前窗口/锚点定位。
- 展开箭头存在展开/收起两种方向，点击前必须识别当前状态。

## Source Image Paths

以下为本次会话中的临时来源，实施时应把需要的裁剪素材复制到项目资源目录，不能让运行时代码依赖临时目录：

- `C:/Users/Administrator/AppData/Local/Temp/codex-clipboard-465e799b-1cf6-4dc9-afa4-bbad554850f0.png`
- `C:/Users/Administrator/AppData/Local/Temp/codex-clipboard-5f0bc6ae-467c-4fba-9de9-4034406b54bd.png`
- `C:/Users/Administrator/AppData/Local/Temp/codex-clipboard-58767b7e-be1c-43cd-9f82-aa551d5a113b.png`
- `C:/Users/Administrator/AppData/Local/Temp/codex-clipboard-f9058623-e0f7-493c-a5e3-2730b05997d1.png`
- `C:/Users/Administrator/AppData/Local/Temp/codex-clipboard-b86680bd-098e-40f3-a016-8ff4da1c5117.png`
- `C:/Users/Administrator/AppData/Local/Temp/codex-clipboard-757141e2-8bfb-46ee-ad03-dbbbc3c7a106.png`
