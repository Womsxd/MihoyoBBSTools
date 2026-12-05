# MihoyoBBSTools Fork 改造调研报告

日期：2026-12-03
上游项目：<https://github.com/Womsxd/MihoyoBBSTools>
调研范围：上游源码、README、199 个 issues、87 个 PR、UIGF 米哈游接口文档、若干社区扫码登录实现。

---

## 1. 执行摘要

本项目可以 fork 后实现，建议将目标定义为：

> **面向熟人社群的米哈游签到凭据管理与自动签到平台**。

不建议把项目目标定义为单纯的“反向代理登录工具”。反向代理米游社登录在技术上可行，但工程复杂、维护脆弱，并且有较高的账号安全、合规和风控风险。

推荐技术路线：

1. **Web 管理台 + 单一共享登录入口**：只防止外部人员误入，不做复杂多用户权限隔离。
2. **扫码登录优先**：用户通过米游社 App 扫码，服务端获取 SToken/mid/uid，再自动兑换和补齐 Cookie。
3. **手动凭据兜底**：保留 Cookie、SToken、云游戏 Token 手动填写能力。
4. **敏感信息加密存储**：通过环境变量配置主密钥，数据库中只保存密文，使用时才在内存解密。
5. **签到任务勾选**：用户可以为每个米哈游账号勾选需要执行的签到内容。
6. **自定义展示名**：签到列表和通知里显示用户自定义名称，而不是 YAML 文件名或 UID。
7. **失败邮件通知**：某个用户签到失败时，可以向该用户配置的邮箱发送失败通知；是否同步通知管理员，由管理员在后台单独配置。
8. **云游戏 Token 分阶段处理**：第一阶段手动填写和校验；后续再评估反向代理或受控浏览器自动捕获。

总体可行性判断：

| 能力 | 可行性 |
|---|---|
| Web 管理台 | 高 |
| 单一共享登录 | 高 |
| 账号列表和自定义展示名 | 高 |
| 签到内容勾选 | 高 |
| 扫码自动获取米游社凭据 | 较高 |
| 敏感信息加密存储 | 高 |
| 用户失败邮件通知 | 高 |
| 管理员可选同步通知 | 高 |
| 反向代理登录抓 Cookie | 技术可行，但复杂且风险高 |
| 云原神 Token 自动捕获 | 中等 |
| 云绝区零 Token 自动捕获 | 低，建议先手动 |
| 完全规避验证码/风控 | 不可能 |

---

## 2. 上游项目现状

### 2.1 技术形态

上游是一个 Python CLI/YAML 配置项目，主要文件包括：

- `main.py`：单账号任务入口；
- `main_multi.py`：扫描 `config/*.yaml` 进行多账号签到；
- `server.py`：命令行式定时循环，不是 Web 服务；
- `config.py`：YAML 配置模型；
- `login.py`：Cookie、SToken、LToken、CookieToken 处理；
- `mihoyobbs.py`：米游社社区任务；
- `gamecheckin.py`：国服游戏签到；
- `hoyo_checkin.py`：国际服游戏签到；
- `cloudgames.py` / `os_cloudgames.py`：云游戏签到；
- `push.py`：通知推送。

当前配置已经按模块拆分，适合映射为 UI 勾选：

```yaml
mihoyobbs:
  enable: true
  checkin: true
  checkin_list: [5, 2]
games:
  cn:
    enable: true
    genshin:
      checkin: true
    honkai_sr:
      checkin: false
  os:
    enable: false
cloud_games:
  cn:
    enable: false
```

但执行模型存在 Web 化障碍：

- 多用户模式通过修改全局 `config.config` 和 `config.config_Path` 实现；
- 任务执行不是隔离的上下文；
- 并发执行可能串配置；
- 因此 Web 版第一版必须使用串行任务队列，或者重构为显式账号运行上下文。

### 2.2 当前用户痛点

上游 README 要求用户：

1. 打开无痕模式；
2. 登录米游社；
3. 打开 F12；
4. 在网络请求中查找 `getUserGameUnreadCount`；
5. 复制请求头 Cookie；
6. 国际服还要单独复制 HoYoLAB Cookie；
7. 云原神还要单独抓 `X-Rpc-Combo_token`；
8. 米游社社区功能还需要另外获取 SToken。

这对普通用户非常不友好。上游 issues 中大量问题都集中在：

- Cookie 缺少字段；
- Cookie 过期；
- 不知道如何获取 SToken；
- 扫码登录转换失败；
- 云游戏 Token 不知如何获取；
- 触发验证码后无法处理。

### 2.3 上游登录能力

上游 `login.py` 已经具备较有价值的 V2 Token 兑换逻辑：

