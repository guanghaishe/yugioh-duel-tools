import sys
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from constant import CardJewelConvertConstants as Constants  # noqa: E402
from duel_module.CardJewelConverter import (  # noqa: E402
    CardJewelConverter,
    DesktopCardJewelAdapter,
    SortDirection,
    _TemplateMatch,
)
from gui.YugiohGUI import YugiohGUI  # noqa: E402


class FakeVision:
    def __init__(
        self,
        *,
        expanded=True,
        direction=SortDirection.DESCENDING,
        rarity_visible_after_scrolls=0,
        selected_count_override=None,
        confirmation_quantity=30,
        fail_state=None,
        selected_rarities=(),
        rarity_selection_unknown=False,
        rarity_presence_unknown=False,
        copy_grid_ready=True,
        conversion_warning=False,
        returns_to_copy_selection=False,
    ):
        self.expanded = expanded
        self.direction = direction
        self.rarity_visible_after_scrolls = rarity_visible_after_scrolls
        self.rarity_scrolls = 0
        self.selected = 0
        self.selected_count_override = selected_count_override
        self.confirmed_quantity = confirmation_quantity
        self.fail_state = fail_state
        self.current_rarities = set(selected_rarities)
        self.rarity_selection_unknown = rarity_selection_unknown
        self.rarity_presence_unknown = rarity_presence_unknown
        self.copy_grid_is_ready = copy_grid_ready
        self.copy_grid_ready_calls = 0
        self.selected_copy_count_calls = 0
        self.window_available = True
        self.success_visible = False
        self.warning_visible = False
        self.conversion_warning = conversion_warning
        self.returns_to_copy_selection = returns_to_copy_selection
        self.copy_selection_visible = False

    def ready(self):
        return True

    def ensure_window(self):
        return self.window_available

    def list_expanded(self):
        return self.expanded

    def has_state(self, state):
        if state == self.fail_state:
            return False
        if state == "rarity_section":
            return self.rarity_scrolls >= self.rarity_visible_after_scrolls
        if state == "conversion_success":
            return self.success_visible
        if state == "glossy_warning":
            return self.warning_visible
        if state == "copy_selection":
            return self.copy_selection_visible
        return True

    def state_presence(self, state):
        if state == "rarity_section" and self.rarity_presence_unknown:
            return None
        return self.has_state(state)

    def read_sort_direction(self):
        return self.direction

    def selected_rarities(self):
        if self.rarity_selection_unknown:
            return None
        return set(self.current_rarities)

    def copy_grid_ready(self):
        self.copy_grid_ready_calls += 1
        return self.copy_grid_is_ready

    def selected_copy_count(self):
        self.selected_copy_count_calls += 1
        if self.selected < Constants.COPIES_PER_ROUND:
            return self.selected
        if self.selected_count_override is not None:
            return self.selected_count_override
        return self.selected

    def confirmation_quantity(self):
        return self.confirmed_quantity


class FakeInput:
    def __init__(self, vision, *, change_direction=True):
        self.vision = vision
        self.change_direction = change_direction
        self.actions = []

    def click(self, action, value=None):
        self.actions.append(("click", action, value))
        if action == "expand_list_controls":
            self.vision.expanded = True
        elif action == "reset_filter":
            self.vision.current_rarities.clear()
        elif action == "select_rarity":
            self.vision.current_rarities.add(value)
        elif action == "sort_direction_toggle" and self.change_direction:
            self.vision.direction = SortDirection.DESCENDING
        elif action == "first_card":
            self.vision.selected = 0
        elif action == "open_copy_selection":
            self.vision.copy_selection_visible = True
        elif action == "convert_selected":
            self.vision.copy_selection_visible = False
        elif action == "confirm_conversion":
            if self.vision.conversion_warning:
                self.vision.warning_visible = True
            else:
                self.vision.success_visible = True
        elif action == "accept_glossy_warning":
            self.vision.warning_visible = False
            self.vision.success_visible = True
        elif action == "leave_success_page":
            self.vision.success_visible = False
            self.vision.copy_selection_visible = self.vision.returns_to_copy_selection
        elif action == "back_to_list":
            self.vision.copy_selection_visible = False
        return True

    def scroll_down(self, area):
        self.actions.append(("scroll", area))
        if area == "rarity_filter":
            self.vision.rarity_scrolls += 1
        return True

    def click_copy(self, index):
        self.actions.append(("copy", index))
        self.vision.selected += 1
        return True


def build_converter(vision, input_adapter):
    return CardJewelConverter(
        vision=vision,
        input_adapter=input_adapter,
        logger=lambda _message: None,
        wait_attempts=1,
        wait_interval=0,
    )


