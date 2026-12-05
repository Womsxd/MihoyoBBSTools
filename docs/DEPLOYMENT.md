# 部署说明（第一阶段 MVP）

## 本地/开发部署

```bash
uv sync --dev
cp .env.example .env
# 编辑 .env，填入 MHY_SECRET_KEY、MHY_ADMIN_USERNAME、MHY_ADMIN_PASSWORD
uv run uvicorn --factory mhy_web.main:create_app --host 127.0.0.1 --port 8000
```

## 生产部署最低要求

- `MHY_ENV=production`。
- 必须配置 `MHY_SECRET_KEY`；缺失时服务拒绝启动。
- 必须配置强 `MHY_ADMIN_PASSWORD`；它用于无管理员时 bootstrap 初始管理员。首次登录后应在 `/admin` 中创建受控用户并评估是否轮换初始密码。
- 使用 HTTPS 反向代理；session cookie 在生产模式标记为 HTTPS only。
- `data/mhy.db` 与密钥分开备份。
- 仅向熟人社群开放，建议使用 VPN、IP allowlist 或反向代理认证进一步收敛访问面。

## 环境变量

以 `.env.example` 为准。真实 `.env` 不得入库。

## 回滚

`0.x` 阶段数据库 schema 仍可能变化。升级前备份 `data/mhy.db` 和密钥；回滚代码时同时回滚数据库备份，避免 schema 不匹配。
