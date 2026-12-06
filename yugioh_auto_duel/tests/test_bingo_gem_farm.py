"""The Bingo farm stays in VRAINS and claims after each completed duel."""

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.modules.setdefault("pyautogui", mock.MagicMock())
sys.modules.setdefault("pyscreeze", mock.MagicMock())

from duel_module.BaseDuel import BaseDuel, MapPageError  # noqa: E402
from duel_module.BingoGemFarm import BingoGemFarm  # noqa: E402


class BingoGemFarmTest(unittest.TestCase):
    def setUp(self):
        self.bot = BingoGemFarm.__new__(BingoGemFarm)
        self.bot.config = SimpleNamespace()
        self.bot.runtime_context = SimpleNamespace(duel_success_flag=True)

    def test_claims_after_each_passer_and_replenishes_without_world_hop(self):
        passer = object()
        events = []
        with mock.patch("util.DuelUtils.change_world") as change, \
                mock.patch("duel_module.BingoGemFarm.BingoReward") as reward, \
                mock.patch("duel_module.BingoGemFarm.ClickUtils.click_by_location", return_value=True), \
                mock.patch("duel_module.BingoGemFarm.task_sleep"), \
                mock.patch.object(self.bot, "_ensure_map_page") as ensure_page, \
                mock.patch.object(self.bot, "get_passer_loc", side_effect=[passer, None, passer, passer, passer, passer, None]) as find_passer, \
                mock.patch.object(self.bot, "duel", side_effect=lambda: events.append("duel")), \
                mock.patch.object(self.bot, "use_duel_orb", side_effect=[True, False]) as orb:
            reward.return_value.claim.side_effect = lambda **kwargs: events.append("claim")
            self.bot.run()
        self.assertEqual(events, ["duel", "claim"] * 4)
        change.assert_not_called()
        ensure_page.assert_not_called()
        self.assertTrue(all(call.kwargs == {"map_confirmed": True}
                            for call in find_passer.call_args_list))
        self.assertEqual(orb.call_count, 2)
        self.assertEqual(
            reward.return_value.claim.call_args_list,
            [mock.call(include_orb=False), mock.call(include_orb=True),
             mock.call(include_orb=True), mock.call(include_orb=False)],
        )

    def test_stops_when_orb_unavailable(self):
        with mock.patch("duel_module.BingoGemFarm.BingoReward"), \
                mock.patch.object(self.bot, "_ensure_map_page"), \
                mock.patch.object(self.bot, "get_passer_loc", return_value=None), \
                mock.patch.object(self.bot, "use_duel_orb", return_value=False) as orb:
            self.bot.run()
        orb.assert_called_once()

    def test_startup_skips_world_page_detection(self):
        context = SimpleNamespace(duel_success_flag=False)
        bot = BaseDuel(SimpleNamespace(duel_type="bingo_gem_farm"), context)
        with mock.patch.object(bot, "_dismiss_appearance_popup"), \
                mock.patch.object(bot, "_ensure_map_page") as ensure_page, \
                mock.patch("duel_module.BaseDuel.MapPageDetector.read_map_page") as read_page:
            bot.prepare_task()
        ensure_page.assert_not_called()
        read_page.assert_not_called()
        self.assertTrue(context.duel_success_flag)

    def test_never_claims_after_failed_duel(self):
        def fail_duel():
            self.bot.runtime_context.duel_success_flag = False

        with mock.patch("duel_module.BingoGemFarm.BingoReward") as reward, \
                mock.patch("duel_module.BingoGemFarm.ClickUtils.click_by_location", return_value=True), \
                mock.patch.object(self.bot, "_ensure_map_page"), \
                mock.patch.object(self.bot, "get_passer_loc", return_value=object()), \
                mock.patch.object(self.bot, "duel", side_effect=fail_duel):
            with self.assertRaises(MapPageError):
                self.bot.run()
        reward.return_value.claim.assert_not_called()


if __name__ == "__main__":
    unittest.main()