class CardJewelConverterTest(unittest.TestCase):
    def test_constants_preserve_hard_business_limits(self):
        self.assertEqual(Constants.VALID_RARITIES, ("R", "SR", "UR"))
        self.assertEqual(Constants.COPY_SELECTION_SCROLLS, 5)
        self.assertEqual(Constants.COPIES_PER_ROUND, 30)
        self.assertEqual(Constants.COPY_GRID_COLUMNS, 6)
        self.assertEqual(Constants.COPY_GRID_ROWS, 5)
        self.assertEqual(
            Constants.COPY_GRID_COLUMNS * Constants.COPY_GRID_ROWS,
            Constants.COPIES_PER_ROUND,
        )
        self.assertLess(
            Constants.RARITY_SCROLL_AMOUNT,
            Constants.COPY_SELECTION_SCROLL_AMOUNT,
        )
        self.assertLessEqual(Constants.RARITY_SCROLL_AMOUNT, -10)
        self.assertGreater(Constants.RARITY_SCROLL_MAX_ATTEMPTS, 0)
        self.assertLessEqual(Constants.RARITY_SCROLL_MAX_ATTEMPTS, 30)

    def test_rarity_dialog_scrolls_until_section_is_visible(self):
        vision = FakeVision(rarity_visible_after_scrolls=2)
        input_adapter = FakeInput(vision)

        result = build_converter(vision, input_adapter).run("SR", 1)

        self.assertTrue(result.completed)
        rarity_scrolls = [
            action for action in input_adapter.actions
            if action == ("scroll", "rarity_filter")
        ]
        self.assertEqual(len(rarity_scrolls), 2)
        reset_index = input_adapter.actions.index(("click", "reset_filter", None))
        select_index = input_adapter.actions.index(("click", "select_rarity", "SR"))
        self.assertLess(reset_index, select_index)
        self.assertTrue(
            all(
                input_adapter.actions.index(action) < select_index
                for action in rarity_scrolls
            )
        )

    def test_unknown_rarity_detection_stops_before_scrolling(self):
        vision = FakeVision(rarity_presence_unknown=True)
        input_adapter = FakeInput(vision)

        result = build_converter(vision, input_adapter).run("R", 1)

        self.assertFalse(result.completed)
        self.assertEqual(result.last_state, "rarity_scroll")
        self.assertNotIn(("scroll", "rarity_filter"), input_adapter.actions)
        self.assertNotIn(("click", "select_rarity", "R"), input_adapter.actions)

    def test_rarity_selection_must_be_visually_confirmed_before_close(self):
        vision = FakeVision(rarity_selection_unknown=True)
        input_adapter = FakeInput(vision)

        result = build_converter(vision, input_adapter).run("SR", 1)

        self.assertFalse(result.completed)
        self.assertEqual(result.last_state, "rarity_selection_gate")
        self.assertNotIn(("click", "close_filter", None), input_adapter.actions)

    def test_filter_is_reset_and_exactly_one_target_rarity_remains_selected(self):
        vision = FakeVision(selected_rarities=("R", "UR"))
        input_adapter = FakeInput(vision)

        result = build_converter(vision, input_adapter).run("SR", 1)

        self.assertTrue(result.completed)
        self.assertEqual(vision.current_rarities, {"SR"})
        self.assertLess(
            input_adapter.actions.index(("click", "reset_filter", None)),
            input_adapter.actions.index(("click", "select_rarity", "SR")),
        )

    def test_multiple_selected_rarities_block_filter_close(self):
        class ResetIgnoringInput(FakeInput):
            def click(self, action, value=None):
                if action == "reset_filter":
                    self.actions.append(("click", action, value))
                    return True
                return super().click(action, value)

        vision = FakeVision(selected_rarities=("R",))
        input_adapter = ResetIgnoringInput(vision)

        result = build_converter(vision, input_adapter).run("SR", 1)

        self.assertFalse(result.completed)
        self.assertEqual(result.last_state, "rarity_selection_gate")
        self.assertEqual(vision.current_rarities, {"R", "SR"})
        self.assertNotIn(("click", "close_filter", None), input_adapter.actions)

    def test_descending_summary_does_not_click_direction_button(self):
        vision = FakeVision(direction=SortDirection.DESCENDING)
        input_adapter = FakeInput(vision)

        result = build_converter(vision, input_adapter).run("R", 1)

        self.assertTrue(result.completed)
        self.assertNotIn(
            ("click", "sort_direction_toggle", None),
            input_adapter.actions,
        )

    def test_ascending_summary_clicks_button_left_of_square_then_rechecks(self):
        vision = FakeVision(direction=SortDirection.ASCENDING)
        input_adapter = FakeInput(vision)

        result = build_converter(vision, input_adapter).run("UR", 1)

        self.assertTrue(result.completed)
        self.assertEqual(
            input_adapter.actions.count(("click", "sort_direction_toggle", None)),
            1,
        )

    def test_unknown_sort_text_stops_before_first_card(self):
        vision = FakeVision(direction=None)
        input_adapter = FakeInput(vision)

        result = build_converter(vision, input_adapter).run("R", 1)

        self.assertFalse(result.completed)
        self.assertEqual(result.successful_rounds, 0)
        self.assertIn("未明确显示升序或降序", result.stopped_reason)
        self.assertNotIn(("click", "first_card", None), input_adapter.actions)

    def test_sort_toggle_is_bounded_when_summary_stays_ascending(self):
        vision = FakeVision(direction=SortDirection.ASCENDING)
        input_adapter = FakeInput(vision, change_direction=False)

        result = build_converter(vision, input_adapter).run("R", 1)

        self.assertFalse(result.completed)
        self.assertEqual(
            input_adapter.actions.count(("click", "sort_direction_toggle", None)),
            Constants.SORT_DIRECTION_MAX_ATTEMPTS,
        )
        self.assertNotIn(("click", "first_card", None), input_adapter.actions)

    def test_exactly_five_copy_scrolls_happen_before_any_of_thirty_clicks(self):
        vision = FakeVision()
        input_adapter = FakeInput(vision)

        result = build_converter(vision, input_adapter).run("R", 1)

        self.assertTrue(result.completed)
        copy_scroll_indexes = [
            index for index, action in enumerate(input_adapter.actions)
            if action == ("scroll", "copy_selection")
        ]
        copy_click_indexes = [
            index for index, action in enumerate(input_adapter.actions)
            if action[0] == "copy"
        ]
        self.assertEqual(len(copy_scroll_indexes), 5)
        self.assertEqual(len(copy_click_indexes), 30)
        self.assertLess(max(copy_scroll_indexes), min(copy_click_indexes))
        self.assertEqual(
            [input_adapter.actions[index][1] for index in copy_click_indexes],
            list(range(30)),
        )
        self.assertEqual(vision.copy_grid_ready_calls, 1)
        self.assertEqual(vision.selected_copy_count_calls, 1)

    def test_copy_grid_gate_is_checked_after_five_scrolls_before_any_click(self):
        vision = FakeVision(copy_grid_ready=False)
        input_adapter = FakeInput(vision)

        result = build_converter(vision, input_adapter).run("R", 1)

        self.assertFalse(result.completed)
        self.assertEqual(result.last_state, "copy_grid_gate")
        self.assertEqual(
            input_adapter.actions.count(("scroll", "copy_selection")),
            5,
        )
        self.assertFalse(any(action[0] == "copy" for action in input_adapter.actions))

    def test_selected_count_not_thirty_blocks_conversion(self):
        vision = FakeVision(selected_count_override=29)
        input_adapter = FakeInput(vision)

        result = build_converter(vision, input_adapter).run("R", 1)

        self.assertFalse(result.completed)
        self.assertEqual(result.successful_rounds, 0)
        self.assertNotIn(("click", "convert_selected", None), input_adapter.actions)
        self.assertEqual(
            len([action for action in input_adapter.actions if action[0] == "copy"]),
            30,
        )

    def test_confirmation_quantity_not_thirty_blocks_final_confirmation(self):
        vision = FakeVision(confirmation_quantity=29)
        input_adapter = FakeInput(vision)

        result = build_converter(vision, input_adapter).run("R", 1)

        self.assertFalse(result.completed)
        self.assertEqual(result.successful_rounds, 0)
        self.assertNotIn(("click", "confirm_conversion", None), input_adapter.actions)

    def test_missing_success_page_does_not_count_round(self):
        vision = FakeVision(fail_state="conversion_success")
        input_adapter = FakeInput(vision)

        result = build_converter(vision, input_adapter).run("R", 1)

        self.assertFalse(result.completed)
        self.assertEqual(result.successful_rounds, 0)

    def test_glossy_warning_is_positively_detected_and_accepted(self):
        vision = FakeVision(conversion_warning=True)
        input_adapter = FakeInput(vision)

        result = build_converter(vision, input_adapter).run("R", 1)

        self.assertTrue(result.completed)
        confirm_index = input_adapter.actions.index(
            ("click", "confirm_conversion", None)
        )
        warning_index = input_adapter.actions.index(
            ("click", "accept_glossy_warning", None)
        )
        leave_index = input_adapter.actions.index(
            ("click", "leave_success_page", None)
        )
        self.assertLess(confirm_index, warning_index)
        self.assertLess(warning_index, leave_index)

    def test_direct_success_does_not_click_glossy_warning_button(self):
        vision = FakeVision(conversion_warning=False)
        input_adapter = FakeInput(vision)

        result = build_converter(vision, input_adapter).run("R", 1)

        self.assertTrue(result.completed)
        self.assertNotIn(
            ("click", "accept_glossy_warning", None),
            input_adapter.actions,
        )

    def test_success_has_priority_when_success_and_warning_both_match(self):
        class SimultaneousOutcomeVision(FakeVision):
            def state_presence(self, state):
                if state == "glossy_warning" and self.success_visible:
                    return True
                return super().state_presence(state)

        vision = SimultaneousOutcomeVision()
        input_adapter = FakeInput(vision)

        result = build_converter(vision, input_adapter).run("R", 1)

        self.assertTrue(result.completed)
        self.assertNotIn(
            ("click", "accept_glossy_warning", None),
            input_adapter.actions,
        )

    def test_unknown_success_detection_blocks_warning_accept_click(self):
        class UnknownSuccessVision(FakeVision):
            def state_presence(self, state):
                if state == "conversion_success":
                    return None
                if state == "glossy_warning":
                    return True
                return super().state_presence(state)

        vision = UnknownSuccessVision()
        input_adapter = FakeInput(vision)

        result = build_converter(vision, input_adapter).run("R", 1)

        self.assertFalse(result.completed)
        self.assertEqual(result.successful_rounds, 0)
        self.assertEqual(result.last_state, "conversion_outcome")
        self.assertNotIn(
            ("click", "accept_glossy_warning", None),
            input_adapter.actions,
        )

    def test_unknown_conversion_outcome_stops_without_warning_click(self):
        class UnknownOutcomeVision(FakeVision):
            def state_presence(self, state):
                if state in {"conversion_success", "glossy_warning"}:
                    return None
                return super().state_presence(state)

        vision = UnknownOutcomeVision()
        input_adapter = FakeInput(vision)

        result = build_converter(vision, input_adapter).run("R", 1)

        self.assertFalse(result.completed)
        self.assertEqual(result.successful_rounds, 0)
        self.assertEqual(result.last_state, "conversion_outcome")
        self.assertNotIn(
            ("click", "accept_glossy_warning", None),
            input_adapter.actions,
        )
        self.assertNotIn(
            ("click", "leave_success_page", None),
            input_adapter.actions,
        )

    def test_glossy_warning_click_failure_stops_before_success(self):
        class WarningClickFailureInput(FakeInput):
            def click(self, action, value=None):
                if action == "accept_glossy_warning":
                    self.actions.append(("click", action, value))
                    return False
                return super().click(action, value)

        vision = FakeVision(conversion_warning=True)
        input_adapter = WarningClickFailureInput(vision)

        result = build_converter(vision, input_adapter).run("R", 1)

        self.assertFalse(result.completed)
        self.assertEqual(result.successful_rounds, 0)
        self.assertEqual(result.last_state, "accept_glossy_warning")
        self.assertNotIn(
            ("click", "leave_success_page", None),
            input_adapter.actions,
        )

    def test_success_ok_returns_to_copy_selection_then_clicks_back(self):
        vision = FakeVision(returns_to_copy_selection=True)
        input_adapter = FakeInput(vision)

        result = build_converter(vision, input_adapter).run("R", 1)

        self.assertTrue(result.completed)
        leave_index = input_adapter.actions.index(
            ("click", "leave_success_page", None)
        )
        back_index = input_adapter.actions.index(("click", "back_to_list", None))
        self.assertLess(leave_index, back_index)

    def test_direct_list_return_does_not_click_back(self):
        vision = FakeVision(returns_to_copy_selection=False)
        input_adapter = FakeInput(vision)

        result = build_converter(vision, input_adapter).run("R", 1)

        self.assertTrue(result.completed)
        self.assertNotIn(("click", "back_to_list", None), input_adapter.actions)

    def test_success_page_counts_round_even_if_return_to_list_fails(self):
        class ReturnFailureVision(FakeVision):
            def __init__(self):
                super().__init__()
                self.success_seen = False

            def has_state(self, state):
                if state == "conversion_success":
                    visible = super().has_state(state)
                    if visible:
                        self.success_seen = True
                    return visible
                if state == "filter_enabled" and self.success_seen:
                    return False
                return super().has_state(state)

        vision = ReturnFailureVision()
        input_adapter = FakeInput(vision)

        result = build_converter(vision, input_adapter).run("R", 1)

        self.assertEqual(result.successful_rounds, 1)
        self.assertFalse(result.completed)
        self.assertEqual(result.last_state, "returning_to_list")
        self.assertIn("返回卡片列表", result.stopped_reason)

    def test_visible_success_overlay_blocks_next_round(self):
        class StuckSuccessInput(FakeInput):
            def click(self, action, value=None):
                result = super().click(action, value)
                if action == "leave_success_page":
                    self.vision.success_visible = True
                return result

        vision = FakeVision()
        input_adapter = StuckSuccessInput(vision)

        result = build_converter(vision, input_adapter).run("R", 2)

        self.assertEqual(result.successful_rounds, 1)
        self.assertFalse(result.completed)
        self.assertIn("conversion_success", result.stopped_reason)
        self.assertEqual(
            input_adapter.actions.count(("click", "first_card", None)),
            1,
        )

    def test_unknown_success_detection_is_not_treated_as_overlay_absent(self):
        class UnknownAfterLeaveVision(FakeVision):
            def state_presence(self, state):
                if state == "conversion_success" and not self.success_visible:
                    return None
                return super().state_presence(state)

        vision = UnknownAfterLeaveVision()
        input_adapter = FakeInput(vision)

        result = build_converter(vision, input_adapter).run("R", 2)

        self.assertEqual(result.successful_rounds, 1)
        self.assertFalse(result.completed)
        self.assertEqual(
            input_adapter.actions.count(("click", "first_card", None)),
            1,
        )

    def test_pre_cancelled_run_has_no_input_actions(self):
        vision = FakeVision()
        input_adapter = FakeInput(vision)
        stop_event = threading.Event()
        stop_event.set()

        result = build_converter(vision, input_adapter).run("R", 2, stop_event)

        self.assertEqual(result.successful_rounds, 0)
        self.assertEqual(input_adapter.actions, [])
        self.assertIn("用户请求停止", result.stopped_reason)

    def test_multiple_rounds_repeat_conversion_and_count_success_only(self):
        vision = FakeVision()
        input_adapter = FakeInput(vision)

        result = build_converter(vision, input_adapter).run("SR", 2)

        self.assertTrue(result.completed)
        self.assertEqual(result.successful_rounds, 2)
        self.assertEqual(
            len([action for action in input_adapter.actions if action[0] == "copy"]),
            60,
        )

    def test_multiple_rounds_use_copy_selection_back_path_each_time(self):
        vision = FakeVision(returns_to_copy_selection=True)
        input_adapter = FakeInput(vision)

        result = build_converter(vision, input_adapter).run("SR", 2)

        self.assertTrue(result.completed)
        self.assertEqual(result.successful_rounds, 2)
        self.assertEqual(
            input_adapter.actions.count(("click", "back_to_list", None)),
            2,
        )
        self.assertEqual(
            input_adapter.actions.count(("click", "first_card", None)),
            2,
        )

    def test_invalid_inputs_are_rejected_before_window_binding(self):
        vision = FakeVision()
        input_adapter = FakeInput(vision)
        converter = build_converter(vision, input_adapter)

        with self.assertRaises(ValueError):
            converter.run("N", 1)
        with self.assertRaises(ValueError):
            converter.run("R", 0)

    def test_missing_visual_calibration_stops_before_window_or_input(self):
        vision = FakeVision()
        vision.ready = mock.Mock(return_value=False)
        vision.ensure_window = mock.Mock(return_value=True)
        input_adapter = FakeInput(vision)

        result = build_converter(vision, input_adapter).run("R", 1)

        self.assertEqual(result.last_state, "calibration")
        self.assertEqual(input_adapter.actions, [])
        vision.ensure_window.assert_not_called()

    def test_desktop_ready_requires_every_declared_template(self):
        with mock.patch.object(Constants, "CARD_CONVERT_IMAGE_DIR", PROJECT_ROOT / "tests"):
            adapter = DesktopCardJewelAdapter(logger=lambda _message: None)

            self.assertFalse(adapter.ready())

    def test_sort_direction_matching_is_restricted_to_top_summary(self):
        adapter = DesktopCardJewelAdapter(logger=lambda _message: None)
        ascending = _TemplateMatch(0.99, 10, 10, 20, 10)
        adapter._match = mock.Mock(side_effect=[ascending, None])

        direction = adapter.read_sort_direction()

        self.assertIs(direction, SortDirection.ASCENDING)
        self.assertEqual(
            adapter._match.call_args_list,
            [
                mock.call("sort_ascending", region=Constants.TOP_SUMMARY_RELATIVE_REGION),
                mock.call("sort_descending", region=Constants.TOP_SUMMARY_RELATIVE_REGION),
            ],
        )

    @mock.patch("pyautogui.scroll")
    @mock.patch("pyautogui.moveTo")
    def test_scroll_does_not_send_input_when_pre_action_screenshot_fails(
        self,
        move_to,
        scroll,
    ):
        adapter = DesktopCardJewelAdapter(logger=lambda _message: None)
        adapter._refresh_window_bounds = mock.Mock(return_value=True)
        adapter._relative_to_absolute = mock.Mock(return_value=(100, 100))
        adapter._screenshot = mock.Mock(return_value=None)

        self.assertFalse(adapter.scroll_down("rarity_filter"))
        move_to.assert_not_called()
        scroll.assert_not_called()

    def test_direction_control_is_derived_from_left_of_rightmost_square(self):
        adapter = DesktopCardJewelAdapter(logger=lambda _message: None)
        adapter._match = mock.Mock(
            return_value=_TemplateMatch(0.99, 800, 200, 100, 60)
        )
        adapter._click_absolute = mock.Mock(return_value=True)

        clicked = adapter._click_sort_direction_control()

        self.assertTrue(clicked)
        adapter._click_absolute.assert_called_once_with(745, 230)
        adapter._match.assert_called_once_with(
            "rightmost_white_square",
            region=Constants.SORT_CONTROLS_RELATIVE_REGION,
        )

    def test_copy_grid_coordinates_are_six_by_five_window_relative_centers(self):
        adapter = DesktopCardJewelAdapter(logger=lambda _message: None)
        adapter._click_relative = mock.Mock(return_value=True)

        for index in range(Constants.COPIES_PER_ROUND):
            self.assertTrue(adapter.click_copy(index))

        points = [call.args[0] for call in adapter._click_relative.call_args_list]
        self.assertEqual(len(points), 30)
        self.assertEqual(points[0], (Constants.COPY_GRID_LEFT, Constants.COPY_GRID_TOP))
        self.assertAlmostEqual(points[5][0], Constants.COPY_GRID_RIGHT)
        self.assertAlmostEqual(points[5][1], Constants.COPY_GRID_TOP)
        self.assertAlmostEqual(points[6][0], Constants.COPY_GRID_LEFT)
        self.assertAlmostEqual(points[6][1], Constants.COPY_GRID_TOP + (
            Constants.COPY_GRID_BOTTOM - Constants.COPY_GRID_TOP
        ) / 4)
        self.assertAlmostEqual(points[-1][0], Constants.COPY_GRID_RIGHT)
        self.assertAlmostEqual(points[-1][1], Constants.COPY_GRID_BOTTOM)

    def test_selected_copy_count_uses_grid_region_and_yellow_color_gate(self):
        import numpy as np

        adapter = DesktopCardJewelAdapter(logger=lambda _message: None)
        adapter._window = SimpleNamespace(left=0, top=0)
        screenshot = np.zeros((100, 100, 3), dtype=np.uint8)
        screenshot[10:20, 10:20] = (0, 255, 255)
        yellow_match = _TemplateMatch(0.99, 10, 10, 10, 10)
        gray_match = _TemplateMatch(0.99, 30, 30, 10, 10)
        adapter._screenshot = mock.Mock(return_value=screenshot)
        adapter._match_all = mock.Mock(return_value=[yellow_match, gray_match])

        self.assertEqual(adapter.selected_copy_count(), 1)
        _, kwargs = adapter._match_all.call_args
        self.assertEqual(
            kwargs["region"],
            Constants.COPY_SELECTION_MARKER_RELATIVE_REGION,
        )
        self.assertIs(kwargs["screenshot"], screenshot)
        self.assertGreaterEqual(
            Constants.COPY_SELECTION_MARKER_RELATIVE_REGION[0],
            Constants.COPY_GRID_LEFT - 0.04,
        )
        self.assertLessEqual(
            Constants.COPY_SELECTION_MARKER_RELATIVE_REGION[2],
            Constants.COPY_GRID_RIGHT + 0.04,
        )

    def test_selected_copy_count_screenshot_failure_is_unknown(self):
        adapter = DesktopCardJewelAdapter(logger=lambda _message: None)
        adapter._screenshot = mock.Mock(return_value=None)
        adapter._match_all = mock.Mock()

        self.assertIsNone(adapter.selected_copy_count())
        adapter._match_all.assert_not_called()

    def test_copy_grid_ready_requires_calibrated_aspect_and_fresh_page_match(self):
        adapter = DesktopCardJewelAdapter(logger=lambda _message: None)
        adapter._window = SimpleNamespace(
            title=Constants.WINDOW_TITLE,
            isMinimized=False,
            left=0,
            top=0,
            width=Constants.COPY_GRID_REFERENCE_WIDTH,
            height=Constants.COPY_GRID_REFERENCE_HEIGHT,
        )
        adapter.state_presence = mock.Mock(return_value=True)

        self.assertTrue(adapter.copy_grid_ready())
        adapter.state_presence.assert_called_once_with("copy_selection")

        adapter._window.width = adapter._window.height
        adapter.state_presence.reset_mock()

        self.assertFalse(adapter.copy_grid_ready())
        adapter.state_presence.assert_not_called()

    def test_copy_grid_rejects_same_aspect_outside_calibrated_window_scale(self):
        adapter = DesktopCardJewelAdapter(logger=lambda _message: None)
        adapter._window = SimpleNamespace(
            width=round(
                Constants.COPY_GRID_REFERENCE_WIDTH
                * (Constants.COPY_GRID_MIN_WINDOW_SCALE - 0.05)
            ),
            height=round(
                Constants.COPY_GRID_REFERENCE_HEIGHT
                * (Constants.COPY_GRID_MIN_WINDOW_SCALE - 0.05)
            ),
        )

        self.assertFalse(adapter._copy_grid_geometry_supported())

        adapter._window.width = round(
            Constants.COPY_GRID_REFERENCE_WIDTH
            * (Constants.COPY_GRID_MAX_WINDOW_SCALE + 0.05)
        )
        adapter._window.height = round(
            Constants.COPY_GRID_REFERENCE_HEIGHT
            * (Constants.COPY_GRID_MAX_WINDOW_SCALE + 0.05)
        )

        self.assertFalse(adapter._copy_grid_geometry_supported())


