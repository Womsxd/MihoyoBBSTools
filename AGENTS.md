# MihoyoBBSTools 社区版项目操作规则

<!-- CONSTRAINTS:BEGIN -->
> ⚠️ **AI 署名约定**（AI Signature Policy）
> 记录于 2026-12-05。
> 约定：允许保留署名推送
> 修改约定请直接编辑本行；详细规则见 [GIT_GOVERNANCE](docs/GIT_GOVERNANCE.md)。
>
> ⚠️ **贡献者身份约定**（Author Identity Policy）
> 记录于 2026-12-05。
> 约定：本地提交使用 `desktop <yjpcrseukw@outlook.com>`；发现其他作者身份时暂停并询问。
> 修改约定请直接编辑本行；详细规则见 [GIT_GOVERNANCE](docs/GIT_GOVERNANCE.md)。
>
> ⚠️ **远端传输约定**（Remote Transport Policy）
> 记录于 2026-12-05。
> 约定：Git clone/fetch/pull/push 使用 SSH；本仓库使用 OpenSSH alias `github-yjp`；PR/API/分支保护等非 Git transport 操作如获授权，可使用 token + HTTPS。
> 修改约定请直接编辑本行；详细规则见 [GIT_GOVERNANCE](docs/GIT_GOVERNANCE.md)。
<!-- CONSTRAINTS:END -->

本文件只保存稳定约束、必读入口和文档地图。当前阶段、验证结果、批准状态、未决事项统一读写 [PROJECT_STATUS](docs/PROJECT_STATUS.md)，不要写进本文件。

## 每次任务开始时的最低阅读

1. 先读 [PROJECT_STATUS](docs/PROJECT_STATUS.md)。
2. 再按任务类型读下方文档地图中的专门文档。
3. 涉及凭据、加密、通知、扫码登录或签到执行时，必须读 [SECURITY](SECURITY.md)、[ARCHITECTURE](docs/ARCHITECTURE.md) 和 [RESEARCH](docs/RESEARCH.md) 的相关章节。
4. 文件存在、自评通过、用户沉默、超时或“看起来合理”都不是用户批准。

## 项目事实

- 本项目是 `Womsxd/MihoyoBBSTools` 的社区版 fork，目标用户是相互信任的熟人社群。
- 项目正在从 CLI/YAML 明文配置工具演进为“Web 管理台 + 加密凭据存储 + 串行签到执行 + 邮件通知”的 small service。
- 上游 CLI 能力仍然保留；第一阶段 Web 服务通过受控临时配置适配 legacy runtime。
- 默认主干分支是 `master`，因为 fork 和上游当前主干均为 `master`。
- 项目处理的是高价值账号会话凭据；Cookie、SToken、LToken、CookieToken、云游戏 Token、SMTP 密码都按秘密信息处理。

## 文档地图

| 目的/任务 | 先读 | 修改后记录到哪里 |
|---|---|---|
| 当前阶段、验证快照、未决事项 | [PROJECT_STATUS](docs/PROJECT_STATUS.md) | [PROJECT_STATUS](docs/PROJECT_STATUS.md) |
| 产品目标、范围、验收标准 | [PRD](docs/PRD.md) | 批准后实质变化先记录 [DECISIONS](docs/DECISIONS.md) |
| 调研结论、登录方案、风险与分阶段路线 | [RESEARCH](docs/RESEARCH.md) | 新调研证据追加或另建调研文档，并同步 DECISIONS |
| 架构、模块边界、数据流、凭据流 | [ARCHITECTURE](docs/ARCHITECTURE.md) | 结构变化时更新 |
| 环境、启动、测试、验证命令 | [DEVELOPMENT](docs/DEVELOPMENT.md) | 命令或流程变化时更新，验证快照写 PROJECT_STATUS |
| 测试策略与关键场景 | [TEST_PLAN](docs/TEST_PLAN.md) | 测试策略变化时更新，实际结果写 PROJECT_STATUS |
| 决策、批准证据、替代方案 | [DECISIONS](docs/DECISIONS.md) | 新决策或批准立即更新 |
| AI 署名、作者身份、push/merge、SSH/API 边界、分支保护 | [GIT_GOVERNANCE](docs/GIT_GOVERNANCE.md) | 政策和证据变化时更新 |
| commit message 规范 | [COMMIT_MESSAGES](docs/COMMIT_MESSAGES.md) | 规范变化时更新 |
| CI 触发、质量检查、远端保护要求 | [CI_CD](docs/CI_CD.md) | workflow 或政策变化时更新；实际运行结果不写回仓库 |
| 安全边界、敏感数据、泄漏响应 | [SECURITY](SECURITY.md) | 安全边界变化时更新 |
| 阶段审核门与裁剪理由 | [STAGE_GATES](docs/STAGE_GATES.md) | 审核门变化时更新 |