- `exchange_token_by_stoken(target)`：`target=2` 换 LToken，`target=4` 换 CookieToken；
- `build_account_cookie()`：补齐 `ltoken_v2`、`cookie_token_v2`、`ltuid_v2`、`account_id_v2`、`account_mid_v2` 等字段；
- `sync_cookie_aliases()`：同步 V1/V2 字段别名。

这部分应该在 fork 中保留并重构为独立的凭证服务，而不是删除重写。

---

## 3. 登录与凭据获取调研

### 3.1 旧 GameToken 扫码方案不可用或不稳定

上游 issue：

- <https://github.com/Womsxd/MihoyoBBSTools/issues/285>
- <https://github.com/Womsxd/MihoyoBBSTools/issues/284>

旧 PR：

- <https://github.com/Womsxd/MihoyoBBSTools/pull/146>
- <https://github.com/Womsxd/MihoyoBBSTools/pull/74>

这些实现基于 GameToken 换 SToken，社区反馈已经不稳定或不可用，不建议直接吸收。

### 3.2 Passport 扫码登录是优先推荐方案

调研中发现两套二维码登录端点：

```text
/account/ma-cn-passport/app/createQRLogin
/account/ma-cn-passport/app/queryQRLoginStatus

/account/ma-cn-passport/web/createQRLogin
/account/ma-cn-passport/web/queryQRLoginStatus
```

本次调研实际请求验证过创建二维码接口，当前可返回 `retcode=0`：

- App 通道生成的 URL 带 `token_types=1`，目标是获取 SToken；
- Web 通道生成的 URL 带 `token_types=4`，主要获取 CookieToken/LToken 类 Web 凭据。

推荐策略（已按 2026-12-05 真实验证修正）：

1. 优先使用 **App-BBS 产品身份**的 App 通道，而不是任意 App 通道；
2. 用户扫码并确认后，从 `tokens` 或响应 Cookie 中提取凭据；
3. 如果拿到 v2 SToken 和 mid，调用 V2 exchange 逻辑补齐 LToken 和 CookieToken；
4. 如果 App-BBS 通道失败，再退回 Web 通道；
5. Web 通道可以作为签到凭据，但可能没有 SToken，续期能力较弱，需要在 UI 中明确提示。

真实验证补充：早期参考实现使用的 HYPContainer App 身份（`ddxf5dufpuyo` / client_type `3`）可以签发形式上有效的 SToken，也能通过 passport exchange 和 `getActionTicketBySToken`，但该 token 在米游社 BBS 社区签到接口稳定返回 `-100`。改用米游社 BBS 产品身份（`bll8iq97cem8` / client_type `2` / `bbs_cn`）创建扫码会话后，同一真实账号的 BBS 签到接口返回 `retcode=0`，完整手动签到成功。因此“App 通道”必须进一步区分产品受众，不能只看 QR confirmed。

需要注意：调研阶段未完成真实账号扫码确认；上述修正来自 fork 内 2026-12-05 的真实 smoke test。

### 3.3 反向代理登录可行但不推荐作为首选

反向代理终止 TLS 后，理论上可以看到：

- `Set-Cookie`；
- 登录响应体；
- 浏览器后续请求里的 Cookie；
- 云游戏请求头中的 `x-rpc-combo_token`。

`HttpOnly` 不能阻止反向代理捕获 Cookie，因为代理在浏览器收到 Cookie 之前就已经看到 `Set-Cookie`。

但完整反向代理米游社登录需要处理：

- `www.miyoushe.com`
- `user.mihoyo.com`
- `passport-api.mihoyo.com`
- `passport-api.miyoushe.com`
- `webapi.account.mihoyo.com`
- `webstatic.mihoyo.com`
- 极验/风控相关域名
- 云游戏相关域名
- 国际服 HoYoLAB/Hoyoverse 域名

还必须处理：

- `Set-Cookie` 的 `Domain` 重写；
- `Secure` 属性，代理必须使用有效 HTTPS；
- `SameSite` 属性；
- JS 中的绝对 URL 重写；
- `Origin` / `Referer` 重写；
- CORS；
- CSP；
- `X-Frame-Options`；
- WebSocket/SSE；
- 上游前端资源版本变化。

风险和缺点：

- 形态上接近第三方登录凭证截获系统；
- 服务器操作者理论上可以看到密码、短信验证码和 Cookie；
- 容易触发米哈游风控、新设备验证、人机验证；
- 长期维护成本高。

结论：**可以实现，但不建议作为默认登录方式。**

### 3.4 受控远程浏览器是比反向代理更稳的备选方案

如果后续一定要自动捕获云游戏 Token，可以考虑：

