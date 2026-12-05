# 架构说明

## 当前形态

仓库同时包含两层：

1. **legacy 签到 runtime**：上游遗留的扁平 Python 模块，例如 `main.py`、`gamecheckin.py`、`mihoyobbs.py`、`cloudgames.py`。
2. **社区版 Web 服务**：`mhy_web/` 包，提供管理员/用户两层登录、账号管理、加密凭据、管理员专用通知配置、串行执行适配和简单 Web UI。

## 模块边界

```text
mhy_web/
  main.py          FastAPI app factory、路由、依赖组装
  settings.py      环境变量配置
  security.py      Fernet 加密、解密、脱敏
  db.py            SQLite schema 与连接
  repository.py    账号、通知设置、运行记录持久化
  auth.py          session、角色检查和 CSRF
  users.py         Web 登录用户、密码哈希和 admin/user 角色
  notifier.py      SMTP 邮件发送与通知路由
  runner.py        legacy runtime 串行执行适配
  legacy_entry.py  子进程入口，把 legacy 结果转成结构化 JSON
  static/          无构建步骤的原生 HTML/CSS/JS 管理台
```

## 数据流

### 凭据写入

```text
UI/API plaintext input
  -> 编辑已有账号时必须显式确认 credentials_confirmed
  -> repository 立即调用 SecretBox.encrypt_secret
  -> SQLite 只保存 enc:v1:<fernet-token>
  -> API response 只返回 has_* 状态，不回显秘密值
```

编辑语义：添加账号时凭据可编辑；编辑已有账号时 UI 默认锁定凭据字段。未勾选“确认更改凭据”时前端不提交 `credentials`；即使绕过前端，PATCH API 也会拒绝未带 `credentials_confirmed: true` 的凭据修改。勾选后仍保持“留空字段不修改”的语义。

### 签到执行

```text
手动触发 API
  -> RunnerManager 单 worker 串行执行
  -> 读取账号并解密到内存
  -> 组装 legacy config
  -> 写入短期临时 config.yaml
  -> 子进程执行 mhy_web.legacy_entry
  -> 解析结构化结果
  -> 回读可能被 legacy 刷新的凭据并重新加密保存
  -> 删除临时目录
  -> 写 run_records / accounts.last_status
  -> 按事件类型发送用户简版邮件和管理员详版邮件
  -> 需要时发送滚动 24 小时管理员摘要
```

临时 YAML 是第一阶段兼容层，不是长期凭据存储。后续应把 legacy runtime 重构为显式账号上下文，消除明文落盘。

## 审计与归属

- 登录、账号查询和账号增删改会写入 `audit_logs`；管理页默认突出增删改，查询/登录折叠展示。
- 账号记录 `created_by`；这只是归属提示和审计上下文，不是权限边界。
- 审计对象优先保存并展示账号显示名称，避免管理员只看见无意义的数据库 id。
- 展示名唯一性由服务端在手动创建、编辑和扫码授权创建时统一校验。

## 安全边界

- `MHY_SECRET_KEY` / `MHY_SECRET_KEY_RING` 是解密不可缺少数的秘密，只能存在于环境变量或部署 secret 系统。
- 数据库泄露时不应直接泄露明文会话凭据。
- 同时拥有数据库和密钥等价于拥有全部账号会话，因此二者必须分开备份和授权。
- SMTP 密码使用同一加密机制；优先推荐环境变量。
- 邮件和运行记录只保存脱敏错误摘要，不保存完整 Cookie/Token。

## 并发约束

legacy runtime 依赖全局 `config.config` 和 `config.config_Path`。在重构完成前：

- 只允许一个签到 worker；
- 不允许并发执行多个账号；
- Web API 可以并发接收请求，但实际签到进入串行队列。

## 技术选择

- FastAPI：轻量 API 与服务端静态 UI。
- SQLite + 标准库 `sqlite3`：第一阶段足够小，避免过早引入 ORM 复杂度。
- 原生 HTML/CSS/JS：熟人小团队场景下避免前端构建链。
- cryptography Fernet：提供认证加密和 key ring 轮换基础。

这些选择不是永久约束；如果账号模型、查询和迁移变复杂，可以在后续决策中切换到 SQLAlchemy/SQLModel。
