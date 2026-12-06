"""A multi-template scan captures the screen once per stable observation."""

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.modules.setdefault("pyautogui", mock.MagicMock())
sys.modules.setdefault("pyscreeze", mock.MagicMock())

from util import ClickUtils  # noqa: E402


class BatchImageSearchTest(unittest.TestCase):
    def test_one_frame_for_multiple_templates_and_first_match(self):
        frame = object()
        point = object()
        with mock.patch.object(ClickUtils, "checkpoint", return_value=1), \
                mock.patch.object(ClickUtils, "_capture_match_frame", return_value=frame) as capture, \
                mock.patch.object(ClickUtils.pyscreeze, "locate",
                                  side_effect=[None, point]) as locate, \
                mock.patch.object(ClickUtils.pyscreeze, "center", side_effect=lambda box: box):
            self.assertIs(ClickUtils.get_first_img_location(["a.png", "b.png", "c.png"]), point)
        capture.assert_called_once_with()
        self.assertEqual(locate.call_args_list, [
            mock.call("a.png", frame, confidence=0.9),
            mock.call("b.png", frame, confidence=0.9),
        ])

    def test_excluding_one_icon_keeps_other_matches_of_the_same_template(self):
        with mock.patch.object(ClickUtils, "_capture_match_frame") as capture, \
                mock.patch.object(ClickUtils.pyscreeze, "locateAll",
                                  return_value=iter([(102, 97), (140, 100)])), \
                mock.patch.object(ClickUtils.pyscreeze, "center", side_effect=lambda box: box):
            point = ClickUtils.get_first_img_location(["passer.png"], exclude_points={(100, 100)})
        self.assertEqual(point, (140, 100))
        capture.assert_called_once_with()

    def test_all_options_preserve_template_order_with_one_capture(self):
        a, b = object(), object()
        with mock.patch.object(ClickUtils, "_capture_match_frame") as capture, \
                mock.patch.object(ClickUtils.pyscreeze, "locate", side_effect=[b, None, a]), \
                mock.patch.object(ClickUtils.pyscreeze, "center", side_effect=lambda box: box):
            self.assertEqual(ClickUtils.get_all_img_locations(["first", "missing", "last"]), [b, a])
        capture.assert_called_once_with()

    def test_passer_retry_skips_initial_wait_and_limits_stuck_dialog(self):
        from util import CommonUtils

        with mock.patch.object(CommonUtils, "task_sleep") as wait, \
                mock.patch.object(ClickUtils, "get_img_location", return_value=None) as find, \
                mock.patch.object(ClickUtils, "click_by_img") as click:
            CommonUtils.click_retry(initial_wait=0, max_attempts=2)
            wait.assert_not_called()
            find.return_value = object()
            with self.assertRaisesRegex(RuntimeError, "2 次"):
                CommonUtils.click_retry(initial_wait=0, max_attempts=2)
        self.assertEqual(click.call_count, 2)
        self.assertEqual(wait.call_args_list, [mock.call(3), mock.call(3)])

    def test_pause_invalidates_frame_before_next_template(self):
        old_frame, new_frame = object(), object()
        with mock.patch.object(ClickUtils, "checkpoint", side_effect=[1, 1, 2, 2, 2, 2, 2, 2]), \
                mock.patch.object(ClickUtils, "_capture_match_frame",
                                  side_effect=[old_frame, new_frame]) as capture, \
                mock.patch.object(ClickUtils.pyscreeze, "locate",
                                  return_value=None) as locate:
            self.assertIsNone(ClickUtils.get_first_img_location(["a.png", "b.png"]))
        self.assertEqual(capture.call_count, 2)
        self.assertEqual(locate.call_args_list, [
            mock.call("a.png", old_frame, confidence=0.9),
            mock.call("a.png", new_frame, confidence=0.9),
            mock.call("b.png", new_frame, confidence=0.9),
        ])


if __name__ == "__main__":
    unittest.main()
