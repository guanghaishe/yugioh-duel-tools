from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
import pyscreeze

from constant import CommonConstants, RewardConstants
from duel_module.BaseDuel import BaseDuel
from util import ClickUtils, MapPageDetector
from util.MapPageDetector import ScreenPoint
from util.TaskControl import checkpoint, sleep as task_sleep


class RewardExtract:
    MAX_IDLE_OBSERVATIONS = 20

    def __init__(self, config, runtime_context):
        self.config = config
        self.runtime_context = runtime_context
        self.insufficient_coins = False

    def extractLotteryReward(self) -> bool:
        """确认一轮奖励后返回 True，开始前硬币不足时返回 False。"""
        self.insufficient_coins = False
        hao_templates = sorted(Path(CommonConstants.hao_logo_dir).glob("*.png"))
        network_attempts = 0
        idle = 0
        draw_submitted = False
        # Retry can restore the result dialog or complete the pending confirmation.
        confirmed_at_retry = None

        while idle < self.MAX_IDLE_OBSERVATIONS:
            generation = checkpoint()
            frame, origin = MapPageDetector._capture_game_frame()
            retry = MapPageDetector.detect_network_retry(frame, origin)
            if retry is not None:
                if checkpoint() != generation:
                    continue
                if network_attempts >= BaseDuel.NETWORK_RETRY_MAX_ATTEMPTS:
                    raise RuntimeError(f"点击重试 {network_attempts} 次后仍未恢复网络连接")
                network_attempts += 1
                print(f"奖励抽取遇到网络弹窗，点击重试（{network_attempts}/{BaseDuel.NETWORK_RETRY_MAX_ATTEMPTS}）")
                if not ClickUtils.click_by_location(retry.overlay_action):
                    raise RuntimeError("点击网络重试按钮失败")
                idle = 0
                task_sleep(3)
                continue

            hao = _find_control(frame, origin, hao_templates) if draw_submitted else None
            lottery_list = None
            if hao is None and (not draw_submitted or confirmed_at_retry is not None):
                lottery_list = _find_control(frame, origin, (RewardConstants.lottery_reward_list_img,))
            insufficient_coins = lottery_list is not None and _draw_once_disabled(frame, origin, lottery_list)
            if checkpoint() != generation:
                continue

            if hao is not None and confirmed_at_retry != network_attempts:
                if not ClickUtils.click_by_location(hao):
                    raise RuntimeError("点击抽取结果的“好”按钮失败")
                confirmed_at_retry = network_attempts
                idle = 0
                continue
            if lottery_list is not None:
                self.insufficient_coins = insufficient_coins
                if confirmed_at_retry is not None:
                    print("彩票奖励抽取完成")
                    return True
                if self.insufficient_coins:
                    return False
                draw = ScreenPoint(lottery_list.x, lottery_list.y + RewardConstants.LOTTERY_CLICK_OFFSET_Y)
                if draw.y >= origin[1] + frame.shape[0]:
                    raise RuntimeError("彩票抽取位置超出游戏窗口，请完整显示奖励页面")
                if not ClickUtils.click_by_location(draw):
                    raise RuntimeError("点击彩票抽取位置失败")
                draw_submitted = True
                idle = 0
                continue
            idle += 1
            task_sleep(0.5)

        if confirmed_at_retry is not None:
            raise RuntimeError("确认奖励后未能识别返回彩票奖励页")
        if draw_submitted:
            raise RuntimeError("已点击抽取，但未能确认本轮结果，请检查游戏界面")
        raise RuntimeError("未找到彩票奖励列表，请打开彩票奖励抽取页面")


@lru_cache(maxsize=1)
def _disabled_draw_template():
    path = Path(RewardConstants.lottery_draw_once_disabled_img)
    template = cv2.imdecode(np.frombuffer(path.read_bytes(), np.uint8), cv2.IMREAD_GRAYSCALE)
    if template is None:
        raise ValueError(f"无法读取彩票按钮模板：{path}")
    return template


def _draw_once_disabled(frame, origin, lottery_list):
    x, y = lottery_list.x - origin[0], lottery_list.y - origin[1]
    # Use the blue list button as evidence that the lottery page is in front.
    anchor = frame[y + 7:y + 16, max(0, x - 45):x + 45]
    if not anchor.size:
        return False
    blue = anchor[:, :, 0].astype(np.int16)
    if ((blue >= 95) & (blue - anchor[:, :, 2] >= 45)).mean() < .30:
        return False

    # The cheapest draw is below and to the left of the list. Match its label
    # and price, then check the panel color since correlation accepts recoloring.
    search = frame[y:, :x]
    template = _disabled_draw_template()
    height, width = template.shape
    if search.shape[0] < height or search.shape[1] < width:
        return False
    scores = cv2.matchTemplate(cv2.cvtColor(search, cv2.COLOR_BGR2GRAY), template, cv2.TM_CCOEFF_NORMED)
    _, score, _, (left, top) = cv2.minMaxLoc(scores)
    if score < .90:
        return False
    panel = search[top:top + height, left:left + width]
    return bool((np.ptp(panel, axis=2) <= 12).mean() >= .95)


def _find_control(frame, origin, templates):
    for path in templates:
        try:
            box = pyscreeze.locate(str(path), frame, confidence=0.9)
        except pyscreeze.ImageNotFoundException:
            continue
        if box is not None:
            return ScreenPoint(origin[0] + box.left + box.width // 2,
                               origin[1] + box.top + box.height // 2)
    return None
