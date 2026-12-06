from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

from constant import CommonConstants, DuelistRoadConstants
from constant.DuelConstants import duel_logo_dir
from util import MapPageDetector
from util.MapPageDetector import ScreenPoint


MATCH_CONFIDENCE = 0.90
# Stable Start lettering within the original 192x125 button template.
START_TEXT = (12, 55, 166, 110)


@lru_cache(maxsize=None)
def _template(path):
    image = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
    if image is None:
        raise ValueError(f"无法读取决斗者之路识图模板：{path}")
    if path == DuelistRoadConstants.roulette_start_img:
        left, top, right, bottom = START_TEXT
        return image[top:bottom, left:right]
    return image


@lru_cache(maxsize=None)
def _template_paths(directory):
    return tuple(str(path) for path in sorted(Path(directory).glob('*.png')))


def _best_match(frame, template, scales):
    best_score, best_match = -1.0, None
    height, width = template.shape
    sizes = dict.fromkeys((round(width * scale), round(height * scale)) for scale in scales)
    for w, h in sizes:
        if not (0 < w <= frame.shape[1] and 0 < h <= frame.shape[0]):
            continue
        model = template if (w, h) == (width, height) else cv2.resize(
            template, (w, h), interpolation=cv2.INTER_AREA if w < width else cv2.INTER_LINEAR
        )
        _, score, _, (x, y) = cv2.minMaxLoc(cv2.matchTemplate(frame, model, cv2.TM_CCOEFF_NORMED))
        if score > best_score:
            best_score, best_match = score, (x, y, w, h)
    return best_match if best_score >= MATCH_CONFIDENCE else None


class RoadFrame:
    """One game-window screenshot and the scale inferred from the activity title."""

    def __init__(self, frame, origin=(0, 0), scale=1.0):
        self.color = frame
        self.gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        self.origin = origin
        self.scale = scale

    def find_network_retry(self):
        height, width = self.color.shape[:2]
        left, right = round(width * .15), round(width * .85)
        top, bottom = round(height * .2), round(height * .8)
        scales = (self.scale, height / 1120, 1.0, .6, .75, 1.25, 1.5, 2.0)
        overlay = MapPageDetector.detect_network_retry(
            self.color[top:bottom, left:right],
            (self.origin[0] + left, self.origin[1] + top), scales=scales,
        )
        return overlay.overlay_action if overlay is not None else None

    def find_activity(self):
        height, width = self.gray.shape
        # Wide game windows can letterbox the portrait at the left edge.
        header = self.gray[:round(height * .22), :]
        title = _template(DuelistRoadConstants.activity_title_img)
        title_width = title.shape[1]
        # Measure the title itself. Window height is only a hint for trying nearby sizes first.
        guess = round(title_width * height / 1080)
        candidates = (self.scale, *(size / title_width for size in range(guess - 7, guess + 4)))
        match = _best_match(header, title, candidates)
        if match is None:
            scales = (size / title_width for size in range(55, 275))
            match = _best_match(header, title, scales)
        if match is None:
            return False
        self.scale = match[2] / title_width
        return True

    def find_start(self):
        # The wheel sits in the lower-right portion of the portrait.
        height, width = self.gray.shape
        top = round(height * .52)
        left, right = width // 2 - height // 5, width // 2 + height // 2
        left, right = max(0, left), min(width, right)
        # The title is narrower than Start. Refine its estimate by a few pixels
        # so rounding the title's width does not also round the Start text up.
        scales = (1.0, *(self.scale * (1 + step / 200) for step in range(-4, 5)))
        point = self._find(DuelistRoadConstants.roulette_start_img, (left, top, right, height), scales)
        if point is None:
            return None
        # Translate the text center to the original button template's center.
        return ScreenPoint(point.x + round(7 * self.scale), point.y - round(20 * self.scale))

    def has_insufficient_keys(self):
        height = self.gray.shape[0]
        top = round(height * .52)
        # The reference window is 1124 px high. Try its height-derived scale
        # as well as the title scale because the title can be clipped off-screen.
        scales = tuple(
            scale * (1 + offset / 100)
            for scale in (height / 1124, self.scale)
            for offset in (0, -2, 2, -4, 4)
        )
        match = _best_match(
            self.gray[top:], _template(DuelistRoadConstants.roulette_disabled_img), scales
        )
        if match is None:
            return False

        # The red key count is just below the gray Start lettering. Its value
        # and digit count can vary, so only check the color in that location.
        x, y, w, h = match
        text_bottom = top + y + h
        count_top = text_bottom + round(.03 * w)
        count_bottom = text_bottom + round(.27 * w)
        if count_bottom > height:
            return False
        count = self.color[count_top:count_bottom, x + round(.10 * w):x + round(.90 * w)]
        blue, green, red = np.moveaxis(count.astype(np.int16), -1, 0)
        red_digits = (red >= 150) & (red - green >= 60) & (red - blue >= 45)
        return bool(red_digits.mean() >= .012)

    def find_area_complete(self):
        # This banner can appear after Roulette Start has already been seen.
        # Its source image is from a 1124 px high game-window capture.
        height, width = self.gray.shape
        region = self.gray[round(height * .22):round(height * .65), :round(width * .75)]
        scale = height / 1124
        match = _best_match(
            region, _template(DuelistRoadConstants.area_complete_img),
            (scale * .98, scale, scale * 1.02, .6, .75, 1.0, 1.25, 1.5),
        )
        if match is None:
            return None
        x, y, w, h = match
        return ScreenPoint(
            self.origin[0] + x + w // 2,
            self.origin[1] + round(height * .22) + y + h // 2,
        )

    def find_duel(self, *, auto_only=False):
        paths = _template_paths(duel_logo_dir)
        if auto_only:
            paths = (path for path in paths if Path(path).name.startswith('auto duel '))
        return self.find(*paths)

    def find_hao(self):
        return self.find(*_template_paths(CommonConstants.hao_logo_dir))

    def find_dialogue_control(self, path):
        height, width = self.gray.shape
        # On direct entry into a dialogue there may be no activity title to measure.
        estimated = height / 1120
        scales = (self.scale, self.scale * .98, self.scale * 1.02, 1.0,
                  estimated * .98, estimated, estimated * 1.02)
        return self._find(path, (0, round(height * .60), width, height), scales)

    def find(self, *paths):
        for path in paths:
            point = self._find(path)
            if point is not None:
                return point
        return None

    def _find(self, path, bounds=None, scales=None):
        height, width = self.gray.shape
        if bounds is None:
            half = round(height * .55)
            bounds = (max(0, width // 2 - half), 0, min(width, width // 2 + half), height)
        left, top, right, bottom = bounds
        template = _template(path)
        if scales is None:
            scales = (self.scale, self.scale * .98, self.scale * 1.02, 1.0)
        match = _best_match(self.gray[top:bottom, left:right], template, scales)
        if match is None:
            return None
        x, y, w, h = match
        return ScreenPoint(
            self.origin[0] + left + x + w // 2,
            self.origin[1] + top + y + h // 2,
        )
