"""Read Duelist Road lap and area labels from the game window."""

import base64
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import re
import subprocess
from typing import NamedTuple

import cv2
import numpy as np

from util.MapPageDetector import ScreenPoint


TEMPLATE_DIR = Path(__file__).resolve().parents[1] / "img/guojifu/event/duelist road logos"
# Scale inferred by RoadFrame from the title in the menu reference capture.
REFERENCE_TITLE_SCALE = 78 / 137
MIN_MATCH = 0.87
MIN_BADGE_MATCH = 0.70
# Paired with the aligned area text, so the edge alone never authorizes input.
MIN_MENU_EDGE_MATCH = 0.83
AREA_DIGIT_LEFT = 25
# Areas are listed in descending order, with unlocked cards 114 px apart
# in the reference screenshot.
MENU_ROW_HEIGHT = 114
SCALE_OFFSETS = (0, -1, 1, -2, 2, -3, 3, -4, 4, -5, 5)
STORY_PANEL_NATIVE_WIDTH = 574


class AreaPage(NamedTuple):
    switch: ScreenPoint
    badge: np.ndarray
    lap_label: np.ndarray
    scale: float


@dataclass(frozen=True)
class AreaMenu:
    back: ScreenPoint | None
    next_area: ScreenPoint | None = None
    next_badge: np.ndarray | None = None
    scroll_at: ScreenPoint | None = None
    unavailable: bool = False
    top_badge: ScreenPoint | None = None
    current_area: ScreenPoint | None = None


@lru_cache
def _template(name):
    return cv2.imdecode(
        np.frombuffer((TEMPLATE_DIR / f"{name}.png").read_bytes(), dtype=np.uint8),
        cv2.IMREAD_GRAYSCALE,
    )


def _match(image, template, *, minimum=MIN_MATCH):
    if any(size < limit for size, limit in zip(image.shape, template.shape)):
        return None
    _, score, _, point = cv2.minMaxLoc(
        cv2.matchTemplate(image, template, cv2.TM_CCOEFF_NORMED)
    )
    return point if score >= minimum else None


def _crop(image, x, y, width, height):
    if x < 0 or y < 0 or x + width > image.shape[1] or y + height > image.shape[0]:
        return image[0:0, 0:0]
    return image[y:y + height, x:x + width]


def _normalized(gray, scale):
    return cv2.resize(
        gray, None,
        fx=1 / scale, fy=1 / scale, interpolation=cv2.INTER_AREA,
    )


def _screen_point(origin, scale, x, y):
    return ScreenPoint(origin[0] + round(x * scale), origin[1] + round(y * scale))


def _nearby_scales(scale):
    return (scale * (1 + offset / 200) for offset in SCALE_OFFSETS)


