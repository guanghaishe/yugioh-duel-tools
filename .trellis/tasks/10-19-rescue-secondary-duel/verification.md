# Verification — 2026-10-19

## 2026-10-26 本轮：高级副本可选使用决斗盘

- 救援功能面板新增“高级副本使用决斗盘”，默认关。Config缺失/无效布尔值关，保存/开始/关闭持久化，切换功能保留选择；新实例冻结本次策略。独立实现代理完成配置/Tk和相关测试，主会话完成物品识别/策略及状态测试。
- 单行支持物品以固定决斗盘名称、对齐Close/Use及蓝色按钮确认可用。开启后一次Use并有界等真实对话/准备，明确灰色关闭后普通入口，未知/失败/持续弹窗停止；默认关闭和特殊事件仍不消耗，召唤物品隔离。
- 用户原图2351×1086，原生游戏区域裁成1382×1086夹具；固定物品名素材75×25。标题/Use灰度相关分数0.96300/0.98580。独立生产pyautogui locator离线检查新图、旧单行弹窗和两行召唤弹窗通过，无测试mock及游戏捕获/输入。
- 完整相关回归：22模块 **446项通过**（69.388秒，无失败/错误/跳过），日志 `research/2026-10-26-duel-disk-regression.log`。包括20项新物品回归及9项真实Tk测试。独立trellis-check复查无可操作缺陷，另跑41项通过（5.961秒）。
- 11个Python文件编译通过；本轮快照目标差异空白检查通过。项目无配置的lint/type-check命令，Ruff/Flake8/mypy不可用，不声明通过。
- 已知启动恢复行为：work预观察会先关闭启动时已开的支持物品弹窗，再按既有额外入口单次试点应用开关；直接进入selector的初始弹窗按开关处理。不重复Use。
- 未进行真实游戏输入、消耗、决斗、助手重启或提交。源码需重启助手加载；现有可执行文件未重建/验证。保留所有既有WIP及任务进行中状态。PRD/设计/实施记录及独立规格 `backend/rescue-duel-disk.md` 已同步。

## 2026-10-26 本轮：实际已胜利却报入口失败

- 原生附件生产离线检测识别到 `battle_end=(475,1064)`；保存重放/结束按钮模板分数分别为 `0.999997914` / `0.999999881`。本轮不改识别素材或阈值。
- 修复前，两项状态化测试复现最终选项输入或嵌套准备等待内的匹配，经短暂准备页后选项消失，打印相同“未能进入决斗”并设置失败标记。
- 修复 `BaseDuel.before_duel` 本次匹配历史保留、空选项时的正向状态等待，以及 `in_duel` 重入准备的同场请求交接。新调用清除历史；未确认请求/其他任务不放宽；未知帧不盲点、不算成功。
- 新增 `tests/test_rescue_ready_transition.py`，9项测试通过。最终 **21模块421项全部通过**（111.050秒，无失败/错误/跳过），日志 `research/2026-10-26-ready-transition-suite.log`。两个变更 Python 文件编译、目标空白检查通过。
- 独立 `trellis-check` 未发现本轮可操作缺陷；另运行4个聚焦模块69项，通过（14.258秒），无额外修改。项目无配置的 lint/type-check 命令，虚拟环境未安装 Ruff/Flake8/Pylint/mypy/Pyright，不声明这些检查通过。
- 原图是失败后的静态画面，未记录运行中间帧；未能读取运行进程版本，不能声称当前助手已加载修复。未进行游戏输入、物品消耗、助手重启或提交；完整实机长匹配/轮换仍未验收。重启助手后才加载修改。
- 细节及根因复盘见 `research/2026-10-26-false-entry-failure.md`；PRD/设计/实施记录与救援规范已同步。

## 2026-10-25 本轮：匹配长等待跨helper交接

