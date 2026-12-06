from util.TaskControl import sleep as task_sleep

from config.Config import Config
from config.RuntimeContext import RuntimeContext
from constant import CommonConstants, SpecialEventConstants
from duel_module.BaseDuel import BaseDuel
from util import ClickUtils, CommonUtils, DuelUtils, EventUtils, MapPageDetector
from util.RescueDuelEntry import select_rescue_entry

class SpecialEventDuel(BaseDuel):
    EVENT_ENTRY_MAX_ATTEMPTS = 5

    def __init__(self, config: Config, runtime_context: RuntimeContext):
        super().__init__(config, runtime_context)

    def special_event_duel(self):
        # 点击 "前往人物出现的地方" 或 "出现"
        ClickUtils.click_by_img(SpecialEventConstants.special_event_logo_dir + self.runtime_context.special_event_file_name)
        task_sleep(3)

        while EventUtils.if_exist_activity():
            self.duel()
            task_sleep(2)


    def before_duel(self):
        if self._prepare_rescue_entry():
            return
        event_paths = [SpecialEventConstants.event_logo_dir + name
                       for name in EventUtils.get_event_logo_list()]
        for _ in range(self.DIALOGUE_RECOVERY_MAX_ACTIONS):
            # 关闭、确认或点击 EVENT 都可能弹出新一层“出现”或目的地选择。
            if not self._open_event_location():
                return
            if self._prepare_rescue_entry():
                return

            hao = DuelUtils.get_hao_loc()
            close = None if hao else ClickUtils.get_img_location(CommonConstants.close_button_img)
            if hao or close:
                print("检测到【好】按钮，点击" if hao else "检测到【关闭】按钮，点击")
                if not ClickUtils.click_by_location(hao or close):
                    break
                task_sleep(2)
                continue

            advanced = self._advance_event_dialogue()
            if DuelUtils.get_duel_logo_loc() is not None:
                if self._prepare_rescue_entry():
                    return
                for loc in DuelUtils.get_all_duel_logo_locs():
                    print(f"尝试点击决斗标签位置: {loc}")
                    if not ClickUtils.click_by_location(loc):
                        continue
                    task_sleep(2)
                    CommonUtils.click_retry()
                    if DuelUtils.get_duel_logo_loc() is None:
                        self.runtime_context.duel_loc = loc
                        self.runtime_context.duel_success_flag = True
                        print("成功进入决斗")
                        return
                print("未能进入决斗")
                break
            if advanced:
                continue

            event = ClickUtils.get_first_img_location(event_paths, log_timing=False)
            if event is not None:
                print("获取到event位置，点击event")
                if not ClickUtils.click_by_pos(event.x, event.y + 20):
                    break
                CommonUtils.click_retry()
                continue

            page = MapPageDetector.read_map_page()
            if page.mode in ("home", "world") and page.overlay is None:
                print("已确认返回地图且未发现活动入口，特殊事件结束")
                break
            task_sleep(1)
        else:
            print("特殊事件等待画面推进超时")
        self.runtime_context.duel_success_flag = False

    def _advance_event_dialogue(self):
        fast_forward = ClickUtils.get_img_location(CommonConstants.dialog_fast_forward_img)
        dialogue = fast_forward or ClickUtils.get_img_location(CommonConstants.dialog_mark_img)
        if dialogue:
            ClickUtils.click_by_location(dialogue)
            CommonUtils.click_retry()
            task_sleep(1)
            return True

        cancel = ClickUtils.get_img_location(CommonConstants.cancel_img)
        if cancel:
            ClickUtils.click_by_location(cancel)
            return True
        partner = ClickUtils.get_img_location(SpecialEventConstants.partner_img)
        if partner:
            ClickUtils.click_by_location(partner)
            CommonUtils.click_retry()
            return True
        role = ClickUtils.get_img_location(SpecialEventConstants.select_role_and_deck_img)
        if role:
            ClickUtils.click_by_pos(role.x, role.y + 130)
            return True
        level = DuelUtils.get_event_level_loc()
        if level:
            ClickUtils.click_by_location(level)
            task_sleep(1)
            return True
        return False

    def _prepare_rescue_entry(self):
        if not select_rescue_entry(self):
            return False
        BaseDuel.before_duel(self)
        return True

    def _open_event_location(self):
        """按界面推进顺序点击活动入口，并防止模板误匹配造成死循环。"""
        for _ in range(self.EVENT_ENTRY_MAX_ATTEMPTS):
            if self._prepare_rescue_entry():
                # Rescue preparation (including BaseDuel final options) finished.
                return False
            click_result = self._click_event_entry_once()
            if click_result is None:
                return True
            if click_result is False:
                print("活动入口点击失败，停止处理特殊事件")
                self.runtime_context.duel_success_flag = False
                return False

        # 最后一次允许的入口点击也可能刚完成跳转，先确认救援页再报耗尽。
        if self._prepare_rescue_entry():
            return False

        print("活动入口连续点击达到上限，停止处理以避免死循环")
        self.runtime_context.duel_success_flag = False
        return False

    @staticmethod
    def _click_event_entry_once():
        # 后续状态必须优先于旧的【出现】入口；弹窗文案本身也包含“出现”。
        entry_buttons = (
            (
                SpecialEventConstants.goto_appearance_location_img,
                "前往出现的地方",
                2,
            ),
            (SpecialEventConstants.goto_activity_img, "前往活动页面", 2),
            (SpecialEventConstants.appear_img, "出现", 0),
        )

        for image_path, label, wait_seconds in entry_buttons:
            location = ClickUtils.get_img_location(image_path)
            if location is None:
                continue

            print(f"检测到【{label}】，点击")
            if not ClickUtils.click_by_location(location):
                return False
            if wait_seconds:
                task_sleep(wait_seconds)
            CommonUtils.click_retry()
            return True

        return None
