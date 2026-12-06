"""Original pixels from the destination popup that blocked HOME confirmation."""

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
sys.modules.setdefault("pyautogui", mock.MagicMock())
sys.modules.setdefault("pyscreeze", mock.MagicMock())

try:
    import cv2
    import numpy as np
except ImportError:
    cv2 = np = None

from constant import CommonConstants, SpecialEventConstants  # noqa: E402
from duel_module.BaseDuel import AppearancePopupError, BaseDuel  # noqa: E402
from duel_module.SpecialEventDuel import SpecialEventDuel
from util.MapPageDetector import ScreenPoint  # noqa: E402


@unittest.skipIf(cv2 is None, "Requires OpenCV and NumPy")
class AppearancePopupVisionTest(unittest.TestCase):
    def setUp(self):
        self.frame = self.read("tests/fixtures/appearance_destination_native.png")

    def read(self, path):
        return cv2.imdecode(np.frombuffer((PROJECT_ROOT / path).read_bytes(), np.uint8), 1)

    def match(self, path):
        template = self.read(path)
        _, score, _, (x, y) = cv2.minMaxLoc(
            cv2.matchTemplate(self.frame, template, cv2.TM_CCOEFF_NORMED)
        )
        return score, ScreenPoint(round(x + template.shape[1] / 2),
                                  round(y + template.shape[0] / 2))

    def test_reported_pixels_reproduce_missing_button_variant(self):
        self.assertLess(self.match(SpecialEventConstants.goto_activity_img)[0], 0.9)
        score, destination = self.match(SpecialEventConstants.goto_appearance_location_img)
        self.assertGreater(score, 0.99)
        score, close = self.match(CommonConstants.close_button_img)
        self.assertGreater(score, 0.99)
        self.assertEqual(close, (282, 735))
        self.assertLess(close.x, destination.x)
        self.assertLess(abs(close.y - destination.y), 30)

    def test_sevens_notice_text_precedes_dim_event_badge(self):
        self.frame = self.read("tests/fixtures/sevens_appearance_event_badge.png")
        event_path = SpecialEventConstants.event_logo_dir + "event_05.png"
        self.assertGreater(self.match(event_path)[0], 0.9)

        def locate(path):
            score, point = self.match(path)
            return point if score >= 0.9 else None

        with mock.patch("duel_module.SpecialEventDuel.ClickUtils.get_img_location", side_effect=locate), \
                mock.patch("duel_module.SpecialEventDuel.ClickUtils.click_by_location", return_value=True) as click, \
                mock.patch("duel_module.SpecialEventDuel.CommonUtils.click_retry"):
            self.assertTrue(SpecialEventDuel._click_event_entry_once())
        click.assert_called_once_with(ScreenPoint(447, 30))

    def test_real_popup_closes_only_observed_close_and_verifies_disappearance(self):
        context = SimpleNamespace(duel_success_flag=True)
        duel = BaseDuel(None, context)
        visible = True

        def locate(path, *, raise_on_error):
            self.assertTrue(raise_on_error)
            if not visible:
                return None
            score, point = self.match(path)
            return point if score >= 0.9 else None

        def close(point):
            nonlocal visible
            self.assertEqual(point, (282, 735))
            visible = False
            return True

        with mock.patch("duel_module.BaseDuel.ClickUtils.get_img_location", side_effect=locate), \
                mock.patch("duel_module.BaseDuel.ClickUtils.click_by_location", side_effect=close) as click, \
                mock.patch("duel_module.BaseDuel.task_sleep"):
            duel._dismiss_appearance_popup()
        click.assert_called_once()
        self.assertFalse(visible)
        self.assertTrue(context.duel_success_flag)

    def test_destination_without_close_does_not_click(self):
        self.frame[710:760, 230:335] = 0
        context = SimpleNamespace(duel_success_flag=True)

        def locate(path, **kwargs):
            score, point = self.match(path)
            return point if score >= 0.9 else None

        with mock.patch("duel_module.BaseDuel.ClickUtils.get_img_location", side_effect=locate), \
                mock.patch("duel_module.BaseDuel.ClickUtils.click_by_location") as click:
            with self.assertRaisesRegex(AppearancePopupError, "关闭按钮无法确认"):
                BaseDuel(None, context)._dismiss_appearance_popup()
        click.assert_not_called()
        self.assertFalse(context.duel_success_flag)


if __name__ == "__main__":
    unittest.main()