- 用户报告匹配可能很久不应结束，截图游戏已胜利，日志却是等待匹配后“未确认救援栏目中的救援决斗按钮”。修复前组合测试精确复现同一错误：_refresh_after_matching看到短暂活动页后调用新入口helper，局部started=False丢失已发起请求，100个无控件帧的第4次被初始定位限额截断。真实中间帧未保留，具体游戏过渡属于推断。
- 新显式 `confirmed_request=True` 跨边界传递；已提交救援/正向匹配后的等待没有时限，暂停/继续/停止有效。首次未知页面仍有界，捕获/输入异常仍停止。原生完成页配对保存重放与好、几何及双亮度确认，返回battle_end状态，按原before/in/after链继续而非在等待helper计数。旧救援结果及通用好不冒充本次战斗结束。
- 游戏原生夹具1394×1121，新replay模板178×40，相关分数0.999999821。独立真实production locator离线确认battle_end=(424,1066)、results=False；origin=(37,52)时正确平移为(461,1118)。无新阈值放宽。
- 新交接模块最终18项通过，含100+等待帧到准备/胜利、初始未知和旧结果负例、保存重放/结束控件缺失错位变暗裁切、暂停继续/暂停中停止、错误与单次实际结束/结算后计数。独立复查无功能缺陷，补2项原生负例。
- 最终完整 **20模块412项通过，0失败/错误/跳过，64.711秒**；日志 `research/matching-handoff-full-suite.log`。5个变更Python文件编译、跟踪差异及新增工具/测试空白检查通过。未配置或安装Ruff/Mypy，不声称lint/type-check通过。
- 无游戏输入、消耗、助手重启、暂存或提交；本轮是原生离线识别及状态化流程验证，没有真实长时间自动匹配/完整实机轮换验收。停止后重启助手加载源码。现有WIP和进行中任务保留。

## 2026-10-25 本轮：第一场后召唤入口未推进

- 用户新图显示第一场结束，第二次召唤1/7失败，实际仍在有“让它立刻出现”的干净活动页。真实production locator离线确认owner/clear=True、support=False、summon_unavailable=False，入口Box(582,631,88,33)；origin=(37,52)时点击目标(663,699)。保留1385×1176未缩放游戏区域夹具。
- 修复前状态化测试复现：第一次入口点击不切页，旧代码只等待物品弹窗并错误停止。未确定实机原始点击为何未推进，确认的是缺少恢复路径。代码仅在Use前连续3帧确认同代干净待召唤页后重定位入口，总共最多3次，普通未推进和结算恢复共用预算；未知/遮挡/暂停清空确认，Use及出现确认不重放。
- 区分入口始终未打开与已经观察到物品弹窗但物品状态未知；独立复查补记popup历史及回归，防止弹窗后来消失时错误声称从未打开。新增重试模块16项，兼容普通/高等级/免费出现、耗尽持续救援和默认事件逻辑。
- 首次完整回归发现1项旧横幅测试由固定帧序列自动打开弹窗，却要求多余的重开；改为首击被横幅拦截、处理后保持原页直到真实第二次入口点击的状态化测试，并保留3帧及单次Use/确认断言。没有为旧假设修改功能行为。
- 最终完整 **19模块394项通过，0失败/错误/跳过，33.671秒**，日志 `research/summon-open-retry-full-suite-final.log`。独立复查3模块63项、修正后的横幅模块12项通过；4个变更Python文件编译和空白检查通过。未配置Ruff/Mypy，不声称lint/type-check通过。
- 本轮无游戏输入、消耗、助手重启、暂存或提交。离线生产识图和模拟流程验证不能等同实机完整轮换验收；停止当前助手并重启后加载源码。任务和既有WIP保留。

## 2026-10-25 本轮：未满足召唤条件时持续救援

