# 前端业务开发进度

工作分支：`feat/weekly-frontend`。联调后端：`feat/weekly-backend`。

PROJECT-CTRL 已确认 FE-DEV-02～05 连续开发，不重新设计 UI，不使用 Mock 冒充真实接口，不合并 master。

| 任务 | 内容 | 状态 |
|---|---|---|
| FE-DEV-02 | 公共请求层及类型体系 | IN_PROGRESS |
| FE-DEV-03 | 系统状态及维护模式 | IN_PROGRESS |
| FE-DEV-04 | 周榜真实接口 | IN_PROGRESS |
| FE-DEV-05 | 历史归档及漏采周期 | TODO |

UI 分支包含关系此前已核对通过；视觉回归仍待执行。

接口目标：GET /api/v1/system/status、/weekly、/periods、/periods/missed；采集 overview/run 以实际后端实现为准，未实现标记待联调。

测试：类型检查、构建、单元测试、视觉回归、真实接口联调均 NOT_RUN。

本地验证：在 apps/web 执行 `npm run api:generate`、`npm run typecheck`、`npm run build`、`npx vitest run`；真实接口使用 feat/weekly-backend 启动服务后通过 Vite 代理验证。

## 实际开发记录

- FE-DEV-02：IN_PROGRESS。http.ts 已实现响应信封校验、错误码/详情、网络异常、取消、Multipart 和下载；保留 request<T> 兼容接口。提交 458371c0edebf4a40b167b4fa63f3db5d264d9d4。生成类型迁移、统一 SSE、数据代次竞态保护及测试尚未完成。
- FE-DEV-03：IN_PROGRESS。新增 system.ts 真实状态 Service，提交 8c136f833d7b9a843dbb85dcc6db05e93a6325c5。全局状态、维护门禁、缓存清理尚未接入页面。
- FE-DEV-04：IN_PROGRESS。weekly.ts 增加 appearance、language、sort 类型化查询参数，提交 98d43b05c99333dd40e03f0b4d27a389e82048b9。页面绑定和采集联调待完成。
- FE-DEV-05：TODO。现有 periods/missed Service 保留，页面绑定待完成。

本轮未修改 UI，所有运行测试 NOT_RUN。下一步完成数据代次保护、类型迁移和页面真实接口绑定。

## 正式应用入口整合

- b9f553a451554edb23f62fb0edb9e319357340de：RepositoryList 复用 Demo 榜单布局、真实筛选排序统计、周期切换、搜索收藏接口。
- 3b6f63cefa9a9da20eb628064308f24fbc0b186c：App 恢复 Demo 全局导航、搜索、主题、侧栏，接入系统状态轮询和维护门禁、代次变化查询重置。
- 60db6b2034064bd8dcc1a6f0e3902554bf50afc9：main.tsx 改为正式 App，配置 Router 和 QueryClientProvider；WeeklyDemo 保留为设计参考。

FE-DEV-02～05 仍 IN_PROGRESS：尚需生成类型迁移、竞态验证、手动采集、归档分组和其他页面视觉整合。维护模式当前采用主内容区整体门禁，恢复操作例外待完善。所有运行测试 NOT_RUN，未确认视觉一致性。未合并 master。