- 服务端运行隔离浏览器；
- 用户通过 noVNC/WebRTC 操作真实米哈游登录页面；
- 登录完成后通过 Playwright/CDP 读取浏览器 Cookie 或网络请求头；
- 捕获完成后销毁浏览器会话。

优点：

- 不需要重写米哈游页面和 JS 资源；
- 对前端版本变化更不敏感；
- 对云游戏 Token 捕获更直接。

缺点：

- 部署更重；
- 需要会话隔离和资源回收；
- 仍然要求用户信任服务器运营者。

建议把它放在后期，不作为第一阶段目标。

---

## 4. 凭据类型与签到能力矩阵

不同签到并不共用同一套凭据，不能假设一个 Cookie 覆盖全部任务。

| 功能 | 所需凭据 | 获取方式建议 | 第一阶段 |
|---|---|---|---|
| 国服游戏签到 | 国服 CookieToken/LToken 系列 | 扫码登录后自动构建 | 支持 |
| 米游社社区签到 | SToken + stuid + mid | App 扫码通道 | 支持 |
| 米游社网页活动 | 国服米游社 Cookie | 复用国服凭据 | 支持 |
| 国际服游戏签到 | HoYoLAB Cookie | 手动或后续国际服登录 | 手动 |
| 国服云原神 | `x-rpc-combo_token` | 手动或后续捕获器 | 手动 |
| 国服云绝区零 | 另一套 `x-rpc-combo_token` | 移动端抓包/手动 | 手动 |
| 国际服云原神 | 国际服 cloud token | 手动或后续捕获器 | 手动 |
| 云星穹铁道 | 当前看无每日签到需求 | 不实现 | 不实现 |

---

## 5. 目标产品需求

### 5.1 登录鉴权

系统只面向熟人社群，不做复杂多用户隔离。

需要一个简单入口防止外部误入：

- 管理员配置一个共享用户名/密码，或仅密码；
- 登录成功后签发 signed session cookie；
- session 设置过期时间；
- 所有管理 API 需要登录；
- 写操作需要 CSRF 防护；
- 生产环境必须 HTTPS。

不需要实现：

- 复杂角色权限；
- 用户之间的数据隔离；
- 自助注册；
- OAuth 多 provider。

可选增强：

- 记录登录 IP 和时间；
- 多次失败登录后临时锁定；
- 管理员可修改共享密码。

### 5.2 账号与展示名

每个米哈游账号是一条账号记录，而不是一个 YAML 文件。

字段包括：

- `display_name`：用户自定义对外展示名；
- `uid` / `stuid`；
- `mid`；
- 凭据状态；
- 启用状态；
- 上次运行状态；
- 绑定时间；
- 更新时间；
- 通知邮箱。

所有用户登录共享后台后都能看到有哪些人配置了自动签到，但敏感凭据不可见。

### 5.3 签到任务勾选

用户可以对每个账号配置：

- 米游社社区签到；
- 国服游戏签到：原神、崩坏 2、崩坏 3、未定事件簿、星穹铁道、绝区零等；
- 国际服游戏签到；
- 云游戏签到；
- 网页活动；
- 是否启用该账号；
- 是否接收失败邮件。

UI 应明确提示某些功能依赖特定凭据，例如：

- 勾选国际服时必须配置 HoYoLAB Cookie；
- 勾选云原神时必须配置云原神 Token；
- 勾选云绝区零时必须配置云绝区零 Token；
- 勾选 BBS 社区签到时必须有有效 SToken。

### 5.4 失败邮件通知

当一个用户的签到失败时，系统应该能够通过邮件通知该用户：

- 签到失败；
- 触发验证码；
- Cookie/SToken 失效；
- 云游戏 Token 失效；
- 需要用户手动处理。

同时，管理员可以单独设置：

- 是否把用户失败同步通知管理员；
- 是否只在凭据失效/验证码时通知管理员；
- 是否所有失败都通知管理员；
- 管理员接收邮箱。

建议通知配置分两层：

#### 账号级配置

每个账号可配置：

- `notify_email_enabled`：是否启用邮件通知；
- `notify_email`：接收通知的邮箱；
- `notify_on_failure`：失败时通知；
- `notify_on_captcha`：触发验证码时通知；
- `notify_on_credential_expired`：凭据失效时通知；
- `notify_on_success`：成功时是否通知，默认关闭，避免骚扰。

#### 管理员级配置

管理员可配置：

- `admin_notify_enabled`：是否接收同步通知；
- `admin_notify_email`：管理员邮箱；
- `admin_notify_on_failure`：所有失败都同步；
- `admin_notify_on_captcha`：验证码同步；
- `admin_notify_on_credential_expired`：凭据失效同步；
- `admin_notify_digest`：是否合并为每日摘要，而不是每失败一次发一封。

### 5.5 邮件内容要求

