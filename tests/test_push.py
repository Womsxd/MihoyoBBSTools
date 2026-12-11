import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import push


class PushHandlerTest(unittest.TestCase):
    sendkey = "scx-123456-" + "Ab0Zx9" * 4
    pushdeer_token = "PDU_test_key"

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

    def load_pushdeer(self, api_url, token=None):
        if token is None:
            token = self.pushdeer_token
        self.handler.cfg.read_string(f"""
[pushdeer]
api_url={api_url}
token={token}
""")

    def test_self_hosted_pushdeer_and_max_can_send_in_same_run(self):
        self.load_settings(channels="pushdeer, serverchan_max")
        self.load_pushdeer("https://deer.example.test/self%20host/")
        accepted = Mock(status_code=200)
        accepted.json.return_value = {"code": 0}
        self.http.post.side_effect = [accepted, self.http.post.return_value]

        self.assertEqual(self.handler.push(0, "签到成功\r\n已领取奖励"), 0)

        deer_request, max_request = self.http.post.call_args_list
        self.assertEqual(deer_request.kwargs, {
            "url": "https://deer.example.test/self%20host/message/push",
            "data": {
                "pushkey": self.pushdeer_token,
                "text": push.get_push_title(0),
                "desp": "签到成功\r\n\r\n已领取奖励",
                "type": "markdown",
            },
            "timeout": 15,
        })
        self.assertEqual(max_request.kwargs["url"], "https://123456.max.ft07.com/v1/send")

    def test_pushdeer_requires_an_explicit_api_address_and_key(self):
        self.load_settings(channels="pushdeer")
        for address, token in (
            ("", self.pushdeer_token),
            ("deer.example.test", self.pushdeer_token),
            ("https://deer.example.test/?x=y", self.pushdeer_token),
            ("https://deer.example.test", ""),
        ):
            with self.subTest(address=address):
                self.load_pushdeer(address, token)
                with self.assertLogs(push.log, "WARNING"):
                    self.assertEqual(self.handler.push(0, "签到成功"), 1)
        self.http.post.assert_not_called()

    def test_pushdeer_business_error_does_not_log_receipt_or_stop_max(self):
        self.load_settings(channels="pushdeer, serverchan_max")
        self.load_pushdeer("http://deer.example.test:8800")
        rejected = Mock(status_code=200)
        rejected.json.return_value = {"code": 8003, "error": self.pushdeer_token}
        self.http.post.side_effect = [rejected, self.http.post.return_value]

        with self.assertLogs(push.log, "WARNING") as logs:
            self.assertEqual(self.handler.push(0, "签到完成"), 1)
        self.assertIn("PushDeer 未接受推送", logs.output[0])
        self.assertNotIn(self.pushdeer_token, "\n".join(logs.output))
        self.assertEqual(self.http.post.call_count, 2)
        self.assertEqual(self.http.post.call_args.kwargs["url"], "https://123456.max.ft07.com/v1/send")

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
        self.load_settings(channels="serverchan3, unknown, serverchan_max, ftqq")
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
