"""Screenshot recognition for the Chinese Duel Links gift box."""
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np


@lru_cache(None)
def template(name):
    path = Path(__file__).resolve().parents[1] / "img/guojifu/common/gift_box" / (name + ".png")
    return cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_COLOR)


def match(image, needle):
    if any(a < b for a, b in zip(image.shape[:2], needle.shape[:2])):
        return 0, (0, 0)
    _, score, _, point = cv2.minMaxLoc(cv2.matchTemplate(image, needle, cv2.TM_CCOEFF_NORMED))
    return score, point


def locate(frame, name, top, bottom):
    height = frame.shape[0]
    y = int(height * top)
    region = frame[y:int(height * bottom)]
    base = (height - 36) / 613
    best = None
    for scale in dict.fromkeys((1.0, base, base * .97, base * 1.03, height / 649)):
        needle = cv2.resize(template(name), None, fx=scale, fy=scale)
        score, (x, dy) = match(region, needle)
        if best is None or score > best[0]:
            best = score, (x, y + dy), scale
    return best


def claim_dialog(frame):
    """Find the OK belonging to a receipt or the specific capacity warning."""
    for name, left_offset, right_offset, depth in (
        ("over_limit", -87, 68, 90),
        ("receipt", -105, 205, None),
    ):
        score, (x, y), scale = locate(frame, name, .07, .75)
        if score <= .84:
            continue
        left = max(0, x + round(left_offset * scale))
        top = y + round(20 * scale)
        bottom = frame.shape[0] if depth is None else y + round(depth * scale)
        region = frame[top:bottom, left:x + round(right_offset * scale)]
        button = cv2.resize(template("ok"), None, fx=scale, fy=scale)
        score, (bx, by) = match(region, button)
        if score > .85:
            return name, (left + bx + button.shape[1] // 2,
                          top + by + button.shape[0] // 2)
    return None


def read_counter(region):
    """Match both numbers in the centered page label against the game's glyphs."""
    gray = cv2.cvtColor(region, cv2.COLOR_BGR2GRAY).astype(float)
    ink = np.flatnonzero(gray.min(axis=0) < 140)
    if not len(ink):
        return None

    atlas = cv2.cvtColor(template("page_digits"), cv2.COLOR_BGR2GRAY)
    digits = atlas[:, :70].reshape(11, 10, 7).transpose(1, 0, 2)
    windows = np.lib.stride_tricks.sliding_window_view(gray, (11, 7))
    errors = abs(windows[:, :, None] - digits).sum(axis=(-2, -1))
    digit_at = errors.argmin(axis=2)
    cost_at = errors.min(axis=2)
    ink_cost = np.maximum(210 - gray, 0)
    estimated_count = round((ink[-1] - ink[0] + 1 - 4) / 7)
    best_error, best = 57, None
    for count in range(max(2, estimated_count - 1), min(8, estimated_count + 1) + 1):
        width = 7 * count + 4
        center_left = (gray.shape[1] - width) // 2
        for left in range(max(0, center_left - 2), center_left + 4):
            for top in range(windows.shape[0]):
                patch = gray[top:top + 11, left:left + width]
                outside = ink_cost.sum() - ink_cost[top:top + 11, left:left + width].sum()
                for split in range(max(1, count - 4), count // 2 + 1):
                    slash = 7 * split
                    slash_cost = abs(patch[:, slash:slash + 4] - atlas[:, 70:]).sum()
                    positions = left + 7 * np.arange(count)
                    positions[split:] += 3
                    # The renderer rounds the position on either side of the slash independently.
                    for _ in range(3):
                        cost = cost_at[top, positions].sum() + slash_cost + 2 * outside
                        error = cost / (11 * width)
                        if error < best_error:
                            values = digit_at[top, positions]
                            text = "".join(map(str, values))
                            page, total = int(text[:split]), int(text[split:])
                            if values[0] and values[split] and page <= total:
                                best_error, best = error, (page, total)
                        positions[split:] += 1
    return best


class BoxView:
    """Normalize the panel against the observed title and back button."""
    def __init__(self, frame, origin, title, back):
        self.scale = (back[1] - title[1]) / 550
        self.dx = back[0] - 324*self.scale
        self.dy = back[1] - 605*self.scale
        self.origin = origin
        transform = np.float32([[self.scale, 0, self.dx + 320*self.scale],
                                [0, self.scale, self.dy + 29*self.scale]])
        self.panel = cv2.warpAffine(frame, transform, (462,613),
                                    flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP)

    @classmethod
    def detect(cls, frame, origin):
        score, back, _ = locate(frame, "back", .85, 1)
        if score < .80:
            return None
        score, title, _ = locate(frame, "title", 0, .19)
        if score < .78:
            return None
        view = cls(frame, origin, title, back)
        if view.crop(325,607,367,633).max() < 195:
            return None  # dimmed behind a dialog
        return view

    def crop(self, x, y, right, bottom):
        return self.panel[y-29:bottom-29, x-320:right-320]

    def point(self, x, y):
        return (round(self.origin[0]+self.dx+x*self.scale),
                round(self.origin[1]+self.dy+y*self.scale))

    def page(self):
        return read_counter(self.crop(515,568,587,583))

    def has_gems(self):
        return (match(self.crop(329,157,385,559), template("row_gem"))[0] > .83 or
                match(self.crop(709,157,770,559), template("gem_icon"))[0] > .86)

    def balance_image(self):
        hud = self.crop(620,52,701,77)
        score, (x,y) = match(hud, template("wallet_gem"))
        if score < .77:
            raise RuntimeError("无法确认礼盒顶部的钻石余额")
        amount = hud[max(0,y-1):y+20,x+15:x+51]
        if (amount.min(axis=2) > 155).sum() < 7:
            raise RuntimeError("钻石余额不可见")
        return amount

    def capped(self):
        def enlarge(image):
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            smooth = cv2.GaussianBlur(gray, (3, 3), .5)
            return cv2.resize(smooth, None, fx=4, fy=4, interpolation=cv2.INTER_CUBIC)

        # Subpixel alignment matters for these nine-pixel-high digits.
        amount = enlarge(self.balance_image())
        cap = enlarge(template("cap"))
        score, (x, y) = match(amount, cap)
        if score < .88:
            return False
        sample = amount[y:y+cap.shape[0], x:x+cap.shape[1]]
        return all(match(sample[:, left:left+27], cap[:, left:left+27])[0] >= .88
                   for left in (8, 36, 64, 92))

    def list_ink(self):
        gray = cv2.cvtColor(self.crop(330,159,526,558), cv2.COLOR_BGR2GRAY)
        return gray < 90

    def collect_enabled(self):
        return match(self.crop(501,119,604,154), template("collect"))[0] > .83 and self.blue(495,135)

    def blue(self, x, y):
        b, _, r = self.crop(x,y,x+9,y+5).mean(axis=(0,1))
        return b-r > 70
