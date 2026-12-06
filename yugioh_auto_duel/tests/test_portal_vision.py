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
except ImportError:
    cv2 = None

from duel_module.PortalDuel import PortalDuel  # noqa: E402
from util import ClickUtils  # noqa: E402


class PortalWindowRegionTest(unittest.TestCase):
    def setUp(self):
        self.context = SimpleNamespace(duel_success_flag=True)
        self.duel = PortalDuel(SimpleNamespace(portal_duel_return_to_world=False), self.context)
        self.screen_size = mock.patch.object(ClickUtils.pyautogui, "size", return_value=(2560, 1600)).start()
        self.addCleanup(mock.patch.stopall)

    def test_button_region_uses_exact_game_window_bottom_quarter(self):
        window = SimpleNamespace(
            title="Yu-Gi-Oh! DUEL LINKS", left=51, top=205, width=1944, height=1144,
            isMinimized=False, isActive=True,
        )
        other = SimpleNamespace(title="Yu-Gi-Oh! DUEL LINKS - preview")
        window_api = mock.Mock()
        window_api.getWindowsWithTitle.return_value = [other, window]
        with mock.patch.dict(sys.modules, {"pygetwindow": window_api}):
            self.assertEqual(self.duel._portal_button_region(), (51, 1063, 1944, 286))

    def test_unknown_duplicate_or_minimized_window_stops_without_screen_search(self):
        window = SimpleNamespace(title="Yu-Gi-Oh! DUEL LINKS", isMinimized=True)
        for windows in ([], [window, window], [window]):
            with self.subTest(count=len(windows)), \
                    mock.patch.dict(sys.modules, {"pygetwindow": mock.Mock(
                        getWindowsWithTitle=mock.Mock(return_value=windows)
                    )}), \
                    mock.patch.object(ClickUtils, "get_img_location") as locate:
                self.context.duel_success_flag = True
                with self.assertRaises(RuntimeError):
                    self.duel._get_portal_duel_loc()
                self.assertFalse(self.context.duel_success_flag)
                locate.assert_not_called()

    def test_negative_window_origin_is_clipped_before_numpy_slicing(self):
        window = SimpleNamespace(
            title="Yu-Gi-Oh! DUEL LINKS", left=-395, top=170, width=1944, height=1144,
            isMinimized=False, isActive=True,
        )
        with mock.patch.dict(sys.modules, {"pygetwindow": mock.Mock(
            getWindowsWithTitle=mock.Mock(return_value=[window])
        )}):
            self.assertEqual(self.duel._portal_button_region(), (0, 1028, 1549, 286))

    def test_button_band_outside_primary_screen_stops_with_clear_reason(self):
        for left, top in ((-2000, 170), (2600, 170), (0, 1700), (0, -1500)):
            with self.subTest(left=left, top=top):
                window = SimpleNamespace(
                    title="Yu-Gi-Oh! DUEL LINKS", left=left, top=top, width=1944, height=1144,
                    isMinimized=False, isActive=True,
                )
                with mock.patch.dict(sys.modules, {"pygetwindow": mock.Mock(
                    getWindowsWithTitle=mock.Mock(return_value=[window])
                )}):
                    with self.assertRaisesRegex(RuntimeError, "主屏幕可见范围"):
                        self.duel._portal_button_region()
                    self.assertFalse(self.context.duel_success_flag)

    def test_region_is_forwarded_and_capture_failure_remains_unknown(self):
        class ImageNotFound(Exception):
            pass

        region = (51, 1063, 1944, 286)
        with mock.patch.object(ClickUtils.pyautogui, "ImageNotFoundException", ImageNotFound), \
                mock.patch.object(ClickUtils.pyautogui, "locateCenterOnScreen") as locate:
            ClickUtils.get_img_location("button.png")
            locate.assert_called_once_with("button.png", confidence=0.9)
            locate.reset_mock()
            ClickUtils.get_img_location("button.png", region=region)
            locate.assert_called_once_with("button.png", confidence=0.9, region=region)
            locate.side_effect = OSError("capture failed")
            with mock.patch.object(self.duel, "_portal_button_region", return_value=region):
                with self.assertRaises(OSError):
                    self.duel._get_portal_duel_loc()
                self.assertEqual(locate.call_args.kwargs["region"], region)

                def fail_button_capture(image, **options):
                    if "region" in options:
                        raise OSError("capture failed")
                    return None

                locate.side_effect = fail_button_capture
                with self.assertRaises(OSError):
                    self.duel._keep_post_duel_page()
            self.assertFalse(self.context.duel_success_flag)