- 原生截图复现第三种活动页：寻找副本头目及链接率可见，自己的入口和“让它立刻出现”均无，旧结算逻辑错误超时。新增 `summon_unavailable` 和共享 `activity_state_known`，同帧确认专属提示与救援归属、位置及无遮挡，保留0.9阈值和覆盖层优先级。
- 活动观察、稳定结算、迟到结果恢复及保留活动页接入该状态。面板在启动、批次战前或成功结算后进入本次 `rescue_only`，不盲点召唤、不消耗物品，持续重新定位救援按钮/匹配等待。新副本完成至该页计一次，启动已有副本不计；失败不提交成功场数。源码和面板说明、任务文档、规格同步。
- 原生游戏夹具1403×1151，提示139×27、相关分数0.99999988。实际 production locator 离线确认 owner/clear/unavailable=True，upper/summon=None；origin=(37,52)时 rescue=(477,915)。新增20项测试覆盖原生/负例、结算、连续救援、默认事件及暂停停止。
- 主会话完整18模块 **377项通过，0失败/错误/跳过，58.093秒**。日志 `research/unmet-summon-full-suite.log`。5个变更Python文件编译通过；跟踪文件差异及新增工具/测试/研究文档空白检查通过。7项真实Tk设置测试单独及完整回归均通过；未执行当前助手的重启或游戏流程。
- 独立 `trellis-check` 复查通过，未发现功能缺陷；修正内部召唤方法的None说明，并补物品耗尽关闭后连续3帧无法召唤页面的测试。最终2模块47项通过，5文件编译/空白通过；相对于完整377项只增加文档说明和1项测试，没有功能源码改动。未配置/安装Ruff/Mypy，不声称通过lint/type-check。
- 没有游戏输入、物品消耗、暂存或提交。本轮离线原生识别及模拟调度验证，不代表实机连续自动救援已验收。助手停止后重启加载新源码；保留现有WIP和进行中任务。

## 2026-10-25 本轮：通用高等级召唤与耗尽后持续救援

- 普通召唤物品优先；普通按钮明确禁用后，使用同弹窗说明含通用“高等级”特征的上行物品。用户澄清不绑定当前活动物品名，代码、日志、面板使用高等级命名；名称/图标被替换或删除仍识别，通用文字缺失/错位不授权高级输入或耗尽。
- 支持标题、对齐两行Use、关闭按钮及蓝/灰/未知可用状态同帧确认；两者明确不足才关闭一次、确认3帧无遮挡无副本页，返回None切入本次rescue_only。后续连续救援，不每场重试召唤、不重复消耗；达到总成功场数停止，暂停/停止可用，新实例重置。默认特殊事件仍普通许可策略，单行决斗盘不使用。
- 原生游戏区域夹具1368×1115未缩放。实际production _locate离线返回普通许可禁用、high_level_use=(457,518)、close=(409,762)。新素材只含“高等级”3字66×25，相关分数0.999999642，不含活动名称/图标。
- 独立检查修复两项边界：最终观察不能绕过exhausted_page确认门；高等级文字搜索区被裁切至小于66×25时视为未知，不能使仍可用的普通召唤因模板尺寸错误失败。裁切复现平移-347px，修复后普通动作(92,678)、高等级None、耗尽False。
- 最终独立质量门：**17模块358项通过，0失败/错误/跳过，28.333秒**；7个变更Python文件编译和目标空白检查通过。未配置/安装lint/type-check工具，不声称通过。日志 `research/summon-items-full-suite.log`，细节 `research/2026-10-25-summon-items.md`。
- 本轮实机只读观察：助手窗口68008显示“暂停”，有任务运行，未关闭/重启。未启动新任务、未进行游戏输入或消耗物品；新增召唤及连续救援仅为离线原生图/模拟验证，完整实机轮换未验收。源码修改在停止当前任务并重启助手后生效。
- 无暂存/提交，全部既有WIP保留。本轮实现与复查完成，任务仍保留进行中，避免自动提交或归档既有未提交工作。

## 2026-10-25 Authorized live smoke, final result

