"""World IDs, menu geometry and selected borders from actual game pixels."""
import sys
import unittest
from pathlib import Path
from unittest import mock

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from constant.YuGiOhSeries import YuGiOhSeries
from util import MapPageDetector as detector


class WorldSelectionVisionTest(unittest.TestCase):
    def read(self, name):
        path = Path(__file__).parent / "fixtures" / name
        return cv2.imdecode(np.frombuffer(path.read_bytes(), np.uint8), 1)

    def detect_menu(self, frame, origin=(0, 0)):
        # Isolate logo/outline detection from the independently tested modal
        # classifier. The next test exercises that complete boundary too.
        with mock.patch.object(detector, "detect_map_page", return_value=detector.MapPageObservation(overlay="world_selector")):
            return detector.detect_world_selection(frame, origin)

    def test_live_menus_all_nine_ids_and_selected_world_end_to_end(self):
        for name, selected in (("world_selector_live_dm.jpg", 1), ("world_selector_live_gx.jpg", 3)):
            with self.subTest(name=name):
                self.assertEqual(detector.detect_map_page(self.read(name)).overlay, "world_selector")
                result = detector.detect_world_selection(self.read(name), (-100, 50))
                self.assertEqual(result.page.overlay, "world_selector")
                self.assertEqual(set(result.worlds), set(range(1, 10)))
                self.assertEqual(result.selected_world, selected)
                self.assertEqual([s.value for s in YuGiOhSeries.series_list], list(range(1, 10)))
                for world_id, match in result.worlds.items():
                    self.assertIsNotNone(YuGiOhSeries.get_name_by_number(world_id))
                    self.assertAlmostEqual(match.point.x, 514-100, delta=2)
                    self.assertAlmostEqual(match.point.y, 230+(world_id-1)*47.6+50, delta=3)

    def test_native_all_worlds_at_five_scales_with_origin(self):
        original = self.read("world_selector_gx_native.png")
        for scale in (.6, .75, 1., 1.25, 1.5):
            with self.subTest(scale=scale):
                result = self.detect_menu(cv2.resize(original, None, fx=scale, fy=scale), (-150, 80))
                self.assertEqual(set(result.worlds), set(range(1, 10)))
                self.assertEqual(result.selected_world, 3)
                for i, match in result.worlds.items():
                    self.assertAlmostEqual(match.point.x, 748*scale-150, delta=2)
                    self.assertAlmostEqual(match.point.y, (350+(i-1)*83.4)*scale+80, delta=3)

    def test_independent_dm_and_dsod_screenshots_correspond(self):
        for name, selected in (("map_world_selector.png", 1), ("world_selector_second_selected_native.png", 2)):
            with self.subTest(name=name):
                result = self.detect_menu(self.read(name))
                self.assertEqual(set(result.worlds), set(range(1, 10)))
                self.assertEqual(result.selected_world, selected)

    def test_missing_target_and_missing_selected_logo_are_not_wrong_ids(self):
        frame = self.read("world_selector_gx_native.png")
        frame[568:635, 689:850] = 0  # missing world 4
        result = self.detect_menu(frame)
        self.assertNotIn(4, result.worlds)
        self.assertEqual(result.selected_world, 3)
        frame[491:543, 698:798] = 0  # keep selected outline, remove GX logo
        result = self.detect_menu(frame)
        self.assertNotIn(3, result.worlds)
        self.assertEqual(result.selected_world, 3)

    def test_known_target_stops_after_complete_scale_even_with_one_missing_id(self):
        frame = self.read("world_selector_gx_native.png")
        frame[568:635, 689:850] = 0  # world 4 is absent; GX remains visible
        with mock.patch.object(detector, "detect_map_page", return_value=detector.MapPageObservation(overlay="world_selector")), \
                mock.patch.object(detector, "checkpoint") as checkpoint:
            result = detector.detect_world_selection(frame, target_world_id=3)
        self.assertIn(3, result.worlds)
        self.assertNotIn(4, result.worlds)
        self.assertEqual(result.selected_world, 3)
        checkpoint.assert_called_once_with()

    def test_unknown_transition_skips_world_logo_sweep(self):
        frame = self.read("world_selector_gx_native.png")
        with mock.patch.object(detector, "detect_map_page", return_value=detector.MapPageObservation()), \
                mock.patch.object(detector, "checkpoint") as checkpoint:
            result = detector.detect_world_selection(frame, target_world_id=3)
        self.assertFalse(result.worlds)
        self.assertIsNone(result.selected_world)
        checkpoint.assert_not_called()

    def test_nine_worlds_stop_after_first_complete_scale(self):
        frame = self.read("world_selector_gx_native.png")
        with mock.patch.object(detector, "detect_map_page", return_value=detector.MapPageObservation(overlay="world_selector")), \
                mock.patch.object(detector, "checkpoint") as checkpoint:
            result = detector.detect_world_selection(frame, target_world_id=3)
        self.assertEqual(set(result.worlds), set(range(1, 10)))
        checkpoint.assert_called_once_with()

    def test_missing_or_ambiguous_outline_cannot_prove_selection(self):
        original = self.read("world_selector_gx_native.png")
        frame = original.copy()
        frame[480:491, 690:848] = 0
        frame[544:555, 690:848] = 0
        self.assertIsNone(self.detect_menu(frame).selected_world)
        frame = original.copy()
        frame[563:574, 690:848] = original[480:491, 690:848]
        frame[627:638, 690:848] = original[544:555, 690:848]
        self.assertIsNone(self.detect_menu(frame).selected_world)

    def test_dimmed_blank_and_network_foreground_block_world_actions(self):
        original = self.read("world_selector_gx_native.png")
        for frame in (np.zeros_like(original), (original*.35).astype(np.uint8)):
            result = self.detect_menu(frame)
            self.assertFalse(result.worlds)
            self.assertIsNone(result.selected_world)
        with mock.patch.object(detector, "detect_map_page", return_value=detector.MapPageObservation(overlay="network_retry")):
            result = detector.detect_world_selection(original)
            self.assertFalse(result.worlds)
            self.assertIsNone(result.selected_world)

    def test_confirmed_map_skips_world_logo_scan(self):
        for name, mode in (("map_world.jpg", "world"), ("map_home.jpg", "home")):
            with self.subTest(name=name):
                result = detector.detect_world_selection(self.read(name))
                self.assertEqual(result.page.mode, mode)
                self.assertFalse(result.worlds)
                self.assertIsNone(result.selected_world)


if __name__ == "__main__":
    unittest.main()
