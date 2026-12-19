# 正式业务开发进度

编码前读取 STD-01～14、总体架构及 PRD 采集规则。每批修改合并 master。

BE-01：官方周榜 HTTP 获取、HTML 解析、DEC-35 数量校验及首排名去重、未知字段、限流分类、结构化日志已编写。30 秒请求上限；16 MiB 响应安全上限为实施默认值，待真实样本验证。禁止重定向及隐式重试。尚未接入任务、原始数据及快照事务；120 秒任务总上限由 Worker 接入。固定样本测试已编写，未运行；真实 GitHub HTML 兼容性未验证。BE-02～19 待开发。此前阶段未验证事项继续保留。


## BE-CORE 开发计划与变更记录（2026-12-19）

以下为用户确认的执行策略，不代表业务已经实现或验收通过。原有 BE-01～19 编号及需求、架构、API 契约保持不变；批次为执行分组，不替代原任务编号。

### 计划及决策变更日志

| 编号 | 原执行方式 → 新执行方式 | 原因及影响 |
| --- | --- | --- |
| BE-PLAN-001 | 开发前全面专项审查 → 开发优先 | 加快真实业务交付，非阻塞审查后移 |
| BE-PLAN-002 | 分散推进 → 六批业务开发、集中测试、最终联调共八批 | 明确执行顺序，不改变需求范围 |
| BE-PLAN-003 | 分阶段全面测试审查 → 集中后处理 | 保留必要语法、导入、启动检查；数据损坏、事务一致性及开发阻塞问题立即处理 |
| BE-PLAN-004 | 逐批等待确认 → 前六批连续推进 | 仅实质性业务歧义或超出授权的变更需确认 |
| BE-PLAN-005 | 聊天中记录 → 所有计划、任务、优先级、技术决策、延期及状态变更同步记录仓库 | 支持中断恢复和负责人交接 |
| BE-PLAN-006 | 代码与记录可能分离 → 每批代码与对应进度文档同步提交 | 记录真实成果、测试状态、遗留问题、提交及合并结果；不虚报验收 |

### 当前开发计划

| 批次 | 范围 | 状态 |
| --- | --- | --- |
| 01 | BE-01～04：持久化任务调度、采集周期状态机、榜单快照及真实采集闭环 | 优先推进；已有实现需复用 |
| 02 | 采集管理、任务管理、日志、原始数据、失败重试 | 待推进 |
| 03 | 项目身份识别、归并、GitHub 项目资料增强 | 待推进 |
| 04 | 项目详情、README、历史趋势、历史归档 | 待推进 |
| 05 | 全局搜索、关键词匹配、排序及筛选 | 待推进 |
| 06 | 收藏管理、收藏列表及状态 | 待推进 |
| 07 | 核心业务综合测试、审查及问题修复 | 延后 |
| 08 | 前后端真实接口联调及最终验收 | 延后 |

### 待测试与待审查清单

| 编号 | 事项 | 处理阶段 | 状态 |
| --- | --- | --- | --- |
| QA-01 | 真实 GitHub 周榜采集验证 | 07 | 待验证 |
| QA-02 | PRD 需求覆盖率审查 | 07 | 待审查 |
| QA-03 | API 契约一致性检查 | 07 | 待审查 |
| QA-04 | 数据库约束与事务验证 | 07 | 待验证 |
| QA-05 | 并发、幂等、取消及重试验证 | 07 | 待验证 |
| QA-06 | 重启、休眠、时间回拨及跨周验证 | 07 | 待验证 |
| QA-07 | 项目身份归并及数据一致性 | 07 | 待验证 |
| QA-08 | 搜索准确性及性能测试 | 07 | 待验证 |
| QA-09 | README 缓存及异常场景 | 07 | 待验证 |
| QA-10 | Ruff、Pyright、pytest 全量检查 | 07 | 待执行 |
| QA-11 | 前后端真实 API 联调 | 08 | 待执行 |
| QA-12 | 后端代码质量与安全审查 | 07 | 待审查 |

延期原因统一为优先完成真实业务开发；不免除验收要求，原有未验证事项继续保留。单元测试随业务编写，集中执行；必要的阻塞性验证不得延期。

### 遗留问题与恢复入口

- BE-01 真实 HTML 兼容性、响应上限及固定样本测试仍待验证。
- 先前阶段性分支审查发现调度、任务队列和榜单查询已有部分实现；真实采集 Worker、原始数据持久化及快照与任务成功原子事务尚需核实并补齐。分支代码不等同于 master 已合并成果。
- 项目详情、搜索、收藏、采集及任务管理接口需核实并替换尚存的 501 占位实现，不使用 Mock 冒充真实业务。
- 恢复工作时先读取本文件、当前分支及提交状态，核对已完成代码后继续第一项未完成任务，避免重复开发。

