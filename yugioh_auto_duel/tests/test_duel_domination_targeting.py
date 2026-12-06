import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

sys.modules.setdefault("pyautogui", mock.MagicMock())
sys.modules.setdefault("pyscreeze", mock.MagicMock())

from constant import CommonConstants, DuelDominationConstants  # noqa: E402
from duel_module.DuelDominationDuel import DuelDominationDuel  # noqa: E402


class DuelDominationTargetingTest(unittest.TestCase):
    def setUp(self):
        self.duel = DuelDominationDuel(None, SimpleNamespace())
        self.duel._is_gold_colored_edge = mock.Mock(return_value=True)

    @mock.patch("duel_module.DuelDominationDuel.ClickUtils.get_img_location")
    def test_prefers_full_gold_template(self, get_img_location):
        gold_location = SimpleNamespace(x=100, y=200)
        get_img_location.return_value = gold_location

        target = self.duel._get_gold_node_location()

        self.assertIs(target, gold_location)
        get_img_location.assert_called_once_with(DuelDominationConstants.gold_node_img)

    @mock.patch(
        "duel_module.DuelDominationDuel.pyautogui.Point",
        side_effect=lambda x, y: SimpleNamespace(x=x, y=y),
    )
    @mock.patch(
        "duel_module.DuelDominationDuel.pyautogui.center",
        side_effect=lambda location: location,
    )
    @mock.patch("duel_module.DuelDominationDuel.pyautogui.locateAllOnScreen")
    @mock.patch("duel_module.DuelDominationDuel.ClickUtils.get_img_location")
    def test_uses_aligned_gold_edges_when_character_covers_node(
        self,
        get_img_location,
        locate_all_on_screen,
        _center,
        _point,
    ):
        get_img_location.return_value = None
        locate_all_on_screen.side_effect = [
            [SimpleNamespace(x=431, y=544)],
            [SimpleNamespace(x=507, y=544)],
            [],
        ]

        target = self.duel._get_gold_node_location()

        self.assertEqual((target.x, target.y), (469, 552))

    @mock.patch(
        "duel_module.DuelDominationDuel.pyautogui.Point",
        side_effect=lambda x, y: SimpleNamespace(x=x, y=y),
    )
    @mock.patch(
        "duel_module.DuelDominationDuel.pyautogui.center",
        side_effect=lambda location: location,
    )
    @mock.patch("duel_module.DuelDominationDuel.pyautogui.locateAllOnScreen")
    @mock.patch("duel_module.DuelDominationDuel.ClickUtils.get_img_location")
    def test_selects_valid_pair_after_incorrect_first_candidate(
        self,
        get_img_location,
        locate_all_on_screen,
        _center,
        _point,
    ):
        get_img_location.return_value = None
        locate_all_on_screen.side_effect = [
            [
                SimpleNamespace(x=763, y=513),
                SimpleNamespace(x=606, y=816),
            ],
            [SimpleNamespace(x=682, y=816)],
            [],
        ]

        target = self.duel._get_gold_node_location()

        self.assertEqual((target.x, target.y), (644, 824))

    @mock.patch(
        "duel_module.DuelDominationDuel.pyautogui.center",
        side_effect=lambda location: location,
    )
    @mock.patch("duel_module.DuelDominationDuel.pyautogui.locateAllOnScreen")
    @mock.patch("duel_module.DuelDominationDuel.ClickUtils.get_img_location")
    def test_rejects_single_edge_without_gold_color(
        self,
        get_img_location,
        locate_all_on_screen,
        _center,
    ):
        get_img_location.return_value = None
        locate_all_on_screen.side_effect = [
            [SimpleNamespace(x=431, y=544)],
            [],
            [],
        ]
        self.duel._is_gold_colored_edge.return_value = False

        target = self.duel._get_gold_node_location()

        self.assertIsNone(target)

    @mock.patch(
        "duel_module.DuelDominationDuel.pyautogui.center",
        side_effect=lambda location: location,
    )
    @mock.patch("duel_module.DuelDominationDuel.pyautogui.locateAllOnScreen")
    @mock.patch("duel_module.DuelDominationDuel.ClickUtils.get_img_location")
    def test_rejects_misaligned_edge_pair(
        self,
        get_img_location,
        locate_all_on_screen,
        _center,
    ):
        get_img_location.return_value = None
        locate_all_on_screen.side_effect = [
            [SimpleNamespace(x=431, y=544)],
            [SimpleNamespace(x=620, y=520)],
            [],
        ]
        self.duel._is_gold_colored_edge.return_value = False

        target = self.duel._get_gold_node_location()

        self.assertIsNone(target)

    @mock.patch("duel_module.DuelDominationDuel.pyautogui.screenshot")
    @mock.patch(
        "duel_module.DuelDominationDuel.pyautogui.center",
        side_effect=lambda location: location,
    )
    @mock.patch("duel_module.DuelDominationDuel.pyautogui.locateAllOnScreen")
    @mock.patch("duel_module.DuelDominationDuel.ClickUtils.get_img_location")
    def test_rejects_gray_edge_pair(
        self,
        get_img_location,
        locate_all_on_screen,
        _center,
        _screenshot,
    ):
        get_img_location.return_value = None
        locate_all_on_screen.side_effect = [
            [SimpleNamespace(x=562, y=189)],
            [SimpleNamespace(x=638, y=189)],
            [],
        ]
        self.duel._is_gold_colored_edge.return_value = False

        target = self.duel._get_gold_node_location()

        self.assertIsNone(target)

    @mock.patch(
        "duel_module.DuelDominationDuel.pyautogui.Point",
        side_effect=lambda x, y: SimpleNamespace(x=x, y=y),
    )
    @mock.patch(
        "duel_module.DuelDominationDuel.pyautogui.center",
        side_effect=lambda location: location,
    )
    @mock.patch("duel_module.DuelDominationDuel.pyautogui.locateAllOnScreen")
    @mock.patch("duel_module.DuelDominationDuel.pyautogui.screenshot")
    @mock.patch("duel_module.DuelDominationDuel.ClickUtils.get_img_location")
    def test_uses_single_gold_colored_edge_for_character_base(
        self,
        get_img_location,
        screenshot,
        locate_all_on_screen,
        _center,
        _point,
    ):
        get_img_location.return_value = None
        screenshot.return_value.size = (828, 720)
        locate_all_on_screen.side_effect = [
            [],
            [SimpleNamespace(x=571, y=322)],
            [SimpleNamespace(x=151, y=443)],
        ]

        target = self.duel._get_gold_node_location()

        self.assertEqual((target.x, target.y), (533, 330))

    def test_gold_color_gate_rejects_gray_pixels(self):
        screenshot = mock.Mock()
        screenshot.size = (828, 720)
        screenshot.crop.return_value.convert.return_value.getdata.return_value = [
            (120, 120, 120)
        ] * 100

        is_gold = DuelDominationDuel._is_gold_colored_edge(
            self.duel,
            screenshot,
            SimpleNamespace(x=562, y=189),
        )

        self.assertFalse(is_gold)

    def test_gold_color_gate_accepts_gold_pixels(self):
        screenshot = mock.Mock()
        screenshot.size = (828, 720)
        screenshot.crop.return_value.convert.return_value.getdata.return_value = [
            (200, 120, 50)
        ] * 100

        is_gold = DuelDominationDuel._is_gold_colored_edge(
            self.duel,
            screenshot,
            SimpleNamespace(x=571, y=322),
        )

        self.assertTrue(is_gold)

    @mock.patch(
        "duel_module.DuelDominationDuel.pyautogui.center",
        side_effect=lambda location: location,
    )
    @mock.patch("duel_module.DuelDominationDuel.pyautogui.locateAllOnScreen")
    @mock.patch("duel_module.DuelDominationDuel.pyautogui.screenshot")
    @mock.patch("duel_module.DuelDominationDuel.ClickUtils.get_img_location")
    def test_rejects_single_gold_edge_near_yellow_house(
        self,
        get_img_location,
        screenshot,
        locate_all_on_screen,
        _center,
    ):
        get_img_location.return_value = None
        screenshot.return_value.size = (828, 720)
        locate_all_on_screen.side_effect = [
            [],
            [SimpleNamespace(x=188, y=493)],
            [SimpleNamespace(x=151, y=443)],
        ]

        target = self.duel._get_gold_node_location()

        self.assertIsNone(target)

    @mock.patch(
        "duel_module.DuelDominationDuel.pyautogui.center",
        side_effect=lambda location: location,
    )
    @mock.patch("duel_module.DuelDominationDuel.pyautogui.locateAllOnScreen")
    def test_orders_yellow_houses_from_bottom_to_top(
        self,
        locate_all_on_screen,
        _center,
    ):
        top_house = SimpleNamespace(x=298, y=128)
        bottom_house = SimpleNamespace(x=151, y=443)
        locate_all_on_screen.return_value = [top_house, bottom_house]

        locations = self.duel._get_unhandled_house_locations()

        self.assertEqual(locations, [bottom_house, top_house])

    @mock.patch("duel_module.DuelDominationDuel.task_sleep")
    @mock.patch.object(DuelDominationDuel, "_click_retry_once")
    @mock.patch.object(
        DuelDominationDuel,
        "_is_unreachable_target",
        side_effect=[True, False],
    )
    @mock.patch.object(DuelDominationDuel, "_get_unhandled_house_locations")
    @mock.patch(
        "duel_module.DuelDominationDuel.ClickUtils.click_by_location",
        return_value=True,
    )
    def test_house_handler_skips_unreachable_candidate(
        self,
        click_by_location,
        get_house_locations,
        _is_unreachable_target,
        _click_retry_once,
        _sleep,
    ):
        bottom_house = SimpleNamespace(x=151, y=443)
        top_house = SimpleNamespace(x=298, y=128)
        get_house_locations.return_value = [bottom_house, top_house]

        handled = self.duel._handle_house_event()

        self.assertTrue(handled)
        self.assertEqual(
            click_by_location.call_args_list,
            [mock.call(bottom_house), mock.call(top_house)],
        )

    @mock.patch.object(DuelDominationDuel, "_wait_for_map", return_value=True)
    @mock.patch.object(DuelDominationDuel, "_handle_house_event")
    @mock.patch.object(DuelDominationDuel, "_enter_gold_node_duel", return_value=True)
    def test_prepare_prioritizes_gold_node_before_house(
        self,
        enter_gold_node_duel,
        handle_house_event,
        _wait_for_map,
    ):
        self.duel.prepare()

        enter_gold_node_duel.assert_called_once_with()
        handle_house_event.assert_not_called()


    @mock.patch.object(DuelDominationDuel, "_wait_for_map", return_value=True)
    @mock.patch.object(DuelDominationDuel, "_handle_house_event", return_value=True)
    @mock.patch.object(
        DuelDominationDuel,
        "_enter_gold_node_duel",
        side_effect=[False, True],
    )
    def test_prepare_retries_gold_once_after_house(
        self,
        enter_gold_node_duel,
        handle_house_event,
        _wait_for_map,
    ):
        self.duel.prepare()

        self.assertEqual(enter_gold_node_duel.call_count, 2)
        handle_house_event.assert_called_once_with()


    @mock.patch("duel_module.DuelDominationDuel.ClickUtils.click_by_img")
    @mock.patch("duel_module.DuelDominationDuel.ClickUtils.get_img_location")
    def test_post_duel_prefers_next_step_over_duel_evaluation(
        self,
        get_img_location,
        click_by_img,
    ):
        visible = SimpleNamespace(x=100, y=200)
        get_img_location.side_effect = lambda target: (
            visible
            if target
            in (
                CommonConstants.next_step_img,
                CommonConstants.duel_evaluation_img,
            )
            else None
        )
        click_by_img.return_value = True

        clicked = self.duel._click_after_duel_action()

        self.assertTrue(clicked)
        click_by_img.assert_called_once_with(CommonConstants.next_step_img)
        self.assertNotIn(
            mock.call(CommonConstants.duel_evaluation_img),
            get_img_location.call_args_list,
        )


if __name__ == "__main__":
    unittest.main()
