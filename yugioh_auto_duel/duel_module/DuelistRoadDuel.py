import subprocess
import sys

import pyautogui

from constant import CommonConstants, DuelistRoadConstants
from duel_module.BaseDuel import BaseDuel
from util import ClickUtils, DuelistRoadArea, MapPageDetector
from util.DuelistRoadVision import RoadFrame
from util.TaskControl import checkpoint, sleep as task_sleep


class DuelistRoadDuel(BaseDuel):
    ACTIVITY_PAGE_RETRIES = 5
    ROULETTE_START_ATTEMPTS = 2
    ROULETTE_RESULT_RETRIES = 30
    DUEL_SETUP_RETRIES = 30
    AUTO_DUEL_RETRIES = 30
    DUEL_ENTRY_RETRIES = 15
    PREPARE_RECOVERY_RETRIES = 8
    AFTER_DUEL_RETRIES = 120
    NETWORK_RETRY_MAX_ATTEMPTS = 15
    RETRY_INTERVAL_SECONDS = 1
    AREA_SWITCH_RETRIES = 12
    AREA_LOAD_RETRIES = 20
    # PyAutoGUI forwards raw wheel deltas on Windows, where one notch is 120.
    AREA_SCROLL_UP = 240 if sys.platform == "win32" else 2
    _unavailable_next_area = None
    _last_area = None
    _area_transition_pending = False
    _story_pending = False
    activity_scale = 1.0

    def __init__(self, config, runtime_context):
        super().__init__(config, runtime_context)
        self.switch_area = config.duelist_road_switch_area
        self.laps_before_switch = config.duelist_road_laps_before_switch
        self.insufficient_keys = False

    def _read_frame(self):
        while True:
            generation = checkpoint()
            frame, origin = MapPageDetector._capture_game_frame()
            if checkpoint() == generation:
                return RoadFrame(frame, origin, scale=self.activity_scale)

    def prepare(self):
        self.insufficient_keys = False
        self.runtime_context.duel_success_flag = True
        self.runtime_context.duel_loc = None

        if not self._wait_for_activity_page():
            message = self._fail_area_transition_or("未识别到决斗者之路活动页，请先打开活动页")
            raise RuntimeError(message)
        if self.insufficient_keys:
            return

        for attempt in range(self.ROULETTE_START_ATTEMPTS):
            duel_logo_loc, roulette_start_loc = self._wait_for_round_entry()
            if not self.runtime_context.duel_success_flag:
                return
            if duel_logo_loc is not None:
                print("检测到已有决斗按钮，跳过转盘启动")
                self.runtime_context.duel_loc = duel_logo_loc
                return

            if roulette_start_loc is None:
                message = self._fail_area_transition_or("未找到 Roulette Start 或决斗按钮，结束本轮")
                if self._story_pending or attempt > 0:
                    raise RuntimeError(message)
                return

            print("点击 Roulette Start" if attempt == 0 else "区域结算结束，重新点击 Roulette Start")
            if not ClickUtils.click_by_location(roulette_start_loc):
                self._fail("点击 Roulette Start 失败，结束本轮")
                return

            for _ in range(self.ROULETTE_RESULT_RETRIES):
                generation = checkpoint()
                frame = self._read_frame()
                # A late settlement can replace the entry after Start was seen.
                if self._dismiss_area_complete(frame) or self._return_from_area_menu(frame):
                    task_sleep(self.RETRY_INTERVAL_SECONDS)
                    break
                if self._click_story_once(frame, generation, resume_dialogue=True):
                    task_sleep(self.RETRY_INTERVAL_SECONDS)
                    continue
                duel_logo_loc = frame.find_duel()
                if duel_logo_loc is not None:
                    self._story_pending = False
                    print("转盘结束，检测到决斗按钮")
                    self.runtime_context.duel_loc = duel_logo_loc
                    return
                task_sleep(self.RETRY_INTERVAL_SECONDS)
            else:
                message = self._fail_area_transition_or("等待转盘生成决斗按钮超时，结束本轮")
                if self._story_pending:
                    raise RuntimeError(message)
                return

        message = "转盘启动后反复出现区域结算，停止决斗者之路"
        self._fail(message)
        raise RuntimeError(message)

    def _wait_for_round_entry(self):
        """Dismiss a lingering result overlay before looking for Start."""
        for attempt in range(self.AREA_LOAD_RETRIES):
            if attempt >= self.PREPARE_RECOVERY_RETRIES and not (
                self._area_transition_pending or self._story_pending
            ):
                break
            generation = checkpoint()
            frame = self._read_frame()
            if frame.find_network_retry() is not None:
                self._click_retry_once(frame)
                task_sleep(self.RETRY_INTERVAL_SECONDS)
                continue
            if self._dismiss_area_complete(frame):
                task_sleep(self.RETRY_INTERVAL_SECONDS)
                continue
            if self._return_from_area_menu(frame):
                task_sleep(self.RETRY_INTERVAL_SECONDS)
                continue
            if self._click_close_popup(frame):
                task_sleep(self.RETRY_INTERVAL_SECONDS)
                continue
            if self._click_story_once(frame, generation, resume_dialogue=True):
                task_sleep(self.RETRY_INTERVAL_SECONDS)
                continue
            duel_logo_loc = frame.find_duel()
            if duel_logo_loc is None and self._stop_if_insufficient_keys(frame, generation):
                return None, None
            if checkpoint() != generation:
                continue
            roulette_start_loc = frame.find_start() if duel_logo_loc is None else None
            if duel_logo_loc is not None or roulette_start_loc is not None:
                changed = self._advance_area_if_due(frame, generation)
                if not self.runtime_context.duel_success_flag:
                    return None, None
                if changed or checkpoint() != generation:
                    continue
                if self._area_transition_pending or self._story_pending:
                    task_sleep(self.RETRY_INTERVAL_SECONDS)
                    continue
                return duel_logo_loc, roulette_start_loc

            if self._area_transition_pending or self._story_pending:
                task_sleep(self.RETRY_INTERVAL_SECONDS)
                continue
            fallback_loc = getattr(self, "after_duel_fallback_loc", None)
            if fallback_loc is None:
                fallback_loc = self.runtime_context.end_duel_loc
            if fallback_loc is None:
                task_sleep(self.RETRY_INTERVAL_SECONDS)
                continue

            print(f"未检测到本轮入口，点击结算备用位置恢复页面（第 {attempt + 1} 次）")
            ClickUtils.click_by_location(fallback_loc)
            task_sleep(self.RETRY_INTERVAL_SECONDS)

        return None, None

    def _advance_area_if_due(self, frame, generation):
        """Use the game's persisted lap progress before opening the area list."""
        area = DuelistRoadArea.detect_area_page(frame)
        if checkpoint() != generation:
            return False
        if area is None:
            return False
        self._last_area = area
        self._area_transition_pending = False
        self._story_pending = False
        if not self.switch_area:
            return False
        try:
            lap = DuelistRoadArea.read_current_lap(area)
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            print(f"决斗者之路当前圈数识别失败（{type(exc).__name__}）")
            return False

        # The HUD shows the lap in progress, so lap 1 means zero completed laps.
        if lap is None or lap - 1 < self.laps_before_switch:
            return False
        if self._unavailable_next_area is not None:
            last_lap, last_badge = self._unavailable_next_area
            if lap == last_lap and DuelistRoadArea.same_area(area, last_badge):
                return False
        if checkpoint() != generation:
            return False

        print(f"当前区域进入第 {lap} 圈，查找下一区域")
        if ClickUtils.click_by_location(area.switch):
            self._select_next_area(area, lap)
        else:
            self._fail("打开决斗者之路区域列表失败")
        return True

    def _select_next_area(self, area, lap):
        previous_top_badge = None
        unchanged_top = 0
        saw_menu = False
        for _ in range(self.AREA_SWITCH_RETRIES):
            generation = checkpoint()
            frame = self._read_frame()
            menu = DuelistRoadArea.detect_area_menu(frame, area)
            if menu is None or checkpoint() != generation:
                previous_top_badge = None
                unchanged_top = 0
                task_sleep(self.RETRY_INTERVAL_SECONDS)
                continue
            saw_menu = True
            if menu.next_area is not None:
                if (ClickUtils.click_by_location(menu.next_area) and self._wait_for_area_ready(
                    area.scale, menu.next_badge, previous_badge=area.badge,
                )):
                    self._unavailable_next_area = None
                    print("已进入决斗者之路下一区域")
                    return
                if not self.insufficient_keys:
                    self._fail("未能确认进入决斗者之路下一区域")
                return
            if menu.top_badge is not None and menu.top_badge == previous_top_badge:
                unchanged_top += 1
            else:
                unchanged_top = 0
            if not menu.unavailable and unchanged_top < 2:
                if menu.scroll_at is not None:
                    pyautogui.moveTo(menu.scroll_at.x, menu.scroll_at.y)
                    if checkpoint() != generation:
                        previous_top_badge = None
                        unchanged_top = 0
                        continue
                    print("向上滚动区域列表，查找下一区域")
                    pyautogui.scroll(self.AREA_SCROLL_UP)
                    previous_top_badge = menu.top_badge
                else:
                    previous_top_badge = None
                task_sleep(self.RETRY_INTERVAL_SECONDS)
                continue
            return_loc = menu.back or menu.current_area
            if (return_loc is not None and ClickUtils.click_by_location(return_loc)
                    and self._wait_for_area_ready(area.scale, area.badge)):
                self._unavailable_next_area = (lap, area.badge)
                print("未找到已解锁的下一区域，继续当前区域")
                return
            if not self.insufficient_keys:
                self._fail("无法返回决斗者之路当前区域")
            return
        message = ("未能确认下一区域，停止决斗者之路" if saw_menu
                   else "未识别到决斗者之路区域列表，停止决斗者之路")
        self._fail(message)
        raise RuntimeError(message)

    def _wait_for_area_ready(self, scale, badge, *, previous_badge=None):
        for _ in range(self.AREA_LOAD_RETRIES):
            generation = checkpoint()
            frame = self._read_frame()
            if self._click_story_once(frame, generation):
                task_sleep(self.RETRY_INTERVAL_SECONDS)
                continue
            page = DuelistRoadArea.detect_area_page(frame, scale)
            if (page is not None and DuelistRoadArea.same_area(page, badge)
                    and (previous_badge is None or not DuelistRoadArea.same_area(page, previous_badge))):
                if self._stop_if_insufficient_keys(frame, generation):
                    return False
                if ((frame.find_start() is not None or frame.find_duel() is not None)
                        and checkpoint() == generation):
                    self._last_area = page
                    self._story_pending = False
                    return True
            if previous_badge is not None and not self._story_pending and checkpoint() == generation:
                action = frame.find_hao()
                if action is not None and checkpoint() == generation:
                    ClickUtils.click_by_location(action)
                elif checkpoint() == generation and not self._click_dialog_once(frame):
                    self._click_retry_once(frame)
            task_sleep(self.RETRY_INTERVAL_SECONDS)
        return False

    def _wait_for_activity_page(self):
        for attempt in range(self.AREA_LOAD_RETRIES):
            if attempt >= self.ACTIVITY_PAGE_RETRIES and not (
                self._area_transition_pending or self._story_pending
            ):
                break
            generation = checkpoint()
            frame = self._read_frame()
            if frame.find_network_retry() is not None:
                self._click_retry_once(frame)
                task_sleep(self.RETRY_INTERVAL_SECONDS)
                continue
            if self._dismiss_area_complete(frame):
                task_sleep(self.RETRY_INTERVAL_SECONDS)
                continue
            if self._return_from_area_menu(frame):
                task_sleep(self.RETRY_INTERVAL_SECONDS)
                continue
            if self._click_story_once(frame, generation, resume_dialogue=True):
                task_sleep(self.RETRY_INTERVAL_SECONDS)
                continue
            if frame.find_activity():
                self.activity_scale = frame.scale
                return True
            if self._stop_if_insufficient_keys(frame, generation):
                return True
            task_sleep(self.RETRY_INTERVAL_SECONDS)
        return False

    def before_duel(self):
        if self.runtime_context.duel_success_flag is False:
            return

        if self.runtime_context.duel_loc is None:
            self._fail("没有可用的决斗按钮，结束本轮")
            return

        print("点击决斗按钮")
        if not ClickUtils.click_by_location(self.runtime_context.duel_loc):
            self._fail("点击决斗按钮失败，结束本轮")
            return

        if not self._select_hard_difficulty():
            self._fail("等待困难难度选择超时，结束本轮")
            return

        if not self._enter_auto_duel():
            self._fail("等待自动决斗按钮或进入决斗超时，结束本轮")

    def _select_hard_difficulty(self):
        for _ in range(self.DUEL_SETUP_RETRIES):
            frame = self._read_frame()
            hard_loc = frame.find(DuelistRoadConstants.difficulty_hard_img)
            if hard_loc is not None:
                print("选择困难难度")
                if ClickUtils.click_by_location(hard_loc):
                    task_sleep(self.RETRY_INTERVAL_SECONDS)
                    return True

            if not self._click_dialog_once(frame):
                self._click_retry_once(frame)
            task_sleep(self.RETRY_INTERVAL_SECONDS)

        return False

    def _enter_auto_duel(self):
        for _ in range(self.AUTO_DUEL_RETRIES):
            frame = self._read_frame()
            duel_logo_loc = frame.find_duel(auto_only=True)
            if duel_logo_loc is not None:
                print("检测到决斗标签，点击进入决斗")
                if ClickUtils.click_by_location(duel_logo_loc):
                    return self._wait_until_duel_logo_disappears()

            if not self._click_dialog_once(frame):
                self._click_retry_once(frame)
            task_sleep(self.RETRY_INTERVAL_SECONDS)

        return False

    def _wait_until_duel_logo_disappears(self):
        for _ in range(self.DUEL_ENTRY_RETRIES):
            task_sleep(self.RETRY_INTERVAL_SECONDS)
            frame = self._read_frame()
            if frame.find_duel(auto_only=True) is None:
                print("已进入决斗")
                return True
            self._click_retry_once(frame)
        return False

    def _click_dialog_once(self, frame, *, story_generation=None):
        action = frame.find_dialogue_control(CommonConstants.dialog_fast_forward_img)
        message = "点击对话快进"
        if action is None:
            action = frame.find_dialogue_control(CommonConstants.dialog_mark_img)
            message = "点击对话框"
        if action is None:
            return False

        if story_generation is not None:
            if checkpoint() != story_generation:
                return True
            self._story_pending = True
        print(message)
        clicked = ClickUtils.click_by_location(action)
        # A visible story still blocks background input if its click failed.
        return clicked or story_generation is not None

    def _click_story_once(self, frame, generation, *, resume_dialogue=False):
        intro = DuelistRoadArea.find_area_intro(frame)
        if checkpoint() != generation:
            return True
        if intro is not None:
            self._story_pending = True
            self.activity_scale = frame.scale
            print("检测到决斗者之路剧情标题页，点击继续")
            ClickUtils.click_by_location(intro)
            return True
        if self._story_pending or resume_dialogue:
            return self._click_dialog_once(frame, story_generation=generation)
        return False

    def _get_end_duel_loc(self):
        frame = self._read_frame()
        if self._click_retry_once(frame):
            return None
        return frame.find(CommonConstants.end_duel_img)

    def after_duel(self):
        self.runtime_context.duel_loc = None
        # Reuse the last safe progression point while an animation is loading.
        self.after_duel_fallback_loc = self.runtime_context.end_duel_loc

        if self.runtime_context.duel_success_flag is False:
            return

        network_attempts = 0
        for _ in range(self.AFTER_DUEL_RETRIES):
            generation = checkpoint()
            frame = self._read_frame()
            retry_loc = frame.find_network_retry()
            if retry_loc is not None:
                network_attempts += 1
                if network_attempts > self.NETWORK_RETRY_MAX_ATTEMPTS:
                    self._fail("网络重试弹窗持续出现，停止当前功能")
                    raise RuntimeError("网络重试弹窗持续出现，停止当前功能")
                print(f"检测到网络重试弹窗，点击重试（第 {network_attempts} 次）")
                if not ClickUtils.click_by_location(retry_loc):
                    self._fail("网络重试按钮点击失败，停止当前功能")
                    raise RuntimeError("网络重试按钮点击失败，停止当前功能")
                task_sleep(self.RETRY_INTERVAL_SECONDS)
                continue
            network_attempts = 0
            if self._dismiss_area_complete(frame):
                task_sleep(self.RETRY_INTERVAL_SECONDS)
                continue
            if self._return_from_area_menu(frame):
                task_sleep(self.RETRY_INTERVAL_SECONDS)
                continue
            if (self._area_transition_pending or self._story_pending) and self._click_close_popup(frame):
                task_sleep(self.RETRY_INTERVAL_SECONDS)
                continue
            if self._click_story_once(frame, generation):
                task_sleep(self.RETRY_INTERVAL_SECONDS)
                continue
            if self._stop_if_insufficient_keys(frame, generation):
                return
            if checkpoint() != generation:
                continue
            if frame.find_start() is not None:
                changed = self._advance_area_if_due(frame, generation)
                if not changed and checkpoint() != generation:
                    continue
                if self._area_transition_pending or self._story_pending:
                    task_sleep(self.RETRY_INTERVAL_SECONDS)
                    continue
                if self.runtime_context.duel_success_flag:
                    print("检测到 Roulette Start，本轮执行完成")
                return

            if not (self._area_transition_pending or self._story_pending) and self._click_after_duel_action(frame):
                task_sleep(self.RETRY_INTERVAL_SECONDS)
                continue

            self._click_retry_once(frame)
            task_sleep(self.RETRY_INTERVAL_SECONDS)

        message = self._fail_area_transition_or("等待返回决斗者之路活动页超时，结束本轮")
        if self._story_pending:
            raise RuntimeError(message)

    def _dismiss_area_complete(self, frame):
        complete_loc = frame.find_area_complete()
        if complete_loc is None:
            return False
        self._area_transition_pending = True
        print("检测到完成区域奖励画面，点击继续")
        ClickUtils.click_by_location(complete_loc)
        return True

    def _return_from_area_menu(self, frame):
        generation = checkpoint()
        back_loc = DuelistRoadArea.find_area_menu_back(frame)
        if back_loc is None:
            return False
        self._area_transition_pending = True
        menu = (DuelistRoadArea.detect_area_menu(frame, self._last_area)
                if self._last_area is not None else None)
        if checkpoint() == generation:
            current_area = menu.current_area if menu is not None else None
            if current_area is not None:
                print("检测到决斗者之路区域列表，重新进入当前区域")
                ClickUtils.click_by_location(current_area)
            else:
                print("检测到决斗者之路区域列表，点击返回当前区域")
                ClickUtils.click_by_location(back_loc)
        return True

    def _click_after_duel_action(self, frame):
        double_level_up_loc = frame.find(
            CommonConstants.double_level_up_img
        )
        if double_level_up_loc is not None:
            confirm_loc = frame.find(CommonConstants.confirm_img)
            if confirm_loc is not None:
                print("检测到双升页面，点击确定")
                self.after_duel_fallback_loc = confirm_loc
                return ClickUtils.click_by_location(confirm_loc)

        hao_loc = frame.find_hao()
        if hao_loc is not None:
            print("点击好")
            self.after_duel_fallback_loc = hao_loc
            return ClickUtils.click_by_location(hao_loc)

        next_step_loc = frame.find(CommonConstants.next_step_img)
        if next_step_loc is not None:
            print("点击下一步")
            self.after_duel_fallback_loc = next_step_loc
            return ClickUtils.click_by_location(next_step_loc)

        duel_evaluation_loc = frame.find(CommonConstants.duel_evaluation_img)
        if duel_evaluation_loc is not None:
            print("点击决斗评价加速")
            self.after_duel_fallback_loc = duel_evaluation_loc
            return ClickUtils.click_by_location(duel_evaluation_loc)

        dialog_fast_forward_loc = frame.find(
            CommonConstants.dialog_fast_forward_img
        )
        if dialog_fast_forward_loc is not None:
            print("活动结束后点击对话框快进图标")
            self.after_duel_fallback_loc = dialog_fast_forward_loc
            return ClickUtils.click_by_location(dialog_fast_forward_loc)

        dialog_loc = frame.find(CommonConstants.dialog_mark_img)
        if dialog_loc is not None:
            print("活动结束后点击对话框")
            self.after_duel_fallback_loc = dialog_loc
            return ClickUtils.click_by_location(dialog_loc)

        cancel_loc = frame.find(CommonConstants.cancel_img)
        if cancel_loc is not None:
            print("点击取消")
            self.after_duel_fallback_loc = cancel_loc
            return ClickUtils.click_by_location(cancel_loc)

        if self._click_close_popup(frame):
            return True

        if self.after_duel_fallback_loc is not None:
            print("未检测到结算控件，点击最近一次结算位置继续推进")
            return ClickUtils.click_by_location(self.after_duel_fallback_loc)

        return False

    def _click_close_popup(self, frame):
        close_loc = frame.find(CommonConstants.close_button_img)
        if close_loc is None:
            return False
        print("检测到活动弹窗，点击关闭")
        self.after_duel_fallback_loc = close_loc
        ClickUtils.click_by_location(close_loc)
        return True

    @staticmethod
    def _click_retry_once(frame):
        retry_loc = frame.find_network_retry()
        if retry_loc is not None:
            print("检测到网络重试弹窗，点击重试")
            return ClickUtils.click_by_location(retry_loc)
        retry_loc = frame.find(CommonConstants.retry_img)
        if retry_loc is not None:
            print("检测到重试按钮，执行一次重试")
            return ClickUtils.click_by_location(retry_loc)
        return False

    def finish(self):
        print("决斗者之路流程结束")
        self.runtime_context.duel_loc = None

    def _fail(self, message):
        print(message)
        self.runtime_context.duel_success_flag = False

    def _stop_if_insufficient_keys(self, frame, generation):
        if not frame.has_insufficient_keys() or checkpoint() != generation:
            return False
        self.insufficient_keys = True
        self._fail("决斗者之路钥匙不足，结束当前任务")
        return True

    def _fail_area_transition_or(self, message):
        if self._story_pending:
            message = "等待决斗者之路剧情结束超时"
        elif self._area_transition_pending:
            message = "等待区域解锁动画或重新进入当前区域超时，结束本轮"
        self._fail(message)
        return message
