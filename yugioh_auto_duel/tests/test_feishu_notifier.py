import http.client
import io
import json
import sys
import unittest
import urllib.error
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from util.FeishuNotifier import (  # noqa: E402
    ALERT_PREFIX,
    ALL_MENTION_PREFIX,
    send_feishu_alert,
)


class _FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def read(self):
        return json.dumps(self.payload).encode("utf-8")


class FeishuNotifierTest(unittest.TestCase):
    @mock.patch("util.FeishuNotifier.urllib.request.urlopen")
    def test_send_successful_text_alert(self, urlopen):
        urlopen.return_value = _FakeResponse({"code": 0, "msg": "success"})

        result = send_feishu_alert(
            "任务类型：测试",
            "https://example.test/hook/project",
            timeout=3,
        )

        self.assertTrue(result)
        request = urlopen.call_args.args[0]
        payload = json.loads(request.data.decode("utf-8"))
        self.assertEqual(payload["msg_type"], "text")
        self.assertEqual(
            payload,
            {
                "msg_type": "text",
                "content": {
                    "text": (
                        f"{ALL_MENTION_PREFIX}\n"
                        f"{ALERT_PREFIX}\n"
                        "任务类型：测试"
                    )
                },
            },
        )
        urlopen.assert_called_once_with(request, timeout=3)

    @mock.patch("util.FeishuNotifier.urllib.request.urlopen")
    def test_existing_prefixes_are_not_duplicated(self, urlopen):
        urlopen.return_value = _FakeResponse({"code": 0, "msg": "success"})
        formatted_message = (
            f"{ALL_MENTION_PREFIX}\n{ALERT_PREFIX}\n任务类型：测试"
        )

        self.assertTrue(
            send_feishu_alert(
                formatted_message,
                "https://example.test/hook/project",
            )
        )

        request = urlopen.call_args.args[0]
        payload = json.loads(request.data.decode("utf-8"))
        self.assertEqual(payload["content"]["text"], formatted_message)

    @mock.patch("util.FeishuNotifier.urllib.request.urlopen")
    def test_all_mention_appears_exactly_once(self, urlopen):
        urlopen.return_value = _FakeResponse({"code": 0, "msg": "success"})
        message = (
            f"{ALL_MENTION_PREFIX}\n"
            f"{ALERT_PREFIX}\n"
            f"任务类型：测试\n{ALL_MENTION_PREFIX}"
        )

        self.assertTrue(
            send_feishu_alert(message, "https://example.test/hook/project")
        )

        request = urlopen.call_args.args[0]
        payload = json.loads(request.data.decode("utf-8"))
        alert_text = payload["content"]["text"]
        self.assertTrue(alert_text.startswith(f"{ALL_MENTION_PREFIX}\n"))
        self.assertEqual(alert_text.count(ALL_MENTION_PREFIX), 1)

    @mock.patch("util.FeishuNotifier.urllib.request.urlopen")
    def test_missing_webhook_is_safe_failure(self, urlopen):
        self.assertFalse(send_feishu_alert("测试", ""))
        self.assertFalse(send_feishu_alert("测试", None))
        urlopen.assert_not_called()

    @mock.patch("util.FeishuNotifier.urllib.request.urlopen")
    def test_network_failure_does_not_leak_webhook(self, urlopen):
        webhook_url = "https://example.test/hook/private-value"
        urlopen.side_effect = urllib.error.URLError("offline")
        output = io.StringIO()

        with redirect_stdout(output):
            result = send_feishu_alert("测试", webhook_url)

        self.assertFalse(result)
        self.assertNotIn(webhook_url, output.getvalue())

    @mock.patch("util.FeishuNotifier.urllib.request.urlopen")
    def test_invalid_webhook_is_safe_failure(self, urlopen):
        output = io.StringIO()

        with redirect_stdout(output):
            result = send_feishu_alert("测试", "不是有效的网址")

        self.assertFalse(result)
        self.assertNotIn("不是有效的网址", output.getvalue())
        urlopen.assert_not_called()

    @mock.patch("util.FeishuNotifier.urllib.request.urlopen")
    def test_http_response_failure_is_safe(self, urlopen):
        urlopen.side_effect = http.client.IncompleteRead(b"partial", 10)

        self.assertFalse(
            send_feishu_alert("测试", "https://example.test/hook/project")
        )

    @mock.patch("util.FeishuNotifier.urllib.request.urlopen")
    def test_service_rejection_returns_false(self, urlopen):
        webhook_url = "https://example.test/hook/private-value"
        urlopen.return_value = _FakeResponse(
            {"code": 19001, "msg": f"rejected: {webhook_url}"}
        )
        output = io.StringIO()

        with redirect_stdout(output):
            result = send_feishu_alert("测试", webhook_url)

        self.assertFalse(result)
        self.assertNotIn(webhook_url, output.getvalue())

    @mock.patch("util.FeishuNotifier.urllib.request.urlopen")
    def test_legacy_success_response_is_supported(self, urlopen):
        urlopen.return_value = _FakeResponse(
            {"StatusCode": 0, "StatusMessage": "success"}
        )

        self.assertTrue(
            send_feishu_alert("测试", "https://example.test/hook/project")
        )

    @mock.patch("util.FeishuNotifier.urllib.request.urlopen")
    def test_non_object_response_returns_false(self, urlopen):
        urlopen.return_value = _FakeResponse([])

        self.assertFalse(
            send_feishu_alert("测试", "https://example.test/hook/project")
        )


if __name__ == "__main__":
    unittest.main()
