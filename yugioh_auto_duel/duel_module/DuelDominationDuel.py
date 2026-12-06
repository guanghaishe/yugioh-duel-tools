from util.TaskControl import sleep as task_sleep, checkpoint
import time

import pyautogui

from constant import CommonConstants, DuelDominationConstants
from duel_module.BaseDuel import BaseDuel
from util import ClickUtils, DuelUtils


class DuelDominationDuel(BaseDuel):
    MAP_READY_RETRIES = 6
    HOUSE_SETTLE_RETRIES = 8
    GOLD_NODE_CLICK_RETRIES = 2
    DUEL_ENTRY_RETRIES = 15
    AFTER_DUEL_RETRIES = 120
    RETRY_INTERVAL_SECONDS = 1
    LOCATION_CHANGE_THRESHOLD = 15
    GOLD_NODE_EDGE_HORIZONTAL_DISTANCE = 76
    GOLD_NODE_EDGE_HORIZONTAL_TOLERANCE = 8
    GOLD_NODE_EDGE_VERTICAL_TOLERANCE = 4
    GOLD_NODE_EDGE_CLICK_Y_OFFSET = 8
    GOLD_NODE_EDGE_CONFIDENCE = 0.65
    GOLD_NODE_EDGE_MIN_GOLD_PIXEL_RATIO = 0.2
    GOLD_NODE_EDGE_SAMPLE_HALF_WIDTH = 16
    GOLD_NODE_EDGE_SAMPLE_HALF_HEIGHT = 19
    GOLD_NODE_HOUSE_EXCLUSION_DISTANCE = 80
    GOLD_NODE_SEARCH_REGION = (0, 0, 900, 900)
    GOLD_NODE_EDGE_CLUSTER_SIZE = 8
    GOLD_NODE_EDGE_MAX_CANDIDATES = 24
    MAP_TARGET_CENTER_X = 414
    MAP_TARGET_BOTTOM_Y = 720

    def __init__(self, config, runtime_context):
        super().__init__(config, runtime_context)
        self.handled_house_locations = []

    def prepare(self):
        self.runtime_context.duel_success_flag = True
        self.runtime_context.duel_loc = None

        if not self._wait_for_map():
            self._fail("未识别到决斗主宰地图，请先打开活动地图")
            return

        # A reachable gold node is the primary action. Houses are only a
        # fallback when no gold target is visible.
        if self._enter_gold_node_duel():
            return

        print("未找到金色节点，尝试处理一次黄色房屋事件")
        if self._handle_house_event() and self._enter_gold_node_duel():
            return

        self._fail("未能从金色节点进入决斗，结束本轮")

    def _wait_for_map(self):
        for _ in range(self.MAP_READY_RETRIES):
            if self._is_map_ready():
                return True
            self._click_retry_once()
            task_sleep(self.RETRY_INTERVAL_SECONDS)
        return False

    def _is_map_ready(self):
        return ClickUtils.get_img_location(DuelDominationConstants.map_logo_img) is not None

    def _is_activity_page(self):
        return ClickUtils.get_img_location(DuelDominationConstants.activity_title_img) is not None

    def _handle_house_event(self):
        for house_loc in self._get_unhandled_house_locations():
            print(f"检测到黄色房屋，点击位置: {house_loc}")
            if not ClickUtils.click_by_location(house_loc):
                print("黄色房屋点击失败，尝试下一个候选")
                continue

            task_sleep(self.RETRY_INTERVAL_SECONDS)
            if self._is_unreachable_target():
                self.handled_house_locations.append(house_loc)
                print("黄色房屋不在相邻区域，尝试下一个候选")
                continue

            for _ in range(self.HOUSE_SETTLE_RETRIES - 1):
                self._click_retry_once()
                task_sleep(self.RETRY_INTERVAL_SECONDS)

            self.handled_house_locations.append(house_loc)
            print("黄色房屋点击后已完成有界等待，继续查找金色节点")
            return True

        return False

    def _get_unhandled_house_locations(self):
        try:
            checkpoint()
            locations = pyautogui.locateAllOnScreen(
                DuelDominationConstants.yellow_house_img,
                confidence=0.9,
            )
            centers = [pyautogui.center(location) for location in locations]
            unhandled = [
                center for center in centers if not self._is_house_handled(center)
            ]
            return sorted(unhandled, key=lambda center: center.y, reverse=True)
        except pyautogui.ImageNotFoundException:
            return []
        except Exception as error:
            print(f"获取黄色房屋位置异常: {error}")
        return []

    @staticmethod
    def _is_unreachable_target():
        return (
            ClickUtils.get_img_location(DuelDominationConstants.unreachable_area_img)
            is not None
        )

    def _enter_gold_node_duel(self):
        for attempt in range(self.GOLD_NODE_CLICK_RETRIES):
            gold_node_loc = self._wait_for_gold_node()
            if gold_node_loc is None:
                return False

            print(f"点击金色发光节点（第 {attempt + 1} 次尝试）: {gold_node_loc}")
            if not ClickUtils.click_by_location(gold_node_loc):
                continue
            if self._advance_to_duel_logo():
                return True

        return False

    def _wait_for_gold_node(self):
        for _ in range(self.MAP_READY_RETRIES):
            gold_node_loc = self._get_gold_node_location()
            if gold_node_loc is not None:
                return gold_node_loc
            self._click_retry_once()
            task_sleep(self.RETRY_INTERVAL_SECONDS)
        print("地图上未识别到可攻占的金色节点")
        return None

    def _get_gold_node_location(self):
        gold_node_loc = ClickUtils.get_img_location(DuelDominationConstants.gold_node_img)
        if gold_node_loc is not None:
            return gold_node_loc

        left_edge_locs = self._get_all_image_locations(
            DuelDominationConstants.gold_node_left_edge_img,
            confidence=self.GOLD_NODE_EDGE_CONFIDENCE,
            region=self.GOLD_NODE_SEARCH_REGION,
        )
        right_edge_locs = self._get_all_image_locations(
            DuelDominationConstants.gold_node_right_edge_img,
            confidence=self.GOLD_NODE_EDGE_CONFIDENCE,
            region=self.GOLD_NODE_SEARCH_REGION,
        )
        if not left_edge_locs and not right_edge_locs:
            return None

        try:
            checkpoint()
            screenshot = pyautogui.screenshot()
        except Exception as error:
            print(f"获取金色节点颜色校验截图异常: {error}")
            return None

        raw_left_count = len(left_edge_locs)
        raw_right_count = len(right_edge_locs)
        left_edge_locs = self._prepare_gold_edge_candidates(
            left_edge_locs,
            screenshot,
            self.GOLD_NODE_EDGE_HORIZONTAL_DISTANCE // 2,
        )
        right_edge_locs = self._prepare_gold_edge_candidates(
            right_edge_locs,
            screenshot,
            -(self.GOLD_NODE_EDGE_HORIZONTAL_DISTANCE // 2),
        )
        print(
            "Gold edge candidates: "
            f"raw_left={raw_left_count}, raw_right={raw_right_count}, "
            f"usable_left={len(left_edge_locs)}, "
            f"usable_right={len(right_edge_locs)}"
        )

        house_locs = self._get_all_image_locations(
            DuelDominationConstants.yellow_house_img
        )
        edge_pair = self._find_best_gold_edge_pair(
            left_edge_locs,
            right_edge_locs,
            screenshot,
            house_locs,
        )
        if edge_pair is None:
            target = self._find_best_single_gold_edge_target(
                left_edge_locs,
                right_edge_locs,
                screenshot,
                house_locs,
            )
            if target is None:
                print(
                    "Gold node edges did not form a valid target: "
                    f"left_candidates={len(left_edge_locs)}, "
                    f"right_candidates={len(right_edge_locs)}"
                )
                return None
            print(f"通过金色边缘和颜色识别到黄色人物底座: {target}")
            return target

        left_edge_loc, right_edge_loc = edge_pair
        target_x = round((left_edge_loc.x + right_edge_loc.x) / 2)
        target_y = (
            round((left_edge_loc.y + right_edge_loc.y) / 2)
            + self.GOLD_NODE_EDGE_CLICK_Y_OFFSET
        )
        target = pyautogui.Point(target_x, target_y)
        print(f"通过成对金色边缘识别到被角色遮挡的节点: {target}")
        return target

    @staticmethod
    def _get_all_image_locations(target_img, confidence=0.9, region=None):
        try:
            locate_kwargs = {"confidence": confidence}
            if region is not None:
                locate_kwargs["region"] = region
            checkpoint()
            matches = pyautogui.locateAllOnScreen(
                target_img,
                **locate_kwargs,
            )
            return [pyautogui.center(match) for match in matches]
        except pyautogui.ImageNotFoundException:
            return []
        except Exception as error:
            print(f"Failed to locate all image matches for {target_img}: {error}")
            return []

    def _prepare_gold_edge_candidates(self, locations, screenshot, x_offset):
        clustered_locations = self._coalesce_overlapping_locations(locations)
        gold_locations = [
            location
            for location in clustered_locations
            if self._is_gold_colored_edge(screenshot, location)
        ]
        gold_locations.sort(
            key=lambda location: self._map_target_rank(
                location.x + x_offset,
                location.y + self.GOLD_NODE_EDGE_CLICK_Y_OFFSET,
            )
        )
        return gold_locations[: self.GOLD_NODE_EDGE_MAX_CANDIDATES]

    def _coalesce_overlapping_locations(self, locations):
        buckets = {}
        cell_size = self.GOLD_NODE_EDGE_CLUSTER_SIZE
        for location in locations:
            key = (int(location.x) // cell_size, int(location.y) // cell_size)
            bucket = buckets.setdefault(key, [0, 0, 0, location])
            bucket[0] += location.x
            bucket[1] += location.y
            bucket[2] += 1

        clustered_locations = []
        for x_total, y_total, count, first_location in buckets.values():
            if count == 1:
                clustered_locations.append(first_location)
            else:
                clustered_locations.append(
                    pyautogui.Point(round(x_total / count), round(y_total / count))
                )
        return clustered_locations

    def _map_target_rank(self, target_x, target_y):
        return (
            (target_x - self.MAP_TARGET_CENTER_X) ** 2
            + (target_y - self.MAP_TARGET_BOTTOM_Y) ** 2,
            -target_y,
            target_x,
        )

    def _find_best_gold_edge_pair(
        self,
        left_edge_locs,
        right_edge_locs,
        screenshot,
        house_locs,
    ):
        best_pair = None
        best_error = None

        for left_edge_loc in left_edge_locs:
            for right_edge_loc in right_edge_locs:
                horizontal_distance = right_edge_loc.x - left_edge_loc.x
                horizontal_error = abs(
                    horizontal_distance - self.GOLD_NODE_EDGE_HORIZONTAL_DISTANCE
                )
                vertical_error = abs(right_edge_loc.y - left_edge_loc.y)
                if (
                    horizontal_error > self.GOLD_NODE_EDGE_HORIZONTAL_TOLERANCE
                    or vertical_error > self.GOLD_NODE_EDGE_VERTICAL_TOLERANCE
                ):
                    continue

                target_x = round((left_edge_loc.x + right_edge_loc.x) / 2)
                target_y = (
                    round((left_edge_loc.y + right_edge_loc.y) / 2)
                    + self.GOLD_NODE_EDGE_CLICK_Y_OFFSET
                )
                if self._is_near_house(target_x, target_y, house_locs):
                    continue

                pair_error = horizontal_error + vertical_error
                if best_error is None or pair_error < best_error:
                    best_error = pair_error
                    best_pair = (left_edge_loc, right_edge_loc)

        return best_pair

    def _find_best_single_gold_edge_target(
        self,
        left_edge_locs,
        right_edge_locs,
        screenshot,
        house_locs,
    ):
        targets = []
        half_distance = self.GOLD_NODE_EDGE_HORIZONTAL_DISTANCE // 2
        edge_groups = (
            (left_edge_locs, half_distance),
            (right_edge_locs, -half_distance),
        )
        for edge_locs, x_offset in edge_groups:
            for edge_loc in edge_locs:

                target_x = edge_loc.x + x_offset
                target_y = edge_loc.y + self.GOLD_NODE_EDGE_CLICK_Y_OFFSET
                if self._is_near_house(target_x, target_y, house_locs):
                    continue
                targets.append(pyautogui.Point(target_x, target_y))

        if not targets:
            return None

        return min(
            targets,
            key=lambda target: self._map_target_rank(target.x, target.y),
        )

    def _is_near_house(self, target_x, target_y, house_locs):
        max_distance_squared = self.GOLD_NODE_HOUSE_EXCLUSION_DISTANCE ** 2
        return any(
            (house_loc.x - target_x) ** 2 + (house_loc.y - target_y) ** 2
            <= max_distance_squared
            for house_loc in house_locs
        )

    def _is_gold_colored_edge(self, screenshot, location):
        screen_width, screen_height = screenshot.size
        left = max(0, int(location.x) - self.GOLD_NODE_EDGE_SAMPLE_HALF_WIDTH)
        top = max(0, int(location.y) - self.GOLD_NODE_EDGE_SAMPLE_HALF_HEIGHT)
        right = min(
            screen_width,
            int(location.x) + self.GOLD_NODE_EDGE_SAMPLE_HALF_WIDTH,
        )
        bottom = min(
            screen_height,
            int(location.y) + self.GOLD_NODE_EDGE_SAMPLE_HALF_HEIGHT,
        )
        pixels = list(
            screenshot.crop((left, top, right, bottom)).convert("RGB").getdata()
        )
        if not pixels:
            return False

        gold_pixels = sum(
            red > 150
            and green > 80
            and blue < 130
            and red > blue * 1.5
            and green > blue * 1.15
            for red, green, blue in pixels
        )
        return (
            gold_pixels / len(pixels)
            >= self.GOLD_NODE_EDGE_MIN_GOLD_PIXEL_RATIO
        )

    def _advance_to_duel_logo(self):
        opponent_clicks = 0

        for _ in range(self.DUEL_ENTRY_RETRIES):
            duel_logo_loc = DuelUtils.get_duel_logo_loc()
            if duel_logo_loc is not None:
                self.runtime_context.duel_loc = duel_logo_loc
                print("已进入决斗准备页面")
                return True

            opponent_loc = ClickUtils.get_img_location(DuelDominationConstants.opponent_ap_img)
            if opponent_loc is not None and opponent_clicks < 2:
                opponent_clicks += 1
                print(f"选择人物列表第一项（第 {opponent_clicks} 次尝试）")
                ClickUtils.click_by_location(opponent_loc)
            elif ClickUtils.get_img_location(CommonConstants.dialog_fast_forward_img) is not None:
                ClickUtils.click_by_img(CommonConstants.dialog_fast_forward_img)
            elif ClickUtils.get_img_location(CommonConstants.dialog_mark_img) is not None:
                ClickUtils.click_by_img(CommonConstants.dialog_mark_img)
            elif ClickUtils.get_img_location(CommonConstants.cancel_img) is not None:
                ClickUtils.click_by_img(CommonConstants.cancel_img)

            self._click_retry_once()
            task_sleep(self.RETRY_INTERVAL_SECONDS)

        print("等待人物选择、对话或决斗按钮超时")
        return False

    def _click_retry_once(self):
        if ClickUtils.get_img_location(CommonConstants.retry_img) is not None:
            print("检测到重试按钮，执行一次重试")
            ClickUtils.click_by_img(CommonConstants.retry_img)

    def after_duel(self):
        self.runtime_context.duel_loc = None

        if self.runtime_context.duel_success_flag is False:
            return

        for _ in range(self.AFTER_DUEL_RETRIES):
            if self._is_activity_page():
                print("检测到决斗主宰标题，已返回活动地图")
                return

            if self._click_after_duel_action():
                task_sleep(self.RETRY_INTERVAL_SECONDS)
                continue

            self._click_retry_once()
            task_sleep(self.RETRY_INTERVAL_SECONDS)

        self._fail("等待返回决斗主宰地图超时，结束本轮")

    def _click_after_duel_action(self):
        double_level_up_loc = ClickUtils.get_img_location(CommonConstants.double_level_up_img)
        if double_level_up_loc is not None:
            confirm_loc = ClickUtils.get_img_location(CommonConstants.confirm_img)
            if confirm_loc is not None:
                print("检测到双升页面，点击确定")
                return ClickUtils.click_by_location(confirm_loc)

        # Progress actions win when an earlier page template remains visible.
        if ClickUtils.get_img_location(CommonConstants.next_step_img) is not None:
            print("点击下一步")
            return ClickUtils.click_by_img(CommonConstants.next_step_img)

        if ClickUtils.get_img_location(CommonConstants.duel_evaluation_img) is not None:
            print("点击决斗评价加速")
            return ClickUtils.click_by_img(CommonConstants.duel_evaluation_img)

        hao_loc = DuelUtils.get_hao_loc()
        if hao_loc is not None:
            print("点击好")
            return ClickUtils.click_by_location(hao_loc)

        if ClickUtils.get_img_location(CommonConstants.dialog_fast_forward_img) is not None:
            print("活动结束后点击对话框快进图标")
            return ClickUtils.click_by_img(CommonConstants.dialog_fast_forward_img)

        if ClickUtils.get_img_location(CommonConstants.dialog_mark_img) is not None:
            print("活动结束后点击对话框")
            return ClickUtils.click_by_img(CommonConstants.dialog_mark_img)

        if ClickUtils.get_img_location(CommonConstants.cancel_img) is not None:
            print("点击取消")
            return ClickUtils.click_by_img(CommonConstants.cancel_img)

        if ClickUtils.get_img_location(CommonConstants.close_button_img) is not None:
            print("点击关闭")
            return ClickUtils.click_by_img(CommonConstants.close_button_img)

        # The activity page can show its Back button together with the title.
        # Stop before Back can take the task all the way to the home page.
        if self._is_activity_page():
            return False

        if ClickUtils.get_img_location(CommonConstants.back_img) is not None:
            print("点击后退")
            return ClickUtils.click_by_img(CommonConstants.back_img)

        return False

    def _is_house_handled(self, house_loc):
        return any(
            abs(handled_loc.x - house_loc.x) <= self.LOCATION_CHANGE_THRESHOLD
            and abs(handled_loc.y - house_loc.y) <= self.LOCATION_CHANGE_THRESHOLD
            for handled_loc in self.handled_house_locations
        )

    def _fail(self, message):
        print(message)
        self.runtime_context.duel_success_flag = False
