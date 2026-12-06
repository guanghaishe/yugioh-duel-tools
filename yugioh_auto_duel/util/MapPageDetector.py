from util.TaskControl import sleep as task_sleep, checkpoint
from util.TimeFormat import format_elapsed
"""Identify the map mode from the stage bar and its adjacent HOME/WORLD badge."""

import time
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple


TEMPLATE_DIR = Path(__file__).resolve().parents[1] / "img/guojifu/common/map_mode"
STAGE_MIN_SCORE = 0.85
MODE_MIN_SCORE = 0.70
MODE_MIN_MARGIN = 0.15
STRONG_STAGE_SCORE = 0.95
FADED_MODE_MIN_SCORE = 0.66
FADED_MODE_MIN_MARGIN = 0.20
SELECTOR_MIN_SCORE = 0.82
SELECTOR_CANDIDATE_SCORE = 0.65
GIFT_MIN_SCORE = 0.90
GIFT_POPUP_DEPTHS = {
    "gift_received": None,
    "event_reward": 400,
    "gift_claim_failed": 400,
}
RETRY_MIN_SCORE = 0.90
DIALOGUE_MIN_SCORE = 0.90
DIALOGUE_ARROW_MIN_SCORE = 0.85


class ScreenPoint(NamedTuple):
    x: int
    y: int


@dataclass(frozen=True)
class MapPageObservation:
    mode: str | None = None
    stage_score: float = 0.0
    home_score: float = 0.0
    world_score: float = 0.0
    toggle: ScreenPoint | None = None
    overlay: str | None = None
    overlay_score: float = 0.0
    overlay_action: ScreenPoint | None = None
    world_menu: ScreenPoint | None = None

    @property
    def summary(self):
        if self.overlay == "network_retry":
            return f"网络重试弹窗 (按钮={self.overlay_score:.2f})"
        if self.overlay == "deck_review":
            return f"查看对手卡组弹窗 (标题={self.overlay_score:.2f})"
        if self.overlay == "dialogue":
            return f"未完成的人物对话 (对话={self.overlay_score:.2f})"
        if self.overlay == "duel_prompt":
            return f"未完成的自动决斗选项 (按钮={self.overlay_score:.2f})"
        if self.overlay == "world_selector":
            return f"世界选择菜单 (菜单={self.overlay_score:.2f})"
        if self.overlay == "gift_received":
            return f"物品领取弹窗 (标题={self.overlay_score:.2f})"
        return (
            f"{self.mode.upper() if self.mode else '未知'} "
            f"(关卡={self.stage_score:.3f}, HOME={self.home_score:.3f}, "
            f"WORLD={self.world_score:.3f})"
        )


