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
5. `tests/test_qr_login.py`
   - QR 创建/确认状态解析；
   - SToken V2 exchange 补齐 LToken/CookieToken；
   - 确认后自动建号且不 echo secret；
   - App-BBS 通道使用 BBS 产品身份但仍走 app endpoint。
6. 并发/事务回归
   - 手动触发签到不会因为请求连接与 runner 连接嵌套初始化 SQLite 而死锁；
   - legacy `clear_stoken()` 产生的空 stuid/mid 不会回写覆盖 Web 凭据。
7. 编辑防误改
   - 编辑 UI 包含“确认更改凭据”和扫码通道消歧说明；
   - 前端脚本包含编辑前确认弹窗；
   - PATCH 携带 `credentials` 但未显式确认时返回 400，已有密文不变；
   - 显式确认后凭据修改仍加密保存且不回显秘密。
8. 添加方式与任务层级
   - 扫码授权与手动凭据在添加账号中平级展示；
   - 扫码确认可使用会话中保存的展示名自动建号；
   - 国服/国际服游戏、云游戏和网页活动的层级说明在 UI 中存在。
9. 阶段 3 通知与审计
   - failure/captcha/credential_expired/success 邮件路由、限流和 rate_limited 持久化；
   - 用户邮件简版不包含模块名、内部错误或事件类型英文，管理员邮件保留脱敏内部上下文；
   - 管理员每日摘要生成和每日限流；
   - 审计 API 管理员可见、普通用户 403；
   - 手动创建和扫码自动创建账号都写 account.create 审计；
   - 审计 target_label 使用账号展示名；
   - 展示名重复时手动创建、编辑和扫码创建均返回 409。

## 需要人工/真实环境验证的场景

- 米游社 App 扫码登录闭环：2026-12-05 已用真实 App 验证，App-BBS 通道成功。
- SToken 换 LToken/CookieToken 的真实接口行为：2026-12-05 已验证成功。
- 真实账号签到：2026-12-05 已验证完整手动签到 `success`；验证码触发和凭据刷新回写仍未覆盖。
- 真实 SMTP 服务发送邮件。
- HTTPS 反向代理部署后的 session cookie 行为。

## 验收证据

本地验证结果写入 [PROJECT_STATUS](PROJECT_STATUS.md)，并注明命令、时间和限制。CI 结果以 GitHub Actions 页面为准，不把“当前 CI 状态”写成仓库内静态事实。
