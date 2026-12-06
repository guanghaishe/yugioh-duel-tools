from util.TaskControl import checkpoint, sleep as task_sleep
from util.TimeFormat import format_elapsed
import time
from functools import wraps

from config.Config import Config
from config.RuntimeContext import RuntimeContext
from constant import CommonConstants, SpecialEventConstants
from util import ClickUtils, CommonUtils, DuelUtils, EventUtils, MapPageDetector


class AppearancePopupError(RuntimeError):
    """出现信息弹窗无法安全关闭，需要停止当前任务。"""


class MapPageError(RuntimeError):
    """无法确认 HOME/WORLD 页面，禁止在错误页面继续任务。"""


class BaseDuel:
    APPEARANCE_POPUP_MAX_ATTEMPTS = 3
    MAP_PAGE_MAX_ATTEMPTS = 3
    NETWORK_RETRY_MAX_ATTEMPTS = 15
    POST_DUEL_RESULT_MAX_ATTEMPTS = 10
    DIALOGUE_RECOVERY_MAX_ACTIONS = 60
    DUEL_ENTRY_MAX_ATTEMPTS = 3
    END_POLL_INTERVAL = 5

    def __init__(self, config: Config, runtime_context: RuntimeContext):
        self.config = config
        self.runtime_context = runtime_context

    def check_before(self, func):
        """
        检查当前决斗状态是否正常
        :param func:
        :return:
        """

        @wraps(func)
        def wrapper(*args, **kwargs):
            # 检查环境是否正常
            if self.runtime_context.duel_success_flag is False:
                return
            # 执行原始方法
            return func(*args, **kwargs)
        return wrapper

    def duel(self):
        self.runtime_context.duel_loc = None
        for stage in ("prepare", "before_duel", "in_duel", "after_duel", "finish"):
            started = time.monotonic()
            print(f"[耗时] 决斗阶段 {stage} 开始", flush=True)
            try:
                getattr(self, stage)()
            finally:
                print(f"[耗时] 决斗阶段 {stage}：{format_elapsed(time.monotonic() - started)}", flush=True)
            if self.runtime_context.duel_success_flag is False:
                return

    def prepare_task(self):
        """任务入口先清除遮挡，再重置上一次任务留下的运行状态。"""
        self.runtime_context.rescue_matching_pending = False
        self._resume_matching_request = False
        if getattr(self.config, "duel_type", None) == "rescue_duel":
            if self._wait_for_entry_overlay():
                # This is an already requested rescue, including one waiting
                # above final options. Leave it for the rescue worker rather
                # than recovering its dimmed background as a map dialogue.
                self.runtime_context.rescue_matching_pending = True
                self.runtime_context.duel_success_flag = True
                self.runtime_context.duel_loc = None
                self.runtime_context.end_duel_loc = None
                self.runtime_context.special_event_file_name = None
                return
        self._dismiss_appearance_popup()
        if getattr(self.config, "duel_type", None) in ("bingo_gem_farm", "gift_box_gems", "duelist_road", "reward_extract"):
            # These workers validate their own starting page and overlays.
            self.runtime_context.duel_success_flag = True
            self.runtime_context.duel_loc = None
            self.runtime_context.end_duel_loc = None
            self.runtime_context.special_event_file_name = None
            return
        try:
            observation = MapPageDetector.read_map_page()
        except Exception as exc:
            self.runtime_context.duel_success_flag = False
            raise MapPageError("任务启动时页面识别异常，停止当前任务") from exc
        if observation.mode == "home" or observation.overlay in (
                "world_selector", "gift_received", "network_retry", "dialogue", "duel_prompt", "deck_review"):
            self._ensure_map_page("world")
        self.runtime_context.duel_success_flag = True
        self.runtime_context.duel_loc = None
        self.runtime_context.end_duel_loc = None
        self.runtime_context.special_event_file_name = None

    def _ensure_map_page(self, target):
        """使用窗口内、按比例归一化的 HUD 识别确认当前地图模式。"""
        if target not in ("home", "world"):
            raise ValueError(f"未知地图页面：{target}")
        started = time.monotonic()
        print(f"[耗时] 确认 {target.upper()} 页面开始", flush=True)
        try:
            return self._ensure_map_page_steps(target)
        finally:
            print(f"[耗时] 确认 {target.upper()} 页面：{format_elapsed(time.monotonic() - started)}", flush=True)

    def _ensure_map_page_steps(self, target):
        last_state = "未知"
        attempt = 0
        network_attempts = 0
        dialogue_actions = 0
        resumed_duel = False
        while attempt <= self.MAP_PAGE_MAX_ATTEMPTS:
            self._dismiss_appearance_popup()
            try:
                observation = MapPageDetector.read_map_page()
            except Exception as exc:
                self.runtime_context.duel_success_flag = False
                raise MapPageError("HOME/WORLD 页面识别异常，停止当前任务") from exc
            last_state = observation.summary
            print(f"地图页面识别：{last_state}")
            if observation.mode == target and observation.overlay is None:
                return
            if observation.overlay == "dialogue" and observation.overlay_action is not None:
                if dialogue_actions >= self.DIALOGUE_RECOVERY_MAX_ACTIONS:
                    self.runtime_context.duel_success_flag = False
                    raise MapPageError("恢复人物对话超时，停止当前任务")
                print("检测到未完成对话，继续对话后重新确认地图页面")
                if not ClickUtils.click_by_location(observation.overlay_action):
                    self.runtime_context.duel_success_flag = False
                    raise MapPageError("恢复人物对话点击失败，停止当前任务")
                dialogue_actions += 1
                task_sleep(1)
                continue
            if observation.overlay == "duel_prompt":
                if resumed_duel or observation.overlay_action is None:
                    self.runtime_context.duel_success_flag = False
                    raise MapPageError("未完成决斗恢复失败，停止当前任务")
                print("检测到未完成决斗，完成当前决斗和结算后再返回地图")
                self._resume_interrupted_duel(observation.overlay_action)
                resumed_duel = True
                continue
            if observation.overlay == "network_retry":
                if network_attempts >= self.NETWORK_RETRY_MAX_ATTEMPTS:
                    break
                network_attempts += 1
                print(f"检测到网络重试弹窗，点击重试后重新确认地图页面（{network_attempts}/{self.NETWORK_RETRY_MAX_ATTEMPTS}）")
                if (observation.overlay_action is None
                        or not ClickUtils.click_by_location(observation.overlay_action)):
                    self.runtime_context.duel_success_flag = False
                    raise MapPageError("网络重试按钮点击失败，停止当前任务")
                # Reconnection starts a fresh map check; earlier waits must not
                # prevent navigation. The network click budget remains global.
                attempt = 0
                task_sleep(3)
                continue
            if attempt == self.MAP_PAGE_MAX_ATTEMPTS:
                break
            attempt += 1
            if observation.overlay == "deck_review":
                if observation.overlay_action is not None:
                    print("检测到查看对手卡组弹窗，取消后重新检查地图页面")
                    if not ClickUtils.click_by_location(observation.overlay_action):
                        self.runtime_context.duel_success_flag = False
                        raise MapPageError("查看对手卡组弹窗取消失败，停止当前任务")
                task_sleep(1)
                continue
            if observation.overlay == "gift_received":
                if observation.overlay_action is not None:
                    print("检测到物品领取弹窗，点击「好」后重新检查地图页面")
                    if not ClickUtils.click_by_location(observation.overlay_action):
                        self.runtime_context.duel_success_flag = False
                        raise MapPageError("物品领取弹窗确认失败，停止当前任务")
                task_sleep(1)
                continue
            if observation.overlay == "world_selector":
                print("检测到遗留的世界选择菜单，收起后重新确认地图页面")
                if not ClickUtils.press_key("esc"):
                    self.runtime_context.duel_success_flag = False
                    raise MapPageError("收起世界选择菜单失败，停止当前任务")
                task_sleep(0.5)
                continue
            # 未确认模式时只等待；导航坐标由同一帧里的锚点和文字共同确认。
            if observation.mode is not None and observation.toggle is not None:
                print(f"检测到 {last_state} 页面，切换到 {target.upper()} 页面")
                if not ClickUtils.click_by_location(observation.toggle):
                    self.runtime_context.duel_success_flag = False
                    raise MapPageError(f"切换到 {target.upper()} 页面失败，停止当前任务")
            task_sleep(1)

        self.runtime_context.duel_success_flag = False
        raise MapPageError(
            f"无法确认已进入 {target.upper()} 页面（最后识别：{last_state}），停止当前任务"
        )

    def _resume_interrupted_duel(self, duel_loc):
        """Finish the pending ordinary duel without starting another task's prepare()."""
        self.runtime_context.duel_success_flag = True
        self.runtime_context.duel_loc = duel_loc
        self.runtime_context.end_duel_loc = None
        recovery = BaseDuel(self.config, self.runtime_context)
        for stage in (recovery.before_duel, recovery.in_duel, recovery.after_duel):
            stage()
            if self.runtime_context.duel_success_flag is False:
                raise MapPageError("未完成决斗恢复失败，停止当前任务")

    def _dismiss_appearance_popup(self):
        """清理遮挡剧情的出现信息，返回是否点击过关闭按钮。"""
        for attempt in range(self.APPEARANCE_POPUP_MAX_ATTEMPTS + 1):
            try:
                activity_loc = ClickUtils.get_img_location(
                    SpecialEventConstants.goto_activity_img, raise_on_error=True
                )
                if activity_loc is None:
                    # 出现信息也使用“前往出现的地方”，不能只识别“前往活动”。
                    activity_loc = ClickUtils.get_img_location(
                        SpecialEventConstants.goto_appearance_location_img, raise_on_error=True
                    )
                if activity_loc is None:
                    return attempt > 0
                close_loc = ClickUtils.get_img_location(
                    CommonConstants.close_button_img, raise_on_error=True
                )
            except Exception as exc:
                self.runtime_context.duel_success_flag = False
                raise AppearancePopupError("出现信息弹窗识别异常，停止当前任务") from exc

            # 两个按钮应在同一行，关闭位于活动入口左侧。
            if (close_loc is None or close_loc.x >= activity_loc.x
                    or abs(close_loc.y - activity_loc.y) > 30):
                self.runtime_context.duel_success_flag = False
                raise AppearancePopupError("出现信息弹窗的关闭按钮无法确认，停止当前任务")
            if attempt == self.APPEARANCE_POPUP_MAX_ATTEMPTS:
                self.runtime_context.duel_success_flag = False
                raise AppearancePopupError("出现信息弹窗连续关闭 3 次仍未消失，停止当前任务")

            print("检测到出现信息弹窗，点击关闭后继续原对话")
            if not ClickUtils.click_by_location(close_loc):
                self.runtime_context.duel_success_flag = False
                raise AppearancePopupError("出现信息弹窗关闭失败，停止当前任务")
            task_sleep(1)

    # 决斗开始前
    def _wait_for_entry_overlay(self):
        """Optional foreground wait; unrelated tasks retain their lifecycle."""
        if getattr(self.config, "duel_type", None) != "rescue_duel":
            return False
        from util.RescueDuelEntry import wait_for_matching_overlay
        return wait_for_matching_overlay(self)

    def _refresh_after_matching(self):
        """Reobserve after a known rescue request; never reuse its old target."""
        from util.RescueDuelEntry import (
            RescueEntryError, observe_rescue_page, wait_for_rescue_entry,
        )
        self._rescue_request_confirmed = True
        while True:
            observation = observe_rescue_page()
            if observation.matching:
                self._wait_for_entry_overlay()
                continue
            if observation.blocked:
                self.runtime_context.duel_success_flag = False
                raise RescueEntryError("救援匹配结束后仍有其他遮挡，停止当前任务")
            if observation.owner and not observation.rescue_progressed:
                # A request can return to the activity instead of entering a
                # battle. Retry its freshly observed rescue section, never
                # mistake that known page for loading or summon an own boss.
                return wait_for_rescue_entry(self, confirmed_request=True)
            self.runtime_context.duel_loc = observation.ready
            # Disappeared controls after a positively observed matching request
            # mean battle loading, just as disappearance after a final click.
            return not observation.rescue_progressed

    def before_duel(self):
        # Keep matching history through transient ready frames, including a
        # match handled inside _wait_for_duel_prompt, but never across battles.
        self._rescue_request_confirmed = False
        pending = getattr(self, "_resume_matching_request", False)
        self._resume_matching_request = False
        if self._wait_for_entry_overlay() or pending:
            if self._refresh_after_matching():
                return
        attempts = 0
        while attempts < self.DUEL_ENTRY_MAX_ATTEMPTS:
            if not self._wait_for_duel_prompt():
                return
            task_sleep(2)
            if self._wait_for_entry_overlay():
                if self._refresh_after_matching():
                    return
                continue
            returned_to_dialogue = False
            reobserve_options = False
            options_generation = checkpoint()
            option_locs = DuelUtils.get_all_duel_logo_locs()
            if (not option_locs and self._rescue_request_confirmed
                    and getattr(self.config, "duel_type", None) == "rescue_duel"):
                # A ready frame returned after matching can disappear during
                # the delay above because the game already started. Empty
                # options do not prove failure or success: inherit the request
                # and wait for fresh preparation or a positively observed end.
                from util.RescueDuelEntry import wait_for_rescue_entry
                if wait_for_rescue_entry(self, confirmed_request=True):
                    return
                continue
            for loc in option_locs:
                if self._wait_for_entry_overlay():
                    if self._refresh_after_matching():
                        return
                    reobserve_options = True
                    break
                if checkpoint() != options_generation:
                    # The foreground check can pause and resume without ever
                    # seeing a matching panel. Its fresh frame does not refresh
                    # the option list captured before that pause.
                    reobserve_options = True
                    break
                print(f"尝试点击决斗标签位置: {loc}")
                if not ClickUtils.click_by_location(loc):
                    self.runtime_context.duel_success_flag = False
                    print("决斗入口点击失败")
                    return
                task_sleep(2)
                self._check_duel_retry()
                if self._wait_for_entry_overlay():
                    if self._refresh_after_matching():
                        return
                    # Options returned after matching. Discard the entire old
                    # location list and retry freshly, without spending a retry.
                    reobserve_options = True
                    break
                if DuelUtils.get_duel_logo_loc() is None:
                    # Reconnection may restore dialogue. A vanished duel label
                    # must not send that dialogue into the battle-end wait.
                    if ClickUtils.get_img_location(CommonConstants.dialog_mark_img) is not None:
                        self.runtime_context.duel_loc = None
                        returned_to_dialogue = True
                        print("重试后回到人物对话，继续当前决斗准备")
                        break
                    self.runtime_context.duel_loc = loc
                    self.runtime_context.duel_success_flag = True
                    print("成功进入决斗")
                    return
            if reobserve_options:
                continue
            if not returned_to_dialogue:
                self.runtime_context.duel_success_flag = False
                print("未能进入决斗")
                return
            attempts += 1
        self.runtime_context.duel_success_flag = False
        print("决斗入口连续恢复后仍未进入决斗")

    def _wait_for_duel_prompt(self):
        if self.runtime_context.duel_success_flag is False:
            return False
        retry_cnt = 0
        dialogue_actions = 0

        #  点击对话框直到出现自动决斗图像
        while self.runtime_context.duel_loc is None:
            if self._wait_for_entry_overlay():
                if self._refresh_after_matching():
                    return False
                continue
            self._dismiss_appearance_popup()
            if self._wait_for_entry_overlay():
                if self._refresh_after_matching():
                    return False
                continue
            # A network dialog hides both dialogue and duel options. Recover
            # it before counting a missing dialogue, including after a restart.
            self._check_duel_retry()
            self._dismiss_appearance_popup()
            if ClickUtils.get_img_location(CommonConstants.dialog_mark_img) is None:
                self.runtime_context.duel_loc = DuelUtils.get_duel_logo_loc()
                if self.runtime_context.duel_loc is not None:
                    break
                print("没有找到对话框")
                if retry_cnt < 5:
                    retry_cnt = retry_cnt + 1
                    task_sleep(1)
                    continue
                else:
                    self.runtime_context.duel_success_flag = False
                    print("没有进入对话")
                    return False

            retry_cnt = 0
            if dialogue_actions >= self.DIALOGUE_RECOVERY_MAX_ACTIONS:
                self.runtime_context.duel_success_flag = False
                print("等待对话结束超时")
                return False
            task_sleep(2)
            if self._wait_for_entry_overlay():
                if self._refresh_after_matching():
                    return False
                continue
            print("点击对话框直到出现决斗标签")
            if ClickUtils.get_img_location(CommonConstants.dialog_fast_forward_img) is not None:
                print("点击对话框快进图标")
                clicked = ClickUtils.click_by_img(CommonConstants.dialog_fast_forward_img)
            else:
                clicked = ClickUtils.click_by_img(CommonConstants.dialog_mark_img)
            if not clicked:
                self.runtime_context.duel_success_flag = False
                print("对话点击失败，等待恢复当前流程")
                return False
            dialogue_actions += 1
            self._check_duel_retry()
            task_sleep(2)
            if self._wait_for_entry_overlay():
                if self._refresh_after_matching():
                    return False
                continue
            if ClickUtils.get_img_location(CommonConstants.cancel_img) is not None:
                print("点击取消按钮")
                ClickUtils.click_by_img(CommonConstants.cancel_img)
                task_sleep(1)
            self.runtime_context.duel_loc = DuelUtils.get_duel_logo_loc()

        return True

    def _check_duel_retry(self):
        CommonUtils.click_retry()

    def _get_end_duel_loc(self):
        return ClickUtils.get_img_location(CommonConstants.end_duel_img)

    def _fast_forward_duel_evaluation(self):
        """Click the score animation, or report that Next is already available."""
        while True:
            generation = checkpoint()
            location = ClickUtils.get_img_location(CommonConstants.duel_evaluation_img)
            if location is None:
                location = ClickUtils.get_img_location(CommonConstants.duel_evaluation_compact_img)
            if location is None or ClickUtils.get_img_location(CommonConstants.retry_img) is not None:
                return False
            next_loc = ClickUtils.get_img_location(CommonConstants.next_step_img)
            if checkpoint() != generation:
                continue
            if next_loc is not None:
                return True
            if not ClickUtils.click_by_location(location):
                return False
            print("点击决斗评价，跳过逐项计分动画")
            return True

    # 决斗进行中
    def in_duel(self):
        if self.runtime_context.duel_success_flag is False:
            return

        self.runtime_context.end_duel_loc = None
        end_checks = 0
        # 循环等待决斗结束
        while self.runtime_context.end_duel_loc is None:
            if self._wait_for_entry_overlay():
                if not self._refresh_after_matching():
                    # Re-preparation belongs to this same submitted request;
                    # before_duel resets its per-invocation history otherwise.
                    self._resume_matching_request = True
                    self.before_duel()
                    if self.runtime_context.duel_success_flag is False:
                        return
            self._check_duel_retry()
            self.runtime_context.end_duel_loc = self._get_end_duel_loc()
            end_checks += 1
            if self.runtime_context.end_duel_loc is None:
                print(f"未识别到决斗结束图标（第 {end_checks} 次），继续等待{self.END_POLL_INTERVAL}秒")
                task_sleep(self.END_POLL_INTERVAL)
        ClickUtils.click_by_location(self.runtime_context.end_duel_loc)
        print("决斗结束")
        # Use the transition wait to detect and skip scoring as soon as it appears.
        for delay in (0.25, 0.5, 1, 1.25):
            if self._fast_forward_duel_evaluation():
                return
            task_sleep(delay)
        self._check_duel_retry()

    # 决斗结束后
    def after_duel(self):
        self.runtime_context.duel_loc = None

        if self.runtime_context.duel_success_flag is False:
            return

        # 1. 点击奖励直到不存在奖励标志和出现奖励结束标志
        while DuelUtils.if_exist_reward() is True or DuelUtils.if_exist_end_reward() is False:
            flag = False
            task_sleep(1)
            self._dismiss_appearance_popup()
            if self._keep_post_duel_page():
                return

            # 检测双升图片和确定图片
            double_level_up_loc = ClickUtils.get_img_location(CommonConstants.double_level_up_img)
            if double_level_up_loc is not None:
                confirm_loc = ClickUtils.get_img_location(CommonConstants.confirm_img)
                if confirm_loc is not None:
                    print("检测到双升图片和确定图片，点击确定")
                    ClickUtils.click_by_location(confirm_loc)
                    flag = True
                    self._check_duel_retry()
                    task_sleep(1)
                    continue

            if ClickUtils.get_img_location(CommonConstants.next_step_img) is not None:
                ClickUtils.click_by_img(CommonConstants.next_step_img)
                flag = True
                print("点击下一步")
                self._check_duel_retry()
            elif self._fast_forward_duel_evaluation():
                continue

            hao_loc = DuelUtils.get_hao_loc()
            if hao_loc is not None:
                ClickUtils.click_by_location(hao_loc)
                flag = True
                print("点击好")
                self._check_duel_retry()

            if self._keep_post_duel_page():
                return
            if ClickUtils.get_img_location(CommonConstants.back_img) is not None:
                ClickUtils.click_by_img(CommonConstants.back_img)
                flag = True
                print("点击后退")
                self._check_duel_retry()

            if flag is False and ClickUtils.get_img_location(CommonConstants.dialog_mark_img) is None\
                    and ClickUtils.get_img_location(CommonConstants.guanqia_img) is None:
                # 什么都没点击到，并且没有出现对话框
                print("随便点击一个位置")
                ClickUtils.click_by_location(self.runtime_context.end_duel_loc)
                self._check_duel_retry()
            task_sleep(2)

        # 2. 剧情结束后仍可能出现参战者、宝箱和活动分数结算。
        while True:
            self._dismiss_appearance_popup()
            self._dismiss_post_duel_results()
            if self._keep_post_duel_page():
                return
            if ClickUtils.get_img_location(CommonConstants.dialog_mark_img) is None:
                break
            print("活动结束后点击对话框")
            if ClickUtils.get_img_location(CommonConstants.dialog_fast_forward_img) is not None:
                print("点击对话框快进图标")
                ClickUtils.click_by_img(CommonConstants.dialog_fast_forward_img)
            else:
                ClickUtils.click_by_img(CommonConstants.dialog_mark_img)
            self._check_duel_retry()
            task_sleep(1)

        if self.config.if_special_event_duel is True and EventUtils.if_exist_activity():
            self.runtime_context.special_event_file_name = EventUtils.get_activity_file_name()
            return

        # 3. 决斗结束后点击取消、关闭、后退
        while True:
            self._dismiss_appearance_popup()
            self._dismiss_post_duel_results()
            if self._keep_post_duel_page():
                return
            if not any(ClickUtils.get_img_location(image) is not None for image in (
                CommonConstants.cancel_img,
                CommonConstants.close_button_img,
                CommonConstants.back_img,
            )):
                break

            task_sleep(3)
            # 等待期间页面可能已切回传送门，点击后退前重新确认。
            self._dismiss_appearance_popup()
            self._dismiss_post_duel_results()
            if self._keep_post_duel_page():
                return
            if self.config.if_special_event_duel is True and EventUtils.if_exist_activity():
                self.runtime_context.special_event_file_name = EventUtils.get_activity_file_name()
            if ClickUtils.click_by_img(CommonConstants.cancel_img):
                self._check_duel_retry()
                continue
            task_sleep(1)
            if ClickUtils.click_by_img(CommonConstants.close_button_img):
                self._check_duel_retry()
                continue
            task_sleep(1)
            if self._keep_post_duel_page():
                return
            if ClickUtils.click_by_img(CommonConstants.back_img):
                self._check_duel_retry()
                continue
            task_sleep(1)



    def _dismiss_post_duel_results(self):
        """先完成后续结算，再允许识别活动入口或点击底层后退。"""
        for attempt in range(self.POST_DUEL_RESULT_MAX_ATTEMPTS + 1):
            self._dismiss_appearance_popup()
            try:
                next_loc = ClickUtils.get_img_location(
                    CommonConstants.next_step_img, raise_on_error=True
                )
                result_loc = next_loc if next_loc is not None else DuelUtils.get_hao_loc(
                    raise_on_error=True
                )
            except Exception as exc:
                self.runtime_context.duel_success_flag = False
                raise RuntimeError("决斗后续结算识别异常，停止当前任务") from exc
            if result_loc is None:
                return
            if attempt == self.POST_DUEL_RESULT_MAX_ATTEMPTS:
                self.runtime_context.duel_success_flag = False
                raise RuntimeError("决斗后续结算连续处理 10 次仍未结束，停止当前任务")
            print("处理决斗后续结算：" + ("下一步" if next_loc is not None else "好"))
            if not ClickUtils.click_by_location(result_loc):
                self.runtime_context.duel_success_flag = False
                raise RuntimeError("决斗后续结算点击失败，停止当前任务")
            self._check_duel_retry()
            task_sleep(1)

    def _keep_post_duel_page(self):
        """子类可在确认目标页面后结束结算，避免继续退出该页面。"""
        return False

    def prepare(self):
        pass

    def finish(self):
        print("决斗流程结束")
        self.runtime_context.duel_success_flag = True
        self.runtime_context.duel_loc = None