### 文档维护与提交规则

复用现有文档：本文件维护计划、任务进度、遗留问题及变更日志；api-implementation-status.md 维护接口实现；database-implementation-status.md 维护数据库及迁移；backend-architecture.md 维护架构决策；backend-foundation-status.md 维护基础设施变更。

每次计划、任务新增/取消、优先级、技术方案或延期变更，记录编号、日期、原内容、新内容、原因、影响及处理计划。先记录计划再实施，完成后记录实际模块、测试 PASS/FAIL/SKIP/未执行、遗留问题及提交引用；代码和对应进度文档同批提交，遵循现有每批合并 master 规则，合并后记录来源、目标及结果。提交引用可在后续记录补充，不要求提交包含自身 SHA。未经验证不得标记验收通过。不得擅自修改已确认 PRD、架构及 API 契约。

本次仅记录计划与管理规则，未修改业务代码，未执行测试，未执行分支合并。


## BE-CORE 任务清单补齐（2026-12-19）

基线：master 47e2b5cc；通过 PR #10 同步至 feat/weekly-backend，合并提交 a225305ba11890424b5c420602f3f86e8418bc0f。保留原有代码。依据 PRD F01～F10、页面需求、追踪矩阵、数据库设计、API 契约及已有模块。BE-01～04 沿用已明确名称；仓库现有进度文档仅列 BE-02～19 待开发，未找到 BE-05～19 原始逐项名称，以下为候选范围映射，待 PROJECT-CTRL 核对原始分工，不视为重新编号或正式冻结。所有路径相对 /api/v1。

| 编号 | 业务范围 / 建议负责人 | 接口 | 依赖 | 实现状态 | 验收标准 |
|---|---|---|---|---|---|
| BE-01 | 官方周榜采集 / CORE | 内部采集服务 | HTTP adapter | 部分 | F07-02/04/05/06：真实响应、数量校验、首排名去重、异常分类 |
| BE-02 | 持久化任务调度 / CORE | POST /collection/run、POST /tasks/{task_id}/retry | DB、01 | 部分 | BE-AC-01/02/05：领取互斥、预算、超时、取消及恢复 |
| BE-03 | 周期状态机 / CORE | GET /collection/overview、/periods | 02 | 部分 | BE-AC-03/04/05：跨周、回拨、截止、补偿及首次豁免 |
| BE-04 | 快照及查询 / CORE | GET /weekly、/periods、/periods/missed | 01～03 | 部分；三个查询路由已接入 | F07-07/11、BE-AC-02：唯一快照与任务成功原子提交；真实历史及筛选 |
| BE-05 | 采集管理 / CORE | GET /collection/overview、POST /collection/run | 02～04 | 未实现业务路由 | F08-01/02/05：真实状态、手动门禁与确认 |
| BE-06 | 任务管理及日志 / CORE | GET /tasks、/tasks/{task_id}、/tasks/{task_id}/events、/tasks/{task_id}/raw/{raw_id}；POST /tasks/{task_id}/retry | 02～04 | 未实现业务路由 | F08-03/04/06/07/09：分页、脱敏、原始数据、幂等重试 |
| BE-07 | 项目身份归并 / CORE | GET /repositories/resolve | 04 | 部分：有效身份视图；归并服务待实现 | BE-AC-06/07：历史、收藏、会话保留；同名不同ID隔离 |
| BE-08 | 项目资料增强 / CORE | POST /collection/metadata/retry | 02、07 | 未实现业务路由 | BE-AC-08：部分失败保留有效字段，独立重试 |
| BE-09 | 项目详情 / CORE | GET /repositories/{repository_id} | 04、07、08 | 未实现业务路由 | F05-01/02：来源快照与最新资料分离 |
| BE-10 | README / CORE | GET /repositories/{repository_id}/readme；POST 同路径 /refresh | 02、07 | 未实现业务路由 | BE-AC-09、DEC-82/83：缓存、版本、手动优先、失败保留 |
| BE-11 | 历史统计与归档 / CORE | GET /repositories/{repository_id}/history、/periods、/periods/missed | 04、07 | 部分：归档查询已有 | F02、F05-09～11：有效快照统计、缺口不补零、历史不覆盖 |
| BE-12 | 全局搜索 / CORE | GET /search | 07～09 | 未实现业务路由 | DEC-80、DB-AC-16：多词AND、等级计数、稳定分页、万条500ms端到端 |
| BE-13 | 收藏 / CORE | GET /favorites；GET/PUT/DELETE /repositories/{repository_id}/favorite | 07、09 | 未实现业务路由 | F04、DEC-81：幂等、持久化、筛选排序、并发唯一 |
| BE-14 | AI 中文介绍 / AI 专项 | POST /repositories/{repository_id}/introduction/regenerate、/collection/introductions/retry | 02、07、10、17 | 未实现业务路由 | BE-AC-10/11：版本保护、失败保留、异步不阻塞 |
| BE-15 | AI 会话与上下文 / AI 专项 | /repositories/{repository_id}/sessions、/sessions/{session_id}、/sessions/{session_id}/model、/sessions/{session_id}/messages | 07、10、17 | 待专项核实 | BE-AC-12/15：项目隔离、预算、先保存问题 |
| BE-16 | AI 生成与 SSE / AI 专项（全局事件需协调） | POST /sessions/{session_id}/messages、/sessions/{session_id}/messages/{message_id}/regenerate、/generations/{generation_id}/stop；GET /generations/{generation_id}、/generations/{generation_id}/events、/events | 02、15、17 | 契约已有，流逻辑待实现 | BE-AC-13～16：终态唯一、断线恢复、原子替换 |
| BE-17 | 系统及模型配置 / SYSTEM 专项 | GET /system/status；/settings/general、/settings/github、/settings/github/test、/settings/collection、/settings/models 及其 test、selection、{model_id} 子路由 | DB、密钥适配器 | 部分：系统状态已有，配置待专项核实 | F09、DEC-57/89：掩码、草稿测试、在途保护 |
| BE-18 | 备份及导出 / DATA 专项 | GET /data/info、/backups、/backups/{backup_id}、/backups/{backup_id}/download、/data/export；POST /backups | DB、02、04 | 待专项核实 | F10-01/02、BE-AC-17：一致快照、无密钥、失败不回滚榜单 |
| BE-19 | 恢复与维护 / DATA 专项 | POST /restores/preview、/restores；DELETE /restores/preview/{preview_id}；GET /restores/{restore_id} | 02、18、SYSTEM | 部分：维护基础已有，恢复待实现 | B01～10、BE-AC-18～21：前置备份、校验、回滚、代次隔离 |