- User explicitly authorized two real battles and ordinary permit use. Exactly two were entered and won: one assistance battle and one already spawned level1000 own-boss battle. Game defeat counter rose275->276->277. No third battle or further summon was attempted.
- First GUI run(total2,X10) automatically handled the retained pointsOK, entered assistance, won and cleared its results. It then reached a free level1000 summon directly, skipping Use, and exposed a missing state-machine branch. Existing template detected appeared at0.999789; native fixture retained. Fixed positive appeared continuation after submitted open, with no forced Use/reopen. Manually acknowledged that already-created prompt once to continue the same boss.
- Second GUI run(total1,X10) automatically entered/won that existing boss. Its blue `完成讨伐！` required a distinct result cue. Added the specific blue cue and tested it separately from green `完成救援！`; no confidence relaxation, timer increase or arbitrary unknown tap.
- After review, invoked **only** the existing guarded `settle_rescue_results` on the still-pending blue result. Initial kind had to becompleted_raid; no work/before_duel/in_duel/summon function was called. It completed5 observed result actions and returned `LIVE_SETTLEMENT_OK {"result_actions":5,"activity_clear":true,"success":true,"new_battles":0,"summon_calls":0}`. Fresh Computer Use snapshot confirmed fully bright activity and permits7263.
- Ordinary permits remained7263 throughout (the observed summon was free); no PDA or performance duel disk was used. Both actual battles completed, but this was **not** one uninterrupted two-work run: the free prompt was manually acknowledged and the final blue settlement was verified separately after the fixes. Full X10 cycle remains simulated, not a12-battle live claim.
- Final independent quality gate: **326 tests across16 modules pass** (25.360s),4 changed Python compile, target diff/explicit whitespace pass. Tests include free direct appeared, normal paid path, two green+ten blue X10 result actions, resource history, fresh pause/stop and native negatives. Lint/type-check unavailable.
- Final idle assistant restarted from projectvenv: window920084/process6248. X10 and total1000 persisted and visibly restored, startupstderr empty. No task left running. No staging/commits; unrelated WIP preserved.

Evidence: `research/2026-10-25-direct-summon-progress.md`, `research/2026-10-25-owned-raid-banner.md`, and their retained native frames/fixtures. Independent suite log: `research/blue-banner-full-suite.log`. Earlier approval rejection was resolved by the user's explicit authorization; the live battle quota is now exhausted.

## 2026-10-25 Interactive completed-rescue banner

- New failure is a green `完成救援！` result requiring input. The production detector formerly returned ownerTrue/clearFalse/resultsFalse, so the safe completion gate passively waited44 polls and stopped. Increasing that timeout would not advance it.
- Added specific `completed_rescue_banner.png`, native crop(145,433,618,538),473x105. It is a positive result action before Next/participants/background and uses existing fresh-generation/shared-budget handling. No resource or retry-timing changes.
- Native game-only fixture `rescue_completed_banner_native.png` is1334x1083, from the user's2335x1083 source. Best-match score0.99999988; other native states score below0.317. Independent production locator returns the banner center(380,484), or(417,536) at origin(37,52), safely within the cue; first-accepted production matching differs1pixel from highest-score test center.
- Failing-before actualwork+after_duel regression never advances the banner on a poll and reproduces the old timeout. New behavior clicks banner, participantsNext and lastNext before counting. X10 multiwork regression includes two interactive banners; negatives, simultaneousNext, shifted origins, persistentbudget, pause/stop and errors covered.
- Independent review found no further product issue: **318 tests across16 modules pass** (20.046s),4 changed Python compile and targeted diff/explicit whitespace checks pass. Lint/type-check tools/config unavailable.
- Manual live verification completed `banner -> participantsNext -> chestsNext -> bright unobstructed activity`, with permits remaining7263 and no new duel. Moving the partly off-screen game fully visible corrected clipped Computer Use target geometry; game size was preserved.
- Restarted idle assistant with the banner fix. Set2 battles for a bounded automatic smoke test, but automatic approval review rejected the Start click because explicit authorization to start real duels/spend normal permits was insufficient. No battle started; restored X10/1000 and asked the user for explicit two-battle authorization. Automatic cycle remains unverified pending that answer. No staging/commits; all earlier WIP preserved.

