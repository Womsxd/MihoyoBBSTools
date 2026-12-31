import json
import logging
import random
import time
from copy import deepcopy

import captcha
import config
import login
import setting
import tools
from error import CaptchaError, StokenError
from loghelper import log
from request import http


def wait():
    time.sleep(random.randint(3, 8))


class CommunityError(Exception):
    """可安全展示给用户的社区任务错误。"""


def checked_response(response, action, allowed=()):
    if response.status_code != 200:
        raise CommunityError(f"{action}失败（HTTP {response.status_code}）")
    data = response.json()
    code = data.get("retcode") if isinstance(data, dict) else None
    if type(code) is not int:
        raise CommunityError(f"{action}响应格式异常")
    if code != 0 and code not in allowed:
        if code == 1034:
            raise CaptchaError(action)
        raise CommunityError(f"{action}失败（retcode={code}）")
    return data


class Mihoyobbs:
    POST_LIMITS = {"read_num": 3, "like_num": 5}

    def __init__(self):
        self.today_get_coins = 0
        self.today_have_get_coins = 0
        self.have_coins = 0
        self.bbs_config = config.config["mihoyobbs"]
        self.bbs_list = [setting.mihoyobbs_List.get(i) for i in self.bbs_config["checkin_list"]
                         if setting.mihoyobbs_List.get(i) is not None]
        self.headers = {
            "DS": tools.get_ds(web=False),
            "cookie": login.get_stoken_cookie(),
            "x-rpc-client_type": setting.mihoyobbs_Client_type,
            "x-rpc-app_version": setting.mihoyobbs_version,
            "x-rpc-sys_version": "12",
            "x-rpc-channel": "miyousheluodi",
            "x-rpc-device_id": config.config["device"]["id"],
            "x-rpc-device_name": config.config["device"]["name"],
            "x-rpc-device_model": config.config["device"]["model"],
            "x-rpc-h265_supported": "1",
            "Referer": "https://app.mihoyo.com",
            "x-rpc-verify_key": setting.mihoyobbs_verify_key,
            "x-rpc-csm_source": "discussion",
            "Content-Type": "application/json; charset=UTF-8",
            "Host": "bbs-api.miyoushe.com",
            "Connection": "Keep-Alive",
            "Accept-Encoding": "gzip",
            "User-Agent": "okhttp/4.9.3"
        }
        self.task_header = {
            'Accept': 'application/json, text/plain, */*',
            'Origin': 'https://webstatic.mihoyo.com',
            'User-Agent': 'Mozilla/5.0 (Linux; Android 12; Unspecified Device) AppleWebKit/537.36 (KHTML, like Gecko) '
                          f'Version/4.0 Chrome/103.0.5060.129 Mobile Safari/537.36 miHoYoBBS/{setting.mihoyobbs_version}',
            'Referer': 'https://webstatic.mihoyo.com',
            'Accept-Encoding': 'gzip, deflate',
            'Accept-Language': 'zh-CN,en-US;q=0.8',
            'X-Requested-With': 'com.mihoyo.hyperion',
            "Cookie": config.config.get("account", {}).get("cookie", ""),
        }
        if config.config["device"]["fp"] != "":
            self.headers["x-rpc-device_fp"] = config.config["device"]["fp"]
        self.used_titles = set()
        self.task_do = {
            "sign": False,
            "read": False,
            "like": False,
            "share": False,
            **self.POST_LIMITS,
        }
        self.get_tasks_list()

    def get_max_req_post_num(self):
        return max(
            (self.task_do.get(f"{key}_num", 1) for key in ("read", "like", "share")
             if self.bbs_config[key] and not self.task_do[key]),
            default=0,
        )

    def refresh_list(self) -> None:
        self.postsList = self.get_list()

    def _challenge_or_stop(self, action):
        try:
            challenge = self.get_pass_challenge()
        except Exception as exc:
            # 已收到 1034，后续查询失败也要保留原始验证提示。
            raise CaptchaError(action) from exc
        if not challenge:
            raise CaptchaError(action)
        return challenge

    def get_pass_challenge(self):
        req = http.get(url=setting.bbs_get_captcha, headers=self.headers)
        data = req.json()
        if data["retcode"] != 0:
            return None
        captcha_result = captcha.bbs_captcha(data["data"]["gt"], data["data"]["challenge"])
        if captcha_result is not None:
            challenge = data["data"]["challenge"]
            if type(captcha_result) == dict:
                validate = captcha_result["validate"]
                challenge = captcha_result["challenge"]
            else:
                validate = captcha_result

            check_req = http.post(url=setting.bbs_captcha_verify, headers=self.headers,
                                  json={"geetest_challenge": challenge,
                                        "geetest_seccode": validate + "|jordan",
                                        "geetest_validate": validate})
            check = check_req.json()
            if check["retcode"] == 0:
                return check["data"]["challenge"]
        return None

    # 获取任务列表，用来判断做了哪些任务
    def get_tasks_list(self, update=False):
        log.info("正在获取任务列表")
        req = http.get(url=setting.bbs_tasks_list, params={"point_sn": "myb"}, headers=self.task_header)
        data = checked_response(req, "获取任务列表", allowed=(-100,))
        if data["retcode"] == -100:
            if not update and login.update_cookie_token():
                self.task_header['Cookie'] = config.config['account']['cookie']
                return self.get_tasks_list(True)
            else:
                log.error("获取任务列表失败，你的 cookie 可能已过期，请重新设置 cookie。")
                config.clear_cookie()
                raise StokenError('Cookie expires')
        if not isinstance(data.get("data"), dict):
            raise CommunityError("任务列表响应格式异常")
        for field in ("can_get_points", "already_received_points", "total_points"):
            value = data["data"].get(field)
            if type(value) is not int or value < 0:
                raise CommunityError("积分数据异常")
        self.today_get_coins = data["data"]["can_get_points"]
        self.today_have_get_coins = data["data"]["already_received_points"]
        self.have_coins = data["data"]["total_points"]
        tasks = {
            58: {"attr": "sign", "done": "is_get_award"},
            59: {"attr": "read", "done": "is_get_award", "num_attr": "read_num"},
            60: {"attr": "like", "done": "is_get_award", "num_attr": "like_num"},
            61: {"attr": "share", "done": "is_get_award"}
        }
        if self.today_get_coins == 0:
            self.task_do["sign"] = True
            self.task_do["read"] = True
            self.task_do["like"] = True
            self.task_do["share"] = True
        else:
            missions = data["data"]["states"]
            for task in tasks.keys():
                mission_state = next((x for x in missions if x["mission_id"] == task), None)
                if mission_state is None:
                    continue
                do = tasks[task]
                if mission_state[do["done"]]:
                    self.task_do[do["attr"]] = True
                elif do.get("num_attr") is not None:
                    # happened_times 是当日累计值，复查不能再从剩余次数中扣一遍。
                    key = do["num_attr"]
                    remaining = max(0, self.POST_LIMITS[key] - mission_state["happened_times"])
                    self.task_do[key] = min(self.task_do[key], remaining)
        if data['data']['can_get_points'] != 0:
            if len(data['data']['states']) == 0:
                log.info(f"今天可以获得 {self.today_get_coins} 个米游币")
            else:
                new_day = data['data']['states'][0]['mission_id'] >= 62
                log.info(f"{'新的一天，今天可以获得' if new_day else '似乎还有任务没完成，今天还能获得'}"
                        f" {self.today_get_coins} 个米游币")

    # 获取要帖子列表
    def get_list(self) -> list:
        if not self.bbs_list:
            raise CommunityError("没有可用的社区板块")
        log.info("正在获取帖子列表......")
        req = http.get(url=setting.bbs_post_list_url,
                       params={"forum_id": self.bbs_list[0]["forumId"],
                               "is_good": str(False).lower(), "is_hot": str(False).lower(),
                               "page_size": 20, "sort_type": 1},
                       headers=self.headers)
        rows = checked_response(req, "获取帖子列表")["data"]["list"]
        # 同一标题只取一篇。候选不足时使用现有帖子，不循环抽取。
        candidates = {}
        for row in rows:
            post = row["post"]
            if post["subject"] not in self.used_titles:
                candidates.setdefault(post["subject"], [post["post_id"], post["subject"]])
        count = min(self.get_max_req_post_num(), len(candidates))
        log.info(f"已获取 {count} 个帖子")
        selected = random.sample(list(candidates.values()), count)
        self.used_titles.update(title for _, title in selected)
        return selected

    # 进行签到操作
    def signing(self):
        if self.task_do["sign"]:
            log.info("讨论区任务已经完成过了~")
            return
        if not self.bbs_list:
            raise CommunityError("没有可用的社区板块")
        log.info("正在签到......")
        for forum in self.bbs_list:
            header = self.headers.copy()
            for retry_count in range(2):
                post_data = json.dumps({"gids": forum["id"]})
                header["DS"] = tools.get_ds2("", post_data)
                req = http.post(url=setting.bbs_sign_url, data=post_data, headers=header)
                data = checked_response(req, "社区签到", allowed=(-100, 1034))
                if data["retcode"] == 1034:
                    if retry_count:
                        raise CaptchaError("社区签到")
                    header["x-rpc-challenge"] = self._challenge_or_stop("社区签到")
                elif data["retcode"] == -100:
                    log.error("签到失败，你的 cookie 可能已过期，请重新设置 cookie。")
                    config.clear_stoken()
                    raise StokenError('Stoken expires')
                else:
                    log.info(f'{forum["name"]}签到请求成功')
                    wait()
                    break

    # 看帖子
    def read_posts(self, post_info):
        req = http.get(url=setting.bbs_detail_url, params={"post_id": post_info[0]}, headers=self.headers)
        checked_response(req, "看帖")
        log.debug(f"看帖：{post_info[1]} 成功")

    # 点赞
    def like_posts(self, post_info, captcha_try: bool = False):
        header = deepcopy(self.headers)
        if captcha_try:
            header["x-rpc-challenge"] = self._challenge_or_stop("点赞")
        req = http.post(url=setting.bbs_like_url, headers=header,
                        json={"post_id": post_info[0], "is_cancel": False})
        data = checked_response(req, "点赞", allowed=(1034,))
        if data["retcode"] == 1034:
            if captcha_try:
                raise CaptchaError("点赞")
            return self.like_posts(post_info, True)
        log.debug(f"点赞：{post_info[1]} 成功")
        if self.bbs_config["cancel_like"]:
            wait()
            self.cancel_like_post(post_info)
        return True

    # 取消点赞
    def cancel_like_post(self, post_info):
        req = http.post(url=setting.bbs_like_url, headers=self.headers,
                        json={"post_id": post_info[0], "is_cancel": True})
        checked_response(req, "取消点赞")
        log.debug(f"取消点赞：{post_info[1]} 成功")
        return True

    # 分享操作
    def share_post(self, post_info):
        req = http.get(url=setting.bbs_share_url, params={"entity_id": post_info[0], "entity_type": 1},
                       headers=self.headers)
        checked_response(req, "分享")
        log.debug(f"分享：{post_info[1]} 成功")

    def post_task(self):
        log.info("正在执行帖子相关任务（看帖/点赞/分享）......")
        if self.task_do["read"] and self.task_do["like"] and self.task_do["share"]:
            log.info("帖子相关任务（看帖/点赞/分享）已全部完成!")
            return
        # 执行帖子的阅读 点赞 和 分享，其中阅读是必完成的
        for post in self.postsList:
            if self.bbs_config["read"] and not self.task_do["read"] and self.task_do["read_num"] > 0:
                self.read_posts(post)
                self.task_do["read_num"] -= 1
                wait()
            if self.bbs_config["like"] and not self.task_do["like"] and self.task_do["like_num"] > 0:
                self.like_posts(post)
                self.task_do["like_num"] -= 1
                wait()
            if self.bbs_config["share"] and not self.task_do["share"]:
                self.share_post(post)
                self.task_do["share"] = True
                wait()

    def run_task(self):
        log.push("米游社：")
        if self.task_do["sign"] and self.task_do["read"] and self.task_do["like"] and \
                self.task_do["share"]:
            log.push("今天已经全部完成了！")
            log.push(f"一共获得 {self.today_have_get_coins} 个米游币")
            log.push(f"目前有 {self.have_coins} 个米游币")
            return
        for attempt in range(2):
            if self.today_get_coins == 0:
                break
            if attempt:
                wait()
            try:
                # 积分可能延迟到账，第二轮仅复查积分和处理剩余帖子任务。
                if attempt == 0 and self.bbs_config["checkin"]:
                    self.signing()
                if self.get_max_req_post_num() > 0:
                    self.refresh_list()
                    self.post_task()
            except CaptchaError:
                # 验证提示优先。复查失败时不能把提交前的积分当作最终结果。
                try:
                    self.get_tasks_list()
                except StokenError:
                    raise
                except Exception:
                    log.push("米游币复查失败，结果未确认", level=logging.WARNING)
                else:
                    self._report_points()
                raise
            self.get_tasks_list()
        self._report_points()
        wait()
        if self.bbs_config["checkin"] and not self.task_do["sign"]:
            raise CommunityError("社区签到奖励未确认")
        if self.get_max_req_post_num() > 0:
            raise CommunityError("可用帖子不足，帖子任务未完成")

    def _report_points(self):
        log.push(f"今天已经获得 {self.today_have_get_coins} 个米游币")
        log.push(f"还能获得 {self.today_get_coins} 个米游币")
        log.push(f"目前有 {self.have_coins} 个米游币")