## 核心不变量

<!-- CONSTRAINTS:BEGIN -->
1. 不在仓库、日志、邮件、API 响应或截图中泄露 Cookie、SToken、Token、SMTP 密码、加密密钥或 `.env` 内容。
2. 敏感信息必须加密落库；只允许在执行签到、校验凭据或发送邮件前于内存中短时解密。
3. 不再把明文 YAML 当作长期存储；第一阶段临时 YAML 只能作为 legacy runtime 的短期兼容层，使用后必须删除。
4. 不虚构批准、验证结果、CI 状态、远端保护状态或扫码登录真实验证结果。
5. 默认使用中文 commit 摘要和正文，type 前缀保持英文机器可读；详细规范见 [COMMIT_MESSAGES](docs/COMMIT_MESSAGES.md)。
6. 不擅自 push、merge、发布、改写历史、删除分支、创建 release/tag 或修改远端仓库设置；这些操作按当次明确授权执行。
7. `AGENTS*.md` 约束区内任何变更都必须被用户明确点名或已批准提案覆盖；模糊指令不构成约束变更授权。
8. 不反向代理米哈游密码登录主流程；扫码登录优先，手动凭据兜底，云游戏捕获器后续单独评审。
9. legacy runtime 使用全局配置，签到执行必须串行；未重构为显式上下文前不得并发执行多个账号。
<!-- CONSTRAINTS:END -->

## Git 与提交约束

- 主干分支：`master`。
- 功能开发使用短期分支，经 PR 合入；政策上禁止直接 push `master`。
- Git clone/fetch/pull/push 使用 `github-yjp` SSH alias，不使用 HTTPS Git remote。
- push、PR、merge、分支保护和远端设置变更需当次明确授权。
- 提交前检查工作区、diff、作者身份、AI 署名和敏感信息。
- 本项目允许保留 AI 署名；署名格式和边界见 [GIT_GOVERNANCE](docs/GIT_GOVERNANCE.md)。

## 编码与验证

- Python 版本和依赖权威入口是 `pyproject.toml` / `uv.lock`。
- 开发命令以 [DEVELOPMENT](docs/DEVELOPMENT.md) 为准。
- 未运行不宣称通过；验证快照写 [PROJECT_STATUS](docs/PROJECT_STATUS.md)。
- 修改加密、凭据、通知或执行链路时，至少运行 pytest；涉及 UI 时进行浏览器 smoke test。

## 变更控制

对已批准产品范围、凭据模型、安全边界、Git 政策、commit 规范或架构边界的实质变化，先在 [DECISIONS](docs/DECISIONS.md) 记录决策；影响已批准基线时再建立 `docs/changes/CR-<id>.md`。用户明确授权的当次变更可作为批准证据。

## Definition of Done 与审核包

每次完成输出一页以内 Review Packet：完成内容和产物入口、验证与置信度、至多三项待决定、风险/未完成事项、当前审核门与下一步。