测试状态：以上各业务任务均未在本轮执行测试；BE-01～04 已有部分测试代码，不能视为通过。既有基础工程 18 passed 与契约生成验证见基础及 API 状态文档，不等同于业务验收。候选映射仅供总控确认，CORE 不自行开发 AI、系统设置、备份恢复。

遗漏及跨专项接口：全局 SSE 事件发布/重连、维护门禁及 data_epoch、后置任务可靠派发、密钥保护、磁盘不足、单实例、数据库迁移、历史身份归并对 AI/收藏影响、性能与前端联调，纳入现有任务和 QA-01～12，不另造 BE 编号。CORE 提供队列及业务事件，AI/SYSTEM/DATA 具体消费者由总控分配；未接入消费者不得标记成功。

第一批实施顺序：复用 queue、periods、policy、trending、parser、queries；补齐 Worker 与生命周期、原始数据持久化、项目最小身份、快照/任务/后置派发原子提交、手动触发最小入口。网络不持有写事务；完整管理查询留第二批。当前仅完成分支同步与候选任务梳理，未修改业务代码，未运行测试，第一批仍 IN_PROGRESS。

### 第一批增量记录（2026-12-19）

- BE-01/04：提交 64f804b3f90c1d266a48510e5e20313d55e9f8ef，collection/service.py 新增 archive_response，独立短事务保存完整响应、哈希、大小、HTTP 状态及获取时间，并更新运行中尝试的 fetched_at；解析失败时可保留已归档响应。
- 尚未连接 Worker，尚未完成快照原子提交、生命周期及手动入口；本增量不代表采集闭环完成。
- 测试、语法及启动检查均未执行，待后续验证；未合入 master。此次代码与文档为连续两次提交，后续应尽量同批原子提交。

### 第一批执行链路增量（2026-12-19）