Command adds `tests.test_rescue_completed_banner` to the15-module list below. Detailed proof and manual sequence: `research/2026-10-25-completed-rescue-banner.md`; test logs: `research/banner-full-suite.log` and `research/banner-failing-before.log`.

## 2026-10-25 完整结算与无遮挡活动页

- 用户澄清真正顺序是上一场救援结算未点完就计为结束，随后点击召唤，才暴露参战者页面。最后一个Next直接返回活动页，没有必须出现的好按钮。
- 原生证据证明归属灰度相关匹配忽略变暗：正常结构亮像素保留约0.85以上，结算遮罩下仅约0.21。旧的连续3帧归属/背景按钮匹配不等于无遮挡。
- 旧实现失败回归：实际work+after_duel接收12次遮挡背景后，尚未处理任何结算动作就提交completed_duels=1。修复加入同帧activity_clear校验和跨结算调用共享的动作预算，所有Next/好处理完成并确认无遮挡活动页后才返回、计数、轮换。
- 召唤尝试之后出现Next/好会继续处理并重新观察；已提交许可使用/出现确认不重发。仅在使用许可前、恢复到明确待召唤页时，允许有界重开召唤。
- 新游戏区域夹具 `tests/fixtures/rescue_participants_after_rescue_native.png` 来自用户2509×1089原图，裁剪 `(0,0,1383,1089)`，不缩放，不含助手日志。
- 父代理独立干净进程使用真实生产locate检测：新夹具results=True、动作 `(426,1041)`；遮去标题和Next后owner=True但activity_clear=False；两个无遮挡原生夹具均activity_clear=True。无测试mock、桌面捕获或输入。
- 实现者15模块307项通过。独立检查未发现产品问题，补上X=10组合回归：12次实际work+after_duel模拟，每次包含12帧压暗过渡，走完首次救援、10副本、第二次救援；首次召唤被Next打断后恢复，11次开窗但许可和出现确认各恰好10次，结算未完成时不提交计数。最终 **308项通过**（13.693秒，无失败/错误/跳过），6个Python文件编译和目标差异/空白检查通过。没有配置或安装lint/type-check工具。
- 真实桌面仅观察并尝试两次明确Next，页面未建立后续推进；不能记作实机结算或完整自动轮换验收。没有许可消耗、没有启动新任务。已关闭空闲旧助手，通过项目虚拟环境重启新窗口526884，救援面板保留X=10、总场数1000、开始按钮空闲，启动stderr为空。未暂存/提交，保留原有WIP。

运行命令（内层仓库）：

```powershell
../.venv/Scripts/python.exe -m unittest tests.test_rescue_late_settlement tests.test_rescue_overlays tests.test_rescue_rotation tests.test_rescue_duel tests.test_special_event_duel tests.test_config tests.test_rescue_gui tests.test_gui_pause tests.test_event_utils tests.test_task_control tests.test_base_duel_popup tests.test_post_duel_results tests.test_portal_duel tests.test_dialogue_recovery tests.test_map_page -q
```

## 2026-10-24 当前增量：寻找等待与延迟结算

