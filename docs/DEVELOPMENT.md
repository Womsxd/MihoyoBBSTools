# 开发环境与命令

## 环境要求

- Python `>=3.11`（以 `pyproject.toml` 为准）。
- 推荐使用 `uv` 管理虚拟环境和锁文件。
- 不要把真实 Cookie、SToken、Token、SMTP 密码或 `.env` 提交进仓库。

## 初始化

```bash
uv sync --dev
cp .env.example .env
```

生成加密密钥并写入 `.env`：

```bash
uv run python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

`.env` 至少应包含：

```bash
MHY_SECRET_KEY=<生成的 Fernet key>
MHY_ADMIN_USERNAME=admin
MHY_ADMIN_PASSWORD=<初始管理员强密码>
MHY_ENV=development
MHY_DATABASE_PATH=./data/mhy.db
```

## 启动 Web 服务

```bash
uv run uvicorn --factory mhy_web.main:create_app --host 127.0.0.1 --port 8000 --reload
```

访问：<http://127.0.0.1:8000/>。首次启动会在没有任何管理员时用环境变量创建 bootstrap 管理员；登录后可在 <http://127.0.0.1:8000/admin> 创建普通用户或额外管理员。

生产环境不要使用 `--reload`，并必须通过 HTTPS 反向代理暴露服务。

## 测试与静态检查

```bash
uv run pytest
uv run python -m compileall -q mhy_web
node --check mhy_web/static/app.js
```

当前仓库没有统一的 lint 配置；上游 legacy 代码风格保持最小侵入，新增 `mhy_web/` 代码优先保证类型清晰、无秘密泄漏和测试覆盖。

## legacy CLI 兼容

上游 CLI 仍然可以按原 README 使用，但那是兼容路径，不是社区版目标形态。社区版 Web 执行通过 `RunnerManager` 生成短期临时 YAML 调用 legacy runtime。

## 浏览器 smoke test

涉及 UI 时：

1. 启动 Web 服务。
2. 打开 `http://127.0.0.1:8000/`。
3. 使用 `.env` 中的共享账号登录。
4. 创建一个使用假凭据的测试账号。
5. 确认列表展示凭据状态，但页面和网络响应不出现输入的 Cookie/SToken/Token 明文。

## 数据库

默认 SQLite 文件是 `data/mhy.db`，已在 `.gitignore` 中排除。删除数据库不会删除已提交代码，但会导致加密凭据记录丢失；如果没有备份密钥，密文也无法恢复。
