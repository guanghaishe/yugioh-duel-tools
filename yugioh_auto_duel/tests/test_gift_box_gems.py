"""Replay actual gift-box captures and exercise reverse traversal without input."""
import sys
import unittest
from pathlib import Path
from unittest import mock

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from duel_module.GiftBoxGems import GiftBoxGems
from util.GiftBoxVision import BoxView, claim_dialog

FIXTURES = ROOT / "tests/fixtures"


def frame(name):
    return cv2.imread(str(FIXTURES / "gift_box" / (name + ".jpg")))


class GiftBoxTest(unittest.TestCase):
    def test_pages_and_shifted_non_gem_rewards(self):
        for name, page, gems in [
            ("last", (54, 54), False), ("p51", (51, 54), True), ("after", (51, 53), False)
        ]:
            view = BoxView.detect(frame(name), (40, 70))
            self.assertEqual(view.page(), page)
            self.assertEqual(view.has_gems(), gems)
            self.assertFalse(view.capped())
            self.assertTrue(view.collect_enabled())
            self.assertLess(abs(view.point(550, 136)[0] - 280), 2)

    def test_cap_at_three_scales(self):
        box = frame("p51")
        road = cv2.imread(str(FIXTURES / "duelist_road_area4_centered_after_scroll.jpg"))
        box[52:75, 330:389] = road[52:75, 635:694]
        for scale in (.75, 1.0, 1.5):
            view = BoxView.detect(cv2.resize(box, None, fx=scale, fy=scale), (0, 0))
            self.assertTrue(view.capped(), scale)

    def test_receipt_only_clicks_its_ok(self):
        receipt = frame("receipt")
        self.assertIsNone(BoxView.detect(receipt, (0, 0)))
        bot = GiftBoxGems()
        with mock.patch("util.MapPageDetector._capture_game_frame", side_effect=[(receipt, (0, 0)), (frame("after"), (0, 0))]), \
             mock.patch("duel_module.GiftBoxGems.click") as click:
            self.assertFalse(bot.acknowledge())
        x, y = click.call_args.args[0]
        self.assertTrue(170 < x < 305 and 510 < y < 550)

    def test_limit_warning_matches_reason_and_own_button(self):
        popup = cv2.imread(str(FIXTURES / "gift_box/over_limit.png"))
        for scale in (.57, 1.0, 1.25):
            with self.subTest(scale=scale):
                canvas = np.zeros((round(1090 * scale), round(1380 * scale), 3), np.uint8)
                dialog = cv2.resize(popup, None, fx=scale, fy=scale)
                canvas[180:180+dialog.shape[0], 200:200+dialog.shape[1]] = dialog
                kind, (x, y) = claim_dialog(canvas)
                self.assertEqual(kind, "over_limit")
                self.assertTrue(132 < (x-200)/scale < 371 and 172 < (y-180)/scale < 234)
                canvas[180+round(160*scale):] = 0
                self.assertIsNone(claim_dialog(canvas))

    def test_mixed_receipt_then_limit_warning(self):
        box = frame("after")
        popup = cv2.imread(str(FIXTURES / "gift_box/over_limit.png"))
        small = cv2.resize(popup, None, fx=.57, fy=.57)
        warning = (box * .35).astype(np.uint8)
        warning[218:218+small.shape[0], 97:97+small.shape[1]] = small
        events = [(image, (0, 0)) for image in (frame("receipt"), warning, box)]
        with mock.patch("util.MapPageDetector._capture_game_frame", side_effect=events), \
             mock.patch("duel_module.GiftBoxGems.sleep"), mock.patch("duel_module.GiftBoxGems.click") as click:
            self.assertTrue(GiftBoxGems().acknowledge())
            self.assertEqual(click.call_count, 2)

    def test_over_limit_skips_each_page_once_even_with_unchanged_balance(self):
        bot = GiftBoxGems()
        view = mock.Mock()
        view.capped.return_value = False
        view.point.side_effect = lambda x, y: (x, y)
        bot.guard = mock.Mock()
        bot.open_box = mock.Mock(return_value=(view, (1, 2)))
        bot.scan_page = mock.Mock(return_value=(view, True))
        bot.wait_page = mock.Mock(side_effect=[(view, page) for page in ((2,2), (2,2), (1,2), (1,2))])
        bot.acknowledge = mock.Mock(return_value=True)
        with mock.patch("duel_module.GiftBoxGems.click") as click:
            bot.run()
        self.assertEqual(click.call_args_list, [mock.call(point) for point in
                         ((729,576), (550,136), (464,576), (550,136))])
        self.assertEqual(bot.scan_page.call_count, 2)

    def test_reverse_scan_stops_at_cap_or_first_page(self):
        for capped, expected in [(True, ["last", "prev", "collect"]),
                                 (False, ["last", "prev", "collect", "prev"])]:
            bot = GiftBoxGems()
            view = mock.Mock()
            view.point.side_effect = lambda x,y: {729:"last",464:"prev",550:"collect"}[x]
            view.capped.side_effect = [False, False, False, False, capped, False]
            view.balance_image.side_effect = [np.zeros((8,8), np.uint8), np.eye(8, dtype=np.uint8)]
            bot.open_box = mock.Mock(return_value=(view,(1,3)))
            bot.wait_page = mock.Mock(side_effect=[(view,(3,3)), (view,(2,3)), (view,(2,2)), (view,(1,2))])
            bot.scan_page = mock.Mock(side_effect=[(view,False),(view,True),(view,False),(view,False)])
            bot.acknowledge = mock.Mock(return_value=False)
            bot.guard = mock.Mock()
            with mock.patch("duel_module.GiftBoxGems.click") as click, \
                 mock.patch("duel_module.GiftBoxGems.match", return_value=(0,(0,0))):
                bot.run()
            self.assertEqual([call.args[0] for call in click.call_args_list], expected)

    def test_full_wallet_stops_before_pagination(self):
        bot = GiftBoxGems()
        view = mock.Mock()
        view.capped.return_value = True
        bot.open_box = mock.Mock(return_value=(view, (1, 54)))
        with mock.patch("duel_module.GiftBoxGems.click") as click:
            bot.run()
        click.assert_not_called()

    def test_last_page_removed_rechecks_new_last_before_going_back(self):
        bot = GiftBoxGems()
        view = mock.Mock()
        view.capped.return_value = False
        view.point.side_effect = lambda x, y: (x, y)
        first_amount = np.eye(8, dtype=np.uint8)
        view.balance_image.side_effect = [first_amount, 1 - first_amount]
        bot.open_box = mock.Mock(return_value=(view, (1, 2)))
        bot.wait_page = mock.Mock(side_effect=[(view, (2, 2)), (view, (1, 1))])
        bot.scan_page = mock.Mock(side_effect=[(view, True), (view, False)])
        bot.guard = mock.Mock()
        bot.acknowledge = mock.Mock(return_value=False)
        with mock.patch("duel_module.GiftBoxGems.click") as click:
            bot.run()
        self.assertEqual(click.call_args_list, [mock.call((729, 576)), mock.call((550, 136))])
        self.assertEqual(bot.scan_page.call_args_list[-1], mock.call(view, (1, 1)))

    def test_gem_revealed_after_scroll(self):
        bot = GiftBoxGems()
        top, lower = mock.Mock(), mock.Mock()
        top.has_gems.return_value = False
        top.list_ink.return_value = np.zeros((8,8),bool)
        lower.list_ink.return_value = np.ones((8,8),bool)
        lower.has_gems.return_value = True
        top.point.return_value = (5,5)
        bot.wait_page = mock.Mock(return_value=(lower,(1,1)))
        bot.guard = mock.Mock()
        with mock.patch("duel_module.GiftBoxGems.pyautogui.moveTo"), mock.patch("util.ClickUtils.scroll"), mock.patch("duel_module.GiftBoxGems.sleep"):
            self.assertEqual(bot.scan_page(top,(1,1)), (lower,True))


if __name__ == "__main__":
    unittest.main()