邮件中不得包含：

- Cookie；
- SToken；
- LToken；
- CookieToken；
- 云游戏 Token；
- 原始密码/验证码；
- 完整请求头。

邮件可以包含：

- 展示名；
- 脱敏 UID；
- 失败模块；
- 失败原因分类；
- 建议操作；
- 后台链接。

示例：

```text
主题：米游社签到失败提醒 - 小明

小明，你配置的自动签到失败了。

失败模块：原神国服签到
失败原因：触发验证码，需要手动处理
时间：2026-12-03 09:30

请登录签到平台查看详情。
```

---

## 6. 敏感信息加密存储设计

这是必须优先实现的安全改造。上游当前将 Cookie/SToken/Token 明文存储在 YAML 中，存在明显安全隐患。

### 6.1 目标

- 数据库中不保存明文 Cookie/SToken/Token；
- 通过环境变量配置加密密钥；
- 只有需要执行签到或校验凭据时才解密；
- 日志、异常栈、通知、API 响应中不得出现明文敏感信息；
- 不再生成持久化的明文 YAML 配置。

### 6.2 推荐方案：Fernet 对称加密

使用 Python `cryptography` 库的 Fernet：

```text
pip install cryptography
```

环境变量：

```bash
MHY_SECRET_KEY=base64url-encoded-32-byte-key
```

生成方式：

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

建议 `.env.example` 只保存占位符，不保存真实密钥：

```bash
# 必填：通过 Fernet.generate_key() 生成
MHY_SECRET_KEY=replace-with-generated-fernet-key

# 可选：密钥轮换时使用，加密永远使用第一个 key
# MHY_SECRET_KEY_RING=new_key,old_key1

# 后台共享登录
MHY_ADMIN_USERNAME=admin
MHY_ADMIN_PASSWORD=replace-with-strong-password

# SMTP 密码推荐走环境变量；如果走 UI 配置，则入库前加密
# MHY_SMTP_PASSWORD=replace-with-smtp-password
```

数据库中的密文格式建议带版本前缀：

```text
enc:v1:<fernet-token>
```

好处：

- 后续可以识别加密格式版本；
- 支持密钥轮换；
- 可以区分旧数据和新数据。

### 6.3 密钥管理规则

1. 生产环境启动时如果没有配置 `MHY_SECRET_KEY`，应直接拒绝启动。
2. 开发环境可以自动生成本地开发密钥，但必须打印明显警告。
3. 不得把 `.env` 或密钥提交进 Git。
4. Docker 部署时优先使用 Docker secret / compose env_file，而不是写死在镜像里。
5. 密钥丢失后，已有密文无法恢复，用户需要重新绑定账号。
6. 备份数据库不等于备份可用凭据，还必须同时安全备份密钥。

### 6.4 密钥轮换

建议预留可选环境变量：

```bash
MHY_SECRET_KEY_RING=new_key,old_key1,old_key2
```

规则：

- 加密时永远使用第一个 key；
- 解密时依次尝试 key ring；
- 后台可以提供一次性迁移命令，把旧 key 密文全部重加密为新 key。

第一版可以先只支持单 key，但数据格式要预留 `enc:v1:`。

### 6.5 加密 helper 设计

建议实现独立模块，例如 `security/secret_box.py`：

```python
encrypt_secret(plain: str | None) -> str | None
decrypt_secret(cipher: str | None) -> str | None
is_encrypted(value: str) -> bool
redact_secret(value: str) -> str
```

使用约束：

- API 返回账号信息时绝不返回明文；
- 前端编辑时如果用户没有重新输入，则不更新该字段；
- 用户输入新凭据后立即加密再落库；
- 日志系统统一调用 `redact_secret` 或关键字过滤；
- 解密对象尽量短生命周期，避免长期保存在全局变量里。

### 6.6 与上游 YAML 执行模型的兼容

上游签到模块当前依赖 YAML/全局 config。

短期兼容方案：

1.  worker 执行某个账号时，在内存中组装配置；
2. 如果必须生成临时 YAML，只能写入权限为 `0600` 的临时目录；
3. 任务结束后立即删除；
4. 临时文件不得进入备份、日志或版本控制；
5. 这只是过渡方案。

中长期方案：

- 重构签到模块，让它们接收显式 `AccountRuntime` 对象；
- 不再读写全局 YAML；
- 从根上避免明文落盘。

---

## 7. 通知系统改造设计

### 7.1 现状

上游 `push.py` 支持多个推送渠道，但以全局推送为主，不适合“某个用户的失败通知给对应用户”。

### 7.2 新通知抽象

建议定义统一通知接口：

```python
class Notifier:
    def send(self, event: NotificationEvent) -> None:
        ...
```

事件模型：

