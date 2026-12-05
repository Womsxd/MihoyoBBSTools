# Git 治理

## 本地作者身份

本仓库本地身份由用户显式指定：

```text
user.name = desktop
user.email = yjpcrseukw@outlook.com
```

只修改仓库本地 config，不修改全局 git config。发现历史或待推送提交中存在其他作者身份时，暂停并询问用户；不得静默改写历史。

## AI 署名政策

本项目政策：**允许保留署名推送**。

允许示例：

```text
Generated with [Devin](https://devin.ai)
Co-Authored-By: Devin <158243242+devin-ai-integration[bot]@users.noreply.github.com>
```

边界：

- 允许署名不等于允许泄露秘密；提交前仍必须扫描 token、Cookie、SToken、SMTP 密码和 `.env`。
- 如果用户以后改变政策，必须先修改 `AGENTS.md` 顶部约束区和本文件，再按新政策执行。

## 远端传输

Git `clone/fetch/pull/push` 使用 SSH：

```text
git@github-yjp:stride-ground/MihoyoBBSTools.git
git@github-yjp:Womsxd/MihoyoBBSTools.git
```

- `origin`：用户 fork。
- `upstream`：上游仓库。
- 不使用 HTTPS Git remote 推拉。
- 不把 token 或密码写进 remote URL。
- 检查 SSH config 时只记录 alias 是否存在，不复制私钥路径或内容。

GitHub PR、issue、merge、分支保护等 API 操作在用户当次授权后可以使用 token + HTTPS。token 由本机凭据存储提供给命令进程，不得输出、写入仓库或保存到 remote URL。

## 分支与合并政策

- 主干分支：`master`。
- 功能开发使用短期分支，例如 `feature/web-foundation`。
- 政策上禁止直接 push `master`；通过 PR 合入。
- 远端保护的实际配置以 GitHub 现场查询为准；本文件只记录政策，不证明远端已经配置。
- 合并后是否删除分支由用户在当次 PR/merge 授权中决定。

## push 前检查

1. `git status` 和完整 diff。
2. 作者身份是否为 `desktop <yjpcrseukw@outlook.com>`。
3. commit message 是否符合 [COMMIT_MESSAGES](COMMIT_MESSAGES.md)。
4. 是否包含 AI 署名；本项目允许保留，但署名不应掩盖用户决策。
5. 是否包含秘密信息、真实凭据、`.env`、数据库或本机隐私路径。
6. remote 是否仍为 SSH alias。

## 分支保护目标

建议远端保护方向：

- 禁止 force push 和删除主干；
- 要求 PR；
- 在 CI 稳定后要求必需检查通过；
- 不要求无法完成的审批人数量，避免单管理员项目被锁死。

这些是目标政策，不代表当前远端已配置；实际配置必须用 GitHub API 现场查询确认。