@lru_cache(maxsize=1)
def _load_templates():
    import cv2
    import numpy as np

    paths = {name: TEMPLATE_DIR / f"{name}.png" for name in ("stage", "home", "world")}
    paths.update({name: TEMPLATE_DIR / f"{name}.png" for name in ("home_native", "world_native")})
    paths["stage_native"] = TEMPLATE_DIR.parent / "guanqia.png"
    paths["world_legacy"] = TEMPLATE_DIR.parent / "world.png"
    world_logos = TEMPLATE_DIR.parent.parent / "duel/world logos"
    paths.update({f"selector_{world_id:02}": world_logos / f"{world_id:02}.png"
                  for world_id in range(1, 10)})
    paths["selector_first_native"] = TEMPLATE_DIR / "selector_first_native.png"
    paths["selector_second_native"] = TEMPLATE_DIR / "selector_second_native.png"
    paths["selector_second_selected_native"] = TEMPLATE_DIR / "selector_second_selected_native.png"
    paths.update({f"selector_world_{i:02}_native": TEMPLATE_DIR / f"selector_world_{i:02}_native.png"
                  for i in range(1, 10)})
    paths.update({f"selector_world_{i:02}_compact": TEMPLATE_DIR / f"selector_world_{i:02}_compact.png"
                  for i in range(1, 10)})
    paths.update({f"selector_world_{i:02}_gx_compact": TEMPLATE_DIR / f"selector_world_{i:02}_gx_compact.png"
                  for i in (1, 3)})
    for name in ("selector_world_03_unselected_native", "selector_world_02_selected_native",
                 "selector_world_01_selected_native"):
        paths[name] = TEMPLATE_DIR / f"{name}.png"
    paths.update({name: TEMPLATE_DIR / f"{name}.png" for name in GIFT_POPUP_DEPTHS})
    paths["gift_good"] = TEMPLATE_DIR / "gift_good.png"
    paths["deck_review"] = TEMPLATE_DIR / "deck_review.png"
    paths["deck_review_cancel"] = TEMPLATE_DIR / "deck_review_cancel.png"
    paths["dialogue_header"] = TEMPLATE_DIR.parent / "dialogMark.png"
    paths["dialogue_next"] = TEMPLATE_DIR / "dialogue_next.png"
    duel_logos = TEMPLATE_DIR.parent.parent / "duel/duel logos"
    paths.update({f"auto_duel_{i}": duel_logos / f"auto duel {i:02}.png" for i in range(1, 6)})
    templates = {name: cv2.imdecode(np.frombuffer(path.read_bytes(), dtype=np.uint8), cv2.IMREAD_COLOR)
                 for name, path in paths.items()}
    if any(template is None for template in templates.values()):
        raise ValueError("地图状态模板无法读取")
    return templates