```python
NotificationEvent:
- account_id
- display_name
- masked_uid
- event_type           # failure / captcha / credential_expired / success / test
- module               # bbs / genshin_cn / honkai_sr_cn / cloud_genshin / ...
- severity             # info / warning / error
- message              # 已脱敏的消息
- suggested_action
- occurred_at
```

### 7.3 邮件适配器

实现 `EmailNotifier`：

- SMTP host；
- SMTP port；
- SMTP username；
- SMTP password 或授权码；
- SMTP 密码也应加密存储，或直接由环境变量提供；
- TLS/SSL 配置；
- From 地址和显示名。

推荐 SMTP 密码优先使用环境变量：

```bash
MHY_SMTP_PASSWORD=...
```

如果允许管理员在 UI 配置 SMTP 密码，则必须使用同一套 `encrypt_secret` 加密后保存。

### 7.4 通知路由

通知路由器按照事件类型决定收件人：

1. 如果账号启用 `notify_email_enabled`，发送给该账号邮箱；
2. 如果管理员开启对应同步策略，发送给管理员邮箱；
3. 用户通知和管理员通知可以使用不同模板；
4. 支持每日摘要模式，避免邮件轰炸。

### 7.5 去重和限流

需要避免每次任务失败都重复发邮件。

建议规则：

- 同一账号同一事件类型，N 小时内只发一次；
- 凭据失效类事件在状态未恢复前只发一次；
- 验证码事件可以每日最多一次；
- 状态从失败恢复成功时，可选发送恢复通知；
- 管理员可以选择接收即时通知或每日汇总。

### 7.6 后台设置页面

管理员设置页应该提供：

- SMTP 配置；
- 发送测试邮件；
- 管理员通知开关；
- 管理员通知类型；
- 是否每日摘要；
- 通知限流参数。

账号编辑页应该提供：

- 用户通知邮箱；
- 是否启用失败通知；
- 是否验证码通知；
- 是否凭据失效通知。

---

## 8. 推荐系统架构

### 8.1 总体结构

```text
┌──────────────────────────────────────────┐
│ Web UI                                   │
│ - 登录                                   │
│ - 账号列表                               │
│ - 扫码绑定                               │
│ - 勾选签到任务                           │
│ - 通知设置                               │
└──────────────────────────────────────────┘
                   │
                   ▼
┌──────────────────────────────────────────┐
│ FastAPI Backend                          │
│ - Auth                                   │
│ - Account API                            │
│ - QR Login API                           │
│ - Task Config API                        │
│ - Notification API                       │
│ - Run History API                        │
└──────────────────────────────────────────┘
        │                 │              │
        ▼                 ▼              ▼
┌─────────────┐   ┌──────────────┐   ┌────────────────┐
│ SQLite DB   │   │ SecretBox    │   │ Task Scheduler │
│ - accounts  │   │ - encrypt    │   │ - APScheduler  │
│ - settings  │   │ - decrypt    │   │ - random jitter│
│ - run_logs  │   │ - redact     │   │ - serial queue │
└─────────────┘   └──────────────┘   └────────────────┘
                                             │
                                             ▼
                                  ┌────────────────────┐
                                  │ Signin Runtime     │
                                  │ - upstream adapter │
                                  │ - account context  │
                                  └────────────────────┘
```

### 8.2 后端技术建议

- FastAPI；
- SQLite；
- SQLAlchemy 或 SQLModel；
- APScheduler；
- cryptography；
- itsdangerous/starlette session；
- Jinja + htmx/Alpine.js，或独立 Vue/React 前端。

熟人小团队场景下，推荐先用 FastAPI + Jinja + htmx，降低构建复杂度。

### 8.3 第一版 API 草案

#### 登录会话

```text
POST /api/auth/login
POST /api/auth/logout
GET  /api/auth/session
```

#### 账号管理

```text
GET    /api/accounts
POST   /api/accounts/manual
GET    /api/accounts/{account_id}
PATCH  /api/accounts/{account_id}
DELETE /api/accounts/{account_id}
POST   /api/accounts/{account_id}/validate-credentials
POST   /api/accounts/{account_id}/run
```

`GET /api/accounts` 只返回展示名、UID 脱敏值、凭据状态、启用状态、任务勾选和最近执行状态，不返回任何凭据明文。

#### 执行记录

```text
GET /api/accounts/{account_id}/runs
GET /api/runs/{run_id}
```

#### 通知设置

```text
GET   /api/settings/notifications
PATCH /api/settings/notifications
POST  /api/settings/notifications/test
```

#### 扫码登录

```text
POST /api/auth/mihoyo/qr/start
GET  /api/auth/mihoyo/qr/{session_id}/status
POST /api/auth/mihoyo/qr/{session_id}/cancel
```

