# 决策记录

## D-0001：保留 `master` 作为当前主干

- 日期：2026-12-05
- 状态：已采用
- 证据：`stride-ground/MihoyoBBSTools` fork 默认分支和上游 `Womsxd/MihoyoBBSTools` 主干均为 `master`。
- 决策：当前以 `master` 为主干分支，分支保护政策适用于 `master`；是否迁移到 `main` 另行决策。
- 影响：文档中的“主干”均指 `master`，不虚构存在 `main`。

## D-0002：Git transport 使用 `github-yjp` SSH alias

- 日期：2026-12-05
- 状态：已批准
- 批准证据：用户明确说明本机配置 `stride-ground` 的 SSH 别名 `github-yjp`，不要用 HTTPS 推拉。
- 决策：`clone/fetch/pull/push` 使用 SSH alias；HTTPS 只允许用于已获授权的 GitHub API/PR/分支保护操作。
- 禁止：把 token 写入 remote URL、仓库、日志或文档。

## D-0003：仓库本地 Git 身份

- 日期：2026-12-05
- 状态：已批准
- 批准证据：用户明确指定“本项目配置 git user 为 desktop，git email 为 yjpcrseukw@outlook.com”。
- 决策：仓库本地 `user.name=desktop`、`user.email=yjpcrseukw@outlook.com`。
- 发现其他作者身份时暂停并询问，不静默改写历史。

## D-0004：允许保留 AI 署名

- 日期：2026-12-05
- 状态：已批准
- 批准证据：用户明确说明“本项目保留 AI 署名”。
- 决策：本项目 commit 可以保留 `Generated with` / `Co-Authored-By` 等 AI 署名；push 前仍应检查是否存在敏感信息或非预期作者。

## D-0005：第一阶段选择 FastAPI + SQLite + 原生静态 UI

- 日期：2026-12-05
- 状态：已采用
- 理由：熟人社群 small service 需要快速落地；上游没有 Web 服务基础。FastAPI 提供轻量 API，SQLite 足够第一阶段使用，原生 UI 避免引入前端构建链。
- 替代方案：SQLModel/SQLAlchemy、Vue/React SPA、DaCapo 外部配置 UI。
- 影响：后续账号模型复杂化时可再评估 ORM 和独立前端。

## D-0006：敏感字段使用 Fernet `enc:v1:` 信封加密

- 日期：2026-12-05
- 状态：已批准
- 批准证据：用户明确要求“在环境变量中配置一个加密变量，对机密信息进行加密，需要使用时进行解密”。
- 决策：Cookie、SToken、云游戏 Token、SMTP 密码等敏感字段以 `enc:v1:` Fernet 密文落库；`MHY_SECRET_KEY`/`MHY_SECRET_KEY_RING` 通过环境变量提供。
- 边界：数据库与密钥必须分开备份；密钥丢失则密文不可恢复。

## D-0007：第一阶段允许短期临时 YAML 作为 legacy 兼容层

- 日期：2026-12-05
- 状态：已采用，带风险
- 理由：上游签到模块依赖 YAML/全局 config，直接复用可以最快交付手动签到能力。
- 约束：临时 YAML 只在 worker 执行期间存在，尽量设置 `0600`，执行后删除；它不是长期存储。后续必须重构为显式账号上下文。
- 风险：执行期间仍存在明文短时间落盘；该风险已在 [PROJECT_DISCOVERY](PROJECT_DISCOVERY.md) 和 [SECURITY](../SECURITY.md) 中记录。

## D-0008：依赖版本选择

- 日期：2026-12-05
- 状态：已采用
- 决策：直接依赖优先选择发布时间超过 7 天的稳定版本，并通过 `uv.lock` 冻结解析结果。FastAPI 使用 `0.165.0` 而非发布不足 7 天的 `0.165.1`。
- 影响：后续升级依赖时应检查发布日期和变更日志。

