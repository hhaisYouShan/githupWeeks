# GitHub Weekly 后端总体架构 V1.1

> **2026-12-20 受控需求修订（已确认）**：F10/P07-05 简化为数据管理：数据库信息、导出一致性备份、导入覆盖恢复。取消独立备份列表、详情、下载记录、自动周期备份及保留策略、独立预检/取消/进度接口；JSON/CSV 榜单导出移出一期。恢复前内部保护、完整性校验、失败回滚、崩溃恢复、密钥隔离及 B01～B10 保留。数据库升级前内部安全保护不属于用户自动备份功能。保留原需求编号，F10-02 改为数据库信息（复用 F09-09）；原独立预览改为本地文件选择与覆盖确认，服务端在导入请求内完成校验。目标 API 为 GET /api/v1/system/database、GET /api/v1/backup/export、POST /api/v1/backup/restore；后者 multipart file + confirm=true，成功验证后返回 200，失败返回统一错误；恢复期间复用系统状态及维护门禁，不新增进度 API。现有代码与历史测试记录不因文档修订而改变；旧范围描述如有冲突以本修订为准。


- 日期：2026-12-18
- 状态：总体架构与技术栈已确认；详细设计与正式实现持续推进，取消独立 POC。
- 产品基线：[PRD](../product/PRD-V1.md)、[页面需求](../product/page-requirements.md)、[追踪矩阵](../product/requirements-traceability.md)、[Demo 清单](../design/demo-checklist.md)。
- 全新周榜项目，不兼容旧日榜代码、接口、数据库及历史数据。本文不改变产品规则或原开发任务编号。

## 1. 总体架构

Local-first 模块化单体，单 Python 进程、单 Uvicorn Worker、单 SQLite 数据库。前端 REST API + SSE；正式部署同源提供静态资源和 API，默认仅监听 loopback。后台 Worker 为逻辑执行单元，不独立部署。

```mermaid
flowchart TD
  Web[前端] --> API[FastAPI REST / SSE]
  API --> Biz[业务模块]
  Biz --> Queue[Scheduler / SQLite 持久化队列]
  Queue --> Workers[asyncio Workers]
  Biz --> DB[(SQLite)]
  Workers --> DB
  Workers --> GitHub[Trending / GitHub API]
  Workers --> LLM[DeepSeek / Ollama Provider]
  Workers --> Files[本地备份与日志]
```

## 2. 已确认技术栈

| 领域 | 技术 |
|---|---|
| Runtime / Web | Python 3.13 + FastAPI + Uvicorn |
| 数据库 | SQLite + SQLAlchemy 2.x + aiosqlite + Alembic |
| 校验与配置 | Pydantic 2.x + Pydantic Settings |
| 采集 | HTTPX + BeautifulSoup4 + lxml |
| 调度 | asyncio + SQLite 持久化任务队列 |
| AI | DeepSeek API（OpenAI Python SDK 兼容客户端）+ Ollama Python SDK + Provider Adapter + SSE |
| 工程 | uv + pyproject.toml + Ruff + Pyright |
| 测试 | pytest + pytest-asyncio + respx + HTML Fixtures |
| 接口 | OpenAPI + 自动生成 TypeScript API Client |
| 部署 | 本地单进程、单 Uvicorn Worker、单数据库 |

DeepSeek 兼容客户端仅调用 DeepSeek，不接入 OpenAI 模型服务。Ollama 独立适配。PRD 现有 OpenAI Compatible 通用服务配置能力仍为产品基线；其与仅指定两种服务的范围差异须由产品确认，不在本文擅自删除需求。具体依赖版本在正式工程安装及测试时锁定。SSE 实现库、结构化日志库及密钥存储机制在详细设计确定。

## 3. 模块边界

| Package | 职责 |
|---|---|
| system | 生命周期、健康检查、维护模式 |
| scheduler | 周期、定时、启动及唤醒补偿 |
| task | 持久化队列、领取、重试、取消、执行记录 |
| collection | 官方周榜获取、解析、校验 |
| snapshot | 不可变快照及历史查询 |
| repository | 稳定身份、资料、历史名称、归并 |
| analytics | 排名、Stars、上榜统计，严格遵循 PRD 指标 |
| search | 多关键词搜索、排序、分页 |
| favorite | 收藏及取消 |
| readme | 获取、缓存、版本更新 |
| ai_introduction | 中文介绍生成及更新 |
| ai_chat | 会话、上下文、消息、流式响应 |
| settings | 配置、模型、连接测试 |
| backup | 备份、恢复、导出 |

业务层通过适配接口访问 GitHub、LLM、数据库与文件系统；不强制简单模块采用完整 DDD 分层。

## 4. 采集与异步增强

定时、手动、启动/唤醒补偿 → Scheduler → 持久化任务 → HTTPX Fetcher → Parser → Validator → SQLAlchemy 事务提交 → 后置任务。

- 仅直接采集 https://github.com/trending?since=weekly，不从日榜推算，不固定项目数量。
- 保存原始响应、原始排名、通过校验的数据获取时间；异常页、空榜、身份解析失败及数量不一致按 PRD 拒绝。未知指标不填零。
- 同周期唯一成功快照，不覆盖；快照与任务成功状态原子提交。重启先检查已提交结果。
- 周期级预算、截止时间、手动任务冲突及补偿遵循 DEC-74～76 等现行规则，不另设隐式重试预算。
- 项目资料、身份归并、README、AI 介绍、统计在成功提交后独立执行；后置任务失败不回滚榜单。持久化后置任务或可恢复的派发记录避免提交后崩溃丢任务。
- Repository ID 归并保留历史、名称、收藏、会话，原始快照不变；资料字段保留最新有效值。周期新增 Stars 取 Trending 原值，一期不新增相邻快照差值指标（DEC-77～79）。

