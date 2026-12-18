# PROJECT-STRUCTURE 工程治理实施及验收记录

日期：2026-12-18

## 1. 范围与已确认决策

基线：master `141508445de81b2ef4734fbeccdfe02327f48ca2`；专项分支 `chore/project-structure`。仅工程结构、配置和必要文档治理，不修改产品规则、页面业务、API 契约、后端业务源码、数据库 Schema 或既有测试。专项分支在合并后保留。

| 决策 | 实施结果 |
|---|---|
| 根工程管理 | Makefile 统一入口，移除根 package.json 与 npm workspace；应用独立管理依赖。 |
| Node.js | 根 .nvmrc 固定 22 LTS 主版本，apps/web engines 和 engine-strict 约束同一范围，CI 读取 .nvmrc。 |
| API Client | 复用 apps/web/src/services/generated；真实 FastAPI 导出、固定 openapi-typescript 7.8.0、模板生成；产物忽略。 |
| 文档治理 | 保留产品文档、技术设计和任务编号；修正 README、工程布局、依赖说明及生成状态。 |

阶段一至三为现状核对、方案及决策确认；本记录包含阶段四实施与阶段五验收证据。具体采用 CI 的既有工作流统一编排，不额外创造工作流或业务分支。

## 2. 实施明细

- 根 Makefile 提供 setup、setup-web、setup-server、dev-web、dev-server、api-generate、check-web、test-server、lint-server、format-check-server、typecheck-server、check-server、check 和 help 等目标。
- npm 锁在 apps/web/package-lock.json，uv 锁在 apps/server/uv.lock；CI 使用 npm ci、uv sync --locked。
- Vite 保持 5173，明确 loopback 监听，开发 /api 代理到 127.0.0.1:3001；后端仍为单 worker。
- API 生成脚本使用项目锁定的本地生成器，不使用临时 npx 下载。生成前可独立构建 Mock 前端；引入生成客户端的业务模块须先执行生成。
- 首次 Python 安装测试发现 SQLAlchemy asyncio 缺失 greenlet。通过 SQLAlchemy 官方 asyncio extra 声明补齐运行依赖；未改动业务代码或版本范围。
- 保留全部后端质量门禁，不通过禁用规则、删除测试或改业务逻辑规避失败。

## 3. 实际验证

环境：Node.js v22.24.0、Python 3.13.5、Vite 6.4.6、openapi-typescript 7.8.0，Linux。

| 验证项 | 结果 |
|---|---|
| npm ci（独立前端） | PASS |
| uv sync --locked（独立后端） | PASS |
| 前端未生成 API 时 typecheck、build | PASS |
| 真实 FastAPI 生成 OpenAPI | PASS，60 个不同 V1 operation ID |
| TypeScript schema、REST/SSE 适配器生成及 typecheck、build | PASS |
| 连续两次生成 SHA-256 比较 | PASS，四个产物一致 |
| 后端 pytest | PASS，18 passed，7 warnings |
| 实际启动 FastAPI、Vite | PASS，临时数据目录成功初始化 SQLite |
| 后端 /api/system/health、/openapi.json | HTTP 200 |
| 前端首页及 /api/system/health、/api/v1/system/status 代理 | HTTP 200；ready=false 为当前业务状态 |
| 后端 Ruff lint | 既有 FAIL，327 errors |
| 后端 Ruff format | 既有 FAIL，39 files would be reformatted |
| 后端 Pyright | 既有 FAIL，4 errors |
| 产品、业务与测试文件未改 | PASS，Git diff 核对 |

Ruff / Pyright 的基线检查在工程变更前已执行，修改后仍为同数量问题。完整质量检查不能标记 PASS；上述技术欠账交由后端专项修复，CI 继续按原有门禁报告失败，不作为工程结构改动已通过的虚假证明。pytest 依赖弃用警告也保留。当前仅工程治理验收通过，不代表 PRD 正式验收、正式接口业务联调、真实外部服务或生产部署完成。
