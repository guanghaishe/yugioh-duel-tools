from util.TaskControl import sleep as task_sleep
from util.TimeFormat import format_elapsed
import os
import time
from contextlib import contextmanager

from config import RuntimeContext
from constant import DuelConstants, CommonConstants
from constant.CommonConstants import juedouzhu_img
from constant.YuGiOhSeries import YuGiOhSeries
from duel_module.BaseDuel import BaseDuel, MapPageError
from service.EventDispatcherService import EventDispatcherService
from util import ClickUtils, CommonUtils, DuelUtils, EventUtils, MapPageDetector
from util.FeishuNotifier import send_feishu_alert


PASSER_NO_OUTPUT_ALERT_THRESHOLD = 6
PASSER_NO_OUTPUT_ALERT_LIMIT = 15


@contextmanager
def timed_step(name):
    started = time.monotonic()
    print(f"[耗时] {name} 开始", flush=True)
    try:
        yield
    finally:
        print(f"[耗时] {name}：{format_elapsed(time.monotonic() - started)}", flush=True)


class PasserDuelV2(BaseDuel):
    END_POLL_INTERVAL = 2
    KEY_CONFIRM_MAX_ATTEMPTS = 10
    WORLD_SELECTOR_MAX_ATTEMPTS = 3

    def __init__(self, config, runtime_context: RuntimeContext):
        super().__init__(config, runtime_context)
        self.passer_list = self.init_passer_list()
        self.exclamation_mark_list = self.init_exclamation_mark_list()
        self.eventDispatcherService = EventDispatcherService(config, runtime_context)
        self.last_passer_count = 0
        self.last_key_count = 0
        self.consecutive_no_output_runs = 0
        self.no_output_alerts_sent = 0


    def run(self):
        run_started = time.monotonic()
        passer_count = 0
        orb_used = 0
        # 即使 use_duel_orb 为 False，循环也会运行一次
        max_orbs = self.config.duel_orb_count if getattr(self.config, 'use_duel_orb', False) else 0

        while True:
            sweep_started = time.monotonic()
            skipped_world_points = set()
            skipped_selector_points = set()
            # 1. 清理路人 + 小红帽
            # 重试页面会遮挡主界面元素；必须先处理干净再开始搜索路人。
            print("查找当前世界是否存在路人")

            while True:
                self._handle_special_event("当前世界")
                with timed_step("当前世界：确认地图并查找路人"):
                    self._ensure_map_page("world")
                    passer_loc = self.get_passer_loc(exclude_list=skipped_world_points, map_confirmed=True)
                if passer_loc is None:
                    print("当前世界路人已经清理完毕")
                    break

                print("开始清理路人")
                with timed_step("当前世界：点击路人并完成决斗"):
                    if not self._click_current_world_passer(passer_loc, skipped_world_points):
                        skipped_world_points.add(passer_loc)
                        print(f"当前世界路人 {passer_loc} 未响应，本轮跳过，继续寻找其他路人")
                        continue
                    self._complete_passer_duel()
                    passer_count += 1

            # 2. 清理其他世界的路人
            while True:
                self._handle_special_event("其他世界")
                with timed_step("其他世界：查找世界菜单入口"):
                    self._ensure_map_page("world")
                    world_change_loc = DuelUtils.get_world_change_loc()
                if world_change_loc is None:
                    print("未能找到世界切换图标")
                    break

                with timed_step("其他世界：打开菜单并查找路人"):
                    if not ClickUtils.click_by_location(world_change_loc):
                        self.runtime_context.duel_success_flag = False
                        raise MapPageError("打开世界选择菜单失败，停止当前任务")
                    self._dismiss_appearance_popup()
                    # 菜单会遮住关卡和 WORLD 标志；这里只扫描菜单中的候选人物。
                    passer_loc = self._find_passer_in_world_selector(skipped_selector_points)
                if passer_loc is None:
                    if not ClickUtils.press_key("esc"):
                        self.runtime_context.duel_success_flag = False
                        raise MapPageError("关闭世界选择菜单失败，停止当前任务")
                    self._ensure_map_page("world")
                    break

                print("开始清理路人")
                with timed_step("其他世界：进入路人对话"):
                    if not self._enter_selector_passer(passer_loc, skipped_selector_points):
                        skipped_selector_points.add(passer_loc)
                        print(f"世界菜单路人 {passer_loc} 未响应，本轮跳过，继续寻找其他路人")
                        continue
                with timed_step("其他世界：完成路人决斗"):
                    self._complete_passer_duel()
                    passer_count += 1
            with timed_step("全部路人清理后返回指定世界"):
                returned = self._return_to_world(self.config.passer_duel_return_world_idx, "全部路人清理结束")
            if returned:
                print("所有世界路人清理完毕，已返回指定世界")
            else:
                self._ensure_map_page("world")
                print("所有世界路人清理完毕；返回指定世界未成功，已告警并继续后续任务")
            print(f"[耗时] 本轮清理路人：{format_elapsed(time.monotonic() - sweep_started)}，累计 {passer_count} 人", flush=True)

            # 检查是否需要使用决斗珠
            if orb_used < max_orbs:
                print(f"准备使用决斗珠，当前已使用: {orb_used} / {max_orbs}")
                self.use_duel_orb()
                orb_used += 1
                print("决斗珠已使用，开始新一轮清理")
                task_sleep(2)
                continue
            else:
                break

        keys_started = time.monotonic()
        print("准备捡钥匙任务")
        # 1. 确认进入 HOME 拾取钥匙；已经在目标页时不再切换。
        self._ensure_map_page("home")

        # 2. 搜索钥匙
        key_cnt = 0
        for i in range(5):
            exclamation_mark_loc = self.get_exclamation_mark_loc(map_confirmed=i == 0)
            while exclamation_mark_loc is not None:
                if not ClickUtils.click_by_location(exclamation_mark_loc):
                    self.runtime_context.duel_success_flag = False
                    raise MapPageError("点击钥匙失败，停止当前任务")
                # 等待 【好】 图标
                for _ in range(self.KEY_CONFIRM_MAX_ATTEMPTS):
                    self._dismiss_appearance_popup()
                    try:
                        hao_loc = DuelUtils.get_hao_loc(raise_on_error=True)
                    except Exception as exc:
                        self.runtime_context.duel_success_flag = False
                        raise MapPageError("钥匙领取确认识别异常，停止当前任务") from exc
                    if hao_loc is not None:
                        break
                    CommonUtils.click_retry()
                    task_sleep(0.5)
                else:
                    self.runtime_context.duel_success_flag = False
                    raise MapPageError("等待钥匙领取确认超时，停止当前任务")
                if not ClickUtils.click_by_location(hao_loc):
                    self.runtime_context.duel_success_flag = False
                    raise MapPageError("点击钥匙领取确认失败，停止当前任务")
                task_sleep(1)
                # A successful input does not prove that the reward overlay
                # closed. Drain known gift controls before scanning the map.
                self._ensure_map_page("home")
                key_cnt += 1
                # 搜索下一个感叹号
                exclamation_mark_loc = self.get_exclamation_mark_loc(map_confirmed=True)
            ClickUtils.click_by_img(CommonConstants.turn_right_button_img)
            task_sleep(2)

        # 3. 清理弹窗并确认回到 WORLD，供下一轮清理路人。
        self._ensure_map_page("world")
        print("一共拾取了 " + str(key_cnt) + " 把钥匙")
        print("捡钥匙任务完成")
        print(f"[耗时] 拾取钥匙：{format_elapsed(time.monotonic() - keys_started)}，{key_cnt} 把", flush=True)
        self._record_run_result(passer_count, key_cnt)
        print(f"[耗时] 本次路人任务总计：{format_elapsed(time.monotonic() - run_started)}", flush=True)

    def _return_to_world(self, world_idx, reason):
        if DuelUtils.change_world(world_idx) is True:
            return True
        name = YuGiOhSeries.get_name_by_number(world_idx) or "未知"
        message = (
            "任务类型：路人清理\n"
            f"返回世界失败：{world_idx}（{name}）\n"
            f"触发阶段：{reason}\n"
            "处理方式：切换重试已结束，继续当前任务；未确认已返回指定世界\n"
            f"发生时间：{time.strftime('%Y-%m-%d %H:%M:%S', time.localtime())}"
        )
        print(message)
        try:
            send_feishu_alert(
                message, getattr(self.config, 'yugioh_auto_duel_feishu_webhook_url', ''),
            )
        except Exception as exc:
            # Alert delivery is best effort and cannot change the continuation policy.
            print(f"返回世界失败告警发送异常：{type(exc).__name__}；继续当前任务")
        return False

    def _handle_special_event(self, phase):
        if self.config.if_special_event_duel is not True:
            return
        with timed_step(f"{phase}：检查特殊事件"):
            # “决斗者出现”会压暗地图，必须先识别前景事件。
            self._refresh_special_event()
            if self.runtime_context.special_event_file_name is None and self._dismiss_appearance_popup():
                self._refresh_special_event()
        if self.runtime_context.special_event_file_name is not None:
            with timed_step(f"{phase}：处理特殊事件并返回"):
                self.eventDispatcherService.dispatchEvent()
                self._return_to_world(self.config.special_event_duel_return_world_idx, "特殊事件结束")

    def _refresh_special_event(self):
        # 决斗后和切换世界后都可能出现新事件；仅使用当前画面的识别结果。
        if self.config.if_special_event_duel is True:
            self.runtime_context.special_event_file_name = EventUtils.get_activity_file_name()

    def _click_current_world_passer(self, passer_loc, excluded=()):
        ClickUtils.click_by_location(passer_loc)
        if ClickUtils.get_img_location(CommonConstants.dialog_mark_img) is not None:
            return True

        CommonUtils.click_retry()
        self._dismiss_appearance_popup()
        if (ClickUtils.get_img_location(CommonConstants.dialog_mark_img) is not None
                or DuelUtils.get_duel_logo_loc() is not None):
            return True

        try:
            observation = MapPageDetector.read_map_page()
        except Exception as exc:
            self.runtime_context.duel_success_flag = False
            raise MapPageError("重试点击路人前无法识别地图，停止当前任务") from exc
        if observation.mode != "world" or observation.overlay is not None:
            return True  # Let the existing duel/recovery flow handle the transition.
        if self._find_passer_loc(excluded) != passer_loc:
            return False
        print("点击路人后未出现对话框，重新点击一次")
        ClickUtils.click_by_location(passer_loc)
        if (ClickUtils.get_img_location(CommonConstants.dialog_mark_img) is not None
                or DuelUtils.get_duel_logo_loc() is not None):
            return True
        observation = MapPageDetector.read_map_page()
        return observation.mode != "world" or observation.overlay is not None

    def _check_duel_retry(self):
        # Click helpers already wait for the transition.
        CommonUtils.click_retry(initial_wait=0, max_attempts=self.NETWORK_RETRY_MAX_ATTEMPTS)

    def _enter_selector_passer(self, passer_loc, excluded=()):
        # Switching worlds can close the menu before the dialogue opens.
        network_attempts = 0
        attempt = 0
        while attempt <= self.WORLD_SELECTOR_MAX_ATTEMPTS:
            if self._dismiss_appearance_popup():
                passer_loc = None
            if passer_loc is not None:
                if attempt and ClickUtils.get_img_location(CommonConstants.dialog_mark_img) is not None:
                    return True
                if not ClickUtils.click_by_location(passer_loc):
                    print("路人点击未成功，重新检查当前画面")
                passer_loc = None
            if ClickUtils.get_img_location(CommonConstants.dialog_mark_img) is not None:
                return True
            observation = MapPageDetector.read_map_page()
            if observation.overlay in ("duel_prompt", "dialogue") and observation.overlay_action is not None:
                return True
            if observation.overlay == "network_retry":
                if (network_attempts >= self.NETWORK_RETRY_MAX_ATTEMPTS
                        or observation.overlay_action is None
                        or not ClickUtils.click_by_location(observation.overlay_action)):
                    break
                network_attempts += 1
                print(f"进入路人对话时遇到网络重试，已点击 {network_attempts}/{self.NETWORK_RETRY_MAX_ATTEMPTS} 次")
                task_sleep(3)
                attempt = 0
                continue
            attempt += 1
            print(f"等待路人对话（{attempt}/{self.WORLD_SELECTOR_MAX_ATTEMPTS + 1}）：{observation.summary}")
            if attempt <= self.WORLD_SELECTOR_MAX_ATTEMPTS:
                if observation.overlay == "world_selector":
                    passer_loc = self._find_passer_loc(excluded)
                elif observation.mode == "world" and observation.overlay is None:
                    passer_loc = self._find_passer_loc()
                    if passer_loc is None:
                        opener = DuelUtils.get_world_change_loc()
                        if opener is not None:
                            print("未出现路人对话，重新打开世界菜单查找路人")
                            if not ClickUtils.click_by_location(opener):
                                break
                if passer_loc is not None:
                    print("未出现路人对话，已重新定位路人，准备再次点击")
                else:
                    task_sleep(0.5)
            elif observation.overlay == "world_selector" or (observation.mode == "world" and observation.overlay is None):
                return False
        self.runtime_context.duel_success_flag = False
        raise MapPageError("点击世界菜单路人后未能进入对话或决斗，停止当前任务")

    def _complete_passer_duel(self):
        self.duel()
        if self.runtime_context.duel_success_flag is False:
            print("路人决斗中断，先恢复当前对话或决斗并确认 WORLD，再继续任务")
            self._ensure_map_page("world")
            self.runtime_context.duel_success_flag = True

    def _record_run_result(self, passer_count, key_count):
        """保存单次任务结果，并维护连续无产出告警状态。"""
        self.last_passer_count = passer_count
        self.last_key_count = key_count
        print(
            f"本次路人任务统计：清理路人 {passer_count} 个，拾取钥匙 {key_count} 把"
        )

        if passer_count > 0 or key_count > 0:
            self.consecutive_no_output_runs = 0
            self.no_output_alerts_sent = 0
            return

        self.consecutive_no_output_runs += 1
        if self.consecutive_no_output_runs < PASSER_NO_OUTPUT_ALERT_THRESHOLD:
            return
        if self.no_output_alerts_sent >= PASSER_NO_OUTPUT_ALERT_LIMIT:
            return

        self.no_output_alerts_sent += 1
        occurred_at = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime())
        message = (
            "任务类型：路人清理\n"
            f"告警阈值：连续 {PASSER_NO_OUTPUT_ALERT_THRESHOLD} 次任务无产出\n"
            f"异常条件：连续 {self.consecutive_no_output_runs} 次任务无产出\n"
            f"本周期告警：第 {self.no_output_alerts_sent} 次"
            f"（上限 {PASSER_NO_OUTPUT_ALERT_LIMIT} 次）\n"
            f"最近一次统计：清理路人 {passer_count} 个，拾取钥匙 {key_count} 把\n"
            f"发生时间：{occurred_at}"
        )
        send_feishu_alert(
            message,
            getattr(self.config, 'yugioh_auto_duel_feishu_webhook_url', ''),
        )



    def get_passer_loc(self, exclude_list=None, *, map_confirmed=False):
        if not map_confirmed:
            self._ensure_map_page("world")
        return self._find_passer_loc(exclude_list or ())

    def _find_passer_loc(self, excluded=()):
        """只查找人物模板；菜单打开期间由调用者保证 WORLD 流程。"""
        started = time.monotonic()
        print(f"开始匹配路人图像（{len(self.passer_list)} 张模板）")
        location = ClickUtils.get_first_img_location(
            [DuelConstants.passer_logo_dir_v2 + file for file in self.passer_list],
            exclude_points=excluded,
        )
        print(f"路人图像匹配结束：{'找到' if location is not None else '未找到'}，耗时 {format_elapsed(time.monotonic() - started, precision=1)}")
        return location

    def _find_passer_in_world_selector(self, excluded=()):
        """确认菜单实际打开后查找人物，不要求被菜单遮住的 HUD 可见。"""
        attempt = 0
        network_attempts = 0
        reopen_after_retry = False
        while attempt <= self.WORLD_SELECTOR_MAX_ATTEMPTS:
            print(f"确认世界选择菜单（{attempt + 1}/{self.WORLD_SELECTOR_MAX_ATTEMPTS + 1}）")
            check_started = time.monotonic()
            self._dismiss_appearance_popup()
            try:
                observation = MapPageDetector.read_map_page()
            except Exception as exc:
                self.runtime_context.duel_success_flag = False
                raise MapPageError("世界选择菜单识别异常，停止当前任务") from exc
            print(f"世界菜单检查：{observation.summary}，耗时 {format_elapsed(time.monotonic() - check_started, precision=1)}")
            if observation.overlay == "world_selector":
                return self._find_passer_loc(excluded)
            if observation.overlay == "network_retry":
                if network_attempts >= self.NETWORK_RETRY_MAX_ATTEMPTS:
                    break
                if (observation.overlay_action is None
                        or not ClickUtils.click_by_location(observation.overlay_action)):
                    self.runtime_context.duel_success_flag = False
                    raise MapPageError("网络重试按钮点击失败，停止当前任务")
                network_attempts += 1
                attempt = 0
                reopen_after_retry = True
                print(f"世界选择菜单被网络弹窗打断，点击重试后重新确认页面（{network_attempts}/{self.NETWORK_RETRY_MAX_ATTEMPTS}）")
                task_sleep(3)
                continue
            if reopen_after_retry and observation.mode == "world" and observation.overlay is None:
                try:
                    world_change_loc = DuelUtils.get_world_change_loc()
                except Exception as exc:
                    self.runtime_context.duel_success_flag = False
                    raise MapPageError("世界选择菜单入口识别异常，停止当前任务") from exc
                if world_change_loc is None or not ClickUtils.click_by_location(world_change_loc):
                    self.runtime_context.duel_success_flag = False
                    raise MapPageError("重试后打开世界选择菜单失败，停止当前任务")
                # Retry may restore the map instead of the menu. Reopen once
                # from fresh WORLD evidence, then require the menu itself.
                reopen_after_retry = False
                attempt = 0
                task_sleep(1)
                continue
            if attempt == self.WORLD_SELECTOR_MAX_ATTEMPTS:
                break
            attempt += 1
            task_sleep(0.5)
        self.runtime_context.duel_success_flag = False
        raise MapPageError("未能确认世界选择菜单已打开，停止当前任务")

    def get_exclamation_mark_loc(self, exclude_list=None, *, map_confirmed=False):
        if not map_confirmed:
            self._ensure_map_page("home")
        return ClickUtils.get_first_img_location(
            [DuelConstants.exclamation_mark_dir + file for file in self.exclamation_mark_list]
        )


    def init_passer_list(self) -> list:
        '''
        初始化路人列表
        :return:
        '''
        passer_list = []
        for filename in os.listdir(DuelConstants.passer_logo_dir_v2):
            passer_list.append(filename)
        print("路人列表初始化完成")
        return passer_list

    def init_exclamation_mark_list(self):
        '''
        初始化感叹号列表
        :return:
        '''
        passer_list = []
        for filename in os.listdir(DuelConstants.exclamation_mark_dir):
            passer_list.append(filename)
        print("感叹号列表初始化完成")
        return passer_list

    def use_duel_orb(self):
        '''
        使用决斗珠恢复路人
        :return:
        '''
        # 1. 点击决斗珠图标
        print("点击决斗珠图标")
        orb_loc = ClickUtils.get_img_location(CommonConstants.duel_orb_img)
        if orb_loc is not None:
            if not ClickUtils.click_by_location(orb_loc):
                return False
        else:
            # 如果没找到图标，尝试根据大概位置点击（通常在右侧菜单或顶部）
            print("未能找到决斗珠图标，跳过使用")
            return False

        task_sleep(1.5)

        # 2. 点击决斗珠文字位置的偏移量位置
        DUEL_ORB_OFFSET_X = 0
        DUEL_ORB_OFFSET_Y = 90
        juedouzhu_loc = ClickUtils.get_img_location(CommonConstants.juedouzhu_img)
        if juedouzhu_loc is None:
            print("未找到决斗者宝珠选项，停止使用")
            ClickUtils.press_key("esc")
            return False
        print(f"点击偏移位置: {juedouzhu_loc.x + DUEL_ORB_OFFSET_X}, {juedouzhu_loc.y + DUEL_ORB_OFFSET_Y}")
        if not ClickUtils.click_by_pos(juedouzhu_loc.x + DUEL_ORB_OFFSET_X, juedouzhu_loc.y + DUEL_ORB_OFFSET_Y):
            return False
        CommonUtils.click_retry()

        # 3. 点击确认
        print("点击确认")
        confirm_loc = None
        for _ in range(5):
            confirm_loc = ClickUtils.get_img_location(CommonConstants.confirm_img)
            if confirm_loc is not None:
                break
            task_sleep(0.5)
        if confirm_loc is None:
            print("没有宝珠使用确认按钮，可能已耗尽")
            ClickUtils.press_key("esc")
            return False
        for _ in range(10):
            if confirm_loc is None:
                break
            if not ClickUtils.click_by_location(confirm_loc):
                return False
            CommonUtils.click_retry()
            confirm_loc = ClickUtils.get_img_location(CommonConstants.confirm_img)
        if confirm_loc is not None:
            raise MapPageError("宝珠确认弹窗未关闭")

        # 4. 点击好
        print("点击好")
        for _ in range(10):
            hao_loc = DuelUtils.get_hao_loc()
            if hao_loc is None:
                break
            if not ClickUtils.click_by_location(hao_loc):
                return False
            CommonUtils.click_retry()
        task_sleep(1)
        return True
