# Commit Message 规范

## 格式

```text
<type>(<scope>): <中文摘要>

<中文正文：为什么改、改了什么、边界/影响>

验证：<验证命令与结果；未验证则说明原因>
Refs: <issue/decision/CR；没有可省略>
```

## 规则

- `type` 使用英文小写：`feat/fix/docs/style/refactor/test/chore/ci/perf/revert`。
- 摘要使用中文，说明对象和变化方向；禁止 `update`、`fix`、`misc` 这类无信息量摘要。
- 正文使用中文，至少说明为什么、改了什么、边界或影响。
- `验证：` 必填，写具体命令和结果；未验证必须说明原因。
- 本项目允许保留 AI 署名，但署名不能替代正文和验证记录。
- 不得包含 token、Cookie、SToken、SMTP 密码、私钥或真实私有配置。
- 混合变更尽量拆分提交；无法拆分时按主导语义选择 type。

## 示例

```text
feat(web): 增加加密账号凭据管理接口

社区版需要从明文 YAML 过渡到 Web 管理台。本次新增账号 CRUD、
凭据加密落库和 CSRF 保护，避免 API 回显 Cookie/SToken。

只覆盖手动凭据录入，不包含扫码登录；legacy 签到执行仍走串行
子进程适配层。

验证：uv run pytest 通过；node --check mhy_web/static/app.js 通过
```
