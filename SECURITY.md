# 安全说明

## 项目处理的敏感资产

- 米游社 Cookie / CookieToken / LToken；
- SToken、stuid、mid；
- HoYoLAB Cookie；
- 云游戏 `x-rpc-combo_token`；
- SMTP 用户名、密码或授权码；
- `MHY_SECRET_KEY` / `MHY_SECRET_KEY_RING`；
- 用户邮箱、UID、签到状态和审计日志。

这些凭据本质上等价于账号会话或邮件发送能力，必须按秘密信息处理。

## 加密存储政策

- 数据库中不得保存明文 Cookie、SToken、云游戏 Token 或 SMTP 密码。
- 秘密字段使用 `enc:v1:` + Fernet 认证加密。
- 主密钥通过 `MHY_SECRET_KEY` 或 `MHY_SECRET_KEY_RING` 环境变量提供。
- 只有签到执行、凭据校验或发送邮件前才在内存中短时解密。
- 数据库和密钥必须分开备份、分开授权；同时拥有二者等价于拥有全部账号会话。

## 禁止事项

- 不得把 `.env`、真实 Cookie、SToken、Token、SMTP 密码、数据库文件提交进仓库。
- 不得在日志、异常、邮件、API 响应、截图或 issue/PR 中输出秘密值。
- 不得把 token 拼进 Git remote URL。
- 不得默认反向代理米哈游密码登录主流程。

## 临时 YAML 风险

第一阶段为了复用 legacy runtime，执行签到时会把解密后的配置写入短期临时 `config.yaml`：

- 文件只存在执行期间；
- 尽量设置 `0600`；
- 执行结束后删除；
- 这不是长期存储，但仍是已知残余风险。

后续应重构 legacy runtime 为显式账号上下文，彻底消除明文落盘。

## 部署建议

- 生产环境必须配置 `MHY_SECRET_KEY` 和强初始管理员密码。
- 使用 HTTPS 反向代理暴露 Web 服务。
- 仅向熟人社群开放，必要时增加 IP allowlist/VPN/反向代理认证。
- 定期更换管理员/用户密码和 SMTP 授权码。
- 服务器磁盘、数据库备份和密钥备份都应限制访问。

## 泄漏响应

如果怀疑 Cookie/SToken/Token 或密钥泄露：

1. 立即停止服务或禁用受影响账号。
2. 让用户在米哈游/HoYoLAB 侧重新登录或重置会话。
3. 轮换 `MHY_SECRET_KEY`；旧密文需要重新录入或执行有计划的密钥轮换迁移。
4. 更换 SMTP 授权码和后台登录密码。
5. 检查审计日志、运行记录、服务器访问日志和仓库历史。
