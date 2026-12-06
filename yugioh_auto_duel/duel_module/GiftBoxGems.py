"""Collect gift-box gems, oldest pages first."""
import numpy as np
import pyautogui

from util import ClickUtils, MapPageDetector
from util.GiftBoxVision import BoxView, claim_dialog, locate, match
from util.TaskControl import checkpoint, sleep


def click(point):
    if not ClickUtils.click_by_pos(*point):
        raise RuntimeError("礼盒按钮点击失败")


class GiftBoxGems:
    def capture(self):
        while True:
            self.generation = checkpoint()
            frame, origin = MapPageDetector._capture_game_frame()
            if self.generation == checkpoint():
                return frame, origin

    def guard(self):
        if checkpoint() != self.generation:
            raise _RefreshView

    def wait_page(self, expected=None):
        for _ in range(18):
            frame, origin = self.capture()
            view = BoxView.detect(frame, origin)
            if view is not None:
                page = view.page()
                if page and (expected is None or page[0] == expected):
                    if (page[0] > 1) == view.blue(429,573) and (page[0] < page[1]) == view.blue(696,573):
                        return view, page
                if (not page and not view.collect_enabled() and
                        not view.blue(429,573) and not view.blue(696,573) and
                        not view.list_ink().any()):
                    return view, (0, 0)
            sleep(.25)
        raise RuntimeError(f"无法确认礼盒页码或翻页结果（预期 {expected}）")

    def open_box(self):
        frame, origin = self.capture()
        if BoxView.detect(frame, origin) is None:
            score, (x,y), scale = locate(frame, "entrance", .04, .24)
            if score < .86:
                raise RuntimeError("未找到礼盒入口，请从决斗世界地图开始")
            self.guard()
            click((origin[0]+x+round(12*scale), origin[1]+y+round(11*scale)))
        return self.wait_page()

    def scan_page(self, view, page, *, rewind=False):
        """Scroll in overlapping increments; two stationary probes confirm the end."""
        stationary = 0
        for _ in range(80):
            if not rewind and view.has_gems():
                return view, True
            before = view.list_ink()
            self.guard()
            pyautogui.moveTo(*view.point(555, 450))
            for _ in range(4):
                self.guard()
                ClickUtils.scroll(120 if rewind else -120)
                sleep(.08)
            sleep(.20)
            view, actual = self.wait_page(page[0])
            if actual != page:
                raise RuntimeError("检查礼物列表时页码发生变化")
            stationary = stationary + 1 if np.mean(before != view.list_ink()) < .003 else 0
            if stationary >= 2:
                return view, view.has_gems()
        raise RuntimeError("无法确认当前礼盒列表已滚动到底")

    def acknowledge(self):
        # A mixed claim can show a receipt and a separate capacity warning.
        dismissed = set()
        for _ in range(24):
            frame, origin = self.capture()
            if dismissed and BoxView.detect(frame, origin) is not None:
                return "over_limit" in dismissed
            dialog = claim_dialog(frame)
            if dialog:
                name, (x, y) = dialog
                if name not in dismissed and checkpoint() == self.generation:
                    click((origin[0] + x, origin[1] + y))
                    dismissed.add(name)
            sleep(.25)
        raise RuntimeError("无法确认领取结果或返回礼盒，请检查游戏弹窗")

    def run(self):
        while True:
            try:
                return self.collect_pages()
            except _RefreshView:
                print("继续任务，重新核对礼盒位置")

    def collect_pages(self):
        view, page = self.open_box()
        if view.capped():
            print("钻石已达 9999，结束领取")
            return
        if page[0] < page[1]:
            self.guard()
            click(view.point(729,576))
            view, page = self.wait_page(page[1])
        elif page[0]:
            view, _ = self.scan_page(view, page, rewind=True)

        skipped_limit = False
        while page[0]:
            if view.capped():
                print("钻石已达 9999，结束领取")
                return
            print(f"检查礼盒第 {page[0]}/{page[1]} 页")
            view, found = self.scan_page(view, page)
            if found:
                if view.capped():
                    print("钻石已达 9999，结束领取")
                    return
                if not view.collect_enabled():
                    raise RuntimeError("当前页有宝石，但无法确认收取所有按钮")
                previous_balance = view.balance_image()
                old_page = page
                self.guard()
                click(view.point(550,136))
                over_limit = self.acknowledge()
                if over_limit:
                    skipped_limit = True
                    print(f"第 {old_page[0]} 页有奖励领取后会超过上限，跳过本页")
                view, page = self.wait_page()
                if view.capped():
                    print("钻石已达 9999，结束领取")
                    return
                if not page[0]:
                    break
                if page[0] == old_page[0] - 1:
                    continue  # Removing the last page already moved us back.
                if page[0] != old_page[0]:
                    raise RuntimeError("领取后页码异常，已停止")
                if not over_limit:
                    new_balance = view.balance_image()
                    if previous_balance.shape == new_balance.shape and match(new_balance, previous_balance)[0] > .995:
                        raise RuntimeError("领取后钻石余额未变化，请检查礼盒领取结果")
                    # A partial claim can leave more gems below the fold.
                    view, remaining = self.scan_page(view, page)
                    if remaining:
                        continue
            if page[0] == 1:
                break
            self.guard()
            click(view.point(464,576))
            view, page = self.wait_page(page[0]-1)
        if skipped_limit:
            print("礼盒已检查到首页，超过上限的奖励已跳过")
        else:
            print("礼盒已从末页检查到首页，钻石领取完毕")


class _RefreshView(Exception):
    """A pause crossed a screenshot-based action."""