- 根因一：参战者/下一步覆盖层上，背景“让它立刻出现”仍能匹配；旧逻辑提前接受活动页并提交上一场。现同帧先检查结算层，连续3次确认干净活动页，实际召唤和自己入口输入前再次检查。参战者标题存在但按钮尚未出现时也阻止背景输入。
- 根因二：旧等待仅覆盖救援入口到准备页，遗漏最终选项后的寻找。现具体“正在寻找能够救援的决斗”文字与对应面板共同识别正常匹配，启动恢复、对话延迟后、最终选项前后、战斗等待均持续协作等待，不消耗入口重试额度。
- 寻找结束后丢弃旧坐标：返回选项重新定位，返回明确活动页重新发起救援，不将该活动页当成战斗加载；启动已有请求不重新召唤副本。
- 真实原生截图回归：`rescue_participants_late_native.png` 和 `rescue_matching_overlay_native.png`。保持0.9匹配阈值；文字缺少对齐面板、仅面板无文字等负例不认为匹配。
- 实现者验证14个相关模块293项通过；独立复查另外复现并修复暂停恢复后可能使用旧选项列表的问题，增加代次保护和移动目标回归。最终 **294项通过，0失败、0错误、0跳过**（11.812秒），含7项真实Tk测试；9个目标Python文件编译、目标差异及空白检查通过。
- 独立干净进程使用生产识图函数验证两张原生夹具均优先返回覆盖层，阻止背景召唤/对话/最终选项。生产Next中心为 `(531,1087)`，最高分模拟定位 `(531,1088)`，均在按钮内；该检查没有进行桌面捕获或输入。没有遗留功能发现。
- 全仓差异空白检查有未修改的 `config/config.txt:16` 既有EOF空行，未将其计为本次回归。未配置/安装lint/type-check工具，不声称通过。
- 本轮确认助手空闲、游戏在主界面后，关闭旧助手并用项目虚拟环境pythonw重启，新窗口ID为133702；救援面板X=1、开始按钮空闲，启动stderr为空。没有点击开始或进行新的游戏输入/完整自动对局。离线原图、状态/Events测试和真实Tk验证不能替代完整实机救援/轮换验收。
- 未暂存或提交；保留既有无关WIP。实现及检查context manifests验证通过。

运行命令（内层仓库）：

```powershell
../.venv/Scripts/python.exe -m unittest tests.test_rescue_overlays tests.test_rescue_rotation tests.test_rescue_duel tests.test_special_event_duel tests.test_config tests.test_rescue_gui tests.test_gui_pause tests.test_event_utils tests.test_task_control tests.test_base_duel_popup tests.test_post_duel_results tests.test_portal_duel tests.test_dialogue_recovery tests.test_map_page -q
```

## 2026-10-23 当前轮换交付：X个副本与救援1场

- 用户在最终方案后回复“开始”，批准X默认1、初始已有副本不占配额、每轮救援1场和匹配持续等待。
- 新增 `rescue_duel_summons_per_rescue` Config/Tk/INI贯通字段，保存和启动校验正整数；真实面板显示新X输入及轮换说明。
- 启动完成已有副本后救援；无已有副本先救援；随后X个新副本与救援1场轮换。同一副本多场只计一个新召唤，结算并确认待召唤页后提交计数；单次work最多一场，GUI总场数语义保持。
- 明确发起救援后持续重新定位/点击入口或等待，不超时跳过。暂停保留阶段，停止中断等待；对话和明确自动决斗选项优先于背景救援入口，通用决斗后缀不能认作准备状态。
- 局部结算钩子先清理参战者/宝箱/活动分数覆盖层，再正向确认并保留活动页。SpecialEvent默认入口不启用轮换。
- 两位实现者完成独立文件范围；检查者未发现产品代码问题，补充真实救援对话物理帧回归。最终11个相关模块 **224项通过**，其中 **7项实际Tk测试，无跳过**；10个目标Python文件编译、目标差异/显式空白检查通过。
- 未配置/安装Ruff、Flake8、Pylint、mypy、Pyright，不将lint/type-check记为通过。
- 原生像素回归覆盖救援按钮 `(969,1022)` 与自己的普通入口 `(972,651)`，保持0.9阈值，支持原点平移；原生真实救援对话帧证明进入对话后不再点背景救援按钮。
- 人工实机点击救援 -> 对话 -> 普通/自动决斗选项，然后点击返回恢复活动页；本轮未开战、未消耗物品，许可仍6535。匹配等待和完整自动多轮对局仍未实机验证，状态/Events模拟单独记录。
- 已关闭空闲旧助手，通过项目虚拟环境重启并用Computer Use确认新面板X=1、轮换说明完整可见、开始按钮空闲。第一次使用系统解释器启动因缺少项目依赖退出，已纠正；虚拟环境启动stderr为空。未自动开始任务。
- 详细人工/物理帧证据见 `research/rotation-native-observation.md`，界面验收截图为 `research/screenshots/rescue_rotation_gui_logical.png`。未暂存或提交，既有无关WIP保留。

