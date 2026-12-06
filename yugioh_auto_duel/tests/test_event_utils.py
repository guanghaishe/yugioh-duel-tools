import sys
import unittest
from pathlib import Path
from unittest import mock


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
sys.modules.setdefault("pyautogui", mock.MagicMock())
sys.modules.setdefault("pyscreeze", mock.MagicMock())

from constant import SpecialEventConstants  # noqa: E402
from util import EventUtils  # noqa: E402


class ActivityLogoTest(unittest.TestCase):
    def setUp(self):
        self.entries = [
            "appear.png", "appearing.png", "goto_activity.png",
            "goto_appearance_location.png",
        ]
        self.cache = mock.patch.object(EventUtils, "activity_logo_list", [])
        self.cache.start()
        self.addCleanup(self.cache.stop)

    @mock.patch("util.EventUtils.os.listdir")
    def test_navigation_buttons_are_not_event_entries(self, listdir):
        listdir.return_value = self.entries
        self.assertEqual(EventUtils.get_activity_logo_list(), ["appear.png", "appearing.png"])

    def test_cached_navigation_buttons_are_also_excluded(self):
        EventUtils.activity_logo_list = self.entries
        self.assertEqual(EventUtils.get_activity_logo_list(), ["appear.png", "appearing.png"])

    @mock.patch("util.EventUtils.get_event_logo_list", return_value=[])
    @mock.patch("util.EventUtils.ClickUtils.get_img_location")
    def test_navigation_only_screen_is_not_dispatched_as_rescue(self, locate, *_):
        EventUtils.activity_logo_list = self.entries
        locate.side_effect = lambda image: (
            object() if image == SpecialEventConstants.goto_activity_img else None
        )
        self.assertFalse(EventUtils.if_exist_activity())
        self.assertIsNone(EventUtils.get_activity_file_name())
        searched = [call.args[0] for call in locate.call_args_list]
        self.assertNotIn(SpecialEventConstants.goto_activity_img, searched)
        self.assertNotIn(SpecialEventConstants.goto_appearance_location_img, searched)

    @mock.patch("util.EventUtils.get_event_logo_list", return_value=[])
    @mock.patch("util.EventUtils.ClickUtils.get_img_location")
    def test_real_event_entry_remains_detectable(self, locate, *_):
        EventUtils.activity_logo_list = self.entries
        locate.side_effect = lambda image: (
            object() if image.endswith("/appearing.png") else None
        )
        self.assertTrue(EventUtils.if_exist_activity())
        self.assertEqual(EventUtils.get_activity_file_name(), "appearing.png")


if __name__ == "__main__":
    unittest.main()