## D-0009：Web 登录账号采用 admin/user 两层角色

- 日期：2026-12-05
- 状态：已批准
- 批准证据：用户明确要求“把账号体系分两层。一层管理员。一层用户”，并要求 SMTP 与管理员通知只有管理员可见和设置。
- 决策：Web 登录账号存 SQLite，密码使用 PBKDF2-HMAC-SHA256 哈希；角色只有 `admin` 和 `user`。`admin` 可访问 `/admin`、SMTP/管理员通知和登录用户管理；`user` 只能使用签到账号功能。环境变量中的管理员凭据只用于无管理员时 bootstrap。
- 边界：这不是多租户隔离；所有登录用户仍能看到社群签到账号列表。


## D-0010：扫码默认使用 App-BBS 产品身份

- 日期：2026-12-05
- 状态：已采用，基于真实账号对照验证
- 证据：HYPContainer App 通道签发的 SToken 可通过 passport exchange 和 `getActionTicketBySToken`，但 BBS 社区签到稳定 `-100`；改用 `bll8iq97cem8` / client_type `2` / `bbs_cn` 的 App-BBS 扫码通道后，单接口返回 `retcode=0`，完整手动签到 `success`。
- 决策：API 和 UI 默认扫码通道为 `app_bbs`；UI 不再展示已知只能覆盖游戏签到、不能覆盖社区签到的 HYPContainer 通道。旧 `app` flow 仅为兼容已存在会话保留。
- 影响：扫码登录能力以真实签到成功为准，不把“扫码 confirmed”或“passport exchange 成功”误报为完整可用。


## D-0011：编辑已有账号时凭据修改必须显式确认

- 日期：2026-12-05
- 状态：已批准
- 批准证据：用户要求“编辑展示的凭据……默认置灰……在旁边放一个确认更改的小勾选框，需要显式勾上才能改写。防止用户错误改写。用户一般只需要改签到内容”。
- 决策：编辑账号前必须确认；编辑模式下凭据输入默认禁用。只有勾选“确认更改凭据”后，前端才解锁并允许提交凭据字段。服务端 API 同时要求携带 `credentials_confirmed: true`，否则拒绝任何携带 `credentials` 的 PATCH。
- 边界：该保护不改变“留空字段不修改”的既有语义；扫码自动绑定等内部受信任流程仍可调用 repository 层更新凭据。

## D-0012：UI 的 App 扫码入口特指 App-BBS 通道

- 日期：2026-12-05
- 状态：已批准，作为 D-0010 的消歧补充
- 批准证据：用户指出新旧通道“是一个提示词”，要求记入文档、说清楚、不要造成歧义。
- 决策：UI 文案 `App（推荐，含 SToken）` 提交的是 `flow=app_bbs`，即使用米游社 BBS 产品身份 `bll8iq97cem8` / client_type `2` / `bbs_cn` 的通道；它不是旧 HYPContainer `flow=app`。旧 HYPContainer flow 仅为兼容历史 session 在 API/schema 中保留，不在 UI 提供，也不应被理解为推荐入口。
- 影响：文档、测试和未来排障必须区分“UI 文案 App”与“内部 flow 名称 app/app_bbs”；不得只凭 UI 文案推断实际产品身份。


## D-0013：添加账号方式与签到任务采用显式层级

- 日期：2026-12-05
- 状态：已批准
- 批准证据：用户连续指出扫码绑定层级、扫码展示名、凭据提示、国服/国际服/云游戏/网页活动层级歧义。
- 决策：扫码授权与手动凭据填写在“添加账号”中平级；扫码必须能填写展示名。签到内容按父子层级展示：国服游戏、国际服游戏、国服云游戏、国际服云游戏各有总开关和具体子项；米游社社区签到与网页活动是独立顶层模块。
- 边界：UI 禁用子项只是防止误解的层级表达，不改变既有 task_config 数据结构；父开关关闭时保存的子项状态仍保留。