运行命令（内层仓库）：

```powershell
../.venv/Scripts/python.exe -m unittest tests.test_rescue_rotation tests.test_rescue_duel tests.test_special_event_duel tests.test_config tests.test_rescue_gui tests.test_gui_pause tests.test_event_utils tests.test_task_control tests.test_base_duel_popup tests.test_post_duel_results tests.test_portal_duel -q
```

## 2026-10-23 follow-up: no active boss, summon before entry

- 根因：已确认救援页不代表自己的副本已出现；`upper=None` 的正常待召唤状态被入口选择器提前抛错，原清理副本流程无法到达。
- 共享入口选择现在先确认“让它立刻出现”，然后有界执行打开召唤弹窗、使用下行普通许可、确认出现提示，最后重新观察普通入口，沿用原有额外入口试点及回退规则。所有调用方共用该流程。
- 两行召唤弹窗采用独立的标题/关闭几何和下行 Use 模板范围；一行决斗盘弹窗仍只关闭，不使用。删除 `prepare_clear_copy` 原有无界图片点击和关闭按钮偏移点击。
- 新增16项回归，覆盖完整召唤、已有副本不召唤、假归属/普通入口缺失拒绝、上行PDA排除、资源输入不重复、暂停/停止及最后一次确认后的观察。
- 实现者运行七个相关 unittest 模块：**137项通过**（其中救援67项）；3个改动Python文件编译及目标差异/空白检查通过。没有配置或安装 lint/type-check 工具。
- 独立复查未发现新增问题、未改动文件；再次运行上述137项测试全部通过（2.826秒），编译、目标差异及显式空白检查通过。确认两行许可与一行决斗盘分流、一次输入、暂停/停止、所有调用方和末次操作后观察均满足约定。
- 人工实机已使用100个普通许可（6635->6535）召唤1000级副本，点击出现提示后普通及额外入口显示；未进行决斗。程序只读实机观察也确认当前页面 `owner=True, upper=(1290,1084)`。
- 人工流程不等同于修改后的程序自动召唤及完整对局验收；自动化回归使用状态模拟和原素材构造图片。逻辑截图仅作人工状态证据，保存在 `research/screenshots/`。详见 `research/no-active-boss.md`。
- 当前已运行的助手仍是旧进程，重启后加载新代码；未暂存或提交，既有工作区修改保留。

## 2026-10-22 follow-up: visible rescue section, clipped owner button

- 根因：普通入口仍可见时，原页面归属按钮可能位于可视范围外。不能用缺失的“救援决斗”按钮作为唯一归属依据。
- 修复：旧归属按钮识别保留，另用同帧对齐的救援栏目标题和专属说明确认页面；普通入口使用该布局独立的搜索范围。没有普通入口时仍停止，不把下方入口的“决斗”后缀误当普通入口。
- 保留阈值 0.9、下方试点一次、确认原页后普通入口回退、支持物品弹窗关闭优先、暂停后重新定位及未知状态停止。
- 本次失败截图已保留为不缩放的游戏区域夹具。新增截图回归先在旧实现上失败，修复后通过；模拟操作使用实际识别结果，仅点击 `(450, 781)` 一次。
- 实现阶段 7 个相关测试模块共 **121 项通过**；3 个变更 Python 文件编译检查及差异/空白检查通过。
- 独立复查未发现需修复的问题：再次运行 **121 项测试全部通过**，5 个相关 Python 文件编译通过；核对实际匹配库的原生与偏移坐标、素材范围及原有流程兼容性通过。
- 使用无测试 mock 的实际 `pyautogui.locate` 离线验证，得到普通入口 `(450, 691)`；原点偏移 `(37, 52)` 时为 `(487, 743)`。新素材取自附件救援栏目，不包含下方入口。
- 项目未配置、虚拟环境未安装 Ruff/Flake8/Pylint/mypy/Pyright，未声称运行这些检查。
- 本轮未进行实机截图或游戏点击，未暂存或提交。详细来源、匹配分数和回归证据见 `research/visible-rescue-section.md`。

