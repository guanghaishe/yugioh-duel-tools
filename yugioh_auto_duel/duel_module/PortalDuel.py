from util.TaskControl import sleep as task_sleep
import time

from constant import PortalConstants, CommonConstants
from duel_module.BaseDuel import BaseDuel
from service.EventDispatcherService import EventDispatcherService
from util import EventUtils, ClickUtils, CommonUtils, DuelUtils


class PortalDuel(BaseDuel):
    PORTAL_ENTRY_MAX_ATTEMPTS = 20
    PORTAL_RETURN_MAX_ATTEMPTS = 30

    def __init__(self, config, runtime_context):
        super().__init__(config, runtime_context)
        self.eventDispatcherService = EventDispatcherService(config, runtime_context)
        self.insufficient_items = False
        self.completed_duels = 0
        self._return_this_round = None

    def prepare(self):
        self.insufficient_items = False
        self.runtime_context.duel_loc = None
        if self.config.if_special_event_duel is True and EventUtils.if_exist_activity():
            self.runtime_context.special_event_file_name = EventUtils.get_activity_file_name()

        if self.runtime_context.special_event_file_name is not None:
            self.eventDispatcherService.dispatchEvent()
            DuelUtils.change_world(self.config.portal_duel_return_world_idx)

        # 每次都重新识别页面；再次挑战可能直接出现最终选项，跳过对话。
        saw_duel_button = False
        for attempt in range(self.PORTAL_ENTRY_MAX_ATTEMPTS + 1):
            self._dismiss_appearance_popup()
            if self._has_insufficient_items():
                return
            auto_duel_loc = self._get_portal_auto_duel_loc()
            if auto_duel_loc is not None:
                self.runtime_context.duel_loc = auto_duel_loc
                print("检测到最终自动决斗选项，继续启动决斗")
                return
            if ClickUtils.get_img_location(
                CommonConstants.dialog_mark_img, raise_on_error=True
            ) is not None:
                print("检测到传送门对话，继续决斗流程")
                return
            if attempt == self.PORTAL_ENTRY_MAX_ATTEMPTS:
                self.runtime_context.duel_success_flag = False
                if saw_duel_button:
                    raise RuntimeError("传送门准备未进入对话或最终决斗选项，停止当前任务")
                raise RuntimeError("未识别到传送门入口或决斗按钮，请打开传送门决斗页面后重试")
            duel_logo_loc = self._get_portal_duel_loc()
            if duel_logo_loc is not None:
                saw_duel_button = True
                print(f"点击传送门决斗按钮，等待对话或最终选项（{attempt + 1}/{self.PORTAL_ENTRY_MAX_ATTEMPTS}）")
                ClickUtils.click_by_location(duel_logo_loc)
            else:
                portal_loc = ClickUtils.get_img_location(
                    PortalConstants.portal_img, raise_on_error=True
                )
                if portal_loc is not None:
                    print(f"点击传送门入口（{attempt + 1}/{self.PORTAL_ENTRY_MAX_ATTEMPTS}）")
                    ClickUtils.click_by_location(portal_loc)
                else:
                    print(f"未识别到传送门入口或决斗按钮，等待重试（{attempt + 1}/{self.PORTAL_ENTRY_MAX_ATTEMPTS}）")
            CommonUtils.click_retry()
            task_sleep(1)

    def _portal_button_region(self):
        """仅在唯一游戏窗口的底部按钮区识别决斗文字，排除奖励页标题。"""
        import pygetwindow

        windows = [
            window for window in pygetwindow.getWindowsWithTitle("Yu-Gi-Oh! DUEL LINKS")
            if window.title == "Yu-Gi-Oh! DUEL LINKS"
        ]
        if len(windows) != 1:
            self.runtime_context.duel_success_flag = False
            raise RuntimeError(f"传送门按钮识别的游戏窗口数量异常：{len(windows)}")
        window = windows[0]
        if window.isMinimized or window.width <= 0 or window.height <= 0:
            self.runtime_context.duel_success_flag = False
            raise RuntimeError("传送门按钮识别的游戏窗口不可用")
        if not window.isActive:
            window.activate()
            task_sleep(0.2)
        button_top = int(window.height * 0.75)
        # locateOnScreen 在主屏截图上用 NumPy 切片；负坐标会从末尾计数，产生空区域。
        screen_width, screen_height = ClickUtils.pyautogui.size()
        left = max(0, window.left)
        top = max(0, window.top + button_top)
        right = min(screen_width, window.left + window.width)
        bottom = min(screen_height, window.top + window.height)
        if right <= left or bottom <= top:
            self.runtime_context.duel_success_flag = False
            raise RuntimeError("传送门按钮区不在主屏幕可见范围内，请将游戏窗口移入主屏幕后重试")
        return (left, top, right - left, bottom - top)

    def _get_portal_auto_duel_loc(self):
        region = self._portal_button_region()
        for image in PortalConstants.portal_auto_duel_imgs:
            location = ClickUtils.get_img_location(image, raise_on_error=True, region=region)
            if location is not None:
                return location
        return None

    def _get_portal_duel_loc(self):
        region = self._portal_button_region()
        for image in PortalConstants.portal_duel_imgs:
            location = ClickUtils.get_img_location(image, raise_on_error=True, region=region)
            if location is not None:
                return location
        return None

    def _has_insufficient_items(self):
        if self.insufficient_items:
            return True
        try:
            location = ClickUtils.get_img_location(
                PortalConstants.insufficient_items_img,
                raise_on_error=True,
                region=self._portal_button_region(),
            )
        except Exception:
            self.runtime_context.duel_success_flag = False
            raise
        if location is None:
            return False
        self.insufficient_items = True
        self.runtime_context.duel_success_flag = False
        print("传送门钥匙或活动物品数量不足，结束当前任务")
        return True

    def _keep_post_duel_page(self):
        # 耗尽后的灰色按钮也是已返回传送门的证据，优先终止结算及后续输入。
        if self._has_insufficient_items():
            return True
        return_this_round = self._return_this_round
        if return_this_round is None:
            return_this_round = self._should_return_this_round()
        if return_this_round:
            return False
        try:
            # 只接受普通决斗按钮；对话未结束时不能把背景按钮当作完成。
            if ClickUtils.get_img_location(
                CommonConstants.dialog_mark_img, raise_on_error=True
            ) is not None:
                return False
            if self._get_portal_auto_duel_loc() is not None:
                return False
            return self._get_portal_duel_loc() is not None
        except Exception:
            self.runtime_context.duel_success_flag = False
            raise

    def _should_return_this_round(self):
        return (getattr(self.config, "portal_duel_return_to_world", True)
                and (self.completed_duels + 1)
                % getattr(self.config, "portal_duel_return_every", 1) == 0)

    def after_duel(self):
        if self.insufficient_items or not self.runtime_context.duel_success_flag:
            return
        # Base settlement checks the target page several times within one round.
        self._return_this_round = self._should_return_this_round()
        try:
            super().after_duel()
            if not self.runtime_context.duel_success_flag:
                return
            if not self._return_this_round:
                # 结算后可能短暂没有任何控件，等待页面加载后再确认。
                # 未确认时只处理网络重试，不能点击后退或背景位置。
                for attempt in range(self.PORTAL_RETURN_MAX_ATTEMPTS + 1):
                    if self._keep_post_duel_page():
                        break
                    if attempt == self.PORTAL_RETURN_MAX_ATTEMPTS:
                        self.runtime_context.duel_success_flag = False
                        raise RuntimeError(
                            "未确认返回传送门决斗页面"
                            f"（等待重试 {self.PORTAL_RETURN_MAX_ATTEMPTS} 次后超时），停止当前任务"
                        )
                    print(f"等待返回传送门决斗页面（{attempt + 1}/{self.PORTAL_RETURN_MAX_ATTEMPTS}），1秒后重试")
                    CommonUtils.click_retry()
                    task_sleep(1)
                if self.insufficient_items:
                    return
                print("本次决斗完成，留在传送门页面")
            self.completed_duels += 1
        finally:
            self._return_this_round = None



