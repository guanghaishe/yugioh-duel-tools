# 副本与救援轮换设计（2026-10-23已批准）

## 2026-10-26 可选决斗盘

- Tk BooleanVar -> Config.rescue_duel_use_duel_disk -> UTF-8 INI同名键 -> RescueDuel实例冻结 use_duel_disk。仅面板work显式将策略传给自己的入口选择；默认事件不启用。
- Observation增加单行决斗盘已确认、可用Use坐标/禁用状态；独立名称素材与单行弹窗几何确认物品，复用现有蓝/灰按钮状态检测，不识别可变额外入口。
- 支持弹窗策略在首次已开弹窗/下方试点后共享：关闭时沿旧路径；开启且明确可用时新鲜观察后一次Use，随后有界观察推进且绝不回放Use；明确禁用才关闭回普通入口；未知阻止输入。
- 资源输入采用TaskControl generation guard和cooperative sleep，暂停重新观察坐标，取消传播。单行决斗盘与两行召唤资源互不授权。

## 已发起救援的等待上下文交接

匹配证据属于本次请求，不能仅保留在wait_for_rescue_entry的局部started变量中。BaseDuel在匹配结束后回到活动页时，须把已提交请求的上下文传递给重新定位/等待流程，使长时间无可操作控件的帧继续等待。返回状态区分准备和已经进入/结束决斗，沿BaseDuel既有战斗/结算阶段交接，不能把胜利“好”归类为旧救援结算异常；使用专属决斗证据加现有结束控件，不能仅凭通用确认按钮。保持未授权未知页面的有限初始查找、错误传播、暂停代次守卫和成功结算后才计数。

## 首次召唤入口点击未推进

open提交入口点击后只进入等待弹窗状态，不代表弹窗已经打开。在permit阶段、物品尚未使用时，连续正向确认仍为干净待召唤活动页才允许重新定位入口，合计最多3次。结算恢复和普通未推进共用同一入口预算；弹窗/出现/自己的入口等前向状态优先，遮挡、未知和暂停跨代重置确认。资源Use一旦提交则不再允许入口重试；保持原资源状态和结果恢复逻辑。耗尽预算后提供针对入口未打开的原因，不伪报物品不足。

## 2026-10-25 无立即召唤入口的活动页

观察结果增加明确的“召唤条件未满足”状态：归属、无遮挡和专属寻找副本头目的说明需同帧确认，并排除已识别的自己的副本入口、立即召唤入口及覆盖层。采用专属说明原生模板，与已确认救援栏目或旧版专属救援按钮按原生几何对齐，保持原识别阈值，不把单纯缺少按钮当状态。该状态可结束结算和活动观察，但不授权自己的入口/资源输入。调度在启动、战前观察和战后结算时转 rescue_only，清理活动副本批次标记，按原无限匹配和成功场数逻辑持续救援；新实例重新检查。特殊事件的默认召唤行为不自动加入持续救援。

## Boundaries and Data Flow

- Tk X输入 -> Config.rescue_duel_summons_per_rescue -> UTF-8 INI `[Settings]`同名键 -> 新RescueDuel实例冻结本次X。缺失/无效配置加载1，保存/启动必须正整数。
- RescueDuel维护本次阶段/计数；RescueDuelEntry提供同帧观察及指定入口策略；BaseDuel保留对话/战斗/结算。
- 通过明确策略区分面板轮换与SpecialEvent默认行为，避免通用入口自动召唤绕过救援调度。
- 活动页结算保留采用救援实例 `_keep_post_duel_page` 等局部接入：先清理结算覆盖层，再正向确认活动页，避免返回地图中断轮换。

## State Machine

- startup_owned：首次观察有自己的副本则逐场完成至已确认待召唤；该副本不占新召唤配额。随后rescue；没有自己的副本直接rescue。
- rescue：反复重新观察、点击已定位救援按钮。进入本次匹配后，没有可继续控件时只轮询等待，不超时、不跳过。对话/准备优先于背景按钮；成功结算一场转owned_batch，批次计数0。
- owned_batch：无自己的副本时只召唤一次并确认出现；该副本尚在则继续打。完成副本并正向确认待召唤后计数+1，达到X转rescue。
- work每次最多成功完成一场决斗；GUI成功返回后计一次总场数。失败必须终止，不得正常返回而误计成功。总场数达到时即退出，不强行完成批次。
- 暂停保留阶段；停止中断所有等待；新启动重新初始化。运行阶段不持久化到配置。

## Observation and Input Contracts

- 扩展观察结果提供自己的入口、待召唤、救援栏目按钮及推进状态；救援按钮限制在已确认救援栏目，不能把自己的可变名称额外入口当救援。
- 必要时在已确认活动内有界滚动找救援栏目，操作前检查点、操作后重新捕获；找不到不等于空列表，不自动切回召唤。
- 发起已确认救援后，捕获成功但没有可继续控件的帧允许继续等，不需识别等待动画所有文字。仅对正向已定位的入口/对话/准备输入，未知帧不盲点。
- 捕获/匹配库/输入异常仍停止；等待使用TaskControl，可暂停/停止。暂停跨捕获/输入重新定位，已提交召唤及物品使用不因暂停重发。
- 自己的副本保留+90原生像素单次试点、决斗盘默认关闭/面板可选使用、普通入口回退和两行召唤弹窗下行许可定位。

## Compatibility, Failure and Rollback