class CardJewelGUITest(unittest.TestCase):
    @mock.patch("gui.YugiohGUI.threading.Thread")
    def test_run_duel_dispatches_card_conversion_worker(self, thread_type):
        gui = YugiohGUI.__new__(YugiohGUI)
        gui.master = mock.Mock()
        gui._set_task_buttons = mock.Mock()
        gui.duel_thread = None
        gui.duel_type = SimpleNamespace(get=mock.Mock(return_value="card_convert"))
        gui.duel_times = SimpleNamespace(get=mock.Mock(return_value="3"), set=mock.Mock())
        gui.use_duel_orb = SimpleNamespace(get=mock.Mock(return_value=False))
        gui.card_convert_rarity = SimpleNamespace(get=mock.Mock(return_value="SR"))
        gui.stop_event = threading.Event()
        gui.config = SimpleNamespace(save=mock.Mock())

        gui.run_duel()

        self.assertEqual(gui.config.duel_times, 1)
        gui.duel_times.set.assert_called_once_with("1")
        thread_type.assert_called_once_with(
            target=gui._run_worker,
            args=(gui.worker_card_convert, "卡片转换", 1, gui.task_control),
        )
        thread_type.return_value.start.assert_called_once_with()

    @mock.patch("gui.YugiohGUI.CardJewelConverter")
    @mock.patch("builtins.print")
    def test_worker_submits_once_and_does_not_report_jewel_success(self, print_mock, converter_type):
        gui = YugiohGUI.__new__(YugiohGUI)
        gui.config = SimpleNamespace(card_convert_rarity="UR")
        gui.stop_event = threading.Event()
        converter_type.return_value.run_selection.return_value = SimpleNamespace(
            submitted=True,
            clicked_copies=30,
            stopped_reason="",
        )

        gui.worker_card_convert("卡片转换", 2)

        converter_type.return_value.run_selection.assert_called_once_with(gui.stop_event)
        converter_type.return_value.run.assert_not_called()
        output = "\n".join(call.args[0] for call in print_mock.call_args_list)
        self.assertIn("已提交选择", output)
        self.assertNotIn("转换成功", output)