### 8.4 数据库草案

#### `accounts`

```text
id
display_name
enabled
uid
stuid
mid
cn_cookie_enc
stoken_enc
os_cookie_enc
cloud_tokens_enc_json
device_json
task_config_json
notify_email_enabled
notify_email
notify_on_failure
notify_on_captcha
notify_on_credential_expired
notify_on_success
created_at
updated_at
last_login_at
last_run_at
last_status
last_error_type
```

#### `run_records`

```text
id
account_id
status                 # success / partial / failed / captcha / skipped
summary_json
error_type
error_message_safe
started_at
finished_at
duration_ms
trigger_type           # schedule / manual / retry
```

#### `notification_settings`

```text
id
smtp_host
smtp_port
smtp_username
smtp_password_enc
smtp_use_tls
smtp_from
admin_notify_enabled
admin_notify_email
admin_notify_on_failure
admin_notify_on_captcha
admin_notify_on_credential_expired
admin_notify_digest
rate_limit_minutes
updated_at
```

#### `login_sessions`

```text
id
flow                   # app_qr / web_qr / manual / cloud_capture
ticket
status                 # pending / scanned / confirmed / expired / failed / canceled
qr_url
result_account_id
error_message_safe
created_at
expires_at
```

#### `audit_logs`

```text
id
actor                  # shared-admin 或后续简单用户标识
action
target_type
target_id
ip
created_at
detail_json_safe
```

---

## 9. 扫码登录实现建议

### 9.1 API 流程

#### 创建扫码会话

```text
POST /api/auth/mihoyo/qr/start
body:
{
  "flow": "app" | "web"
}
```

后端：

1. 生成或复用设备 ID；
2. 调用 `createQRLogin`；
3. 保存 ticket、qr_url、过期时间；
4. 将二维码图片或 qr_url 返回前端。

#### 轮询扫码状态

```text
GET /api/auth/mihoyo/qr/{session_id}/status
```

后端：

1. 调用 `queryQRLoginStatus`；
2. 如果状态为 Created/Scanned，返回前端继续等待；
3. 如果 Confirmed：
   - 提取 `tokens`、`Set-Cookie`、`user_info`；
   - 保存 stoken/mid/uid；
   - 调用 V2 exchange 补齐 LToken/CookieToken；
   - 组装完整 Cookie；
   - 加密保存；
   - 创建或更新账号；
4. 如果过期或取消，标记会话失效。

### 9.2 前端展示

扫码页面需要明确显示：

- 当前是 App 通道还是 Web 通道；
- 二维码有效期；
- 已扫码/待确认状态；
- 成功后展示绑定的 UID 和脱敏账号信息；
- 如果只有 Web 凭据，没有 SToken，则提示 BBS 社区签到不可用或无法自动续期。

### 9.3 实现注意

建议优先测试两组参数：

1. `x-rpc-app_id=bll8iq97cem8`，米游社 App 方向；
2. `x-rpc-app_id=ddxf5dufpuyo`，社区部分项目使用的 HYPContainer 方向。

本调研中，使用 `bll8iq97cem8` 请求 App 创建二维码接口可以返回 `token_types=1`。最终应以真实米游社 App 扫码确认结果为准。

---

## 10. 反向代理/云游戏捕获器的定位

### 10.1 第一阶段不做反向代理

第一阶段只做：

- 云游戏 Token 手动填写；
- Token 校验；
- 失效提醒；
- 清楚图文引导。

### 10.2 第二阶段可选实现云原神捕获

优先考虑受控浏览器，而不是完整反向代理。

如果仍要做反向代理，应限制范围：

- 只代理云游戏登录和 token 获取相关域名；
- 不代理米哈游账号密码登录主流程；
- 不记录请求体；
- 不记录 Cookie 到普通日志；
- 捕获后立即加密入库；
- 会话结束立即销毁临时数据。

### 10.3 反向代理风险告知

如果产品中保留此能力，UI 必须明确提示：

- 服务器会经手登录流量；
- 不要输入不理解其含义的验证码或密码；
- 只适用于熟人信任环境；
- 管理员应确保 HTTPS、访问控制和服务端安全。

---

## 11. 上游 issues / PRs 吸收建议

### 11.1 高优先级吸收

