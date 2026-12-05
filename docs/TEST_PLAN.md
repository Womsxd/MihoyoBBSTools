# 测试计划

## 测试原则

- 安全关键行为必须有自动化测试：加密落库、API 不回显秘密、SMTP 密码加密、CSRF、通知路由。
- 不使用真实米哈游账号做默认测试；真实扫码/签到验证只能作为人工 smoke test。
- 失败通知测试通过 monkeypatch 替换 SMTP 发送，不连接真实邮件服务器。

## 当前自动化测试覆盖

1. `tests/test_security.py`
   - Fernet 加密信封；
   - 错误 key 解密失败；
   - key ring 解密旧 key；
   - 输出脱敏。
2. `tests/test_web_api.py`
   - 未登录不可访问账号 API；
   - CSRF 缺失不可写；
   - 账号凭据加密落库；
   - API 不回显秘密；
   - SMTP 密码加密落库；
   - 凭据 shape validation。
3. `tests/test_runner_config.py`
   - Web 账号凭据能正确映射到 legacy YAML config 结构。
4. `tests/test_notifications.py`
   - 用户失败邮件路由；
   - 管理员同步通知开关；
   - 邮件内容不含秘密。

## 需要人工/真实环境验证的场景

- 米游社 App 扫码登录闭环。
- SToken 换 LToken/CookieToken 的真实接口行为。
- 真实账号签到、验证码触发和凭据刷新回写。
- 真实 SMTP 服务发送邮件。
- HTTPS 反向代理部署后的 session cookie 行为。

## 验收证据

本地验证结果写入 [PROJECT_STATUS](PROJECT_STATUS.md)，并注明命令、时间和限制。CI 结果以 GitHub Actions 页面为准，不把“当前 CI 状态”写成仓库内静态事实。
