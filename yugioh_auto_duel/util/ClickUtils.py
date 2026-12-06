from util.TaskControl import sleep as task_sleep, checkpoint
from util.TimeFormat import format_elapsed
import time

import pyautogui
import pyscreeze

from util import CommonUtils


def click_by_img(target_img, x_offset=0, y_offset=0, confidence=0.9):
    try:
        while True:
            generation = checkpoint()
            location = pyautogui.locateCenterOnScreen(target_img, confidence=confidence)
            if checkpoint() == generation:
                break
        pyautogui.click(location.x + x_offset, location.y + y_offset, clicks=1, interval=0.2, duration=0.2, button="left")
        task_sleep(1)
        return True
    except pyautogui.ImageNotFoundException:
        print(f"没有找到图片：{target_img}")
        return False
    except Exception as e:
        print(f"click_by_img 异常: {e}")
        return False

def click_by_img_if_exist(target_img):
    while get_img_location(target_img) is not None:
        click_by_img(target_img)
        task_sleep(1)
        CommonUtils.click_retry()


def click_by_pos(pos_x, pos_y):
    try:
        checkpoint()
        pyautogui.click(pos_x, pos_y, clicks=1, interval=0.2, duration=0.2, button="left")
        task_sleep(1)
        return True
    except Exception as e:
        print(f"click_by_pos 异常: {e}")
        return False


def click_by_location(location):
    try:
        checkpoint()
        pyautogui.click(location.x, location.y, clicks=1, interval=0.2, duration=0.2, button="left")
        task_sleep(1)
        return True
    except Exception as e:
        print(f"click_by_location 异常: {e}")
        return False

def click_by_location_if_exist(location):
    if location is not None:
        click_by_location(location)


def press_key(key):
    try:
        checkpoint()
        pyautogui.press(key)
        return True
    except Exception as exc:
        print(f"press_key 异常: {exc}")
        return False


def get_img_location(target_img, confidence=0.9, *, raise_on_error=False, region=None):
    try:
        checkpoint()
        options = {"confidence": confidence}
        if region is not None:
            options["region"] = region
        location = pyautogui.locateCenterOnScreen(target_img, **options)
        return location
    except pyautogui.ImageNotFoundException:
        # print(f"没有找到图片：{target_img}")
        return None
    except Exception as e:
        if raise_on_error:
            raise
        print(f"get_img_location 异常: {e}")
        return None


def _capture_match_frame():
    # PyScreeze converts a PIL screenshot for every template. Convert once,
    # using the same channel order and grayscale setting as its matcher.
    import cv2
    import numpy as np

    rgb = np.asarray(pyautogui.screenshot().convert("RGB"))
    conversion = cv2.COLOR_RGB2GRAY if pyscreeze.GRAYSCALE_DEFAULT else cv2.COLOR_RGB2BGR
    return cv2.cvtColor(rgb, conversion)


def _first_unskipped_box(boxes, exclude_points):
    # Nearby matches can be neighboring pixels of the same passer icon.
    for box in boxes:
        cx, cy = pyscreeze.center(box)
        if not any(abs(cx - x) <= 12 and abs(cy - y) <= 12 for x, y in exclude_points):
            return box
    return None


def _find_on_one_frame(target_imgs, confidence, *, first_only, ignore_errors, log_timing, exclude_points=()):
    """Return one center per matched template, in priority order."""
    if not target_imgs:
        return []
    while True:
        generation = checkpoint()
        started = time.monotonic()
        try:
            frame = _capture_match_frame()
        except Exception as exc:
            if not ignore_errors:
                raise
            print(f"批量截图失败：{exc}")
            return []
        captured = time.monotonic()
        points = []
        for target_img in target_imgs:
            if checkpoint() != generation:
                break
            try:
                if exclude_points:
                    # One template can match several passers in the same menu.
                    boxes = pyscreeze.locateAll(target_img, frame, confidence=confidence)
                    box = _first_unskipped_box(boxes, exclude_points)
                else:
                    box = pyscreeze.locate(target_img, frame, confidence=confidence)
            except pyscreeze.ImageNotFoundException:
                continue
            except Exception as exc:
                if not ignore_errors:
                    raise
                print(f"匹配模板失败 {target_img}：{exc}")
                continue
            if box is not None:
                points.append(pyscreeze.center(box))
                if first_only:
                    break
        # Also invalidate a negative result if paused during the last match.
        if checkpoint() == generation:
            if log_timing:
                print(f"[耗时] 批量找图：截图 {format_elapsed(captured - started)}，匹配 {format_elapsed(time.monotonic() - captured)}，模板 {len(target_imgs)} 张", flush=True)
            return points


def get_first_img_location(target_imgs, confidence=0.9, *, ignore_errors=False, log_timing=True,
                           exclude_points=()):
    points = _find_on_one_frame(target_imgs, confidence, first_only=True,
                                ignore_errors=ignore_errors, log_timing=log_timing, exclude_points=exclude_points)
    return points[0] if points else None


def get_all_img_locations(target_imgs, confidence=0.9):
    return _find_on_one_frame(target_imgs, confidence, first_only=False,
                              ignore_errors=True, log_timing=False)


def scroll(amount):
    checkpoint()
    pyautogui.scroll(amount)