- 3550483c：快照、临时身份、原始排名、周期终态、任务终态及后置派发同一事务。
- 31649234：Worker 接入真实采集、原始响应归档、120 秒超时、取消、失败及重试记录。
- 7967712d：应用启动恢复、轮询领取及退出取消；补充 clock 与 ready。
- 4ae4a1a7：POST /collection/run 持久化受理，返回 202；其余采集管理占位留第二批。
- 受现有文件更新接口限制，快照与 Worker 暂放对应模块 __init__.py，后续应迁移独立实现文件；代码与文档连续提交而非单次提交。另 cd0350e2 仅调整 collection 模块说明，无业务变化。
- 未执行语法、启动、单元或集成测试；尚需验证循环异常恢复、休眠识别（当前轮询间隔启发式可能误判）、时间回拨、临时身份与已确认身份衔接、取消竞争、限流及重试规则。后置消费者尚未接入。不得标记验收通过；第一批 IN_PROGRESS，暂未合入 master。

### 第一批阻塞问题修复（2026-12-19）

- 7a49feac：启动恢复完成后才开放 ready；调度异常进入维护而非静默退出；正常 Worker 耗时不直接计为休眠。跨周执行期间错过计划边界、真实休眠与回拨仍需验证。
- c252d738：手动失败不直接派发自动重试，避免手动执行消耗自动重试机会；完整调度预算规则仍待验证。
- 本轮未执行语法、导入、启动及事务测试，未完成取消竞争验证。第一批保持 IN_PROGRESS，不合并 master，不宣称验收完成；第二批尚未开始。

### 第一批必要验证门禁（2026-12-19）

- 54636a1f：调度补偿不将手动失败直接当作自动重试延迟依据；预算与补偿仍需运行验证。
- 静态核对：采集服务回调、原始数据归档、快照事务、队列领取及手动请求参数已核对；不等同于运行通过。
- 实际环境检查：Python 3.13.5、uv 可用；git ls-remote 访问 GitHub 失败（Could not resolve host: github.com），未能取得本地完整项目。
- 语法、导入、应用启动、事务、取消、重试、重启、跨周、真实采集与 API 查询均未执行；真实采集不得以模拟数据替代。
- 第一批仍 IN_PROGRESS，未达到提交总控验收门禁，不合并 master。遵循最新指令，必要验证通过后先交 PROJECT-CTRL 审核，再安排合并。

### 第一轮本地自动化测试反馈与修复（2026-12-19）

- 用户本地报告：45 个测试，43 PASS、2 FAIL、11 warnings。失败为 test_placeholder_is_not_success 与 test_lifespan_and_maintenance；非阻塞弃用警告延期。
- 3645996a：真实周榜及两个归档接口统一检查数据库和 ready，未启动或未就绪返回 503 MAINTENANCE，避免未执行 lifespan 时访问不存在的 database 属性产生 500。
- 1a1fda0b：保留真实未实现搜索接口 501/NOT_IMPLEMENTED 断言；新增未就绪三个查询接口 503 及真实初始化空库周榜 200、首周期、空快照、空条目及零计数断言。
- 27875625：正常启动 ready=true，进入维护 ready=false，单纯清除维护标志不恢复 ready，退出应用 ready=false；新增数据库初始化异常时系统状态可读、维护原因、无数据代次及业务 503 测试。
- 未删除、跳过或放宽原有测试；新增三个测试。未修改业务启动成功条件或 API 契约。修复后尚未执行测试，由用户本地 make test-server 复验；第一批仍 IN_PROGRESS，暂不合并 master。

### 第一轮代码质量反馈修复（2026-12-19）

- 用户本地报告：依赖安装成功，pytest 43 PASS/2 FAIL（45），Ruff Format 41 文件待格式化，Pyright 6 errors/0 warnings。前两项测试失败已在 00b6c250 及其前序提交修复，保留原测试并新增三个用例。
- f49655df：手动采集 API 将持久化字符串 ID 转为 UUID，对六种 TaskStatus 逐一匹配并拒绝非法状态；补充数据库非空门禁。
- 816ac88c：lifespan 使用显式 Database | None 局部变量并在非空分支恢复、启动及关闭；关闭后清除 app.state.database。
- 46cc86ad：三个 HTTP 异常处理器接受 Exception 并以 isinstance 收窄，不匹配时重新抛出；不使用 Any、ignore 或关闭检查。
- 9f69bf24、c1d6b817、06110b1c：对本轮三个生产文件进行人工导入顺序、长行及布局整理。历史基础设施文档已记录 Ruff/Pyright 遗留问题，但缺少本地逐条 Ruff 输出及基线对照，不能准确划分全部 41 文件；未执行 Ruff，不宣称格式化或 lint 全部通过。
- 本轮容器 git ls-remote 仍报 DNS 解析失败，ruff 不在 PATH。pytest、Pyright、Ruff 均待用户本地复验；不合并 master，不开始第二批，不处理非阻塞弃用警告。