| 来源 | 内容 | 建议 |
|---|---|---|
| PR #279 | 删除帖子浏览/点赞相关功能 | 先验证，若确实失效则移除或默认关闭 |
| PR #255 | DaCapo 配置 UI 映射 | 借鉴 `template.yml` 的字段设计，不依赖 DaCapo |
| Issue #270 | 验证码状态识别不可靠 | 改成结构化任务状态 |
| Issue #200 | 随机签到时间、设备 fp | 调度器支持时间窗口和 jitter |
| Issue #61 | 一个任务失败影响后续任务 | 改成任务级隔离，失败不阻塞其他模块 |
| Issue #47 | 多用户分别推送 | 用账号级通知邮箱实现 |
| Issue #198/#236/#274 | 验证码与打码服务 | 预留 captcha provider 接口，不作为硬依赖 |
| Issue #292 | 云星铁每日签到需求不明 | 第一版不实现 |
| Issue #256 | 云绝区零 Token 获取困难 | 第一版只提供手动填写和校验 |

### 11.2 不建议直接吸收

| 来源 | 原因 |
|---|---|
| PR #146 | 旧 GameToken 扫码路线，已不稳定 |
| PR #74 | 大规模重构且扫码路线过时 |
| PR #97/#98 | 外部 submodule + 密码自动登录思路，安全和维护风险高 |

### 11.3 可顺手合并的小修复

- PR #290：SMTP From 头修复；
- PR #291：qmsg 修复；
- PR #289：国际服云原神请求头修复，上游 master 已包含。

---

## 12. 分阶段实施计划

### 阶段 0：fork 与安全底线

目标：建立可维护的 fork 基础。

任务：

1. fork 上游；
2. 保留 MIT License 和上游版权信息；
3. 建立分支保护、格式化、基本测试；
4. 增加 `.env.example`；
5. 禁止提交 `.env`、真实 Cookie、真实 Token；
6. 确定 Python 版本和依赖管理方式，建议使用 `uv`。

验收标准：

- fork 可以本地启动；
- 上游现有 CLI 签到流程仍可运行；
- 仓库中没有真实凭据样例。

### 阶段 1：Web 管理台 + 手动凭据 + 加密存储

目标：先替代 YAML 手工配置。

功能：

1. 共享登录；
2. 账号列表；
3. 自定义展示名；
4. 手动录入 Cookie/SToken/云游戏 Token；
5. 任务勾选；
6. SQLite 存储；
7. 所有敏感字段加密；
8. 串行执行队列；
9. 手动触发签到；
10. 运行记录页面。

验收标准：

- 数据库中不存在明文 Cookie/SToken/Token；
- API 不返回敏感明文；
- 日志不包含敏感明文；
- 可以添加多个账号并手动执行；
- 一个账号失败不影响其他账号。

### 阶段 2：扫码登录

目标：解决普通用户不会抓 Cookie/SToken 的核心痛点。

功能：

1. App QR 登录；
2. Web QR fallback；
3. 扫码状态轮询；
4. SToken/mid/uid 提取；
5. V2 exchange 自动补齐 Cookie；
6. 扫码成功后自动创建账号；
7. 凭据有效性校验。

验收标准：

- 用户无需打开 F12 即可完成绑定；
- 绑定后可以执行国服游戏签到；
- 绑定后可以执行 BBS 社区签到；
- Web-only 凭据有明确能力提示。

### 阶段 3：邮件通知系统

目标：用户失败能自己感知，管理员可选择是否同步感知。

功能：

1. SMTP 配置；
2. SMTP 密码加密或使用环境变量；
3. 账号级通知邮箱；
4. 失败/验证码/凭据失效通知；
5. 管理员同步通知开关；
6. 管理员每日摘要；
7. 通知限流和去重；
8. 测试邮件按钮。

验收标准：

- 某账号失败时，该账号邮箱收到通知；
- 邮件不包含敏感凭据；
- 管理员可以独立选择是否同步接收；
- 同一故障不会反复轰炸；
- SMTP 密码不明文落库。

### 阶段 4：调度与风控优化

功能：

1. 每日时间窗口；
2. 每账号随机执行时间；
3. 任务间随机延迟；
4. 设备 fp 配置；
5. 验证码 provider 接口；
6. 任务级结构化状态。

验收标准：

- 可以在后台配置签到窗口；
- 不同账号不是同一秒集中执行；
- 验证码状态可以准确显示；
- 失败模块可以独立定位。

### 阶段 5：云游戏 Token 辅助

功能：

1. 云游戏 Token 校验；
2. 更清晰的获取指引；
3. 受控浏览器或有限范围代理捕获；
4. Token 失效提醒。

验收标准：

- 云原神 Token 至少可以手动配置并验证；
- 云绝区零明确提示只能手动/抓包；
- 后续捕获器不记录敏感明文日志。

---

## 13. 安全要求清单

实施时必须满足：

