import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

sys.modules.setdefault("pyautogui", mock.MagicMock())
sys.modules.setdefault("pyscreeze", mock.MagicMock())

from constant import CommonConstants, SpecialEventConstants  # noqa: E402
from duel_module.SpecialEventDuel import SpecialEventDuel  # noqa: E402


class SpecialEventDuelTest(unittest.TestCase):
    def setUp(self):
        self.runtime_context = SimpleNamespace(duel_success_flag=True)
        self.duel = SpecialEventDuel(None, self.runtime_context)
        self.rescue_entry = mock.patch(
            "duel_module.SpecialEventDuel.select_rescue_entry", return_value=False
        ).start()
        self.addCleanup(mock.patch.stopall)

    def test_destination_button_template_exists(self):
        template_path = PROJECT_ROOT / SpecialEventConstants.goto_appearance_location_img

        self.assertTrue(template_path.is_file())

    @mock.patch("duel_module.SpecialEventDuel.CommonUtils.click_retry")
    @mock.patch("duel_module.SpecialEventDuel.task_sleep")
    @mock.patch(
        "duel_module.SpecialEventDuel.ClickUtils.click_by_location",
        return_value=True,
    )
    @mock.patch("duel_module.SpecialEventDuel.ClickUtils.get_img_location")
    def test_destination_button_has_priority_over_generic_appear_text(
        self,
        get_img_location,
        click_by_location,
        sleep,
        click_retry,
    ):
        destination_loc = SimpleNamespace(x=395, y=455)

        def locate(image_path):
            if image_path == SpecialEventConstants.goto_appearance_location_img:
                return destination_loc
            if image_path == SpecialEventConstants.appear_img:
                return SimpleNamespace(x=260, y=12)
            return None

        get_img_location.side_effect = locate

        result = self.duel._click_event_entry_once()

        self.assertTrue(result)
        click_by_location.assert_called_once_with(destination_loc)
        get_img_location.assert_called_once_with(
            SpecialEventConstants.goto_appearance_location_img
        )
        sleep.assert_called_once_with(2)
        click_retry.assert_called_once_with()

    @mock.patch("duel_module.SpecialEventDuel.CommonUtils.click_retry")
    @mock.patch("duel_module.SpecialEventDuel.task_sleep")
    @mock.patch(
        "duel_module.SpecialEventDuel.ClickUtils.click_by_location",
        return_value=True,
    )
    @mock.patch("duel_module.SpecialEventDuel.ClickUtils.get_img_location")
    def test_generic_appear_entry_remains_supported(
        self,
        get_img_location,
        click_by_location,
        sleep,
        click_retry,
    ):
        appear_loc = SimpleNamespace(x=120, y=240)

        def locate(image_path):
            if image_path == SpecialEventConstants.appear_img:
                return appear_loc
            return None

        get_img_location.side_effect = locate

        result = self.duel._click_event_entry_once()

        self.assertTrue(result)
        click_by_location.assert_called_once_with(appear_loc)
        sleep.assert_not_called()
        click_retry.assert_called_once_with()

    @mock.patch.object(SpecialEventDuel, "EVENT_ENTRY_MAX_ATTEMPTS", 2)
    @mock.patch.object(SpecialEventDuel, "_click_event_entry_once", return_value=True)
    def test_event_entry_clicks_are_bounded(self, click_event_entry_once):
        result = self.duel._open_event_location()

        self.assertFalse(result)
        self.assertEqual(click_event_entry_once.call_count, 2)
        self.assertFalse(self.runtime_context.duel_success_flag)

    @mock.patch.object(SpecialEventDuel, "_click_event_entry_once", return_value=False)
    def test_event_entry_stops_when_click_fails(self, click_event_entry_once):
        result = self.duel._open_event_location()

        self.assertFalse(result)
        click_event_entry_once.assert_called_once_with()
        self.assertFalse(self.runtime_context.duel_success_flag)

    @mock.patch.object(SpecialEventDuel, "_click_event_entry_once", return_value=None)
    def test_event_entry_finishes_when_no_entry_control_remains(
        self, click_event_entry_once
    ):
        result = self.duel._open_event_location()

        self.assertTrue(result)
        click_event_entry_once.assert_called_once_with()
        self.assertTrue(self.runtime_context.duel_success_flag)

    @mock.patch("duel_module.SpecialEventDuel.BaseDuel.before_duel")
    @mock.patch.object(SpecialEventDuel, "_open_event_location")
    def test_rescue_page_uses_shared_selector_and_normal_final_options(self, open_event, base_before):
        self.rescue_entry.return_value = True

        self.duel.before_duel()

        self.rescue_entry.assert_called_once_with(self.duel)
        base_before.assert_called_once_with(self.duel)
        open_event.assert_not_called()

    @mock.patch("duel_module.SpecialEventDuel.BaseDuel.before_duel")
    @mock.patch.object(SpecialEventDuel, "_click_event_entry_once", return_value=True)
    def test_new_rescue_page_interrupts_generic_event_entry_loop(self, click_entry, base_before):
        self.rescue_entry.side_effect = [False, False, True]

        self.duel.before_duel()

        click_entry.assert_called_once_with()
        base_before.assert_called_once_with(self.duel)

    @mock.patch("duel_module.SpecialEventDuel.BaseDuel.before_duel")
    @mock.patch.object(SpecialEventDuel, "EVENT_ENTRY_MAX_ATTEMPTS", 2)
    @mock.patch.object(SpecialEventDuel, "_click_event_entry_once", return_value=True)
    def test_last_allowed_event_click_can_reveal_rescue_page(self, click_entry, base_before):
        self.rescue_entry.side_effect = [False, False, True]

        self.assertFalse(self.duel._open_event_location())

        self.assertEqual(click_entry.call_count, 2)
        base_before.assert_called_once_with(self.duel)
        self.assertTrue(self.runtime_context.duel_success_flag)

    @mock.patch("duel_module.SpecialEventDuel.BaseDuel.before_duel")
    @mock.patch.object(SpecialEventDuel, "_open_event_location", return_value=True)
    def test_dialogue_revealing_rescue_page_preempts_generic_upper_duel_click(self, open_event, base_before):
        revealed = False
        event_path = SpecialEventConstants.event_logo_dir + "event.png"
        location = SimpleNamespace(x=441, y=616)

        def locate(image_path):
            if image_path in (event_path, CommonConstants.dialog_mark_img):
                return location
            return None

        def advance_dialogue(point):
            nonlocal revealed
            self.assertEqual(point, location)
            revealed = True

        self.rescue_entry.side_effect = lambda duel: revealed
        with mock.patch("duel_module.SpecialEventDuel.task_sleep"), \
                mock.patch("duel_module.SpecialEventDuel.CommonUtils.click_retry"), \
                mock.patch("duel_module.SpecialEventDuel.EventUtils.get_event_logo_list", return_value=["event.png"]), \
                mock.patch("duel_module.SpecialEventDuel.ClickUtils.get_img_location", side_effect=locate), \
                mock.patch("duel_module.SpecialEventDuel.ClickUtils.click_by_location", side_effect=advance_dialogue) as click, \
                mock.patch("duel_module.SpecialEventDuel.DuelUtils.get_hao_loc", return_value=None), \
                mock.patch("duel_module.SpecialEventDuel.DuelUtils.get_event_level_loc", return_value=None), \
                mock.patch("duel_module.SpecialEventDuel.DuelUtils.get_duel_logo_loc", return_value=location), \
                mock.patch("duel_module.SpecialEventDuel.DuelUtils.get_all_duel_logo_locs", return_value=[location]) as generic_options:
            self.duel.before_duel()

        self.assertTrue(revealed)
        base_before.assert_called_once_with(self.duel)
        generic_options.assert_not_called()
        click.assert_called_once_with(location)

    def test_close_reveals_announcement_then_destination_before_event_duel(self):
        from util import ClickUtils, DuelUtils, EventUtils, MapPageDetector
        from util.MapPageDetector import ScreenPoint

        # Every scene retains the background stage HUD. The destination also
        # offers Close, and the EVENT badge moves after travelling.
        close, appear, destination, event, duel = [ScreenPoint(x, 100) for x in range(5)]
        scenes = [
            {CommonConstants.close_button_img: close},
            {SpecialEventConstants.appear_img: appear},
            {CommonConstants.close_button_img: close,
             SpecialEventConstants.goto_appearance_location_img: destination},
            {}, {}, {},
        ]
        step = 0

        def locate(path):
            if path == CommonConstants.guanqia_img:
                return event
            return scenes[step].get(path)

        def click(point):
            nonlocal step
            self.assertEqual(point, [close, appear, destination, event, duel][step])
            step += 1
            return True

        def click_event(x, y):
            self.assertEqual((x, y), (event.x, event.y + 20))
            return click(event)

        with mock.patch.object(EventUtils, "get_event_logo_list", return_value=["event_05.png"]), \
                mock.patch.object(ClickUtils, "get_img_location", side_effect=locate), \
                mock.patch.object(ClickUtils, "get_first_img_location", return_value=event), \
                mock.patch.object(ClickUtils, "click_by_location", side_effect=click), \
                mock.patch.object(ClickUtils, "click_by_pos", side_effect=click_event), \
                mock.patch.object(DuelUtils, "get_hao_loc", return_value=None), \
                mock.patch.object(DuelUtils, "get_event_level_loc", return_value=None), \
                mock.patch.object(DuelUtils, "get_duel_logo_loc", side_effect=lambda: duel if step == 4 else None), \
                mock.patch.object(DuelUtils, "get_all_duel_logo_locs", return_value=[duel]), \
                mock.patch.object(MapPageDetector, "read_map_page") as map_page, \
                mock.patch("duel_module.SpecialEventDuel.CommonUtils.click_retry"), \
                mock.patch("duel_module.SpecialEventDuel.task_sleep"):
            self.duel.before_duel()

        self.assertEqual(step, 5)
        self.assertEqual(self.runtime_context.duel_loc, duel)
        self.assertTrue(self.runtime_context.duel_success_flag)
        map_page.assert_not_called()

    def test_only_unobstructed_map_ends_event_when_no_event_control_remains(self):
        from util import ClickUtils, DuelUtils, MapPageDetector
        from util.MapPageDetector import MapPageObservation

        with mock.patch.object(ClickUtils, "get_img_location", return_value=None), \
                mock.patch.object(ClickUtils, "get_first_img_location", return_value=None), \
                mock.patch.object(DuelUtils, "get_hao_loc", return_value=None), \
                mock.patch.object(DuelUtils, "get_duel_logo_loc", return_value=None), \
                mock.patch.object(DuelUtils, "get_event_level_loc", return_value=None), \
                mock.patch.object(MapPageDetector, "read_map_page", side_effect=[
                    MapPageObservation(stage_score=0.970), MapPageObservation(mode="world"),
                ]) as read_page, mock.patch("duel_module.SpecialEventDuel.task_sleep"):
            self.duel.before_duel()
        self.assertEqual(read_page.call_count, 2)
        self.assertFalse(self.runtime_context.duel_success_flag)


if __name__ == "__main__":
    unittest.main()
