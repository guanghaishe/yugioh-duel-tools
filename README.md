# 游戏王决斗链接工具集

这个仓库收录两个可独立使用的 Windows 工具，面向《游戏王：决斗链接》（Yu-Gi-Oh! DUEL LINKS）玩家。

| 我想做什么 | 使用哪个工具 |
| --- | --- |
| 自动操作游戏界面，重复完成路人决斗、传送门或活动任务 | [自动决斗助手](yugioh_auto_duel/)通过截图识别界面并模拟操作。国际服提供图形界面，国服提供独立脚本。 |
| 在 Steam 版普通路人决斗中使用 9000 分配置 | [决斗评分工具](duel_score_trainer/README.md)连接本机游戏进程，修改对手 LP 和评分统计。兼容性取决于游戏版本。 |

## 启动自动决斗助手

国际服可从 [dist 目录](yugioh_auto_duel/dist/)打开 `DL决斗助手.exe`。从源码运行时，请先进入助手目录，以便程序找到配置和识图素材。

```powershell
cd yugioh_auto_duel
python main.py
```

国服入口为 [GuofuMain.py](yugioh_auto_duel/GuofuMain.py)。运行前检查文件末尾启用的任务，当前默认执行自动领取技能。国服和国际服的模块说明见[主文件说明](yugioh_auto_duel/README_MAIN_FILES.md)。

## 使用决斗评分工具

[评分工具使用说明](duel_score_trainer/README.md)列出了 Windows 成品、操作步骤和各版本的实测记录。选择成品时，请先核对说明中对应的 Steam 构建版本。

## 参与开发

两个工具分别维护源码、资源和测试。项目协作约定见 [AGENTS.md](AGENTS.md)。[.codex](.codex/) 提供 Codex 配置和钩子，[.agents/skills](.agents/skills/) 存放项目技能。Claude Code 通过 [CLAUDE.md](CLAUDE.md) 读取同一份协作约定。开发流程、代码规范和任务记录位于 [.trellis](.trellis/)。
