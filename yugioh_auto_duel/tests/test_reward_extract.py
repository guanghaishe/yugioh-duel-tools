import io
import threading
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import cv2
import numpy as np

from constant import CommonConstants, RewardConstants
from duel_module.BaseDuel import BaseDuel
from duel_module.RewardExtract import RewardExtract, _draw_once_disabled, _find_control
from gui.YugiohGUI import YugiohGUI
from util import ClickUtils, MapPageDetector
from util.MapPageDetector import MapPageObservation, ScreenPoint
from util.TaskControl import TaskCancelled, TaskControl, task_scope


FIXTURE = Path(__file__).parent / "fixtures" / "reward_extract_network_retry_native.png"
INSUFFICIENT_COINS_FIXTURE = FIXTURE.with_name("reward_extract_insufficient_coins_native.png")
RETRY = ScreenPoint(642, 706)
LIST = ScreenPoint(300, 400)
DRAW = ScreenPoint(LIST.x, LIST.y + RewardConstants.LOTTERY_CLICK_OFFSET_Y)
OK = ScreenPoint(500, 600)


class RewardExtractTest(unittest.TestCase):
    def setUp(self):
        self.config = SimpleNamespace(duel_type="reward_extract")
        self.context = SimpleNamespace()
        self.worker = RewardExtract(self.config, self.context)
        self.worker.MAX_IDLE_OBSERVATIONS = 3
        self.capture = self.enterContext(mock.patch.object(MapPageDetector, "_capture_game_frame"))
        self.detect_retry = self.enterContext(mock.patch.object(
            MapPageDetector, "detect_network_retry",
            side_effect=lambda frame, origin: frame.retry,
        ))
        self.enterContext(mock.patch(
            "duel_module.RewardExtract._find_control",
            side_effect=lambda frame, origin, templates: (
                frame.lottery_list if tuple(templates) == (RewardConstants.lottery_reward_list_img,)
                else frame.hao
            ),
        ))
        self.enterContext(mock.patch(
            "duel_module.RewardExtract._draw_once_disabled",
            side_effect=lambda frame, origin, lottery_list: frame.insufficient_coins,
        ))
        self.click = self.enterContext(mock.patch.object(ClickUtils, "click_by_location", return_value=True))
        self.sleep = self.enterContext(mock.patch("duel_module.RewardExtract.task_sleep"))
        self.log = self.enterContext(redirect_stdout(io.StringIO()))

    @staticmethod
    def scene(*, lottery_list=None, hao=None, retry=False, insufficient_coins=False):
        return SimpleNamespace(
            lottery_list=lottery_list, hao=hao, shape=(1073, 1470, 3),
            insufficient_coins=insufficient_coins,
            retry=MapPageObservation(overlay="network_retry", overlay_action=RETRY) if retry else None,
        ), (0, 0)

    def assert_clicks(self, *points):
        self.assertEqual(self.click.call_args_list, [mock.call(point) for point in points])

    def test_retries_at_each_phase_and_finishes_once(self):
        ready = self.scene(lottery_list=LIST)
        result = self.scene(hao=OK)
        overlay = self.scene(retry=True, lottery_list=LIST, hao=OK)
        self.capture.side_effect = [overlay, ready, overlay, self.scene(), result, overlay, result, ready]

        self.worker.extractLotteryReward()

        self.assert_clicks(RETRY, DRAW, RETRY, OK, RETRY, OK)
        self.assertEqual(self.log.getvalue().count("彩票奖励抽取完成"), 1)

    def test_clicking_ok_then_retry_can_return_directly_to_reward_page(self):
        ready = self.scene(lottery_list=LIST)
        self.capture.side_effect = [ready, self.scene(hao=OK), self.scene(retry=True), ready]

        self.worker.extractLotteryReward()

        self.assert_clicks(DRAW, OK, RETRY)

    def test_recovery_uses_new_draw_coordinates_and_last_retry_can_succeed(self):
        new_list = ScreenPoint(700, 500)
        ready = self.scene(lottery_list=new_list)
        self.capture.side_effect = (
            [self.scene(retry=True)] * BaseDuel.NETWORK_RETRY_MAX_ATTEMPTS
            + [ready, self.scene(hao=OK), ready]
        )

        self.worker.extractLotteryReward()

        self.assert_clicks(*([RETRY] * BaseDuel.NETWORK_RETRY_MAX_ATTEMPTS),
                           ScreenPoint(700, 500 + RewardConstants.LOTTERY_CLICK_OFFSET_Y), OK)

    def test_persistent_retry_never_clicks_draw_or_logs_completion(self):
        self.capture.return_value = self.scene(retry=True, lottery_list=LIST, hao=OK)

        with self.assertRaisesRegex(RuntimeError, "仍未恢复网络连接"):
            self.worker.extractLotteryReward()

        self.assert_clicks(*([RETRY] * BaseDuel.NETWORK_RETRY_MAX_ATTEMPTS))
        self.assertNotIn("彩票奖励抽取完成", self.log.getvalue())

    def test_return_to_list_without_result_does_not_submit_a_second_draw(self):
        ready = self.scene(lottery_list=LIST)
        empty = self.scene(lottery_list=LIST, insufficient_coins=True)
        self.capture.side_effect = [ready, self.scene(retry=True)] + [empty] * 3

        with self.assertRaisesRegex(RuntimeError, "未能确认本轮结果"):
            self.worker.extractLotteryReward()

        self.assert_clicks(DRAW, RETRY)

    def test_final_result_is_counted_then_gui_stops_without_another_round(self):
        gui = YugiohGUI.__new__(YugiohGUI)
        gui.config, gui.runtime_context, gui.stop_flag = self.config, self.context, False
        self.capture.side_effect = [
            self.scene(lottery_list=LIST), self.scene(hao=OK), self.scene(retry=True),
            self.scene(lottery_list=LIST, insufficient_coins=True),
        ]

        gui.worker_reward_extract("奖励抽取", 10000)

        self.assert_clicks(DRAW, OK, RETRY)
        log = self.log.getvalue()
        self.assertEqual(log.count("第 1 次 奖励抽取 结束"), 1)
        self.assertIn("彩票硬币不足，奖励抽取正常结束", log)
        self.assertNotIn("准备运行第 2 次", log)

    def test_confirmation_must_clear_before_finishing(self):
        result = self.scene(hao=OK, lottery_list=LIST)
        self.capture.side_effect = [self.scene(lottery_list=LIST)] + [result] * 4

        with self.assertRaisesRegex(RuntimeError, "未能识别返回彩票奖励页"):
            self.worker.extractLotteryReward()

        self.assert_clicks(DRAW, OK)

    def test_cancellation_during_retry_wait_aborts_round(self):
        control = TaskControl()
        self.capture.return_value = self.scene(retry=True)

        def stop_during_wait(seconds):
            control.stop()
            control.wait(seconds)

        self.sleep.side_effect = stop_during_wait
        with task_scope(control), self.assertRaises(TaskCancelled):
            self.worker.extractLotteryReward()

        self.assert_clicks(RETRY)

    def test_pause_crossing_detection_discards_old_coordinates(self):
        old_list = ScreenPoint(700, 500)
        ready = self.scene(lottery_list=LIST)
        self.capture.side_effect = [self.scene(lottery_list=old_list), ready, self.scene(hao=OK), ready]
        with mock.patch("duel_module.RewardExtract.checkpoint", side_effect=[0, 1] + [1] * 6):
            self.worker.extractLotteryReward()

        self.assert_clicks(DRAW, OK)

    def test_gui_starting_on_retry_stays_in_lottery_and_stops_after_failed_input(self):
        gui = YugiohGUI.__new__(YugiohGUI)
        gui.config, gui.runtime_context = self.config, self.context
        gui.stop_flag, gui.stop_event = False, threading.Event()
        self.capture.return_value = self.scene(retry=True)
        self.click.return_value = False
        with mock.patch.object(BaseDuel, "_dismiss_appearance_popup"), \
                mock.patch.object(MapPageDetector, "read_map_page") as read_map:
            gui._run_worker(gui.worker_reward_extract, "奖励抽取", 2)

        read_map.assert_not_called()
        self.assert_clicks(RETRY)
        self.assertTrue(gui.stop_event.is_set())
        self.assertIn("点击网络重试按钮失败", self.log.getvalue())
        self.assertNotIn("第 1 次 奖励抽取 结束", self.log.getvalue())
        self.assertNotIn("准备运行第 2 次", self.log.getvalue())


