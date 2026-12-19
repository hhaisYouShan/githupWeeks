# GitHub Weekly 一期架构与任务评审

**评审基线**　2026-12-19 · `master@914d0ae3d13d2cea3a49cda21016d0fe7f0af697` · 本地单用户桌面版

**建议保留现有技术选型，调整交付顺序。** 下一次集成先证明用户能从空库采到第一期榜单、进入详情并在重启后找回收藏。采集重试、项目身份和后置任务决定了这条流程能否成立。AI、系统设置可以并行开发，综合回归继续保留。当前构建和主流程均有可复现的阻塞，不宜认定一期可验收。

## 1　产品与设计

[PRD 的产品范围](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/docs/product/PRD-V1.md#L18)与[页面主流程](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/docs/product/page-requirements.md#L70)相符。一期为本地单用户，F01～09 为 P0，F10 为 P1。周榜事实取快照，项目资料可更新。首页把最近可读榜单和当前周期分开显示，资料、介绍、备份失败不影响已提交榜单。这些规则建议维持。

| 需对齐的地方 | 发现与影响 | 建议处理 |
|---|---|---|
| 设计验收与正式开发 | [PRD 阶段顺序](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/docs/product/PRD-V1.md#L487)写明 Demo 验收冻结后正式开发。[Demo 清单](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/docs/design/demo-checklist.md#L4)仍有 78 项未勾选，[前端记录](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/docs/design/frontend-implementation-status.md#L31)已切换正式应用。 | 记录实际并行安排和已确认的 UI 范围。每条流程分别列出 Demo、真实前端、完整系统证据。未勾选只表明清单未记录通过。 |
| 验收追踪 | [D10-07](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/docs/design/demo-checklist.md#L117)要求 19 项专项验收。[矩阵](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/docs/product/requirements-traceability.md#L316)引用 AC-FINAL-17～19，[页面定义](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/docs/product/page-requirements.md#L1041)仅到 16。D10-02 还要求搜索、详情，[跨页映射](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/docs/product/page-requirements.md#L918)仅列 P01。 | 补齐在途模型保护、正常与延迟采集的用例定义或指向已有等价用例。把 P03 和 P04 加入 D10-02 路径。 |
| 维护与恢复 | [完整性检查失败](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/docs/product/page-requirements.md#L1038)也需要日志和安全恢复，但 [C07-E02/E03](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/docs/product/page-requirements.md#L589)仅写回滚失败。[DEC-46](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/docs/product/PRD-V1.md#L276)需预览备份时间，[RestorePreview](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/apps/server/src/github_weekly/api/schemas.py#L649)只有预览过期时间。 | 覆盖启动发现损坏、回滚失败两种场景。预览从已校验的 manifest 读取备份生成时间，导入其他机器的 ZIP 也可核对。 |
| 临时采集窗口 | [验收特例](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/docs/product/PRD-V1.md#L3)允许周六采集，[调度常量](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/apps/server/src/github_weekly/modules/scheduler/policy.py#L21)现为 6 天。正式截止是北京时间周六 00:00。 | 临时规则有明确依据。由 PROJECT-CTRL 确认结束后再恢复，联测设置、页面提示、当前未决周期、跨截止在途提交和首次豁免。已决算历史不重开。 |

## 2　前后端架构与真实行为

### 前端

[前端设计](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/docs/design/frontend-architecture.md#L55)把导航交给 Router，服务端数据交给 Query，界面偏好交给 Zustand。这个划分适合当前产品。需要优先解决两套请求实现、两套周榜组件和门禁覆盖范围。

- **构建失败，已复现。** [CI](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/.github/workflows/backend-check.yml#L20)先检查前端，再生成契约，但 [weeklyBoard](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/apps/web/src/services/weeklyBoard.ts#L1)已依赖生成文件。生成后仍有三个独立错误。采集管理把[单任务和批量受理](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/apps/web/src/features/collection/CollectionPage.tsx#L17)混在一个返回类型里，[重试参数](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/apps/web/src/features/weekly/CurrentCollection.tsx#L32)可能为 `undefined`，[周榜组件](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/apps/web/src/features/weekly/WeeklyResults.tsx#L7)引用的 `WeeklyPage.module.css` 缺失。正式构建先生成契约，再执行类型检查、Vitest 和打包。需要保留独立 Mock 构建时，将其入口与正式依赖隔开。
- **首页入口尚未统一，静态核对。** [正式路由](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/apps/web/src/app/App.tsx#L25)使用 [RepositoryList](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/apps/web/src/features/weekly/RepositoryList.tsx#L25)，无快照回退为 0 个项目，日期下拉过滤无快照周期，首页缺直接手动采集入口。新增的 CurrentCollection 和 WeeklyResults 尚未挂载。整合时保留原有收藏、详情和 AI 入口，保证默认页自动跟随本周成功，显式历史页保持不动。依据为 [P01](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/docs/product/page-requirements.md#L89)。
- **维护范围不完整，静态核对。** [App](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/apps/web/src/app/App.tsx#L19)只替换主区，侧栏 [ArchiveList](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/apps/web/src/features/archive/ArchiveList.tsx#L7)仍会请求数据。[普通请求](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/apps/web/src/services/http.ts#L69)直接返回 data，系统状态轮询单独处理 data_epoch。建议由应用顶层统一控制维护入口、取消旧请求和恢复后清理状态，验证旧响应不能覆盖新库数据。

### 后端

[单进程模块化单体](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/docs/architecture/backend-architecture.md#L8)、SQLite、持久化任务和 SSE 足以支撑当前范围。[快照事务](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/apps/server/src/github_weekly/modules/snapshot/__init__.py#L91)将成功状态与后置任务一并提交，方向正确。优先处理以下四个跨模块问题。

**A　等待重试时手动接管。** [DEC-20](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/docs/product/PRD-V1.md#L195)和 [P06-E01](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/docs/product/page-requirements.md#L254)区分等待重试和正在执行。非首次周期中，用固定时钟模拟计划采集超时，概览显示排队、无需确认、剩余 3 次。按[管理页](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/apps/web/src/features/collection/CollectionPage.tsx#L17)发送排队任务 ID，返回 409。去掉 ID 返回 202。手动任务再超时，时间推进 301 秒，剩余 3 次，但无下次重试时间，也无任务可领取。

[概览](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/apps/server/src/github_weekly/api/collection.py#L52)将排队任务也列为活动任务，[队列](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/apps/server/src/github_weekly/modules/task/queue.py#L110)仅允许替换运行中的任务。[失败处理](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/apps/server/src/github_weekly/modules/task/__init__.py#L93)跳过所有手动失败。首页与管理页应共用操作逻辑，只在服务要求确认时锁定并发送目标 ID。后端单独判断是否应再排自动任务，继续遵守首次豁免、窗口、限流与剩余预算。

**B　后置任务有派发，缺少执行。** [队列](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/apps/server/src/github_weekly/modules/task/queue.py#L168)创建项目资料、README、中文介绍、备份四类任务，[领取逻辑](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/apps/server/src/github_weekly/modules/task/queue.py#L126)只选择榜单采集。临时库派发一组任务后，四类均排队，领取结果为空。此时[手动刷新 README](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/apps/server/src/github_weekly/api/repository.py#L106)返回 409，违反[手动优先](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/docs/product/page-requirements.md#L197)。各模块要明确谁负责领取、执行、记录失败、重试、重启恢复。手动刷新须能使自动任务的旧响应失效。

**C　同一项目在不同模块有不同身份。** [数据库设计 TX-03](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/docs/architecture/database-design.md#L169)要求归并。用已建立重定向的临时数据模拟旧项目 A 归并至 B，收藏通过 A 查询能定位 B，但使用 A 新建会话返回 201 后，A 下有 1 个会话，B 下为 0。历史别名能打开详情，搜索同一别名却返回 0 项。这里验证的是归并后的读写行为，自动归并服务尚待完成。

[详情](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/apps/server/src/github_weekly/api/repository.py#L12)从[收藏路由](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/apps/server/src/github_weekly/api/favorite.py#L67)导入身份解析，[会话](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/apps/server/src/github_weekly/modules/ai_chat/session_service.py#L46)直接使用传入 ID。建议由 BE-CORE 在 repository 模块提供统一解析，收藏、会话、详情、搜索和后置任务使用最终身份。保留原始快照与消息来源。额外验证同名不同 ID 不串数据。

**D　搜索和收藏复用整期榜单查询。** [搜索](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/apps/server/src/github_weekly/api/search.py#L29)逐期加载项目，再在内存匹配和分页。[单期查询](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/apps/server/src/github_weekly/modules/snapshot/queries.py#L95)每次计算截至该期的历史统计。当前搜索漏掉历史名称，匹配等级也未按 [DEC-80](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/docs/product/PRD-V1.md#L86)区分项目名精确匹配和组织名匹配。建议先按最终项目身份、历史名称和最近一次有效上榜信息批量筛选、排序、分页，再读取当前页的展示数据，复测后再决定索引方案。

| 合成数据分布 | 两次搜索的接口耗时 | 相同数据集读取默认周榜一次 |
|---|---|---|
| 100 期 × 100 项 | 2,933 ms、2,947 ms | 94 ms |
| 400 期 × 25 项 | 12,070 ms、11,724 ms | 104 ms |

两个样本均为 10,000 个不同项目。进程内接口耗时已经超过 [NFR-03](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/docs/product/requirements-traceability.md#L139) 的 500 ms 端到端目标。此处为定位问题的小样本测量，未做正式浏览器性能验收。

另复现了[收藏分页](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/apps/server/src/github_weekly/api/favorite.py#L43)错误。21 个收藏，删除第 2 页唯一一项后再查第 2 页，接口返回总数 20、总页数 1、当前页 2、列表为空。[前端](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/apps/web/src/features/weekly/RepositoryList.tsx#L31)会隐藏分页并显示暂无项目。应按 [AC-FINAL-07](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/docs/product/page-requirements.md#L1051)返回有效末页并同步地址栏。

## 3　任务安排

[原计划](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/docs/architecture/business-implementation-status.md#L23)的采集、管理、资料、详情、搜索、收藏顺序总体合理。第 7 批综合验证和第 8 批最终联调可以保留。需要前移的是每次合并时对正在交付流程的验证，尤其是 QA-03、05、07、08 和 11 中直接影响该流程的场景。第一批已有 [QA 接手专项](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/docs/architecture/business-implementation-status.md#L180)的安排，可以沿用。

**管理记录需要对齐一次。** 本地 master 已依次合入 QA、CORE、FE、AI、SYSTEM，之后还有周榜提交。[前端表](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/docs/design/frontend-implementation-status.md#L5)仅列 FE-DEV-02～05，末段已有更新记录。[BE-05～19](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/docs/architecture/business-implementation-status.md#L73)仍为候选映射，[系统分工](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/docs/architecture/system-implementation-status.md#L25)将模型配置交给 AI，备份恢复后续由系统专项推进。建议 PROJECT-CTRL 核实 BE-17～19 和全局事件的归属，统一记录每条任务对应的负责人、依赖、合并版本、验证结果和未通过项。沿用既有编号。

### 建议的交付顺序

以下为排优先级的建议。文档未提供统一的人力投入和工期基线，因此不推算交付日期。

| 顺序 | 主责与并行工作 | 可验证的完成条件 |
|---|---|---|
| 先恢复构建 | FE 统一本地与 CI 生成顺序、修复 3 项错误。QA 使用干净副本。CORE 同时修复重试。 | 从锁文件安装，生成客户端、类型检查、Vitest、生产构建全部通过。 |
| 第一条用户流程 | FE-DEV-02～05、BE-01～06 与 QA 联调首页和采集管理。SYSTEM 同步系统状态与维护规则。 | 空库不自动采集，窗口内可手动启动，重复操作不重采。失败可接管并保留预算。成功后首页与历史可浏览，重启快照仍在。 |
| 项目身份与可读详情 | CORE 优先 BE-07～11，AI 复用统一身份。SYSTEM 完成 GitHub 配置和凭证。FE 同步详情、收藏与搜索。 | 资料或 README 失败不影响榜单。旧名可搜、同名不同 ID 隔离、旧链接写入会话可找回、收藏跨周保留。BE-12～13 在这一阶段复测性能和分页。 |
| AI 与系统并行收尾 | AI 负责模型配置、介绍、消息持久化、生成、停止及流式恢复。SYSTEM 负责凭证基础设施、维护、备份恢复。FE 对接真实状态。 | 问题只保存一次，停止与完成只有一个终态，刷新可恢复。验证备份失败不回滚榜单、恢复异常退出和回滚失败，覆盖 B01～B10。 |
| 集中验收 | PROJECT-CTRL 与 QA 执行第 7、8 批，复核临时窗口与正式规则。 | 补足真实 GitHub、真实模型、浏览器和 NFR，保留分层记录及未通过项。 |

## 4　验证范围

- 本次使用提交快照的独立副本和临时 SQLite。macOS 26.6.2 arm64，Node 22.18.0，Python 3.13.11。前端按锁文件离线安装，后端使用项目现有虚拟环境。未修改项目文件、分支、配置或原业务库。
- 后端 pytest 57 项通过、19 条警告。Pyright 分析 76 个文件，0 错误、0 警告。前端 Vitest 1 个文件、3 项通过，仅覆盖时间、数值和查询参数。生成契约后的 `npm run build` 在 TypeScript 检查阶段失败。
- 从实际 FastAPI 导出 OpenAPI，并和路由函数逐项比对。60 个 V1 操作中 26 个直接抛出 501 占位异常，分布为备份与数据 10、设置 6、会话与生成 5、事件流 2、批量重试 2、介绍重新生成 1。其他 34 个有实现路径，仍需逐项验收。例如[详情问答入口](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/apps/server/src/github_weekly/api/repository.py#L160)当前固定关闭，[发送消息](/Users/lihaishan/Desktop/openCodeAI/githupWeeks/apps/server/src/github_weekly/api/chat.py#L68)仍是占位。
- 额外场景经进程内 HTTP 请求及任务函数验证。模拟外部超时，使用合成快照和预置重定向。性能样本先读一次周榜，再分别查询 `proj09999 Python` 和 `proj08500 Python`，各命中 1 个项目，计时包含进程内 HTTP 请求和响应，不含数据准备、外部网络或浏览器渲染。
- 本轮没有访问真实 GitHub Trending、调用真实模型、执行真实备份恢复或浏览器端到端验收。项目历史中的人工验收结果保留其原有版本范围。
