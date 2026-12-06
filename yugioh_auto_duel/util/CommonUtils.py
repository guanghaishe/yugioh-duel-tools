from util.TaskControl import sleep as task_sleep
# 点击重试
import time

from util import ClickUtils




def click_retry(*, initial_wait=1.5, max_attempts=None):
    if initial_wait:
        task_sleep(initial_wait)
    retry_img = build_img_path('retry', 'img/guojifu/common/')
    attempts = 0
    while ClickUtils.get_img_location(retry_img) is not None:
        if max_attempts is not None and attempts >= max_attempts:
            raise RuntimeError(f"网络重试 {attempts} 次后弹窗仍未消失")
        ClickUtils.click_by_img(retry_img)
        attempts += 1
        task_sleep(3)


def build_img_path(img_name, img_path='img/guojifu/Common/', suffix='.png'):
    return img_path + img_name + suffix

def cal_dis(x1, y1, x2, y2):
    return ((x1 - x2) ** 2 + (y1 - y2) ** 2) ** 0.5