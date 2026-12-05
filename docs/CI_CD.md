# CI/CD 政策

## 目标

- PR 和主干推送时运行自动化测试。
- 防止明文秘密、Python 语法错误和前端 JS 语法错误进入主干。
- 远端分支保护的实际配置以 GitHub 现场查询为准，本文件不证明已经配置。

## 当前检查方向

1. `uv sync --dev`。
2. `uv run pytest`。
3. `uv run python -m compileall -q mhy_web`。
4. `node --check mhy_web/static/app.js`（若 runner 有 Node）。
5. 简单秘密扫描和 `.env`/数据库入库检查。

## 边界

- 上游 legacy Docker 发布 workflow 是继承内容，不代表社区版发布策略已经确定。
- 不在 CI 中执行真实米哈游签到或使用真实账号凭据。
- GitHub Actions checkout 使用平台默认 HTTPS token 属于 CI runner 内只读 checkout 的显式例外；本项目开发机 Git push/pull 仍使用 SSH alias。

## 分支保护目标

在 CI 稳定后，建议对 `master` 配置：

- 禁止 force push；
- 禁止删除分支；
- 要求 PR；
- 要求必需的测试检查通过。

是否需要审批人数量由管理员根据实际协作人数决定，避免单管理员项目被自己锁死。
