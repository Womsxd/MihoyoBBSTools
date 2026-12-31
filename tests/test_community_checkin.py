import unittest
from unittest.mock import Mock, patch

import config
import main
import main_multi
import mihoyobbs
from error import StokenError
from loghelper import clear_push_message


def response(code=0, data=None):
    result = Mock(status_code=200)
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

    def test_captcha_recheck_timeout_keeps_next_account(self):
        self.replace(main_multi, "get_config_list", Mock(return_value=["first.yaml", "second.yaml"]))
        self.http.get.side_effect = [points(), TimeoutError("private"), points(0)]
        status, message = main_multi.main_multi(True)
        self.assertEqual(status, 3)
        first, second = message.split("second.yaml：")
        self.assertIn("社区签到触发验证码", first)
        self.assertNotIn("private", message)
        self.assertNotIn("今天已经获得", first)
        self.assertIn("复查失败", first)
        self.assertIn("全部完成", second)
        self.assertEqual(self.games.call_count, 2)
        self.http.post.assert_called_once()

    def test_challenge_timeout_keeps_captcha_status(self):
        self.challenge.side_effect = TimeoutError("private")
        status, message = main.main()
        self.assertEqual(status, 3)
        self.assertEqual(message.count("社区签到触发验证码"), 1)
        self.assertNotIn("private", message)
        self.games.assert_called_once()
        self.http.post.assert_called_once()

    def test_initial_query_timeout_is_scoped_to_one_account(self):
        self.replace(main_multi, "get_config_list", Mock(return_value=["first.yaml", "second.yaml"]))
        self.http.get.side_effect = [TimeoutError("private"), points(0)]
        status, message = main_multi.main_multi(True)
        self.assertEqual(status, 2)
        self.assertNotIn("private", message)
        self.assertIn("全部完成", message.split("second.yaml：")[1])
        self.http.post.assert_not_called()
        self.assertEqual(self.games.call_count, 2)

    def test_unknown_code_is_not_retried_or_reported_as_success(self):
        self.http.post.return_value = response(-10001)
        self.http.post.return_value.text = "private"
        status, message = main.main()
        self.assertEqual(status, 2)
        self.assertIn("-10001", message)
        self.assertNotIn("private", message)
        self.http.post.assert_called_once()
        self.games.assert_called_once()

    def test_task_error_does_not_refresh_or_clear_credentials(self):
        self.http.get.return_value = response(-500)
        with patch.object(mihoyobbs.login, "update_cookie_token") as refresh, \
                patch.object(config, "clear_cookie") as clear:
            status, message = main.main()
        refresh.assert_not_called()
        clear.assert_not_called()
        self.assertEqual(status, 2)
        self.assertIn("-500", message)
        self.http.post.assert_not_called()

    def test_unconfirmed_credit_is_partial_even_for_all_accounts(self):
        self.replace(main_multi, "get_config_list", Mock(return_value=["first.yaml", "second.yaml"]))
        self.http.post.return_value = response()
        status, message = main_multi.main_multi(True)
        self.assertEqual(status, 2)
        self.assertEqual(message.count("签到奖励未确认"), 2)
        self.assertIn("部分失败2个", message)
        self.assertEqual(self.http.post.call_count, 4)
        self.assertEqual(self.games.call_count, 2)

    def test_unrelated_remaining_points_are_not_a_checkin_failure(self):
        state = points(10)
        state.json.return_value["data"]["states"] = [{"mission_id": 58, "is_get_award": True}]
        self.http.get.return_value = state
        self.assertEqual(main.main()[0], 0)
        self.http.post.assert_not_called()

    def test_like_api_error_is_not_success(self):
        self.bbs.update(checkin=False, like=True)
        self.http.post.return_value = response(-123)
        status, message = main.main()
        self.assertEqual(status, 2)
        self.assertIn("-123", message)
        self.http.post.assert_called_once()

    def test_invalid_reply_does_not_expose_response_body(self):
        for reply in (None, {}, {"retcode": False}, {"retcode": "private"}):
            with self.subTest(reply=reply):
                self.http.get.return_value.json.return_value = reply
                status, message = main.main()
                self.assertEqual(status, 2)
                self.assertNotIn("private", message)
        self.http.post.assert_not_called()

    def test_invalid_points_are_not_reported_as_success(self):
        for value in (None, -1, False, "0"):
            with self.subTest(value=value):
                state = points(0)
                state.json.return_value["data"]["can_get_points"] = value
                self.http.get.return_value = state
                status, message = main.main()
                self.assertEqual(status, 2)
                self.assertIn("积分数据异常", message)
        self.http.post.assert_not_called()

    def test_task_list_captcha_keeps_games_running(self):
        self.http.get.return_value = response(1034)
        status, message = main.main()
        self.assertEqual(status, 3)
        self.assertIn("获取任务列表触发验证码", message)
        self.games.assert_called_once()
        self.http.post.assert_not_called()

    def test_http_error_does_not_submit_again(self):
        self.http.post.return_value.status_code = 429
        status, message = main.main()
        self.assertEqual(status, 2)
        self.assertIn("HTTP 429", message)
        self.http.post.assert_called_once()
        self.challenge.assert_not_called()

    def test_cookie_refresh_is_bounded(self):
        self.http.get.side_effect = [response(-100), response(-100)]
        with patch.object(mihoyobbs.login, "update_cookie_token", return_value=True) as refresh, \
                patch.object(config, "clear_cookie") as clear:
            with self.assertRaises(StokenError):
                main.main()
        refresh.assert_called_once()
        clear.assert_called_once()
        self.games.assert_called_once()
        self.http.post.assert_not_called()

    def test_recheck_timeout_does_not_report_old_balance(self):
        self.http.post.return_value = response()
        self.http.get.side_effect = [points(), TimeoutError("private")]
        status, message = main.main()
        self.assertEqual(status, 2)
        self.assertNotIn("今天已经获得", message)
        self.assertNotIn("private", message)
        self.games.assert_called_once()

    def test_disabled_community_makes_no_requests(self):
        self.bbs["enable"] = False
        self.assertEqual(main.main()[0], 0)
        self.http.get.assert_not_called()
        self.http.post.assert_not_called()
        self.games.assert_called_once()

    def test_empty_forum_config_does_not_claim_success(self):
        self.bbs["checkin_list"] = []
        self.assertEqual(main.main()[0], 2)
        self.http.post.assert_not_called()
        self.games.assert_called_once()

    def test_post_shortage_is_bounded_and_reported(self):
        self.bbs.update(checkin=False, read=True)
        self.posts.return_value = []
        status, message = main.main()
        self.assertEqual(status, 2)
        self.assertIn("可用帖子不足", message)
        self.assertEqual(self.posts.call_count, 2)
        self.http.post.assert_not_called()

    def test_cumulative_post_progress_is_not_deducted_twice(self):
        self.bbs.update(checkin=False, read=True)
        first, second = points(), points()
        for state, done in ((first, 1), (second, 2)):
            state.json.return_value["data"]["states"] = [
                {"mission_id": 59, "is_get_award": False, "happened_times": done}
            ]
        self.posts.side_effect = [[[1, "one"]], [[2, "two"]]]
        self.http.get.side_effect = [first, response(), second, response(), points(0)]
        self.assertEqual(main.main()[0], 0)
        self.assertEqual(self.posts.call_count, 2)

    def test_post_api_errors_are_not_reported_as_success(self):
        for task in ("read", "share", "cancel_like"):
            with self.subTest(task=task):
                self.bbs.update(checkin=False, read=task == "read", share=task == "share",
                                like=task == "cancel_like", cancel_like=task == "cancel_like")
                if task == "cancel_like":
                    self.http.post.side_effect = [response(), response(-123)]
                    self.http.get.side_effect = [points()]
                else:
                    self.http.get.side_effect = [points(), response(-123)]
                status, message = main.main()
                self.assertEqual(status, 2)
                self.assertIn("-123", message)