def detect_area_page(frame, scale=None):
    estimated = frame.scale / REFERENCE_TITLE_SCALE
    scales = _nearby_scales(scale) if scale else (estimated, estimated * 1.02, estimated * 0.98)
    button = _template("area_switch")
    for candidate in scales:
        gray = _normalized(frame.gray, candidate)
        point = _match(gray[:gray.shape[0] // 2], button)
        if point is None:
            continue
        x, y = point
        if _crop(gray, x, y, button.shape[1], button.shape[0]).max() < 200:
            continue  # Dimmed behind an overlay.
        badge = _crop(gray, x + 25, y - 22, 38, 13)
        lap_label = _crop(gray, x + 18, y - 25, 114, 18)
        if badge.size and lap_label.size:
            return AreaPage(_screen_point(frame.origin, candidate, x + 44, y + 13),
                            badge, lap_label, candidate)
    return None


def detect_area_menu(frame, area):
    # Resampling at the HUD's approximate scale can blur the small badge edge.
    fallback = None
    for scale in _nearby_scales(area.scale):
        menu = _observe_area_menu(frame, area, scale)
        if menu is None:
            continue
        if menu.next_area is not None:
            return menu
        if (fallback is None or menu.unavailable
                or (menu.top_badge is not None and not fallback.unavailable)
                or (menu.current_area is not None and fallback.current_area is None)):
            fallback = menu
    return fallback


def find_area_menu_back(frame):
    """Find Back on the area list without requiring the previous area's badge."""
    estimated = frame.scale / REFERENCE_TITLE_SCALE
    for scale in dict.fromkeys((estimated, 1.0, 1.25, 1.5, 1.75, 2.0, .75)):
        gray = _normalized(frame.gray, scale)
        layout = _find_menu_layout(gray, frame.origin, scale)
        if layout is not None and layout[2] is not None:
            return layout[2]
    return None


def _find_menu_layout(gray, origin, scale):
    top = gray[:gray.shape[0] // 2]
    header_image = _template("area_menu_header")
    header = _match(top, header_image)
    if header is not None and _crop(
        gray, *header, header_image.shape[1], header_image.shape[0]
    ).max() < 200:
        header = None

    if header is not None:
        back = _match_menu_back(gray, origin, scale, header)
        if back is not None:
            return (*header, back)

    # Verify the list independently of Back when the window cuts off the footer.
    deadline = _match(top, _template("area_menu_deadline"))
    if deadline is None:
        return None
    expected_header = deadline[0] - 42, deadline[1] - 54
    if header is not None:
        if abs(header[0] - expected_header[0]) > 3 or abs(header[1] - expected_header[1]) > 3:
            return None
        back = _match_menu_back(gray, origin, scale, header, partial=True)
    else:
        # A vertically clipped capture may lose the logo but keep the footer.
        bottom = gray.shape[0] * 3 // 4
        lottery_image = _template("area_menu_lottery")
        footer = _match(gray[bottom:], lottery_image)
        if footer is None or abs(footer[0] - (deadline[0] - 148)) > 3:
            return None
        if _crop(gray, footer[0], bottom + footer[1],
                 lottery_image.shape[1], lottery_image.shape[0]).max() < 200:
            return None
        header = expected_header
        back = _match_menu_back(gray, origin, scale, header)
        if back is None:
            back = _match_menu_back(gray, origin, scale, header, partial=True)
    return (*header, back)


def _match_menu_back(gray, origin, scale, header, *, partial=False):
    # Back is in the portrait footer, which can be centered in a wide window.
    x, y = header
    back_image = _template("area_menu_back")
    left = max(0, x - 141)
    right = x - 117 + back_image.shape[1]
    if right <= left:
        return None
    if partial:
        top = max(0, y + 516)
        region = gray[top:y + 546, left:right]
        back = _match(region, back_image[:14], minimum=0.92)
    else:
        top = gray.shape[0] * 3 // 4
        back = _match(gray[top:, left:right], back_image)
    if back is None:
        return None
    offset_y = 7 if partial else 19
    return _screen_point(origin, scale, left + back[0] + 27, top + back[1] + offset_y)


def _observe_area_menu(frame, area, scale):
    gray = _normalized(frame.gray, scale)
    origin = frame.origin
    layout = _find_menu_layout(gray, origin, scale)
    if layout is None:
        return None
    x, y, back = layout

    # Search only the strip containing unlocked area labels. Digits are part
    # of the current label match, so a different area's row cannot stand in.
    list_left, list_top = x - 56, y + 67
    labels = _crop(gray, list_left, list_top, 95, 366)
    current = _match(labels, area.badge, minimum=MIN_BADGE_MATCH)
    scroll_at = _screen_point(origin, scale, x + 96, y + 260)
    if current is None:
        return AreaMenu(back, scroll_at=scroll_at)
    current_badge = _crop(labels, *current, 38, 13)
    if not same_area(area, current_badge):
        return AreaMenu(back, scroll_at=scroll_at)
    current_area = _screen_point(origin, scale, x + 96, list_top + current[1] + 46)
    if current[1] < MENU_ROW_HEIGHT:
        top_badge = None
        if current[1] <= 12:
            top_badge = _screen_point(origin, scale, list_left + current[0], list_top + current[1])
        return AreaMenu(back, scroll_at=scroll_at, top_badge=top_badge, current_area=current_area)

    expected_y = list_top + current[1] - MENU_ROW_HEIGHT
    # Some of the next card can be visible while the header still clips its badge.
    scroll_if_clipped = scroll_at if expected_y < list_top + area.badge.shape[0] else None
    edge_x, edge_y = x - 69, expected_y - 10
    edge = _match(
        _crop(gray, edge_x, edge_y, 39, 29),
        _template("area_menu_badge_edge"), minimum=MIN_MENU_EDGE_MATCH,
    )
    if edge is None:
        lock = _match(
            _crop(gray, x + 60, expected_y + 7, 74, 65),
            _template("area_menu_locked"),
        )
        return AreaMenu(
            back, scroll_at=scroll_if_clipped if lock is None else None,
            unavailable=lock is not None, current_area=current_area,
        )
    edge_x += edge[0]
    edge_y += edge[1]
    label = _crop(gray, edge_x + 23, edge_y, 33, 18)
    if not any(
        _match(label, _template(name), minimum=MIN_BADGE_MATCH) is not None
        for name in ("area_menu_label_prefix", "area_menu_label_prefix_compact")
    ):
        return AreaMenu(back, scroll_at=scroll_if_clipped, current_area=current_area)
    next_badge = _crop(gray, edge_x + 27, edge_y + 2, 38, 13)
    if not next_badge.size:
        return AreaMenu(back, scroll_at=scroll_if_clipped, current_area=current_area)
    next_area = _screen_point(origin, scale, edge_x + 158, edge_y + 49)
    return AreaMenu(back, next_area, next_badge, current_area=current_area)


def same_area(page, badge):
    # A few pixels of alignment can differ between a menu card and the HUD.
    padded = cv2.copyMakeBorder(page.badge, 2, 2, 3, 3, cv2.BORDER_REPLICATE)
    return (
        _match(padded, badge, minimum=MIN_BADGE_MATCH) is not None
        and _match(
            padded[:, AREA_DIGIT_LEFT:], badge[:, AREA_DIGIT_LEFT:], minimum=MIN_BADGE_MATCH
        ) is not None
    )


def find_area_intro(frame):
    # The panel is translucent. Its cyan outline and yellow episode subtitle
    # stay visible over different scenery.
    height = frame.color.shape[0]
    top = height // 4
    hsv = cv2.cvtColor(frame.color[top:height * 3 // 4], cv2.COLOR_BGR2HSV)
    cyan = cv2.inRange(hsv, (78, 57, 158), (110, 255, 255))
    outline = cv2.morphologyEx(cyan, cv2.MORPH_CLOSE, np.ones((3, 3), dtype=np.uint8))
    contours, _ = cv2.findContours(outline, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    for contour in contours:
        x, y, width, depth = cv2.boundingRect(contour)
        if not (.43 * height <= width <= .62 * height and 2.21 <= width / depth <= 2.45):
            continue
        if cv2.contourArea(contour) < .90 * width * depth:
            continue
        subtitle = hsv[
            y + round(.49 * depth):y + round(.67 * depth),
            x + round(.35 * width):x + round(.65 * width),
        ]
        yellow = cv2.inRange(subtitle, (18, 135, 170), (39, 255, 255))
        left, _, text_width, text_height = cv2.boundingRect(yellow)
        if not (.06 * width <= text_width <= .16 * width
                and .05 * depth <= text_height <= .13 * depth
                and abs(left + text_width / 2 - subtitle.shape[1] / 2) <= .03 * width):
            continue
        frame.scale = width / STORY_PANEL_NATIVE_WIDTH
        return _screen_point(frame.origin, 1, x + width / 2, top + y + depth / 2)
    return None


# Windows ships the OCR engine separately from its language packages. The
# target system already provides Simplified Chinese OCR. Pass only a cropped
# PNG over stdin and return UTF-8 text as ASCII-safe base64.
_OCR_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Storage.Streams.InMemoryRandomAccessStream, Windows.Storage.Streams, ContentType=WindowsRuntime]
$null = [Windows.Storage.Streams.DataWriter, Windows.Storage.Streams, ContentType=WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics.Imaging, ContentType=WindowsRuntime]
$null = [Windows.Graphics.Imaging.SoftwareBitmap, Windows.Graphics.Imaging, ContentType=WindowsRuntime]
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime]
$null = [Windows.Media.Ocr.OcrResult, Windows.Foundation, ContentType=WindowsRuntime]
$null = [Windows.Globalization.Language, Windows.Globalization, ContentType=WindowsRuntime]
$asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() |
    Where-Object { $_.Name -eq 'AsTask' -and $_.IsGenericMethodDefinition -and
        $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' } |
    Select-Object -First 1
function Await-Result($operation, [Type]$type) {
    $task = $asTask.MakeGenericMethod($type).Invoke($null, @($operation))
    return $task.GetAwaiter().GetResult()
}
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage([Windows.Globalization.Language]::new('zh-Hans-CN'))
while ($null -ne ($line = [Console]::ReadLine())) {
    $stream = [Windows.Storage.Streams.InMemoryRandomAccessStream]::new()
    $writer = [Windows.Storage.Streams.DataWriter]::new($stream)
    $writer.WriteBytes([Convert]::FromBase64String($line))
    $null = Await-Result ($writer.StoreAsync()) ([uint32])
    $null = $writer.DetachStream()
    $writer.Dispose()
    $stream.Seek(0)
    $decoder = Await-Result ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
    $bitmap = Await-Result ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
    $result = Await-Result ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
    [Console]::WriteLine([Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($result.Text)))
    $bitmap.Dispose()
    $stream.Dispose()
}
"""
_ENCODED_OCR_SCRIPT = base64.b64encode(_OCR_SCRIPT.encode("utf-16-le")).decode("ascii")


def read_current_lap(area):
    label = area.lap_label
    variants = ((label, 0), (np.where(label >= 135, 0, 255).astype(np.uint8), 255))
    images = []
    for pixels, border in variants:
        padded = cv2.copyMakeBorder(pixels, 4, 4, 4, 4, cv2.BORDER_CONSTANT, value=border)
        enlarged = cv2.resize(padded, None, fx=4, fy=4, interpolation=cv2.INTER_LANCZOS4)
        _, png = cv2.imencode(".png", enlarged)
        images.append(base64.b64encode(png.tobytes()))
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand", _ENCODED_OCR_SCRIPT],
        input=b"\n".join(images) + b"\n", capture_output=True, timeout=5, check=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    counts = {
        int(match[1])
        for line in result.stdout.splitlines()
        if (match := re.search(r"第\s*([1-9][0-9]*)\s*[圈围]",
                               base64.b64decode(line).decode("utf-8")))
    }
    return counts.pop() if len(counts) == 1 else None
