import unittest
from unittest.mock import Mock, patch

import config
import main
import main_multi
import mihoyobbs
from error import StokenError
from loghelper import clear_push_message


def response(code=0, data=None):
    result = Mock()
    result.json.return_value = {"retcode": code, "message": "OK" if not code else "error", "data": data}
    return result


def points(remaining=30):
    return response(data={"states": [], "can_get_points": remaining,
                          "already_received_points": 30 - remaining, "total_points": 100})


class CommunityCheckinTest(unittest.TestCase):
    def setUp(self):
        self.addCleanup(clear_push_message)
        cfg = config.copy_config()
        self.bbs = cfg["mihoyobbs"]
        self.bbs.update(checkin_list=[5, 2], read=False, like=False, share=False, cancel_like=False)
        self.replace(config, "config", cfg)
        self.replace(config, "config_Path", "")
        self.replace(main, "initialize_config", Mock(return_value=(True, None)))
        self.replace(main, "handle_login", Mock())
        self.games = self.replace(main, "run_cn_tasks", Mock())
        self.replace(mihoyobbs.time, "sleep", Mock())
        self.http = self.replace(mihoyobbs, "http", Mock())
        self.http.get.return_value = points()
        self.http.post.return_value = response(1034)
        self.challenge = self.replace(mihoyobbs.Mihoyobbs, "get_pass_challenge", Mock(return_value=None))
        self.posts = self.replace(mihoyobbs.Mihoyobbs, "get_list", Mock(return_value=[[1, "test"]]))

    def replace(self, obj, name, value):
        replacement = patch.object(obj, name, value)
        self.addCleanup(replacement.stop)
        return replacement.start()

    def test_captcha_stops_community_but_not_games(self):
        status, message = main.main()
        self.assertEqual(status, main.StatusCode.CAPTCHA_TRIGGERED.value)
        self.assertEqual(message.count("社区签到触发验证码"), 1)
        self.http.post.assert_called_once()
        self.games.assert_called_once()

    def test_second_captcha_does_not_start_another_round(self):
        self.challenge.return_value = "test"
        status, message = main.main()
        self.assertEqual(status, 3)
        self.assertEqual(message.count("触发验证码"), 1)
        self.assertEqual(self.http.post.call_count, 2)
        self.challenge.assert_called_once()

    def test_successful_retry_is_not_reported_as_captcha(self):
        self.challenge.return_value = "test"
        self.http.post.side_effect = [response(1034), response(), response()]
        self.http.get.side_effect = [points(), points(0)]
        status, message = main.main()
        self.assertEqual(status, 0)
        self.assertNotIn("触发验证码", message)
        self.assertNotIn("x-rpc-challenge", self.http.post.call_args.kwargs["headers"])

    def test_like_captcha_is_reported_without_reposting(self):
        self.bbs.update(checkin=False, like=True)
        status, message = main.main()
        self.assertEqual(status, 3)
        self.assertIn("点赞触发验证码", message)
        self.http.post.assert_called_once()

    def test_delayed_credit_only_rechecks_points(self):
        self.http.post.return_value = response()
        self.http.get.side_effect = [points(), points(), points(0)]
        status, message = main.main()
        self.assertEqual(status, 0)
        self.assertIn("已经获得 30 个米游币", message)
        self.assertEqual(self.http.post.call_count, 2)  # 两个配置的分区各一次
        self.posts.assert_not_called()

    def test_completed_account_is_skipped(self):
        self.http.get.return_value = points(0)
        self.assertEqual(main.main()[0], 0)
        self.http.post.assert_not_called()
        self.posts.assert_not_called()

    def test_captcha_is_scoped_to_one_account(self):
        self.replace(main_multi, "get_config_list", Mock(return_value=["first.yaml", "second.yaml"]))
        self.http.get.side_effect = [points(), points(), points(0)]
        status, message = main_multi.main_multi(True)
        self.assertEqual(status, 3)
        self.assertIn("社区签到触发验证码", message.split("second.yaml：")[0])
        self.assertIn("全部完成", message.split("second.yaml：")[1])
        self.assertIn("触发验证码的配置文件：['first.yaml']", message)
        self.assertEqual(self.games.call_count, 2)

    def test_enabled_post_tasks_are_preserved(self):
        self.bbs.update(read=True)
        self.http.post.return_value = response()
        self.http.get.side_effect = [points(), response(), points(0)]
        status, _ = main.main()
        self.assertEqual(status, 0)
        self.posts.assert_called_once()
        self.assertEqual(self.http.get.call_args_list[1].kwargs["url"], mihoyobbs.setting.bbs_detail_url)

    def test_expired_stoken_keeps_existing_error_path(self):
        self.http.post.return_value = response(-100)
        with patch.object(config, "clear_stoken") as clear:
            with self.assertRaises(StokenError):
                main.main()
        clear.assert_called_once()
        self.games.assert_called_once()
