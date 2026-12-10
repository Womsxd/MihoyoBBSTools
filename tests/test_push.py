import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import push


class PushHandlerTest(unittest.TestCase):
    sendkey = "scx-123456-" + "Ab0Zx9" * 4

    def setUp(self):
        self.http = Mock()
        self.http.post.return_value.status_code = 200
        self.http.post.return_value.json.return_value = {"pushid": "42", "message_id": "42"}
        with patch.object(push, "get_new_session", return_value=self.http):
            self.handler = push.PushHandler()
        self.enterContext(patch.object(self.handler, "load_config", return_value=True))
        self.enterContext(patch.object(push.config, "update_config_need", False))

    def load_settings(self, channels="serverchan_max", sendkey=None):
        if sendkey is None:
            sendkey = self.sendkey
        self.handler.cfg.read_string(f"""
[setting]
enable=true
push_server={channels}

[serverchan_max]
sendkey={sendkey}
tags=签到完成率 100%
""")

    def test_native_request_only_carries_sendkey_in_authorization(self):
        self.load_settings()
        self.assertEqual(self.handler.push(0, "签到成功"), 0)
        self.http.post.assert_called_once_with(
            url="https://123456.max.ft07.com/v1/send",
            headers={"Authorization": f"Bearer {self.sendkey}"},
            json={
                "title": push.get_push_title(0),
                "desp": "签到成功",
                "tags": "签到完成率 100%",
            },
            timeout=15,
        )

    def test_invalid_sendkey_is_not_logged_or_sent(self):
        for sendkey in ("%" + self.sendkey, self.sendkey + "%", "sctp123456told", ""):
            with self.subTest(key_length=len(sendkey)):
                self.load_settings(sendkey=sendkey)
                with self.assertLogs(push.log, "WARNING") as logs:
                    self.assertEqual(self.handler.push(0, "签到成功"), 1)
                self.assertNotIn(self.sendkey, "\n".join(logs.output))
        self.http.post.assert_not_called()

    def test_ini_parse_error_does_not_log_credential_lines(self):
        with tempfile.TemporaryDirectory() as directory:
            config_path = Path(directory) / "push.ini"
            config_path.write_text(f"[serverchan_max]\n{self.sendkey}\n", encoding="utf-8")
            with patch.object(self.handler, "get_config_path", return_value=str(config_path)):
                with self.assertLogs(push.log, "WARNING") as logs:
                    self.assertFalse(push.PushHandler.load_config(self.handler))
            self.assertNotIn(self.sendkey, "\n".join(logs.output))

    def test_long_multibyte_result_preserves_summary_and_failures(self):
        self.load_settings()
        summary = "脚本执行完毕，共执行3个配置文件，成功1个，失败2个"
        failure = "账号甲：触发验证码，本次签到失败"
        message = "\n".join(["原神：签到成功 🎉" * 4000, failure, summary])
        self.assertEqual(self.handler.push(3, message), 0)
        sent = self.http.post.call_args.kwargs["json"]["desp"]
        self.assertLessEqual(len(sent.encode("utf-8")), push.SERVERCHAN_MAX_DESP_LIMIT)
        self.assertTrue(sent.startswith(summary + "\n" + failure))
        self.assertTrue(sent.endswith("（正文过长，部分签到明细已省略。）"))

    def test_message_unchanged_at_and_below_byte_limit(self):
        limit = push.SERVERCHAN_MAX_DESP_LIMIT
        for length in (limit - 1, limit):
            message = "🎉" * (length // 4) + "x" * (length % 4)
            self.assertEqual(push.limit_serverchan_max_message(message), message)

    def test_truncation_preserves_utf8_one_byte_above_limit(self):
        limit = push.SERVERCHAN_MAX_DESP_LIMIT
        message = "🎉" * (limit // 4) + "x"
        sent = push.limit_serverchan_max_message(message)
        self.assertLessEqual(len(sent.encode("utf-8")), limit)
        self.assertNotIn("\ufffd", sent)
        self.assertTrue(sent.endswith("（正文过长，部分签到明细已省略。）"))

    def test_spaces_and_duplicate_channels(self):
        self.load_settings(channels="ftqq, ServerChan_Max, serverchan_max, ")
        with patch.object(self.handler, "ftqq") as turbo:
            self.assertEqual(self.handler.push(0, "签到成功"), 0)
        turbo.assert_called_once_with(0, "签到成功")
        self.http.post.assert_called_once()

    def test_invalid_channels_and_max_failure_do_not_stop_turbo(self):
        self.load_settings(channels="pushdeer, unknown, serverchan_max, ftqq")
        self.http.post.return_value.status_code = 429
        with patch.object(self.handler, "ftqq") as turbo, self.assertLogs(push.log, "WARNING") as logs:
            self.assertEqual(self.handler.push(1, "签到失败"), 1)
        turbo.assert_called_once_with(1, "签到失败")
        self.assertEqual(len(logs.output), 3)
        self.assertIn("serverchan_max", logs.output[0])
        self.assertIn("HTTP 429", logs.output[2])

    def test_http_200_requires_a_valid_receipt(self):
        self.load_settings()
        self.http.post.return_value.json.return_value = {"pushid": "42", "message_id": "43"}
        with self.assertLogs(push.log, "WARNING"):
            self.assertEqual(self.handler.push(0, "签到成功"), 1)
