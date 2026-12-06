"""Any two distinct menu worlds are sufficient; no privileged top rows."""

import itertools
import sys
import unittest
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from util.MapPageDetector import _load_templates, _unknown_or_selector


class AnyWorldPairTest(unittest.TestCase):
    def logo(self, world):
        path = Path(__file__).resolve().parents[1] / "img/guojifu/duel/world logos" / f"{world:02}.png"
        return cv2.imdecode(np.frombuffer(path.read_bytes(), np.uint8), 1)

    def scene(self, worlds, xs=(140, 140), ys=(180, 340)):
        frame = np.zeros((550, 400, 3), dtype=np.uint8)
        for world, x, y in zip(worlds, xs, ys):
            logo = self.logo(world)
            h, w = logo.shape[:2]
            frame[y:y + h, x:x + w] = logo
        return frame

    def test_every_distinct_pair_including_nonadjacent_worlds(self):
        for pair in itertools.combinations(range(1, 10), 2):
            with self.subTest(pair=pair):
                result = _unknown_or_selector(self.scene(pair), _load_templates())
                self.assertEqual(result.overlay, "world_selector")
                self.assertGreaterEqual(result.overlay_score, 0.82)
                self.assertIsNone(result.mode)
                self.assertIsNone(result.toggle)

    def test_single_duplicate_misaligned_and_dimmed_are_rejected(self):
        cases = {
            "single": self.scene((7,)),
            "duplicate": self.scene((7, 7)),
            "different_columns": self.scene((7, 9), xs=(20, 260)),
            "same_row": self.scene((7, 9), xs=(20, 230), ys=(200, 200)),
            "dimmed": (self.scene((7, 9)) * 0.35).astype(np.uint8),
        }
        for name, frame in cases.items():
            with self.subTest(name=name):
                self.assertIsNone(_unknown_or_selector(frame, _load_templates()).overlay)


if __name__ == "__main__":
    unittest.main()
