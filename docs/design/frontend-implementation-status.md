# 前端业务开发进度

工作分支：`feat/weekly-frontend`。联调后端：`feat/weekly-backend`。

PROJECT-CTRL 已确认 FE-DEV-02～05 连续开发，不重新设计 UI，不使用 Mock 冒充真实接口，不合并 master。

| 任务 | 内容 | 状态 |
|---|---|---|
| FE-DEV-02 | 公共请求层及类型体系 | IN_PROGRESS |
| FE-DEV-03 | 系统状态及维护模式 | TODO |
| FE-DEV-04 | 周榜真实接口 | TODO |
| FE-DEV-05 | 历史归档及漏采周期 | TODO |

UI 分支包含关系此前已核对通过；视觉回归仍待执行。

接口目标：GET /api/v1/system/status、/weekly、/periods、/periods/missed；采集 overview/run 以实际后端实现为准，未实现标记待联调。

测试：类型检查、构建、单元测试、视觉回归、真实接口联调均 NOT_RUN。

本地验证：在 apps/web 执行 `npm run api:generate`、`npm run typecheck`、`npm run build`、`npx vitest run`；真实接口使用 feat/weekly-backend 启动服务后通过 Vite 代理验证。

下一步：实际实现 FE-DEV-02，完成后更新本文并提交代码。
