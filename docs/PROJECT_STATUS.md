# 项目状态

## 当前阶段

- 阶段：阶段 1 MVP 已合入主干；下一阶段是真实签到/SMTP 验证与扫码登录 PoC。
- 当前开发分支：尚未创建；新工作应从 `master` 切短期分支。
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
- 新增 pytest 覆盖加密、API、凭据映射和通知路由。
- 新增治理与安全文档骨架。

## 验证快照（本地历史观察，不代表 CI 当前状态）

时间：2026-12-05，本机 Windows 工作区。

- `uv run pytest`：17 passed。
- `uv run python -m compileall -q mhy_web`：通过。
- `node --check mhy_web/static/app.js`：通过。
- `uv run python scripts/check_secrets.py`：通过。
- 浏览器 smoke test：登录页可渲染；管理员登录后能看到“管理员设置”入口，`/` 签到页不显示 SMTP/管理员通知；创建普通用户后，普通用户会被带回签到页且看不到管理员入口。早期 smoke test 用假凭据创建账号成功，列表只显示凭据状态，不显示秘密明文。

远端历史观察（2026-12-05，可能随后变化，复检需现场查询）：

- PR #1 已合入 `master`；GitHub checks：`test` 两个触发实例均通过，CodeQL/Analyze 通过。
- `master` 分支保护 API 现场查询结果：strict required check `test`、enforce admins、禁止 force push、禁止删除分支、要求 PR 但审批人数为 0。

## 未完成/风险

- 尚未用真实米游社账号执行扫码登录或真实签到。
- 扫码登录 API 尚未实现，属于阶段 2。
- legacy 临时 YAML 在执行期间仍有明文短时间落盘，详见 [SECURITY](../SECURITY.md)。
- SMTP 尚未连接真实邮件服务验证。
- `docs/GOVERNANCE_COVERAGE.json` 仍是未完成的机器审核骨架，不应解释为治理覆盖已完成。

## 下一步

1. 用真实但可控的账号验证一次手动签到和失败通知。
2. 开始阶段 2 扫码登录 PoC。
3. 在真实验证后决定是否把 legacy 临时 YAML 风险列为阶段 2 阻断项。