class PostSelectionTest(unittest.TestCase):
    def setUp(self):
        self.task = mihoyobbs.Mihoyobbs.__new__(mihoyobbs.Mihoyobbs)
        self.task.bbs_list = [{"forumId": "5"}]
        self.task.bbs_config = {"read": True, "like": False, "share": False}
        self.task.headers = {}
        self.task.used_titles = set()
        self.task.task_do = {"read": False, "read_num": 3, "like": False, "like_num": 5, "share": False}

    def select(self, subjects):
        rows = [{"post": {"subject": title, "post_id": i}} for i, title in enumerate(subjects)]
        with patch.object(mihoyobbs, "http") as http, \
                patch.object(mihoyobbs.random, "choice", side_effect=AssertionError("unbounded draw")):
            http.get.return_value = response(data={"list": rows})
            return self.task.get_list()

    def test_empty_list(self):
        self.assertEqual(self.select([]), [])

    def test_short_list_deduplicates_titles(self):
        posts = self.select(["alpha", "alpha", "beta"])
        self.assertCountEqual([p[1] for p in posts], ["alpha", "beta"])
        self.assertEqual(self.select(["alpha", "beta"]), [])

    def test_only_enabled_tasks_determine_sample_size(self):
        self.assertEqual(len(self.select(list("abcdef"))), 3)
        self.task.bbs_config.update(read=False, share=True)
        self.assertEqual(len(self.select(list("abcdef"))), 1)