- [ ] 生产环境必须配置 `MHY_SECRET_KEY`；
- [ ] 数据库中敏感字段全部以 `enc:v1:` 密文保存；
- [ ] `.env` 不进入 Git；
- [ ] 日志中不出现 Cookie/SToken/Token；
- [ ] 邮件中不出现敏感凭据；
- [ ] API 不返回完整凭据；
- [ ] 后台 session 有过期时间；
- [ ] 写操作有 CSRF 防护；
- [ ] HTTPS 部署；
- [ ] 临时 YAML 如果存在，必须 `0600` 权限并执行后删除；
- [ ] 数据库备份和密钥备份分开管理；
- [ ] 管理员能删除账号并真正删除密文凭据；
- [ ] 扫码登录会话有过期时间；
- [ ] 打码服务和第三方推送 token 也按敏感信息处理。

---

## 14. 主要风险与应对

### 14.1 米哈游接口变更

风险：登录、换票、签到接口随时可能变化。
应对：

- 把接口层独立成 adapter；
- 版本号、salt、app_id 做成配置；
- 保留手动 Cookie 兜底；
- 建立真实账号 smoke test。

### 14.2 验证码和风控

风险：无法完全消除验证码。
应对：

- 随机调度；
- 设备 fp；
- 减少并发和固定时间特征；
- 预留打码 provider；
- 失败时明确通知用户手动处理。

### 14.3 凭据泄露

风险：Cookie/SToken 等价于账号会话。
应对：

- 字段级加密；
- 日志脱敏；
- 不明文落盘；
- HTTPS；
- 共享后台密码定期更换；
- 服务器最小权限部署。

### 14.4 共享后台滥用

风险：熟人社群虽然没有隔离，但仍可能有人误改他人配置。
应对：

- 审计日志；
- 展示操作时间和来源 IP；
- 关键操作二次确认；
- 后续可增加简单用户标识，不必做完整权限系统。

### 14.5 邮件通知骚扰

风险：任务每天失败会造成邮件轰炸。
应对：

- 去重；
- 限流；
- 每日摘要；
- 按事件类型配置。

---

## 15. 推荐最终决策

建议立即 fork，但不要先做反向代理。

推荐的最终产品形态是：

1. 一个简单安全的 Web 管理台；
2. 熟人共享登录；
3. 用户扫码绑定米哈游账号；
4. 系统自动补齐和管理凭据；
5. 用户自定义展示名；
6. 用户勾选签到任务；
7. 敏感信息加密存储；
8. 失败时邮件通知对应用户；
9. 管理员可选择是否同步接收失败通知；
10. 云游戏 Token 先手动，后续再做辅助捕获。

这条路线实现难度适中、用户收益最大、风险相对可控。

---

## 16. 参考资料

上游项目：

- <https://github.com/Womsxd/MihoyoBBSTools>

关键 issues：

- <https://github.com/Womsxd/MihoyoBBSTools/issues/285>
- <https://github.com/Womsxd/MihoyoBBSTools/issues/284>
- <https://github.com/Womsxd/MihoyoBBSTools/issues/286>
- <https://github.com/Womsxd/MihoyoBBSTools/issues/288>
- <https://github.com/Womsxd/MihoyoBBSTools/issues/270>
- <https://github.com/Womsxd/MihoyoBBSTools/issues/256>
- <https://github.com/Womsxd/MihoyoBBSTools/issues/236>
- <https://github.com/Womsxd/MihoyoBBSTools/issues/200>
- <https://github.com/Womsxd/MihoyoBBSTools/issues/198>
- <https://github.com/Womsxd/MihoyoBBSTools/issues/180>
- <https://github.com/Womsxd/MihoyoBBSTools/issues/61>
- <https://github.com/Womsxd/MihoyoBBSTools/issues/47>

关键 PR：

- <https://github.com/Womsxd/MihoyoBBSTools/pull/279>
- <https://github.com/Womsxd/MihoyoBBSTools/pull/255>
- <https://github.com/Womsxd/MihoyoBBSTools/pull/146>
- <https://github.com/Womsxd/MihoyoBBSTools/pull/98>
- <https://github.com/Womsxd/MihoyoBBSTools/pull/97>
- <https://github.com/Womsxd/MihoyoBBSTools/pull/290>
- <https://github.com/Womsxd/MihoyoBBSTools/pull/291>

UIGF 文档：

- <https://uigf.org/zh/mihoyo-api-collection/hoyolab/login/qrcode_hoyolab.html>
- <https://uigf.org/zh/mihoyo-api-collection/hoyolab/login/password_hoyolab.html>
- <https://uigf.org/zh/mihoyo-api-collection/hoyolab/login/sms.html>
- <https://uigf.org/zh/mihoyo-api-collection/hoyolab/user/token.html>
- <https://uigf.org/zh/mihoyo-api-collection/other/authentication.html>

其他参考实现：

- <https://github.com/Veersion/dsh-mys-checkin>
- <https://github.com/Womsxd/mihoyo_login>
