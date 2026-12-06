"""Behavioral phase contract: passer scans on WORLD, key scans on HOME."""

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.modules.setdefault("pyautogui", mock.MagicMock())
sys.modules.setdefault("pyscreeze", mock.MagicMock())

from constant import CommonConstants, DuelConstants  # noqa: E402
from duel_module.BaseDuel import MapPageError  # noqa: E402
from duel_module.PasserDuelV2 import PasserDuelV2  # noqa: E402
from util import ClickUtils  # noqa: E402
from util.MapPageDetector import MapPageObservation, ScreenPoint  # noqa: E402


class PasserMapPhasesTest(unittest.TestCase):
    def setUp(self):
        self.page = "home"
        self.events = []
        self.toggle = ScreenPoint(400, 500)
        self.menu_point = ScreenPoint(250, 500)
        self.candidate_point = ScreenPoint(700, 500)
        self.menu_open = False
        self.menu_candidate = False
        self.in_dialog = False
        with mock.patch.object(PasserDuelV2, "init_passer_list", return_value=["passer.png"]), \
                mock.patch.object(PasserDuelV2, "init_exclamation_mark_list", return_value=["key.png"]), \
                mock.patch("duel_module.PasserDuelV2.EventDispatcherService"):
            self.bot = PasserDuelV2(
                SimpleNamespace(if_special_event_duel=False, use_duel_orb=False,
                                duel_orb_count=0, passer_duel_return_world_idx=1),
                SimpleNamespace(duel_success_flag=True, special_event_file_name=None),
            )
        mock.patch.object(self.bot, "_dismiss_appearance_popup", return_value=False).start()
        mock.patch("duel_module.BaseDuel.MapPageDetector.read_map_page",
                   side_effect=self.observe_map).start()
        mock.patch("duel_module.PasserDuelV2.ClickUtils.click_by_location", side_effect=self.click).start()
        mock.patch("duel_module.PasserDuelV2.ClickUtils.click_by_img", return_value=True).start()
        self.press_key = mock.patch(
            "duel_module.PasserDuelV2.ClickUtils.press_key", side_effect=self.close_menu
        ).start()
        mock.patch("duel_module.PasserDuelV2.ClickUtils.get_img_location", side_effect=self.locate).start()
        mock.patch(
            "duel_module.PasserDuelV2.ClickUtils.get_first_img_location",
            side_effect=lambda images, **kwargs: next((point for image in images
                                             if (point := ClickUtils.get_img_location(image)) is not None), None),
        ).start()
        mock.patch("duel_module.PasserDuelV2.CommonUtils.click_retry").start()
        self.world_change = mock.patch(
            "duel_module.PasserDuelV2.DuelUtils.get_world_change_loc", return_value=None
        ).start()
        mock.patch("duel_module.PasserDuelV2.DuelUtils.change_world", return_value=True).start()
        mock.patch("duel_module.PasserDuelV2.task_sleep").start()
        mock.patch("duel_module.BaseDuel.task_sleep").start()
        self.addCleanup(mock.patch.stopall)

    def close_menu(self, key):
        self.assertEqual(key, "esc")
        self.assertTrue(self.menu_open)
        self.menu_open = False
        self.events.append(("menu", "closed"))
        return True

    def click(self, point):
        if point == self.menu_point:
            self.menu_open = not self.menu_open
            self.events.append(("menu", "open" if self.menu_open else "closed"))
            return True
        if point == self.candidate_point:
            self.assertTrue(self.menu_open)
            self.menu_open = False
            self.menu_candidate = False
            self.in_dialog = True
            self.events.append(("enter_world", self.page))
            return True
        self.assertEqual(point, self.toggle)
        self.page = "world" if self.page == "home" else "home"
        self.events.append(("toggle", self.page))
        return True

    def observe_map(self):
        if self.menu_open:
            return MapPageObservation(overlay="world_selector", overlay_score=0.94)
        return MapPageObservation(mode=self.page, toggle=self.toggle)

    def locate(self, image, **kwargs):
        if image == DuelConstants.passer_logo_dir_v2 + "passer.png":
            self.assertEqual(self.page, "world", "路人搜索前必须处于 WORLD")
            self.events.append(("menu_passer" if self.menu_open else "passer", self.page))
            if self.menu_open and self.menu_candidate:
                return self.candidate_point
        elif image == DuelConstants.exclamation_mark_dir + "key.png":
            self.assertEqual(self.page, "home", "钥匙搜索前必须处于 HOME")
            self.events.append(("key", self.page))
        elif image == CommonConstants.dialog_mark_img and self.in_dialog:
            return object()
        return None

    def test_round_starting_on_home_switches_before_passer_scan(self):
        self.bot.run()
        self.assertEqual(self.events[:2], [("toggle", "world"), ("passer", "world")])
        self.assertEqual([event for event in self.events if event[0] == "toggle"],
                         [("toggle", "world"), ("toggle", "home"), ("toggle", "world")])
        self.assertEqual(self.events.count(("key", "home")), 5)
        self.assertEqual(self.page, "world")

    def test_duel_orb_invalidates_world_confirmation_before_next_sweep(self):
        self.bot.config.use_duel_orb = True
        self.bot.config.duel_orb_count = 1
        def use_orb():
            self.page = "home"
        with mock.patch.object(self.bot, "use_duel_orb", side_effect=use_orb):
            self.bot.run()
        self.assertEqual(self.events.count(("passer", "world")), 2)
        self.assertEqual(self.page, "world")

    def test_event_appearing_after_passer_duel_is_dispatched_before_next_scan(self):
        self.bot.config.if_special_event_duel = True
        self.bot.config.special_event_duel_return_world_idx = 1
        scene = {"event": None}
        passer = ScreenPoint(100, 200)

        def finish_duel():
            scene["event"] = "event_06.png"

        def dispatch():
            self.assertEqual(self.bot.runtime_context.special_event_file_name, "event_06.png")
            scene["event"] = None
            self.bot.runtime_context.special_event_file_name = None
            self.events.append(("event", "dispatched"))

        def scan(**kwargs):
            if scene["event"] is None and ("event", "dispatched") not in self.events:
                return passer
            self.assertIn(("event", "dispatched"), self.events)
            return None

        with mock.patch("duel_module.PasserDuelV2.EventUtils.get_activity_file_name",
                        side_effect=lambda: scene["event"]), \
                mock.patch("duel_module.BaseDuel.MapPageDetector.read_map_page",
                           side_effect=lambda: MapPageObservation() if scene["event"] else self.observe_map()), \
                mock.patch.object(self.bot, "get_passer_loc", side_effect=scan), \
                mock.patch.object(self.bot, "_click_current_world_passer", return_value=True), \
                mock.patch.object(self.bot, "_complete_passer_duel", side_effect=finish_duel), \
                mock.patch.object(self.bot.eventDispatcherService, "dispatchEvent", side_effect=dispatch) as handle, \
                mock.patch("duel_module.PasserDuelV2.ClickUtils.click_by_location",
                           side_effect=lambda point: True if point == passer else self.click(point)):
            self.bot.run()
        handle.assert_called_once_with()
        self.assertLess(self.events.index(("event", "dispatched")), self.events.index(("key", "home")))

    def test_dispatches_popup_at_start_and_before_opening_world_selector(self):
        self.bot.config.if_special_event_duel = True
        self.bot.config.special_event_duel_return_world_idx = 1
        self.page = "world"
        self.world_change.return_value = self.menu_point
        scene = {"popup": "appear.png"}
        find_passer = self.bot.get_passer_loc
        self.bot._dismiss_appearance_popup.side_effect = lambda: self.assertIsNone(scene["popup"])

        def dispatch():
            self.assertEqual(self.bot.runtime_context.special_event_file_name, "appear.png")
            self.events.append(("event", "dispatched"))
            scene["popup"] = None
            self.bot.runtime_context.special_event_file_name = None

        def observe_map():
            self.assertIsNone(scene["popup"], "事件弹窗可见时应先分派事件")
            return self.observe_map()

        def scan(**kwargs):
            result = find_passer(**kwargs)
            scene["popup"] = "appear.png"
            return result

        with mock.patch("duel_module.PasserDuelV2.EventUtils.get_activity_file_name",
                        side_effect=lambda: scene["popup"]), \
                mock.patch("duel_module.BaseDuel.MapPageDetector.read_map_page", side_effect=observe_map), \
                mock.patch.object(self.bot, "get_passer_loc", side_effect=scan), \
                mock.patch.object(self.bot.eventDispatcherService, "dispatchEvent", side_effect=dispatch):
            self.bot.run()

        self.assertEqual(self.events[:4], [
            ("event", "dispatched"), ("passer", "world"),
            ("event", "dispatched"), ("menu", "open"),
        ])

    def test_event_refresh_clears_stale_filename(self):
        self.bot.config.if_special_event_duel = True
        self.bot.runtime_context.special_event_file_name = "event_05.png"
        with mock.patch("duel_module.PasserDuelV2.EventUtils.get_activity_file_name", return_value=None):
            self.bot._refresh_special_event()
        self.assertIsNone(self.bot.runtime_context.special_event_file_name)

    def test_event_disabled_does_not_scan(self):
        with mock.patch("duel_module.PasserDuelV2.EventUtils.get_activity_file_name") as scan:
            self.bot._refresh_special_event()
        scan.assert_not_called()

    def test_round_already_on_world_does_not_toggle_before_passer_scan(self):
        self.page = "world"
        self.bot.run()
        self.assertEqual(self.events[0], ("passer", "world"))
        self.assertEqual([event for event in self.events if event[0] == "toggle"],
                         [("toggle", "home"), ("toggle", "world")])

    def test_key_scan_on_wrong_page_recovers_home(self):
        self.page = "world"
        self.bot.get_exclamation_mark_loc()
        self.assertEqual(self.events, [("toggle", "home"), ("key", "home")])

    def test_passer_scan_on_key_page_recovers_world(self):
        self.bot.get_passer_loc()
        self.assertEqual(self.events, [("toggle", "world"), ("passer", "world")])

    def test_current_world_passer_is_clicked_again_if_first_click_misses(self):
        self.page = "world"
        passer = ScreenPoint(100, 200)
        self.bot.duel = mock.Mock()

        def click(point):
            if point != passer:
                return self.click(point)
            self.events.append(("click_passer", point))
            self.in_dialog = self.events.count(("click_passer", point)) == 2
            return True

        def duel():
            self.assertTrue(self.in_dialog)
            self.in_dialog = False

        self.bot.duel.side_effect = duel
        with mock.patch.object(self.bot, "_find_passer_loc", side_effect=[passer, passer, None]), \
                mock.patch("duel_module.PasserDuelV2.DuelUtils.get_duel_logo_loc", return_value=None), \
                mock.patch("duel_module.PasserDuelV2.ClickUtils.click_by_location", side_effect=click):
            self.bot.run()

        self.assertEqual(self.events.count(("click_passer", passer)), 2)
        self.bot.duel.assert_called_once_with()
        self.assertEqual(self.bot.last_passer_count, 1)

    def test_current_world_passer_retry_requires_same_target_and_no_dialogue(self):
        passer = ScreenPoint(100, 200)
        world = MapPageObservation(mode="world")
        dialogue = MapPageObservation(overlay="dialogue")
        for dialog_marks, duel_option, observation, current_passer in (
            ([passer], None, world, passer),
            ([None, passer], None, world, passer),
            ([None, None], passer, world, passer),
            ([None, None], None, dialogue, passer),
            ([None, None], None, world, ScreenPoint(700, 500)),
        ):
            with self.subTest(dialog_marks=dialog_marks, duel_option=duel_option,
                              observation=observation, current_passer=current_passer), \
                    mock.patch("duel_module.PasserDuelV2.ClickUtils.get_img_location", side_effect=dialog_marks), \
                    mock.patch("duel_module.PasserDuelV2.DuelUtils.get_duel_logo_loc", return_value=duel_option), \
                    mock.patch("duel_module.PasserDuelV2.MapPageDetector.read_map_page", return_value=observation), \
                    mock.patch.object(self.bot, "_find_passer_loc", return_value=current_passer), \
                    mock.patch("duel_module.PasserDuelV2.ClickUtils.click_by_location", return_value=True) as click:
                self.bot._click_current_world_passer(passer)

            click.assert_called_once_with(passer)

    def test_network_retry_at_key_phase_entry_recovers_before_scanning(self):
        self.page = "world"
        retry = ScreenPoint(650, 640)
        scene = {"retry": False}

        def observe():
            if scene["retry"]:
                return MapPageObservation(overlay="network_retry", overlay_action=retry)
            return self.observe_map()

        def click(point):
            if point == retry:
                self.events.append(("retry", self.page))
                scene["retry"] = False
                return True
            self.assertFalse(scene["retry"], "网络弹窗未消失时不得操作地图")
            return self.click(point)

        with mock.patch("duel_module.PasserDuelV2.DuelUtils.change_world",
                        side_effect=lambda *_: (scene.update(retry=True), True)[1]), \
                mock.patch("duel_module.BaseDuel.MapPageDetector.read_map_page", side_effect=observe), \
                mock.patch("duel_module.PasserDuelV2.ClickUtils.click_by_location", side_effect=click):
            self.bot.run()

        self.assertLess(self.events.index(("retry", "world")), self.events.index(("toggle", "home")))
        self.assertEqual(self.events.count(("key", "home")), 5)
        self.assertEqual(self.page, "world")
        self.assertTrue(self.bot.runtime_context.duel_success_flag)

    def test_interrupted_passer_duel_is_finished_before_key_phase(self):
        self.page = "world"
        passer, arrow, ready = ScreenPoint(100, 200), ScreenPoint(830, 1090), ScreenPoint(600, 900)
        scene = {"phase": "world"}

        def fail_duel():
            scene["phase"] = "dialogue"
            self.bot.runtime_context.duel_success_flag = False

        def observe():
            if scene["phase"] == "dialogue":
                return MapPageObservation(overlay="dialogue", overlay_action=arrow)
            if scene["phase"] == "prompt":
                return MapPageObservation(overlay="duel_prompt", overlay_action=ready)
            return self.observe_map()

        def click(point):
            if point == passer:
                return True
            if point == arrow:
                scene["phase"] = "prompt"
                return True
            return self.click(point)

        def resume(point):
            self.assertEqual(point, ready)
            self.events.append(("finish_interrupted_duel", self.page))
            scene["phase"] = "world"
            self.bot.runtime_context.duel_success_flag = True

        with mock.patch.object(self.bot, "get_passer_loc", side_effect=[passer, None]), \
                mock.patch.object(self.bot, "_click_current_world_passer", return_value=True), \
                mock.patch.object(self.bot, "duel", side_effect=fail_duel), \
                mock.patch.object(self.bot, "_resume_interrupted_duel", side_effect=resume), \
                mock.patch("duel_module.BaseDuel.MapPageDetector.read_map_page", side_effect=observe), \
                mock.patch("duel_module.PasserDuelV2.ClickUtils.click_by_location", side_effect=click):
            self.bot.run()
        self.assertLess(self.events.index(("finish_interrupted_duel", "world")),
                        self.events.index(("key", "home")))
        self.assertTrue(self.bot.runtime_context.duel_success_flag)
        self.assertEqual(self.page, "world")

    def test_failed_passer_recovery_never_falls_through_to_key_phase(self):
        self.page = "world"
        passer = ScreenPoint(100, 200)

        def fail_duel():
            self.bot.runtime_context.duel_success_flag = False

        def observe():
            if not self.bot.runtime_context.duel_success_flag:
                return MapPageObservation()
            return self.observe_map()

        with mock.patch.object(self.bot, "get_passer_loc", return_value=passer), \
                mock.patch.object(self.bot, "_click_current_world_passer", return_value=True), \
                mock.patch.object(self.bot, "duel", side_effect=fail_duel), \
                mock.patch("duel_module.BaseDuel.MapPageDetector.read_map_page", side_effect=observe), \
                mock.patch("duel_module.PasserDuelV2.ClickUtils.click_by_location", return_value=True):
            with self.assertRaises(MapPageError):
                self.bot.run()
        self.assertFalse(any(event[0] == "key" for event in self.events))

    def test_empty_world_selector_scans_without_map_gate_then_closes(self):
        self.page = "world"
        self.world_change.return_value = self.menu_point
        self.bot.run()
        menu_events = [event for event in self.events if event[0] in ("menu", "menu_passer")]
        self.assertEqual(menu_events, [("menu", "open"), ("menu_passer", "world"), ("menu", "closed")])
        self.assertFalse(self.menu_open)
        self.assertEqual(self.page, "world")

    def test_world_selector_candidate_enters_duel_instead_of_stopping_on_hidden_hud(self):
        self.page = "world"
        self.menu_candidate = True
        self.world_change.return_value = self.menu_point
        self.bot.duel = mock.Mock(side_effect=lambda: setattr(self, "in_dialog", False))
        self.bot.run()
        self.bot.duel.assert_called_once_with()
        self.assertIn(("enter_world", "world"), self.events)
        self.assertEqual(self.bot.last_passer_count, 1)
        self.assertFalse(self.menu_open)
        self.assertEqual(self.page, "world")

    def test_selector_does_not_click_old_character_on_unknown_page(self):
        with mock.patch.object(ClickUtils, "click_by_location", return_value=True) as click, \
                mock.patch("util.MapPageDetector.read_map_page", return_value=MapPageObservation()) as observe:
            with self.assertRaises(MapPageError):
                self.bot._enter_selector_passer(self.candidate_point)
        click.assert_called_once_with(self.candidate_point)
        self.assertEqual(observe.call_count, self.bot.WORLD_SELECTOR_MAX_ATTEMPTS + 1)

    def test_selector_relocates_passer_on_world_until_dialogue(self):
        moved = [ScreenPoint(310, 400), ScreenPoint(320, 410)]
        observations = [
            MapPageObservation(mode="world"), MapPageObservation(mode="world"),
            MapPageObservation(overlay="dialogue", overlay_action=self.toggle),
        ]
        with mock.patch.object(ClickUtils, "click_by_location", return_value=True) as click, \
                mock.patch("util.MapPageDetector.read_map_page", side_effect=observations), \
                mock.patch.object(self.bot, "_find_passer_loc", side_effect=moved):
            self.bot._enter_selector_passer(self.candidate_point)
        self.assertEqual(click.call_args_list, [mock.call(p) for p in [self.candidate_point, *moved]])

    def test_delayed_dialogue_prevents_pending_world_reclick(self):
        with mock.patch.object(ClickUtils, "click_by_location", return_value=True) as click, \
                mock.patch.object(ClickUtils, "get_img_location", side_effect=[None, self.toggle]), \
                mock.patch("util.MapPageDetector.read_map_page", return_value=MapPageObservation(mode="world")), \
                mock.patch.object(self.bot, "_find_passer_loc", return_value=self.candidate_point):
            self.bot._enter_selector_passer(self.candidate_point)
        click.assert_called_once_with(self.candidate_point)

    def test_selector_reopens_menu_when_world_has_no_passer(self):
        self.page = "world"
        self.menu_candidate = True
        self.world_change.return_value = self.menu_point
        with mock.patch.object(ClickUtils, "click_by_location",
                               side_effect=lambda p: True if p == self.toggle else self.click(p)) as click:
            self.bot._enter_selector_passer(self.toggle)
        self.assertEqual(click.call_args_list, [
            mock.call(self.toggle), mock.call(self.menu_point), mock.call(self.candidate_point),
        ])
        self.assertTrue(self.in_dialog)

    def test_persistent_world_skips_after_bounded_passer_clicks(self):
        with mock.patch.object(ClickUtils, "click_by_location", return_value=True) as click, \
                mock.patch("util.MapPageDetector.read_map_page", return_value=MapPageObservation(mode="world")), \
                mock.patch.object(self.bot, "_find_passer_loc", return_value=self.candidate_point):
            self.assertFalse(self.bot._enter_selector_passer(self.candidate_point))
        self.assertEqual(click.call_count, self.bot.WORLD_SELECTOR_MAX_ATTEMPTS + 1)
        self.assertTrue(self.bot.runtime_context.duel_success_flag)

    def test_stuck_passer_does_not_block_next_passer_on_map_or_menu(self):
        stuck = ScreenPoint(320, 410)
        for selector in (False, True):
            with self.subTest(selector=selector):
                self.page = "world"
                self.world_change.return_value = self.menu_point if selector else None
                attempted = []
                def scan(images, *, exclude_points=()):
                    if images != [DuelConstants.passer_logo_dir_v2 + "passer.png"] or self.menu_open != selector:
                        return None
                    if stuck not in exclude_points:
                        return stuck
                    if self.candidate_point not in attempted:
                        return self.candidate_point
                    return None

                def click(point):
                    if point in (stuck, self.candidate_point):
                        attempted.append(point)
                        if point == self.candidate_point:
                            self.menu_open = False
                            self.in_dialog = True
                        return True
                    return self.click(point)

                with mock.patch.object(ClickUtils, "get_first_img_location", side_effect=scan), \
                        mock.patch.object(ClickUtils, "click_by_location", side_effect=click), \
                        mock.patch("duel_module.PasserDuelV2.DuelUtils.get_duel_logo_loc", return_value=None), \
                        mock.patch.object(self.bot, "duel", side_effect=lambda: setattr(self, "in_dialog", False)) as duel:
                    self.bot.run()
                self.assertEqual(attempted, [stuck] * (4 if selector else 2) + [self.candidate_point])
                duel.assert_called_once_with()
                self.assertEqual(self.bot.last_passer_count, 1)

    def test_closing_popup_invalidates_previous_selector_candidate(self):
        moved = ScreenPoint(740, 600)
        with mock.patch.object(self.bot, "_dismiss_appearance_popup", side_effect=[True, False]), \
                mock.patch.object(ClickUtils, "click_by_location", return_value=True) as click, \
                mock.patch("util.MapPageDetector.read_map_page", side_effect=[
                    MapPageObservation(overlay="world_selector"),
                    MapPageObservation(overlay="duel_prompt", overlay_action=moved),
                ]), mock.patch.object(self.bot, "_find_passer_loc", return_value=moved):
            self.bot._enter_selector_passer(self.candidate_point)
        click.assert_called_once_with(moved)

    def test_selector_click_after_retry_uses_fresh_candidate(self):
        moved = ScreenPoint(740, 600)
        retry = ScreenPoint(100, 200)
        observations = [
            MapPageObservation(overlay="network_retry", overlay_action=retry),
            MapPageObservation(overlay="world_selector"),
            MapPageObservation(overlay="duel_prompt", overlay_action=moved),
        ]
        with mock.patch.object(ClickUtils, "click_by_location", return_value=True) as click, \
                mock.patch("util.MapPageDetector.read_map_page", side_effect=observations), \
                mock.patch.object(self.bot, "_find_passer_loc", return_value=moved):
            self.bot._enter_selector_passer(self.candidate_point)
        self.assertEqual(click.call_args_list, [mock.call(self.candidate_point), mock.call(retry), mock.call(moved)])

    def test_failed_menu_open_does_not_continue_to_key_phase(self):
        self.page = "world"
        self.world_change.return_value = self.menu_point
        with mock.patch("duel_module.PasserDuelV2.ClickUtils.click_by_location", return_value=False):
            with self.assertRaisesRegex(MapPageError, "打开世界选择菜单失败"):
                self.bot.run()
        self.assertFalse(any(event[0] == "key" for event in self.events))

    def test_network_error_after_menu_open_recovers_candidate_then_keys(self):
        self.page = "world"
        self.menu_candidate = True
        self.world_change.return_value = self.menu_point
        self.bot.duel = mock.Mock(side_effect=lambda: setattr(self, "in_dialog", False))
        retry = ScreenPoint(650, 640)
        scene = {"network": False, "interrupted": False}

        def observe():
            if scene["network"]:
                return MapPageObservation(overlay="network_retry", overlay_action=retry)
            return self.observe_map()

        def click(point):
            if point == retry:
                scene["network"] = False
                self.events.append(("retry", "world"))
                return True
            self.assertFalse(scene["network"], "网络弹窗未消失时不得操作地图或人物")
            if point == self.menu_point and not scene["interrupted"]:
                scene["interrupted"] = scene["network"] = True
                self.events.append(("menu", "interrupted"))
                return True
            return self.click(point)

        with mock.patch("duel_module.PasserDuelV2.MapPageDetector.read_map_page", side_effect=observe), \
                mock.patch("duel_module.PasserDuelV2.ClickUtils.click_by_location", side_effect=click):
            self.bot.run()

        self.bot.duel.assert_called_once_with()
        self.assertLess(self.events.index(("retry", "world")),
                        self.events.index(("menu_passer", "world")))
        self.assertLess(self.events.index(("enter_world", "world")),
                        self.events.index(("key", "home")))
        self.assertEqual(self.bot.last_passer_count, 1)
        self.assertTrue(self.bot.runtime_context.duel_success_flag)

    def test_failed_empty_selector_close_stops_before_key_phase(self):
        self.page = "world"
        self.world_change.return_value = self.menu_point
        self.press_key.side_effect = None
        self.press_key.return_value = False
        with self.assertRaisesRegex(MapPageError, "关闭世界选择菜单失败"):
            self.bot.run()
        self.assertFalse(any(event[0] == "key" for event in self.events))
        self.assertFalse(self.bot.runtime_context.duel_success_flag)

    def test_retry_restores_empty_selector_and_requires_esc_before_keys(self):
        retry = ScreenPoint(650, 640)
        self.world_change.return_value = self.menu_point
        for close_ok in (True, False):
            with self.subTest(close_ok=close_ok):
                self.page = "world"
                self.menu_open = False
                self.events.clear()
                self.bot.runtime_context.duel_success_flag = True
                self.world_change.reset_mock()
                self.press_key.reset_mock()
                self.press_key.side_effect = lambda key: self.close_menu(key) if close_ok else False
                scene = {"network": False}

                def observe():
                    if scene["network"]:
                        return MapPageObservation(overlay="network_retry", overlay_action=retry)
                    return self.observe_map()

                def click(point):
                    if point == retry:
                        scene["network"] = False
                        self.menu_open = True
                        self.events.append(("retry", "selector"))
                        return True
                    self.assertFalse(scene["network"])
                    if point == self.menu_point:
                        scene["network"] = True
                        self.events.append(("menu", "interrupted"))
                        return True
                    return self.click(point)

                with mock.patch("duel_module.PasserDuelV2.MapPageDetector.read_map_page",
                                side_effect=observe), \
                        mock.patch("duel_module.PasserDuelV2.ClickUtils.click_by_location",
                                   side_effect=click):
                    if close_ok:
                        self.bot.run()
                    else:
                        with self.assertRaisesRegex(MapPageError, "关闭世界选择菜单失败"):
                            self.bot.run()

                self.world_change.assert_called_once_with()
                self.press_key.assert_called_once_with("esc")
                self.assertLess(self.events.index(("retry", "selector")),
                                self.events.index(("menu_passer", "world")))
                if close_ok:
                    self.assertLess(self.events.index(("menu", "closed")),
                                    self.events.index(("key", "home")))
                    self.assertEqual(self.events.count(("key", "home")), 5)
                    self.assertTrue(self.bot.runtime_context.duel_success_flag)
                else:
                    self.assertFalse(any(event[0] == "key" for event in self.events))
                    self.assertFalse(self.bot.runtime_context.duel_success_flag)

    def test_successful_input_without_open_menu_does_not_mean_worlds_are_empty(self):
        self.page = "world"
        self.world_change.return_value = self.menu_point
        with mock.patch("duel_module.PasserDuelV2.ClickUtils.click_by_location", return_value=True):
            with self.assertRaisesRegex(MapPageError, "未能确认世界选择菜单已打开"):
                self.bot.run()
        self.assertFalse(any(event[0] in ("key", "menu_passer") for event in self.events))
        self.assertFalse(self.bot.runtime_context.duel_success_flag)

    def test_key_confirmation_that_needs_two_clicks_resumes_scanning(self):
        key = ScreenPoint(350, 250)
        good = ScreenPoint(400, 700)
        scene = {"key": True, "gift": False, "confirmations": 0}
        original_click = self.click
        original_locate = self.locate

        def click(point):
            if point == key:
                scene["key"] = False
                scene["gift"] = True
                self.events.append(("pick_key", self.page))
                return True
            if point == good:
                scene["confirmations"] += 1
                scene["gift"] = scene["confirmations"] < 2
                self.events.append(("confirm_key", scene["gift"]))
                return True
            self.assertFalse(scene["gift"], "领取弹窗未消失时不得切地图")
            return original_click(point)

        def locate(image, **kwargs):
            self.assertFalse(scene["gift"], "领取弹窗未消失时不得继续扫描地图")
            if image == DuelConstants.exclamation_mark_dir + "key.png" and scene["key"]:
                self.assertEqual(self.page, "home")
                return key
            return original_locate(image, **kwargs)

        def observe():
            if scene["gift"]:
                return MapPageObservation(overlay="gift_received", overlay_action=good)
            return self.observe_map()

        with mock.patch("duel_module.BaseDuel.MapPageDetector.read_map_page", side_effect=observe), \
                mock.patch("duel_module.PasserDuelV2.ClickUtils.click_by_location", side_effect=click), \
                mock.patch("duel_module.PasserDuelV2.ClickUtils.get_img_location", side_effect=locate), \
                mock.patch("duel_module.PasserDuelV2.DuelUtils.get_hao_loc", return_value=good):
            self.bot.run()

        self.assertEqual(scene["confirmations"], 2)
        self.assertFalse(scene["gift"])
        self.assertEqual(self.bot.last_key_count, 1)
        self.assertEqual(self.page, "world")
        self.assertTrue(self.bot.runtime_context.duel_success_flag)


if __name__ == "__main__":
    unittest.main()
