"""Claim available rewards from the anniversary Bingo board."""

import os

from duel_module.BaseDuel import BaseDuel
from util import ClickUtils, MapPageDetector
from util.TaskControl import sleep as task_sleep


class BingoReward(BaseDuel):
    def claim(self, *, include_orb=False):
        try:
            import cv2
        except ImportError:
            print("缺少 OpenCV，跳过宾果奖励")
            return

        template_dir = os.path.join(
            os.path.dirname(os.path.dirname(__file__)), "img", "guojifu", "event", "bingo"
        )
        templates = {
            name: cv2.imread(os.path.join(template_dir, name + ".png"))
            for name in ("menu", "menu_alert", "shortcut", "alert", "title", "close")
        }
        if any(template is None for template in templates.values()):
            print("宾果奖励模板缺失，跳过领取")
            return

        board_open = False
        opened_ui = False
        board_scale = 1.0
        board_anchor = None
        try:
            for name in ("menu", "shortcut", "title"):
                frame, origin = MapPageDetector._capture_game_frame()
                template = templates[name]
                best_score, best_point, best_scale = 0.0, None, 1.0
                for scale in (1.0, 0.9, 0.8, 0.7, 0.6, 1.1, 1.2, 1.3, 1.4):
                    resized = cv2.resize(template, None, fx=scale, fy=scale)
                    if resized.shape[0] > frame.shape[0] or resized.shape[1] > frame.shape[1]:
                        continue
                    _, score, _, point = cv2.minMaxLoc(
                        cv2.matchTemplate(frame, resized, cv2.TM_CCOEFF_NORMED)
                    )
                    if score > best_score:
                        best_score, best_point, best_scale = score, point, scale
                if best_score < (0.84 if name == "title" else 0.82):
                    print(f"未找到宾果{name}界面，跳过领取")
                    return
                if name == "title":
                    board_open = True
                    board_scale = best_scale
                    board_anchor = (origin[0] + best_point[0], origin[1] + best_point[1])
                    break
                if name == "menu":
                    x0, y0, x1, y1, alert_name = 20, -25, 70, 25, "menu_alert"
                else:
                    x0, y0, x1, y1, alert_name = 35, -40, 90, 20, "alert"
                left = max(0, best_point[0] + round(x0 * best_scale))
                top = max(0, best_point[1] + round(y0 * best_scale))
                right = min(frame.shape[1], best_point[0] + round(x1 * best_scale))
                bottom = min(frame.shape[0], best_point[1] + round(y1 * best_scale))
                alert = cv2.resize(templates[alert_name], None, fx=best_scale, fy=best_scale)
                region = frame[top:bottom, left:right]
                if region.shape[0] < alert.shape[0] or region.shape[1] < alert.shape[1]:
                    print(f"{name} 感叹号区域不可见，跳过领取")
                    return
                _, alert_score, _, _ = cv2.minMaxLoc(
                    cv2.matchTemplate(region, alert, cv2.TM_CCOEFF_NORMED)
                )
                if alert_score < 0.82:
                    print(f"{name} 图标没有红色感叹号，跳过领取")
                    return
                x = origin[0] + best_point[0] + round(template.shape[1] * best_scale / 2)
                y = origin[1] + best_point[1] + round(template.shape[0] * best_scale / 2)
                if not ClickUtils.click_by_pos(x, y):
                    print("打开宾果入口失败，跳过领取")
                    return
                opened_ui = True
                task_sleep(1)

            claimed = 0
            # VRAINS diamond is checked every duel. The lower-middle orb is
            # checked only on the two designated visits after an orb refill.
            cells = ((165, 470), (165, 640)) if include_orb else ((165, 470),)
            for index, (dx, dy) in enumerate(cells):
                frame, _ = MapPageDetector._capture_game_frame()
                title = cv2.resize(templates["title"], None, fx=board_scale, fy=board_scale)
                _, score, _, _ = cv2.minMaxLoc(
                    cv2.matchTemplate(frame, title, cv2.TM_CCOEFF_NORMED)
                )
                if score < 0.84:
                    print("宾果页面已关闭，停止检查奖励")
                    break
                x = board_anchor[0] + round(dx * board_scale)
                y = board_anchor[1] + round(dy * board_scale)
                if not ClickUtils.click_by_pos(x, y):
                    break
                task_sleep(0.5)
                observation = MapPageDetector.read_map_page()
                if observation.overlay == "gift_received" and observation.overlay_action is not None:
                    if not ClickUtils.click_by_location(observation.overlay_action):
                        break
                    claimed += 1
                    if index + 1 < len(cells):
                        task_sleep(0.5)
            print(f"宾果奖励检查完成，确认领取 {claimed} 次")
        except Exception as exc:
            print(f"宾果奖励检查失败，跳过：{type(exc).__name__}")
        finally:
            if board_open:
                # The reward dialog was acknowledged in the loop above. Close
                # immediately; the caller verifies the map after this returns.
                try:
                    frame, origin = MapPageDetector._capture_game_frame()
                    close = cv2.resize(templates["close"], None, fx=board_scale, fy=board_scale)
                    _, score, _, point = cv2.minMaxLoc(
                        cv2.matchTemplate(frame, close, cv2.TM_CCOEFF_NORMED)
                    )
                    closed = score >= 0.82 and ClickUtils.click_by_pos(
                        origin[0] + point[0] + close.shape[1] // 2,
                        origin[1] + point[1] + close.shape[0] // 2,
                    )
                except Exception as exc:
                    print(f"宾果关闭按钮识别失败：{type(exc).__name__}；尝试 Esc")
                    closed = False
                if not closed:
                    ClickUtils.press_key("esc")
            elif opened_ui:
                ClickUtils.press_key("esc")