@unittest.skipIf(cv2 is None, "OpenCV is required for screenshot regressions")
class PortalButtonPixelTest(unittest.TestCase):
    def _detect_buttons(self, frame, origin=(51, 205)):
        """Use real region calculation and ClickUtils forwarding with offline pixels."""
        height, width = frame.shape
        import numpy as np
        desktop = np.zeros((1600, 2560), dtype=frame.dtype)
        visible_left, visible_top = max(0, origin[0]), max(0, origin[1])
        visible_right, visible_bottom = min(2560, origin[0] + width), min(1600, origin[1] + height)
        desktop[visible_top:visible_bottom, visible_left:visible_right] = frame[
            visible_top - origin[1]:visible_bottom - origin[1],
            visible_left - origin[0]:visible_right - origin[0],
        ]
        context = SimpleNamespace(duel_success_flag=True)
        duel = PortalDuel(SimpleNamespace(portal_duel_return_to_world=False), context)
        window = SimpleNamespace(
            title="Yu-Gi-Oh! DUEL LINKS", left=origin[0], top=origin[1],
            width=width, height=height, isMinimized=False, isActive=True,
        )

        def locate(image, confidence=0.9, region=None):
            self.assertIsNotNone(region, "Portal buttons must not search the full desktop")
            left, top, region_width, region_height = region
            crop = desktop[top:top + region_height, left:left + region_width]
            template = cv2.imread(str(PROJECT_ROOT / image), cv2.IMREAD_GRAYSCALE)
            self.assertIsNotNone(template)
            _, score, _, (x, y) = cv2.minMaxLoc(
                cv2.matchTemplate(crop, template, cv2.TM_CCOEFF_NORMED)
            )
            if score < confidence:
                return None
            return SimpleNamespace(
                x=left + x + template.shape[1] // 2,
                y=top + y + template.shape[0] // 2,
            )

        window_api = mock.Mock(getWindowsWithTitle=mock.Mock(return_value=[window]))
        with mock.patch.dict(sys.modules, {"pygetwindow": window_api}), \
                mock.patch.object(ClickUtils.pyautogui, "size", return_value=(2560, 1600)), \
                mock.patch.object(ClickUtils.pyautogui, "locateCenterOnScreen", side_effect=locate):
            return duel._get_portal_duel_loc(), duel._get_portal_auto_duel_loc()

    def test_native_exhausted_portal_stops_settlement_in_both_return_modes(self):
        frame = cv2.imread(str(PROJECT_ROOT / "tests/fixtures/portal_insufficient_items_native.png"), 0)
        self.assertEqual(frame.shape, (1070, 1366))
        template = cv2.imread(str(PROJECT_ROOT / "img/guojifu/duel/portal logos/insufficient_items.png"), 0)
        _, score, _, position = cv2.minMaxLoc(cv2.matchTemplate(frame, template, cv2.TM_CCOEFF_NORMED))
        self.assertGreaterEqual(score, 0.99)
        self.assertEqual(position, (230, 904))
        for return_to_world in (True, False):
            with self.subTest(return_to_world=return_to_world):
                context = SimpleNamespace(duel_success_flag=True)
                duel = PortalDuel(SimpleNamespace(portal_duel_return_to_world=return_to_world), context)
                region = (0, 802, 1366, 268)

                def locate(image, confidence=0.9, region=None):
                    self.assertEqual(region, (0, 802, 1366, 268))
                    left, top, width, height = region
                    crop = frame[top:top + height, left:left + width]
                    needle = cv2.imread(str(PROJECT_ROOT / image), 0)
                    _, match, _, (x, y) = cv2.minMaxLoc(cv2.matchTemplate(crop, needle, cv2.TM_CCOEFF_NORMED))
                    return SimpleNamespace(x=x, y=y) if match >= confidence else None

                with mock.patch.object(duel, "_portal_button_region", return_value=region), \
                        mock.patch.object(ClickUtils.pyautogui, "locateCenterOnScreen", side_effect=locate), \
                        mock.patch.object(ClickUtils.pyautogui, "click") as click:
                    self.assertTrue(duel._keep_post_duel_page())
                    self.assertTrue(duel.insufficient_items)
                    self.assertFalse(context.duel_success_flag)
                    click.assert_not_called()

    def test_native_reward_header_matches_small_template_but_button_band_rejects_it(self):
        frame = cv2.imread(str(PROJECT_ROOT / "tests/fixtures/portal_reward_false_duel_native.png"), 0)
        self.assertIsNotNone(frame)
        self.assertEqual(frame.shape, (1144, 1944))
        template = cv2.imread(str(PROJECT_ROOT / "img/guojifu/duel/duel logos/duel 03.png"), 0)
        _, score, _, (_, y) = cv2.minMaxLoc(cv2.matchTemplate(frame, template, cv2.TM_CCOEFF_NORMED))
        self.assertGreaterEqual(score, 0.9)
        self.assertLess(y, frame.shape[0] * 0.75)
        self.assertEqual(self._detect_buttons(frame), (None, None))

    def test_ready_button_remains_detectable_in_bottom_band(self):
        frame = cv2.imread(str(PROJECT_ROOT / "tests/fixtures/portal_ready_native.png"), 0)
        self.assertIsNotNone(frame)
        self.assertEqual(frame.shape, (1144, 1944))
        ordinary, final = self._detect_buttons(frame)
        self.assertIsNotNone(ordinary)
        self.assertIsNone(final)

    def test_ready_button_is_detectable_when_window_starts_left_of_screen(self):
        frame = cv2.imread(str(PROJECT_ROOT / "tests/fixtures/portal_ready_native.png"), 0)
        ordinary, final = self._detect_buttons(frame, origin=(-395, 170))
        self.assertIsNotNone(ordinary)
        self.assertGreaterEqual(ordinary.x, 0)
        self.assertGreaterEqual(ordinary.y, 1028)
        self.assertIsNone(final)


if __name__ == "__main__":
    unittest.main()
