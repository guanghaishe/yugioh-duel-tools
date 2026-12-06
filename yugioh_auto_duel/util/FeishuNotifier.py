import http.client
import json
import urllib.error
import urllib.request


ALERT_PREFIX = "游戏王自动决斗告警"
ALL_MENTION_PREFIX = '<at user_id="all">所有人</at>'
DEFAULT_TIMEOUT_SECONDS = 5


def send_feishu_alert(message, webhook_url, timeout=DEFAULT_TIMEOUT_SECONDS):
    """通过飞书群自定义机器人发送告警，失败时安全降级。"""
    if not isinstance(webhook_url, str) or not webhook_url.strip():
        print("飞书告警发送失败：未配置 Webhook 地址")
        return False

    # 调用方可能已经拼接过提醒标记；统一移除后再在首行添加一次。
    alert_body = message.replace(ALL_MENTION_PREFIX, "").strip()
    if not alert_body.startswith(ALERT_PREFIX):
        alert_body = f"{ALERT_PREFIX}\n{alert_body}"
    alert_text = f"{ALL_MENTION_PREFIX}\n{alert_body}"

    payload = json.dumps(
        {
            "msg_type": "text",
            "content": {"text": alert_text},
        },
        ensure_ascii=False,
    ).encode("utf-8")
    try:
        request = urllib.request.Request(
            webhook_url.strip(),
            data=payload,
            headers={"Content-Type": "application/json; charset=utf-8"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=timeout) as response:
            response_data = json.loads(response.read().decode("utf-8"))
    except (
        urllib.error.URLError,
        TimeoutError,
        OSError,
        http.client.HTTPException,
    ) as error:
        print(f"飞书告警发送失败：网络请求异常（{type(error).__name__}）")
        return False
    except (UnicodeError, json.JSONDecodeError, ValueError) as error:
        print(f"飞书告警发送失败：响应格式异常（{type(error).__name__}）")
        return False

    if not isinstance(response_data, dict):
        print("飞书告警发送失败：响应内容不是对象")
        return False

    response_code = response_data.get("code", response_data.get("StatusCode"))
    if response_code != 0:
        # 服务端错误文本属于不可信输入，可能回显请求信息或凭证。
        print("飞书告警发送失败：服务端拒绝请求")
        return False

    print("飞书告警发送成功")
    return True
