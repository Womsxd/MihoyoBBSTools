# 项目状态

## 当前阶段

- 阶段：阶段 1 MVP 和阶段 2 扫码登录核心闭环已合入主干；阶段 3 邮件通知、行为审计和账号归属提示正在 `feature/audit-ownership` 收尾。
- 当前开发分支：`feature/audit-ownership`。
- 主干分支：`master`。
- 本文件只记录仓库/人工控制状态和带时间戳的历史验证观察；CI、远端分支保护、open PR 等外部可变事实需要现场查询。

## 已批准范围

- 按 [RESEARCH](RESEARCH.md) 开始项目。
- 第一阶段优先 Web 管理台、手动凭据、加密存储、账号展示名、任务勾选、邮件通知基础。
- Git 身份使用 `desktop <yjpcrseukw@outlook.com>`。
- 本项目允许保留 AI 署名。
- Git push/pull 使用 `github-yjp` SSH alias。

## 已完成（本分支工作区）

- 安装并链接 `ai-project-discovery`、`agents-md-authoring`、`author-drift-guard`、`ai-signature-guard` 到多个 agent 技能目录。
- fork 已通过 SSH clone，本地仓库身份已配置。
- 新增 `mhy_web/` FastAPI MVP：
  - 管理员/用户两层登录 session；
  - CSRF 写保护；
  - 账号 CRUD；
  - 凭据加密落库；
  - 任务勾选配置；
  - 独立 `/admin` 管理员页中的 SMTP/管理员通知设置；
  - SMTP 测试邮件接口；
  - 串行 legacy 签到执行适配；
  - 原生 HTML/CSS/JS 管理界面。
- 新增 pytest 覆盖加密、API、凭据映射、通知路由、QR 登录、V2 exchange、SQLite 并发回归和 legacy 凭据回写保护。
- 新增治理与安全文档骨架。

## 验证快照（本地历史观察，不代表 CI 当前状态）

时间：2026-12-05，本机 Windows 工作区。

- `uv run pytest`：35 passed。
- `uv run python -m compileall -q mhy_web`：通过。
- `node --check mhy_web/static/app.js`：通过。
- `uv run python scripts/check_secrets.py`：通过。
- 浏览器 smoke test：登录页可渲染；管理员登录后能看到“管理员设置”入口，`/` 签到页不显示 SMTP/管理员通知；创建普通用户后，普通用户会被带回签到页且看不到管理员入口。早期 smoke test 用假凭据创建账号成功，列表只显示凭据状态，不显示秘密明文。
- 真实扫码 smoke test：第一次 HYPContainer 通道 confirmed 且能换票，但 BBS 社区签到稳定 `-100`；第二次 App-BBS 通道 confirmed 后，BBS 签到单接口 `retcode=0`，账号 2 完整手动签到运行记录为 `success`。第一次通道创建的重复 smoke 账号已按用户批准从本地开发库删除。
- UI/API 防误改验证：编辑账号需确认；编辑模式凭据默认锁定；PATCH 未带 `credentials_confirmed` 的凭据修改返回 400，显式确认后才允许加密更新。UI 文案 `App（推荐，含 SToken）` 明确对应 `flow=app_bbs`，不是旧 HYPContainer `flow=app`。浏览器 smoke 中还发现静态 JS 缓存会导致旧 UI 继续运行，已为 JS/CSS 增加版本参数。扫码授权已并入添加账号卡片并支持展示名；任务勾选已按国服/国际服/云游戏父子层级和独立网页活动展示。
- 秘密落库检查：真实扫码后的 Cookie/SToken 均以 `enc:v1:` 保存；数据库原始字节和运行记录输出中未发现被跟踪的秘密明文。
- 阶段 3 本地验证：failure/captcha/credential_expired/success/digest 的邮件路由、限流和文案分层由自动化测试覆盖；真实 SMTP 已发送过测试邮件、failure 事件和每日摘要。用户邮件现在只包含账号、用户可理解结果和建议操作；管理员邮件才包含模块和脱敏内部上下文。
- 浏览器 smoke：管理员审计页可见增删改记录，当前账号对象显示为展示名；查询/登录默认折叠；非本人或创建者未知账号编辑需要二次确认，取消不会进入编辑，确认后允许编辑。

远端历史观察（2026-12-05，可能随后变化，复检需现场查询）：

- PR #1 已合入 `master`；GitHub checks：`test` 两个触发实例均通过，CodeQL/Analyze 通过。
- `master` 分支保护 API 现场查询结果：strict required check `test`、enforce admins、禁止 force push、禁止删除分支、要求 PR 但审批人数为 0。

## 未完成/风险

- legacy 临时 YAML 在执行期间仍有明文短时间落盘，详见 [SECURITY](../SECURITY.md)。
- 每日摘要当前是滚动 24 小时摘要，在签到运行后触发且约每日最多一封，也可手动触发；固定时间调度仍属于后续自动调度阶段。
- `docs/GOVERNANCE_COVERAGE.json` 仍是未完成的机器审核骨架，不应解释为治理覆盖已完成。

## 下一步

1. 合并阶段 3 收尾分支后，决定下一阶段优先做自动调度、legacy 执行上下文重构，还是云游戏 Token 辅助。
2. 如需验证修正后的用户简版邮件真实投递，可在避免邮件轰炸的前提下单独发送一次样例；当前分层文案已由自动化测试覆盖。