@lru_cache(maxsize=1)
def _load_network_retry_template():
    import cv2
    import numpy as np

    path = TEMPLATE_DIR / "network_retry.png"
    image = cv2.imdecode(np.frombuffer(path.read_bytes(), dtype=np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError(f"无法读取网络重试模板：{path}")
    return image


def detect_network_retry(frame, origin=(0, 0), scales=None):
    """Match the full blue Retry control, never the adjacent red Restart."""
    import cv2

    template = _load_network_retry_template()
    best_score, best_action = 0.0, None
    if scales is None:
        scales = (1.0, frame.shape[0] / 1120, 0.6, 0.75, 1.25, 1.5, 2.0)
    for scale in dict.fromkeys(scales):
        if not 0.35 <= scale <= 2.5:
            continue
        button = cv2.resize(template, None, fx=scale, fy=scale)
        if frame.shape[0] < button.shape[0] or frame.shape[1] < button.shape[1]:
            continue
        _, score, _, (x, y) = cv2.minMaxLoc(
            cv2.matchTemplate(frame, button, cv2.TM_CCOEFF_NORMED)
        )
        if score > best_score:
            best_score = float(score)
            best_action = ScreenPoint(
                round(x + button.shape[1] / 2 + origin[0]),
                round(y + button.shape[0] / 2 + origin[1]),
            )
    if best_score >= RETRY_MIN_SCORE:
        return MapPageObservation(
            overlay="network_retry", overlay_score=best_score, overlay_action=best_action,
        )
    return None


def _detect_deck_review(frame, templates, origin):
    """Identify the specific question and only its aligned full Cancel button."""
    import cv2

    upper = round(frame.shape[0] * 0.20)
    title_region = frame[upper:round(frame.shape[0] * 0.72), :round(frame.shape[1] * 0.65)]
    pending = None
    for scale in dict.fromkeys((1.0, frame.shape[0] / 1103, 0.6, 0.75, 1.25, 1.5, 2.0)):
        if not 0.35 <= scale <= 2.5:
            continue
        title, cancel = [cv2.resize(templates[name], None, fx=scale, fy=scale)
                         for name in ("deck_review", "deck_review_cancel")]
        if title_region.shape[0] < title.shape[0] or title_region.shape[1] < title.shape[1]:
            continue
        _, score, _, (x, y) = cv2.minMaxLoc(
            cv2.matchTemplate(title_region, title, cv2.TM_CCOEFF_NORMED)
        )
        if score < DIALOGUE_MIN_SCORE:
            continue
        y += upper
        pending = MapPageObservation(overlay="deck_review", overlay_score=float(score))
        if frame[y:y + title.shape[0], x:x + title.shape[1]].max() < 200:
            return pending
        # The measured popup has Cancel below and to the left of the question.
        left, right = max(0, x - round(160 * scale)), min(frame.shape[1], x + round(135 * scale))
        top, bottom = y + title.shape[0], min(frame.shape[0], y + round(140 * scale))
        region = frame[top:bottom, left:right]
        if region.shape[0] < cancel.shape[0] or region.shape[1] < cancel.shape[1]:
            continue
        _, button_score, _, (bx, by) = cv2.minMaxLoc(
            cv2.matchTemplate(region, cancel, cv2.TM_CCOEFF_NORMED)
        )
        patch = region[by:by + cancel.shape[0], bx:bx + cancel.shape[1]]
        if button_score >= DIALOGUE_MIN_SCORE and patch.max() >= 200:
            return MapPageObservation(
                overlay="deck_review", overlay_score=min(float(score), float(button_score)),
                overlay_action=ScreenPoint(round(left + bx + cancel.shape[1] / 2 + origin[0]),
                                           round(top + by + cancel.shape[0] / 2 + origin[1])),
            )
    return pending


def _detect_interrupted_duel(frame, templates, origin):
    """Pair the dialogue header with its Next arrow; scope auto options below it."""
    import cv2

    height, width = frame.shape[:2]
    top = round(height * 0.70)
    region = frame[top:, :round(width * 0.75)]
    scales = dict.fromkeys((1.0, height / 1130, 0.6, 0.75, 1.25, 1.5, 2.0))

    def match(area, template):
        if area.shape[0] < template.shape[0] or area.shape[1] < template.shape[1]:
            return 0.0, (0, 0)
        _, score, _, location = cv2.minMaxLoc(cv2.matchTemplate(area, template, cv2.TM_CCOEFF_NORMED))
        return float(score), location

    pending_dialogue = None
    for scale in scales:
        if not 0.35 <= scale <= 2.5:
            continue
        header, arrow = [cv2.resize(templates[name], None, fx=scale, fy=scale)
                         for name in ("dialogue_header", "dialogue_next")]
        score, (x, y) = match(region, header)
        if score < DIALOGUE_MIN_SCORE:
            continue
        y += top
        # The arrow belongs to the white panel below and to the right of the
        # observed name bar. Neither an unrelated triangle nor the bar alone
        # authorizes input.
        left, right = x, min(width, x + round(400 * scale))
        upper, lower = y + header.shape[0], min(height, y + round(320 * scale))
        arrow_score, (ax, ay) = match(frame[upper:lower, left:right], arrow)
        pending_dialogue = MapPageObservation(overlay="dialogue", overlay_score=score)
        patch = frame[upper + ay:upper + ay + arrow.shape[0], left + ax:left + ax + arrow.shape[1]]
        if arrow_score >= DIALOGUE_ARROW_MIN_SCORE and patch.max() >= 200:
            pending_dialogue = MapPageObservation(
                overlay="dialogue", overlay_score=min(score, arrow_score),
                overlay_action=ScreenPoint(round(left + ax + arrow.shape[1] / 2 + origin[0]),
                                           round(upper + ay + arrow.shape[0] / 2 + origin[1])),
            )
            break

    # Ordinary '决斗' also matches reward headings. Only explicit automatic
    # duel options in the game's lower button band may resume an old duel.
    top = round(height * 0.75)
    region = frame[top:]
    for scale in scales:
        if not 0.35 <= scale <= 2.5:
            continue
        for i in range(1, 6):
            button = cv2.resize(templates[f"auto_duel_{i}"], None, fx=scale, fy=scale)
            score, (x, y) = match(region, button)
            patch = region[y:y + button.shape[0], x:x + button.shape[1]]
            if score >= DIALOGUE_MIN_SCORE and patch.max() >= 180:
                return MapPageObservation(
                    overlay="duel_prompt", overlay_score=score,
                    overlay_action=ScreenPoint(round(x + button.shape[1] / 2 + origin[0]),
                                               round(top + y + button.shape[0] / 2 + origin[1])),
                )
    return pending_dialogue


def _detect_gift_popup(frame, templates, ui_scale, origin, header_name):
    """Require the gift title and its own full OK button at a common scale."""
    import cv2

    header, good = [
        cv2.resize(templates[name], None, fx=ui_scale, fy=ui_scale)
        for name in (header_name, "gift_good")
    ]
    height, width = frame.shape[:2]
    upper = round(height * 0.20)
    region = frame[upper:round(height * 0.72), :round(width * 0.65)]
    if region.shape[0] < header.shape[0] or region.shape[1] < header.shape[1]:
        return None
    _, score, _, (x, y) = cv2.minMaxLoc(
        cv2.matchTemplate(region, header, cv2.TM_CCOEFF_NORMED)
    )
    if score < GIFT_MIN_SCORE:
        return None
    y += upper
    # Search only below this title, inside its horizontal span. Background
    # labels or a good/OK button in a different dialog cannot authorize a click.
    top = y + header.shape[0]
    # Long reward messages place OK further below the title than key gifts.
    depth = GIFT_POPUP_DEPTHS[header_name]
    bottom = min(height, y + (header.shape[0] * 4 if depth is None else round(depth * ui_scale)))
    left = max(0, x - round(header.shape[1] * 0.10))
    right = min(width, x + round(header.shape[1] * 1.10))
    buttons = frame[top:bottom, left:right]
    action = None
    if buttons.shape[0] >= good.shape[0] and buttons.shape[1] >= good.shape[1]:
        _, good_score, _, (gx, gy) = cv2.minMaxLoc(
            cv2.matchTemplate(buttons, good, cv2.TM_CCOEFF_NORMED)
        )
        patch = buttons[gy:gy + good.shape[0], gx:gx + good.shape[1]]
        if good_score >= GIFT_MIN_SCORE and patch.max() >= 180:
            action = ScreenPoint(
                round(left + gx + good.shape[1] / 2 + origin[0]),
                round(top + gy + good.shape[0] / 2 + origin[1]),
            )
    return MapPageObservation(
        overlay="gift_received", overlay_score=float(score), overlay_action=action,
    )


def _unknown_or_selector(frame, templates, stage_score=0.0, home_score=0.0, world_score=0.0,
                         scales=None):
    """Any two distinct, aligned world rows identify the foreground selector."""
    import cv2

    height = frame.shape[0]
    top = round(height * 0.18)
    region = frame[top:]
    gray_region = cv2.cvtColor(region, cv2.COLOR_BGR2GRAY)
    # Native crops include stable margins. Their visual logo center is eight
    # pixels right of the crop center; normalize to the small-logo anchors.
    models = [(world_id, f"selector_{world_id:02}", None, 1.) for world_id in range(1, 10)]
    models.extend(((1, "selector_first_native", 48, 1.),
                   (2, "selector_second_native", 48, 1.),
                   (2, "selector_second_selected_native", 48, 1.)))
    models.extend((i, f"selector_world_{i:02}_compact", None, .575) for i in range(1, 10))
    if scales is None:
        scales = dict.fromkeys((1.0, height / 1107, 0.6, .575, 0.75, 1.25, 1.5, 2.0))
    for scale in scales:
        checkpoint()
        if not 0.35 <= scale <= 2.5:
            continue
        candidates = []
        for world_id, name, anchor_x, reference_scale in models:
            ratio = scale/reference_scale
            template = cv2.resize(templates[name], None, fx=ratio, fy=ratio,
                                  interpolation=cv2.INTER_AREA if ratio < 1 else cv2.INTER_LINEAR)
            th, tw = template.shape[:2]
            if region.shape[0] < th or region.shape[1] < tw:
                continue
            gray_template = cv2.cvtColor(template, cv2.COLOR_BGR2GRAY)
            matches = cv2.matchTemplate(gray_region, gray_template, cv2.TM_CCOEFF_NORMED)
            # Keep separate rows even when the strongest occurrence is the
            # current-world badge below the menu, or a shared word in a logo.
            for _ in range(8):
                _, score, _, (x, y) = cv2.minMaxLoc(matches)
                if score < SELECTOR_CANDIDATE_SCORE:
                    break
                matches[max(0, y - th):y + th, max(0, x - tw):x + tw] = -1
                patch = region[y:y + th, x:x + tw]
                if patch.max() < 180:
                    continue
                score = cv2.matchTemplate(patch, template, cv2.TM_CCOEFF_NORMED).item()
                if score < SELECTOR_MIN_SCORE:
                    continue
                cx = x + (tw / 2 if anchor_x is None else anchor_x * scale)
                cy = y + top + th / 2
                for other_id, ox, oy, oh, other_score in candidates:
                    # Variants of the same ID are still one world. Require
                    # nonoverlapping rows, not two matches within one logo.
                    if (world_id != other_id and abs(cx - ox) <= 14 * scale
                            and abs(cy - oy) >= max(65 * scale, (th + oh) / 2)):
                        return MapPageObservation(
                            stage_score=stage_score, home_score=home_score, world_score=world_score,
                            overlay="world_selector", overlay_score=float(min(score, other_score)),
                        )
                candidates.append((world_id, cx, cy, th, float(score)))
    return MapPageObservation(stage_score=stage_score, home_score=home_score, world_score=world_score)


def detect_map_page(frame, origin=(0, 0)):
    """Match stage + adjacent mode at a common UI scale, independent of padding."""
    import cv2
    import numpy as np

    if frame is None or frame.ndim != 3 or frame.shape[2] != 3 or min(frame.shape[:2]) < 100:
        raise ValueError("游戏窗口图像无效")
    templates = _load_templates()
    retry = detect_network_retry(frame, origin)
    if retry is not None:
        return retry
    deck_review = _detect_deck_review(frame, templates, origin)
    if deck_review is not None:
        return deck_review

    def resized(template, scale):
        return cv2.resize(template, (max(1, round(template.shape[1] * scale)),
                                     max(1, round(template.shape[0] * scale))),
                          interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR)

    def match(region, template):
        if region.shape[0] < template.shape[0] or region.shape[1] < template.shape[1]:
            return 0.0, (0, 0)
        _, score, _, location = cv2.minMaxLoc(
            cv2.matchTemplate(region, template, cv2.TM_CCOEFF_NORMED)
        )
        return float(score), location

    stage_top, stage_bottom = round(frame.shape[0] * 0.80), round(frame.shape[0] * 0.93)
    stage_region = frame[stage_top:stage_bottom]
    best = (0.0, (0, 0), templates["stage_native"], 1.0)
    scale_step = 0.025
    # Native screenshot and remote-view screenshot have different DPI and
    # clipping. Derive scale from the HUD itself, not from total window height.
    for name, reference_scale, reference_height in (("stage_native", 1.0, 1144), ("stage", 0.6, 648)):
        for scale in dict.fromkeys((1.0, frame.shape[0] / reference_height)):
            template = resized(templates[name], scale)
            score, location = match(stage_region, template)
            if score > best[0]:
                best = score, location, template, scale * reference_scale
    if best[0] < 0.97:
        for scale in np.arange(0.45, 2.01, scale_step):
            template = resized(templates["stage_native"], float(scale))
            score, location = match(stage_region, template)
            if score > best[0]:
                best = score, location, template, float(scale)
    stage_score, (stage_x, stage_y), stage_template, ui_scale = best
    stage_y += stage_top
    # A gift overlay can obscure/dim the HUD. Its own title and button identify
    # it independently, including native and remote-view DPI variants.
    pending_gift = None
    for scale in dict.fromkeys((ui_scale, frame.shape[0] / 1136, 1.0, 0.6)):
        if not 0.35 <= scale <= 2.5:
            continue
        for header_name in GIFT_POPUP_DEPTHS:
            gift = _detect_gift_popup(frame, templates, scale, origin, header_name)
            if gift is not None:
                if gift.overlay_action is not None:
                    return gift
                if pending_gift is None or gift.overlay_score > pending_gift[0].overlay_score:
                    pending_gift = gift, header_name, scale
    if pending_gift is not None:
        gift, header_name, scale = pending_gift
        # A dimmed HUD can pick a neighboring scale. Refine only a confirmed
        # gift header, still requiring its own OK at the same scale.
        for nearby_scale in (scale - scale_step, scale + scale_step):
            if 0.35 <= nearby_scale <= 2.5:
                refined = _detect_gift_popup(frame, templates, nearby_scale, origin, header_name)
                if refined is not None and refined.overlay_action is not None:
                    return refined
        return gift
    interrupted = _detect_interrupted_duel(frame, templates, origin)
    if interrupted is not None:
        return interrupted
    # The selector can leave a readable map badge behind it. Foreground
    # evidence takes precedence even when the HUD still identifies WORLD.
    # A readable HUD gives the actual UI scale. The selector and HUD share that
    # scale, even when the menu leaves the HUD visible behind it. Search all
    # supported world IDs at that scale; use the broad sweep only without HUD
    # scale evidence.
    selector_scales = (ui_scale,) if stage_score >= STAGE_MIN_SCORE else None
    selector = _unknown_or_selector(frame, templates, stage_score, scales=selector_scales)
    if selector.overlay == "world_selector" and stage_score >= STAGE_MIN_SCORE:
        selector = replace(selector, world_menu=ScreenPoint(
            round(stage_x + stage_template.shape[1] / 2 - 43 * ui_scale + origin[0]),
            round(stage_y + stage_template.shape[0] / 2 + 50 * ui_scale + origin[1]),
        ))
    if selector.overlay is not None or stage_score < STAGE_MIN_SCORE:
        return selector

    # A matching dimmed HUD underneath a modal must not authorize navigation.
    stage_patch = frame[stage_y:stage_y + stage_template.shape[0], stage_x:stage_x + stage_template.shape[1]]
    if np.percentile(stage_patch, 95) < 180:
        return selector

    center_x = stage_x + stage_template.shape[1] / 2
    center_y = stage_y + stage_template.shape[0] / 2
    left, right = round(center_x + 80 * ui_scale), round(center_x + 190 * ui_scale)
    top, bottom = round(center_y + 2 * ui_scale), round(center_y + 45 * ui_scale)
    badge = frame[top:bottom, left:right]
    scores = {}
    # The circle beneath the letters animates. Compare white glyph masks as
    # well as colors so a changing glow cannot turn a confirmed mode unknown.
    badge_glyphs = ((badge.min(axis=2) >= 170) * 255).astype(np.uint8)
    for mode in ("home", "world"):
        models = [(mode, 0.6), (f"{mode}_native", 1.0)]
        if mode == "world":
            models.append(("world_legacy", 1.0))
        candidates = []
        for name, reference_scale in models:
            template = resized(templates[name], ui_scale / reference_scale)
            glyphs = ((template.min(axis=2) >= 170) * 255).astype(np.uint8)
            candidates.append(match(badge, template)[0])
            if glyphs.min() != glyphs.max():
                candidates.append(match(badge_glyphs, glyphs)[0])
        scores[mode] = max(candidates)
    home_score, world_score = scores["home"], scores["world"]
    mode = max(scores, key=scores.get)
    score = scores[mode]
    margin = abs(home_score - world_score)
    regular_badge = score >= MODE_MIN_SCORE and margin >= MODE_MIN_MARGIN
    faded_badge = (
        stage_score >= STRONG_STAGE_SCORE
        and score >= FADED_MODE_MIN_SCORE
        and margin >= FADED_MODE_MIN_MARGIN
    )
    if not (regular_badge or faded_badge):
        return MapPageObservation(stage_score=stage_score, home_score=home_score, world_score=world_score)
    toggle = ScreenPoint(
        round(center_x + 130 * ui_scale + origin[0]),
        round(center_y + 20 * ui_scale + origin[1]),
    )
    return MapPageObservation(mode, stage_score, home_score, world_score, toggle,
                              world_menu=ScreenPoint(round(center_x - 43 * ui_scale + origin[0]),
                                                     round(center_y + 50 * ui_scale + origin[1])))


def _capture_game_frame():
    """Capture the exact game window for the automation's runtime detector."""
    # PyAutoGUI initializes Windows DPI awareness. Do this before window bounds
    # are queried so GetWindowRect and ImageGrab use the same physical pixels.
    import pyautogui  # noqa: F401
    import cv2
    import numpy as np
    import pygetwindow
    from PIL import ImageGrab

    checkpoint()
    windows = [
        window for window in pygetwindow.getWindowsWithTitle("Yu-Gi-Oh! DUEL LINKS")
        if window.title == "Yu-Gi-Oh! DUEL LINKS"
    ]
    if len(windows) != 1:
        raise RuntimeError(f"游戏窗口数量异常：{len(windows)}")
    window = windows[0]
    if window.isMinimized:
        raise RuntimeError("游戏窗口已最小化")
    if not window.isActive:
        activation_error = None
        try:
            window.activate()
        except pygetwindow.PyGetWindowException as exc:
            # Windows can report GetLastError() == 0 even when activation worked.
            activation_error = exc
        task_sleep(0.2)
        if not window.isActive:
            if activation_error is not None:
                raise activation_error
            raise RuntimeError("无法激活游戏窗口")
    left, top, width, height = window.left, window.top, window.width, window.height
    if width <= 0 or height <= 0:
        raise RuntimeError("游戏窗口尺寸无效")
    checkpoint()
    image = ImageGrab.grab(bbox=(left, top, left + width, top + height), all_screens=True)
    frame = cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2BGR)
    return frame, (left, top)


def read_map_page():
    started = time.monotonic()
    frame, origin = _capture_game_frame()
    captured = time.monotonic()
    try:
        return detect_map_page(frame, origin=origin)
    finally:
        print(f"[耗时] 地图识别：截图 {format_elapsed(captured - started)}，匹配 {format_elapsed(time.monotonic() - captured)}", flush=True)


@dataclass(frozen=True)
class WorldLogoMatch:
    world_id: int
    score: float
    point: ScreenPoint
    scale: float


@dataclass(frozen=True)
class WorldSelectionObservation:
    page: MapPageObservation
    worlds: dict[int, WorldLogoMatch]
    selected_world: int | None = None


def detect_world_selection(frame, origin=(0, 0), target_world_id=None):
    """Locate IDs in a common menu column; white row edges prove selection."""
    import cv2
    import numpy as np

    page = detect_map_page(frame, origin)
    # A confirmed map has no visible selector. Avoid the expensive nine-world
    # template sweep on every map observation during a world change.
    # The map classifier already checks the foreground selector. An unknown
    # transition frame cannot authorize a world-logo click, so avoid a second
    # (much more expensive) sweep until the selector itself is visible.
    if page.overlay != "world_selector":
        return WorldSelectionObservation(page, {})
    templates = _load_templates()
    models = [(i, f"selector_world_{i:02}_native", 1.0) for i in range(1, 10)]
    models.extend((i, f"selector_world_{i:02}_compact", .575) for i in range(1, 10))
    models.extend((i, f"selector_world_{i:02}_gx_compact", .575) for i in (1, 3))
    models.extend(((1, "selector_world_01_selected_native", 1.0),
                   (2, "selector_world_02_selected_native", 1.0),
                   (3, "selector_world_03_unselected_native", 1.0)))
    top = round(frame.shape[0] * .18)
    region = frame[top:]
    best = {}
    best_quality = (0, 0.0)
    # Search native fixture scales first, then the smaller live window. Each
    # candidate is supported by another ID with the correct row separation.
    scales = dict.fromkeys((1.0, .6, .75, 1.25, 1.5, frame.shape[0] / 1081,
                            frame.shape[0] / 1107, .55, .575, .56))
    for scale in scales:
        checkpoint()
        if not .35 <= scale <= 2.5:
            continue
        scale_started = time.monotonic()
        print(f"[耗时] 世界菜单比例 {scale:.3f} 开始（{len(models)} 张模板）", flush=True)
        candidates = []
        for world_id, name, reference_scale in models:
            ratio = scale/reference_scale
            model = cv2.resize(templates[name], None, fx=ratio, fy=ratio,
                               interpolation=cv2.INTER_AREA if ratio < 1 else cv2.INTER_LINEAR)
            h, w = model.shape[:2]
            if region.shape[0] < h or region.shape[1] < w:
                continue
            matches = cv2.matchTemplate(region, model, cv2.TM_CCOEFF_NORMED)
            for _ in range(4):
                _, score, _, (x, y) = cv2.minMaxLoc(matches)
                if score < SELECTOR_MIN_SCORE:
                    break
                matches[max(0, y-h):y+h, max(0, x-w):x+w] = -1
                if region[y:y+h, x:x+w].max() < 180:
                    continue
                candidates.append(WorldLogoMatch(world_id, float(score),
                    ScreenPoint(round(x+w/2), round(y+top+h/2)), scale))
        for anchor in candidates:
            group = {}
            for match in candidates:
                dx = abs(match.point.x - anchor.point.x)
                dy = match.point.y - anchor.point.y
                expected = (match.world_id-anchor.world_id) * 83.4 * scale
                if dx > 10*scale or abs(dy-expected) > 10*scale:
                    continue
                if match.world_id not in group or match.score > group[match.world_id].score:
                    group[match.world_id] = match
            quality = (len(group), sum(m.score for m in group.values()))
            if len(group) >= 2 and quality > best_quality:
                best, best_quality = group, quality
        print(f"[耗时] 世界菜单比例 {scale:.3f}：{format_elapsed(time.monotonic() - scale_started)}，候选 {len(candidates)}，有效世界 {len(best)}", flush=True)
        # The menu classifier and aligned column already establish where the
        # target logo belongs. Other worlds need not be found before clicking;
        # the selected outline is checked after the click.
        if len(best) == 9 or target_world_id in best:
            break
    selected = []
    # Two or more correctly spaced IDs establish the nine-row menu grid.
    # Read its white outline even if the selected logo's background changed.
    if best:
        scale = next(iter(best.values())).scale
        cx = float(np.median([m.point.x for m in best.values()]))
        slope, intercept = np.polyfit(list(best), [m.point.y for m in best.values()], 1)
    for world_id in range(1, 10) if best else ():
        cy = best[world_id].point.y if world_id in best else float(slope*world_id+intercept)
        # The row outline changes cyan -> white only on the selected world.
        # Require both long horizontal edges; logo glyphs cannot prove this.
        white_fractions = []
        for dy in (-33, 33):
            x1, x2 = round(cx-49*scale), round(cx+76*scale)
            y1, y2 = round(cy+(dy-4)*scale), round(cy+(dy+4)*scale)
            patch = frame[max(0,y1):min(frame.shape[0],y2), max(0,x1):min(frame.shape[1],x2)]
            white_fractions.append(float(np.max(np.mean(patch.min(axis=2) >= 185, axis=1))) if patch.size else 0.)
        if min(white_fractions) >= .65:
            selected.append(world_id)
    translated = {i: WorldLogoMatch(i, m.score,
                    ScreenPoint(m.point.x+origin[0], m.point.y+origin[1]), m.scale)
                  for i, m in best.items()}
    if len(translated) >= 2:
        page = replace(page, overlay="world_selector",
                       overlay_score=min(m.score for m in translated.values()))
    return WorldSelectionObservation(page, translated, selected[0] if len(selected) == 1 else None)


def read_world_selection(target_world_id=None):
    started = time.monotonic()
    frame, origin = _capture_game_frame()
    captured = time.monotonic()
    try:
        return detect_world_selection(frame, origin, target_world_id=target_world_id)
    finally:
        print(f"[耗时] 世界菜单识别：截图 {format_elapsed(captured - started)}，匹配 {format_elapsed(time.monotonic() - captured)}", flush=True)