class RewardExtractVisionTest(unittest.TestCase):
    def test_reported_insufficient_coins_stops_gui_without_draw_or_error(self):
        frame = cv2.imdecode(np.frombuffer(INSUFFICIENT_COINS_FIXTURE.read_bytes(), np.uint8), cv2.IMREAD_COLOR)
        gui = YugiohGUI.__new__(YugiohGUI)
        gui.config = SimpleNamespace(duel_type="reward_extract")
        gui.runtime_context = SimpleNamespace()
        gui.stop_flag, gui.stop_event = False, threading.Event()
        with mock.patch.object(BaseDuel, "_dismiss_appearance_popup"), \
                mock.patch.object(MapPageDetector, "_capture_game_frame", return_value=(frame, (41, 700))), \
                mock.patch.object(ClickUtils, "click_by_location") as click, \
                redirect_stdout(io.StringIO()) as log:
            gui._run_worker(gui.worker_reward_extract, "奖励抽取", 10000)

        click.assert_not_called()
        self.assertFalse(gui.stop_event.is_set())
        self.assertIn("彩票硬币不足，奖励抽取正常结束", log.getvalue())
        self.assertNotIn("彩票奖励抽取完成", log.getvalue())
        self.assertNotIn("准备运行第 2 次", log.getvalue())

    def test_gray_double_draw_does_not_stop_when_single_draw_has_color(self):
        frame = cv2.imdecode(np.frombuffer(INSUFFICIENT_COINS_FIXTURE.read_bytes(), np.uint8), cv2.IMREAD_COLOR)
        origin = (41, 700)
        anchor = _find_control(frame, origin, (RewardConstants.lottery_reward_list_img,))
        self.assertIsNotNone(anchor)
        self.assertTrue(_draw_once_disabled(frame, origin, anchor))

        single_draw = frame[140:241, 45:264]
        single_draw[:] = np.clip(single_draw.astype(np.int16) + (40, 0, -15), 0, 255)
        self.assertFalse(_draw_once_disabled(frame, origin, anchor))

    def test_dimming_whole_page_does_not_prove_insufficient_coins(self):
        frame = cv2.imdecode(np.frombuffer(INSUFFICIENT_COINS_FIXTURE.read_bytes(), np.uint8), cv2.IMREAD_COLOR)
        dimmed = frame // 3
        anchor = _find_control(dimmed, (0, 0), (RewardConstants.lottery_reward_list_img,))
        self.assertIsNotNone(anchor)
        self.assertFalse(_draw_once_disabled(dimmed, (0, 0), anchor))

    def test_reported_screenshot_targets_blue_retry_and_respects_origin(self):
        frame = cv2.imdecode(np.frombuffer(FIXTURE.read_bytes(), dtype=np.uint8), cv2.IMREAD_COLOR)
        overlay = MapPageDetector.detect_network_retry(frame, (0, 107))
        self.assertIsNotNone(overlay)
        self.assertEqual(overlay.overlay_action, RETRY)

        frame[:, 517:769] = 0
        self.assertIsNone(MapPageDetector.detect_network_retry(frame, (0, 107)))

    def test_normal_round_matches_existing_templates_in_game_frame(self):
        def scene(path, x, y):
            frame = np.zeros((750, 900, 3), dtype=np.uint8)
            template = cv2.imdecode(np.frombuffer(Path(path).read_bytes(), dtype=np.uint8), cv2.IMREAD_COLOR)
            h, w = template.shape[:2]
            frame[y:y + h, x:x + w] = template
            return (frame, (40, 60)), ScreenPoint(40 + x + w // 2, 60 + y + h // 2)

        ready, lottery_list = scene(RewardConstants.lottery_reward_list_img, 240, 170)
        result, ok = scene(Path(CommonConstants.hao_logo_dir) / "01.png", 330, 440)
        draw = ScreenPoint(lottery_list.x, lottery_list.y + RewardConstants.LOTTERY_CLICK_OFFSET_Y)
        with mock.patch.object(MapPageDetector, "_capture_game_frame", side_effect=[ready, result, ready]), \
                mock.patch.object(ClickUtils, "click_by_location", return_value=True) as click:
            RewardExtract(None, None).extractLotteryReward()

        self.assertEqual(click.call_args_list, [mock.call(draw), mock.call(ok)])


if __name__ == "__main__":
    unittest.main()