class CoordinateSelectionTest(unittest.TestCase):
    def setUp(self):
        self.desktop = mock.Mock()
        self.desktop.size.return_value = (1920, 1080)
        self.module_patch = mock.patch.dict(sys.modules, {"pyautogui": self.desktop})
        self.module_patch.start()
        self.addCleanup(self.module_patch.stop)
        for name in (
            "SELECTION_ENTRY_WAIT_SECONDS", "SELECTION_SCROLL_WAIT_SECONDS",
            "SELECTION_CLICK_WAIT_SECONDS", "SELECTION_SUBMIT_WAIT_SECONDS",
        ):
            patch = mock.patch.object(Constants, name, 0)
            patch.start()
            self.addCleanup(patch.stop)
        self.adapter = DesktopCardJewelAdapter(logger=lambda message: None)
        self.adapter._window = SimpleNamespace(
            title=Constants.WINDOW_TITLE, width=1099, height=648,
            left=120, top=80, isMinimized=False, isActive=True,
        )
        self.adapter.ensure_window = mock.Mock(return_value=True)
        # The default path must never reach any template or image operation.
        for name in ("ready", "has_state", "state_presence", "_screenshot", "_match_all"):
            setattr(self.adapter, name, mock.Mock(side_effect=AssertionError("visual path called")))
        self.converter = build_converter(self.adapter, self.adapter)

    def input_calls(self):
        return [call for call in self.desktop.mock_calls if call[0] in ("click", "moveTo", "scroll")]

    def test_exact_entry_five_scrolls_thirty_pixels_then_submit_without_templates(self):
        with mock.patch.object(Constants, "CARD_CONVERT_IMAGE_DIR", Path("missing-template-folder")):
            result = self.converter.run_selection()
        self.assertTrue(result.submitted)
        self.assertEqual((result.scrolls, result.clicked_copies), (5, 30))
        self.assertEqual(result.last_state, "selection_submitted")
        expected_grid = [(x + 120, y + 80) for y in (155, 240, 325, 410, 494)
                         for x in (413, 468, 522, 576, 630, 684)]
        clicks = [call.args[:2] for call in self.desktop.click.call_args_list]
        self.assertEqual(clicks, [(669, 704)] + expected_grid + [(669, 704)])
        actions = self.input_calls()
        self.assertEqual([call[0] for call in actions],
                         ["click", "moveTo"] + ["scroll"] * 5 + ["click"] * 31)
        self.assertEqual(self.desktop.scroll.call_args_list, [mock.call(-5)] * 5)
        self.adapter.ready.assert_not_called()
        self.adapter.has_state.assert_not_called()
        self.adapter._screenshot.assert_not_called()
        self.desktop.screenshot.assert_not_called()

    def test_start_on_selection_skips_entry_click(self):
        result = self.converter.run_selection(start_on_selection=True)
        self.assertTrue(result.submitted)
        self.assertEqual(self.desktop.click.call_count, 31)
        self.assertEqual(self.input_calls()[0][0], "moveTo")

    def test_current_origin_is_added_without_scaling(self):
        self.adapter._window.left = 301
        self.adapter._window.top = 111
        result = self.converter.run_selection(start_on_selection=True)
        self.assertTrue(result.submitted)
        self.assertEqual(self.desktop.click.call_args_list[0].args[:2], (714, 266))
        self.assertEqual(self.desktop.click.call_args_list[-1].args[:2], (850, 735))

    def test_unsupported_dimensions_and_partial_window_stop_before_inputs(self):
        for changes in ({"width": 1100}, {"height": 647}, {"left": -1},
                        {"top": 500}, {"isActive": False}):
            with self.subTest(changes=changes):
                original = vars(self.adapter._window).copy()
                for key, value in changes.items():
                    setattr(self.adapter._window, key, value)
                result = self.converter.run_selection()
                self.assertFalse(result.submitted)
                self.assertEqual(self.input_calls(), [])
                for key, value in original.items():
                    setattr(self.adapter._window, key, value)

    def test_cancel_mid_selection_never_submits(self):
        stop = threading.Event()
        def click(*args, **kwargs):
            if self.desktop.click.call_count == 9:
                stop.set()
        self.desktop.click.side_effect = click
        result = self.converter.run_selection(stop)
        self.assertFalse(result.submitted)
        self.assertEqual(result.clicked_copies, 8)
        self.assertEqual(self.desktop.click.call_count, 9)
        self.assertEqual(sum(call.args[:2] == (669, 704)
                             for call in self.desktop.click.call_args_list), 1)

    def test_scroll_failure_never_selects_or_submits(self):
        self.desktop.scroll.side_effect = [None, RuntimeError("scroll failed")]
        result = self.converter.run_selection()
        self.assertFalse(result.submitted)
        self.assertEqual(result.clicked_copies, 0)
        self.assertEqual(result.scrolls, 1)
        self.assertEqual(self.desktop.click.call_count, 1)

    def test_click_failure_never_submits(self):
        self.desktop.click.side_effect = [None] * 4 + [RuntimeError("click failed")]
        result = self.converter.run_selection()
        self.assertFalse(result.submitted)
        self.assertEqual(result.clicked_copies, 3)
        self.assertEqual(self.desktop.click.call_count, 5)

    def test_cancel_during_wait_never_submits(self):
        stop = threading.Event()
        self.desktop.scroll.side_effect = lambda amount: stop.set()
        result = self.converter.run_selection(stop)
        self.assertFalse(result.submitted)
        self.assertEqual(self.desktop.click.call_count, 1)
        self.assertEqual(self.desktop.scroll.call_count, 1)

    def test_pre_cancelled_runs_do_not_bind_or_click(self):
        stop = threading.Event()
        stop.set()
        result = self.converter.run_selection(stop)
        self.assertFalse(result.submitted)
        self.adapter.ensure_window.assert_not_called()
        self.assertEqual(self.input_calls(), [])


if __name__ == "__main__":
    unittest.main()