## 5. 数据与任务架构

逻辑数据域：采集周期/快照/条目/原始响应；项目/身份/名称；任务/尝试/预算；README/介绍；收藏/会话/消息；配置/密钥引用；备份/维护状态/日志索引。

历史快照与项目最新资料分离。SQLite WAL、外键、busy timeout、短事务、唯一约束、幂等控制；网络请求与模型推理不持有写事务。关键领取、快照提交、身份归并须明确事务边界。具体 Schema、索引及事务策略待设计。

Scheduler 与 Worker 使用 asyncio；队列持久化状态、优先级、重试预算、下次执行时间。采集全局串行，资料更新受控并发，AI 介绍与对话按 PRD 并发和优先级规则，备份恢复串行协调。启动恢复核对快照、在途任务及维护状态；维护期间拒绝新任务。单实例防护、取消与提交竞争、恢复细节待专项设计。

## 6. AI 架构

AI Introduction / AI Chat → Application Service（Prompt、Context、Session、Model Config）→ Execution Engine（并发、超时、取消、持久化、SSE）→ Provider Interface → DeepSeek / Ollama。

模型版本可配置，不写死；适配器统一调用、流式事件、连接测试及异常转换，保留能力差异。完整会话本地保存，发送上下文按预算裁剪；刷新或 SSE 断开不等于取消任务，进程退出按 PRD 标记中断；重新生成失败保留旧回答。密钥不返回前端、不写日志及备份。云端发送资料范围与本地模型差异按产品规则处理。

## 7. 工程布局（工程治理基线）

```text
Makefile
.nvmrc
apps/
  web/
    package.json
    package-lock.json
    src/services/generated/  # 按需生成 OpenAPI、TS 类型及客户端
  server/
    pyproject.toml
    uv.lock
    alembic.ini
    migrations/
    src/github_weekly/
      main.py
      bootstrap/
      modules/        # 第3节14个模块
      infrastructure/
        database/
        github/
        llm/
          base.py
          registry.py
          providers/
            deepseek.py
            ollama.py
        storage/
        security/
        logging/
      shared/
    tests/
      unit/
      integration/
      fixtures/
docs/architecture/
```

根目录 Makefile 统一编排；前端 Node.js 22 LTS + npm（独立 package-lock.json），后端 Python 3.13 + uv（独立 uv.lock），不使用根目录 npm workspace。运行时数据、备份、日志、密钥存放独立应用数据目录，不纳入 Git。OpenAPI 为 REST 契约来源，SSE 事件另定义并验证。客户端按需生成至 apps/web/src/services/generated，产物不提交，生成脚本及适配器模板提交。详见 [工程治理记录](project-structure-governance.md)。

## 8. 安全、恢复与技术边界

本地访问限制、Origin/Host 校验、密钥隔离、README 安全渲染、外部请求超时及安全重定向。备份使用一致数据库快照，恢复遵循维护模式、预备份、校验、回滚及启动恢复规则。具体方案待详细设计。

一期不引入微服务、Redis、消息中间件、独立数据库服务、浏览器采集、LangChain、LangGraph、LiteLLM、Agent Framework、RAG 或向量数据库；不自动导入第三方历史榜单。

## 9. 开源参考

- [github-trending-dataset](https://github.com/linmoxi33/github-trending-dataset)：采集、快照、指标及历史分析；CC0-1.0，复用前验证。
- [trending-on-github](https://github.com/host452b/trending-on-github)：Fetch/Parser/Snapshot 分离、Fixtures、原子写入；未识别许可证，仅参考设计。
- [saiki-mbs/archive](https://github.com/saiki-mbs/github-trending-archive)：周期组织；采集代码不可见。
- [antonkomarev/archive](https://github.com/antonkomarev/github-trending-archive)：补偿思想；仅日榜，不作为官方周榜来源。

不直接 Fork 或依赖第三方运行服务。已有调研为静态审查，非运行验证。

## 10. 后续设计计划

| 编号 | 工作 | 状态 |
|---|---|---|
| BA-01 | 总体架构 | CONFIRMED |
| BA-02 | 技术栈 | CONFIRMED |
| BA-03 | 独立 POC（验证并入正式模块开发） | CANCELLED |
| BA-04 | ER 图及 Schema | DESIGNED（逻辑设计已确认，物理验证待执行） |
| BA-05 | 迁移与事务 | DESIGNED（策略已设计，迁移实现及测试待执行） |
| BA-06 | 采集详细设计 | PENDING |
| BA-07 | 调度及状态机 | PENDING |
| BA-08 | 身份归并与增强 | PENDING |
| BA-09 | 统计与搜索 | PENDING |
| BA-10 | AI 服务 | PENDING |
| BA-11 | API 与 SSE 契约 | PENDING |
| BA-12 | 安全与密钥 | PENDING |
| BA-13 | 备份及恢复 | PENDING |
| BA-14 | 测试与验收 | PENDING |
| BA-15 | 综合评审与冻结 | PENDING |

BA 编号仅为架构工作跟踪，不替换现有开发任务编号。正式开发遵循 PRD 阶段门禁；本文不代表 Demo 验收、POC 或后端实现已完成。

## 11. 后端工程与代码规范

开发及验收必须遵循 [后端工程与代码规范 V1.0](../standards/backend-coding-standard.md)（STD-01～STD-14）。日志与中文注释为重点强制要求；统一采用 structlog 结构化日志及 Google Style Docstring。不纳入 Git 提交规范。

## 12. 数据库详细设计

已确认七个数据域、23张业务表，详见 [数据库详细设计 V1.0](database-design.md)。逻辑字段、约束、索引、事务、迁移与恢复策略以该文档为准。独立 POC 已取消；实际 ORM、迁移及运行验收尚未完成。