## Follow-up verification: support-item popup

- 用户确认“关闭弹窗，改打普通决斗”。新增支持物品弹窗状态及对应关闭定位；关闭一次后重新确认页面，回退普通入口，不消耗决斗盘。
- 已打开的救援弹窗同样恢复；持续弹窗、未知状态、关闭失败及普通入口重新弹窗均有界停止。暂停后重新检测关闭目标，不复用旧坐标。
- 独立检查修复通用标题误接管其他活动的风险：启动时需同帧救援归属；试点后允许使用本次已确认的救援归属处理遮挡。未发现其他未修复问题。
- 实现/复查变更：`util/RescueDuelEntry.py`、`constant/RescueDuelConstants.py`、`tests/test_rescue_duel.py`，新增标题模板及游戏区域离线夹具。
- 最终相关回归 **115 项通过**：`tests.test_rescue_duel tests.test_special_event_duel tests.test_event_utils tests.test_task_control tests.test_base_duel_popup tests.test_post_duel_results tests.test_gui_pause`，使用 `../.venv/Scripts/python.exe -m unittest ... -q`。
- 六个相关 Python 文件编译及目标差异/空白检查通过。未配置或安装 lint/type-check 工具，未声称执行这些检查。
- 原始附件和保留夹具均定位关闭中心 `(402, 702)`；分数及夹具来源见 `research/support-item-popup.md`。
- 仅完成自动化及离线图片验证，未进行实机游戏点击。未暂存或提交；原有修改保留。

## Result

Implementation and independent review complete. No outstanding code findings. No live desktop capture or game input was performed.

## Product changes

- `util/RescueDuelEntry.py`: confirm rescue ownership and upper control in one exact game-window frame, probe `(upper.x, upper.y + 90)` once, wait for positive dialogue/ready progression, permit one freshly observed upper fallback only on the confirmed original page, fail on unknown/capture/detection/input errors. Pause-generation changes discard stale coordinates.
- `duel_module/RescueDuel.py`: reuse the selector in prepare, work, and clear-copy paths.
- `duel_module/SpecialEventDuel.py`: delegate rescue pages to the shared selector and normal BaseDuel preparation, including after dialogue and after the final allowed event-entry action.
- Tests: `tests/test_rescue_duel.py`, `tests/test_special_event_duel.py`.
- No runtime lower-button template, OCR, color, pixel-state, or enabled-state detector was added.

## Automated verification

From inner `yugioh_auto_duel` repository:

```powershell
../.venv/Scripts/python.exe -m unittest tests.test_rescue_duel tests.test_special_event_duel tests.test_event_utils tests.test_task_control tests.test_base_duel_popup tests.test_post_duel_results tests.test_gui_pause -q
```

Result: **92 tests passed**. Before the final integration fixes, both added special-event transition regressions failed and passed after correction.

Compilation of all five changed Python files with `compileall` passed. Targeted `git diff --check` passed. No configured lint/type-check commands or installed Ruff, Flake8, Pylint, mypy, or Pyright were found; these checks are unavailable and are not claimed as passed.

## Offline image evidence

`detect_entry(Image.open(user_attachment))` returns `owner=True`, `upper=(441, 616)`. The authorized relative probe would be `(441, 706)`. Existing templates match at native scale; see `research/screenshot-evidence.md`.

## Practical limits

- Real game progression, a disabled lower entry, and other event layouts remain unverified.
- Existing template scale and owning-page layout are assumed. The lower entry is not inspected to infer clickability.
- Working changes are preserved. No staging or commits performed. The repository contains prior unrelated working and staged changes and uncommitted dependencies; see `commit-plan.md` before any commit.
- Task remains in progress for the workflow commit-confirmation gate. Archive/journal wrap-up waits for that gate.
