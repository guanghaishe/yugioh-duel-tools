"""Key pickup template regression using the supplied failure screenshot."""

import unittest
from pathlib import Path

try:
    import cv2
    import numpy as np
    from PIL import Image
except ImportError:
    cv2 = None


PROJECT_ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_DIR = PROJECT_ROOT / "img/guojifu/duel/exclamation mark logos"
FIXTURE = PROJECT_ROOT / "tests/fixtures/key_exclamation_2026_10_26.png"


@unittest.skipIf(cv2 is None, "Run vision tests with the project's .venv Python")
class KeyTemplateVisionTest(unittest.TestCase):
    def test_template_directory_finds_reported_key_at_existing_threshold(self):
        with Image.open(FIXTURE) as frame:
            # ClickUtils uses PyScreeze's default grayscale OpenCV matching.
            scene = cv2.cvtColor(np.array(frame.convert("RGB")), cv2.COLOR_RGB2GRAY)
            matches = []
            # PasserDuelV2 loads every file in this directory at initialization.
            for path in TEMPLATE_DIR.iterdir():
                with Image.open(path) as template:
                    target = cv2.cvtColor(
                        np.array(template.convert("RGB")), cv2.COLOR_RGB2GRAY
                    )
                _, score, _, (x, y) = cv2.minMaxLoc(
                    cv2.matchTemplate(scene, target, cv2.TM_CCOEFF_NORMED)
                )
                if score > 0.9:
                    height, width = target.shape
                    matches.append((path.name, (x + width // 2, y + height // 2)))

        self.assertIn(("23.png", (401, 689)), matches)
        for name, center in matches:
            with self.subTest(template=name):
                self.assertTrue(365 <= center[0] <= 445)
                self.assertTrue(650 <= center[1] <= 735)

    def test_other_event_icons_and_red_task_exclamation_do_not_match(self):
        with Image.open(FIXTURE) as image:
            frame = np.array(image.convert("RGB"))
        # Keep the neighboring gold event icons and the red task badge intact.
        frame[640:742, 355:451] = 0
        with Image.open(TEMPLATE_DIR / "23.png") as image:
            template = np.array(image.convert("RGB"))

        for grayscale in (True, False):
            with self.subTest(grayscale=grayscale):
                scene, target = frame, template
                if grayscale:
                    scene = cv2.cvtColor(scene, cv2.COLOR_RGB2GRAY)
                    target = cv2.cvtColor(target, cv2.COLOR_RGB2GRAY)
                score = cv2.minMaxLoc(
                    cv2.matchTemplate(scene, target, cv2.TM_CCOEFF_NORMED)
                )[1]
                self.assertLess(score, 0.9)


if __name__ == "__main__":
    unittest.main()
