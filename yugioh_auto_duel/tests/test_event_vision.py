"""Regression pixels for the gold EVENT badge missed by the old templates."""

import sys
import unittest
from pathlib import Path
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

from constant import SpecialEventConstants
from util import EventUtils
from util.MapPageDetector import ScreenPoint


@unittest.skipIf(cv2 is None, "Requires OpenCV and NumPy")
class EventVisionTest(unittest.TestCase):
    def read(self, path):
        return cv2.imdecode(np.frombuffer((PROJECT_ROOT / path).read_bytes(), np.uint8), 1)

    def test_gold_badge_detects_and_dispatches_in_color_and_grayscale(self):
        for grayscale in (False, True):
            with self.subTest(grayscale=grayscale):
                frame = self.read("tests/fixtures/event_gold_native.png")
                if grayscale:
                    frame = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

                def locate(path):
                    template = self.read(path)
                    if grayscale:
                        template = cv2.cvtColor(template, cv2.COLOR_BGR2GRAY)
                    _, score, _, (x, y) = cv2.minMaxLoc(
                        cv2.matchTemplate(frame, template, cv2.TM_CCOEFF_NORMED)
                    )
                    return ScreenPoint(x + template.shape[1] // 2,
                                       y + template.shape[0] // 2) if score >= 0.9 else None

                if not grayscale:
                    for index in range(1, 6):
                        self.assertIsNone(locate(SpecialEventConstants.event_logo_dir + f"event_{index:02d}.png"))
                self.assertEqual(locate(SpecialEventConstants.event_logo_dir + "event_06.png"), (764, 647))
                with mock.patch.object(EventUtils, "event_Logo_list", []), \
                        mock.patch.object(EventUtils, "get_activity_logo_list", return_value=[]), \
                        mock.patch.object(EventUtils.ClickUtils, "get_img_location", side_effect=locate):
                    self.assertTrue(EventUtils.if_exist_activity())
                    self.assertEqual(EventUtils.get_activity_file_name(), "event_06.png")
                    # Keep the cyan banner and news panel: neither is a character event.
                    frame[630:665, 710:815] = 0
                    self.assertFalse(EventUtils.if_exist_activity())
                    self.assertIsNone(EventUtils.get_activity_file_name())


if __name__ == "__main__":
    unittest.main()