- 缺少X的旧配置无需迁移，其他字段保持；运行中保存X只影响下次新启动。
- 面板普通许可不足时允许高等级召唤，两者明确不足才转持续救援；未知或召唤使用后未推进仍停止，不冒充耗尽。本次已发起救援等待无超时。
- 只修改Config、GUI、救援模块/入口工具及关联测试；必要时局部接入共享结算，不做无关重构。回退只回本轮增量，保留前次召唤修复和既有WIP。

## Verification Limits

实现阶段验证救援栏目定位、背景/覆盖层优先级和结算保留页。长时间等待用Events/状态模拟，分别披露真实Tk及实机自动救援/轮换是否完成，不以人工截图或模拟结果推断实机成功。

## 2026-10-24 覆盖层与等待补充

- Observation增加正常匹配、结果层及结果动作字段；具体“正在寻找”文字与对齐面板共同确认正常等待。匹配/结果层优先于对话、最终自动选项及所有背景活动控件，保持0.9阈值。
- BaseDuel在救援任务启动、对话/选项输入前后检查匹配；匹配不消耗入口/对话重试额度，退出后重新捕获，丢弃旧位置。非救援默认调用不触发新等待分支。
- 启动时已处于匹配的请求用本次RuntimeContext临时标记 `rescue_matching_pending` 交给救援work消费，避免恢复逻辑操作被遮挡的地图/准备界面；不持久化、不重新召唤，消费后清理。
- 结果层必须先处理Next/OK；仅有参战者标题但按钮尚未出现也保持阻挡。结算后连续多帧干净活动页才提交，出现晚到的结果层则重新计稳定帧；召唤前再次进行同样验证。
- 图像检测与实际own入口点击的边界也必须识别覆盖层，不能在前置验证后仍因迟到结果误点背景。

## Late results after summon input

The follow-up failure reaches a known results overlay after the summon-open input. Recovery must run in every summon stage, preserving whether permit use or appeared confirmation was already submitted. Drain only positive result actions, reobserve the continuation, and allow a bounded reopen only before permit spending and only on a positively confirmed no-boss page. Never replay permit use to recover a late result. Three clean preflight frames do not guarantee that no future result can arrive.

The primary fix is the preceding settlement gate: normalized template correlation accepts dimmed background controls. Validate an existing stable rescue structure as undimmed in the same frame, continue result Next actions through transitions, and accept only an unobstructed activity page. The user confirmed last Next directly returns to activity; no mandatory OK stage or fixed number of result pages. Summon recovery remains a fallback rather than the completion criterion.

## Interactive completed-rescue result

The green `完成救援！` banner is a positive forward result state requiring a click before participants/Next appears (confirmed live). Add a specific same-frame result classification/action before background controls. Share the existing per-battle result budget and fresh-generation guard; a persistent banner must not become an unlimited blind-tap loop. Passive dimmed frames without this positive cue remain waits, not clickable results.

## Optional permit prompt during summon

Live smoke reached the existing appeared cue directly after summon-open while the state machine still expected a permit dialog. Treat positively observed later success as forward progress and confirm it once after open; do not insist on replaying the optional intermediate permit UI or spending. The existing appeared template already matches0.999789. No detector expansion or threshold decrease is required.

## Owned-raid result cue

The own-boss victory shows blue `完成讨伐！`, while assistance shows green `完成救援！`. Both require forward input, both belong to the same bounded result drain, and each needs its own specific positive cue. Do not use the absence of one cue to infer an unobstructed page or authorize arbitrary taps. Actual two-battle smoke has exhausted its battle quota; only the current second settlement remains.

## 2026-10-25 召唤资源选择与持续救援

本轮用户授权覆盖历史禁止高等级召唤物品和资源不足停止的限制。既有普通许可优先；普通不可用时使用同弹窗上行高等级召唤物品。检测两行使用按钮的蓝色可用/灰色禁用状态，只在两个禁用状态均正向确认时宣布耗尽，未知状态仍停止。

`_summon_own_boss(allow_high_level=False)` 保留默认事件兼容；面板的 `summon_own_boss` 显式启用高等级召唤，返回 Observation 表示召唤成功，返回 None 仅表示两种物品耗尽、弹窗关闭且干净无副本页已确认。异常不返回 None。使用后仍等待 appeared/page，不因未推进改用另一物品。

调度增加 rescue_only 阶段：本次耗尽即转此阶段，一场成功结算后仍保持，不重新召唤或重置已完成的新副本计数。该阶段仅存本次实例；总场数、匹配等待和暂停停止语义保持。恢复启动时遗留支持物品弹窗只关闭、重新观察，再按原启动策略选择阶段。

上行召唤还需匹配其说明中的通用“高等级”特征，与已确认的上行使用按钮对齐；活动专用名称及图标不参与识别。下行可用仍优先普通召唤；上行通用特征未知不妨碍已确认的普通输入，但禁止高等级回退及耗尽结论。

## 2026-10-26 准备选项消失的阶段交接

正常匹配后短暂识别到准备页，不代表本次请求结束。`before_duel` 的同一次调用需要保留已确认匹配上下文，包括由 `_wait_for_duel_prompt` 内部处理匹配的路径；后续选项列表为空时重新观察，沿用 `wait_for_rescue_entry(confirmed_request=True)` 等待正向准备、对话或已结束战斗。未知帧不直接转换成成功，不在观察阶段计数。新一场准备重置此上下文，未确认请求和其他决斗类型仍走原失败边界。
