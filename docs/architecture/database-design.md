# GitHub Weekly 数据库详细设计 V1.0

> **2026-12-20 受控需求修订（已确认）**：F10/P07-05 简化为数据管理：数据库信息、导出一致性备份、导入覆盖恢复。取消独立备份列表、详情、下载记录、自动周期备份及保留策略、独立预检/取消/进度接口；JSON/CSV 榜单导出移出一期。恢复前内部保护、完整性校验、失败回滚、崩溃恢复、密钥隔离及 B01～B10 保留。数据库升级前内部安全保护不属于用户自动备份功能。保留原需求编号，F10-02 改为数据库信息（复用 F09-09）；原独立预览改为本地文件选择与覆盖确认，服务端在导入请求内完成校验。目标 API 为 GET /api/v1/system/database、GET /api/v1/backup/export、POST /api/v1/backup/restore；后者 multipart file + confirm=true，成功验证后返回 200，失败返回统一错误；恢复期间复用系统状态及维护门禁，不新增进度 API。现有代码与历史测试记录不因文档修订而改变；旧范围描述如有冲突以本修订为准。


> **临时验收规则（2026-12-19，BE-01～BE-04）**：正式规则仍为北京时间周一 09:00 至周六 00:00 前；本次验收临时延长至周日 00:00 前（左闭右开）。周六允许手动采集；周一自动触发、重试预算、并发、在途跨截止提交等规则不变。涉及截止的 DEC-14/21/23/48、AC-R04/R05、AC-FINAL-01 及页面提示，验收期间将周五最后一刻/周六截止分别替换为周六最后一刻/周日截止。PROJECT-CTRL 确认验收结束后恢复正式规则。已决算历史周期不重开；当前 pending 周期启动/调度时同步截止。已豁免或漏采的验收库使用独立新测试数据目录，不删除原库。设置接口仍为 501，正式 Saturday 类型契约暂保留，验收不涉及设置接口。

状态：总体方案已由用户确认；详细设计为开发基线，待实际迁移和 正式开发测试验证。
依据：[PRD DEC-01～91、DATA-01～14](../product/PRD-V1.md)、[后端架构](backend-architecture.md)、[代码规范](../standards/backend-coding-standard.md)。
全新周榜数据库，不兼容日榜。SQLite + SQLAlchemy 2.x + aiosqlite + Alembic，单实例、单 Worker。7 个数据域、23 张业务表，不含 alembic_version。禁止将密钥存入业务库。

## 1. 字段约定

以下为完整逻辑字段清单。T=TEXT，I=INTEGER，B=BLOB，J=TEXT JSON（CHECK json_valid），U=TEXT UUID，D=TEXT ISO 日期，M=INTEGER UTC 毫秒。PK 主键，FK 外键，UK 唯一，? 可空，其余 NOT NULL。UUID 由应用生成，时间由应用显式写入；布尔 I 限 0/1，计数非负，未知指标 NULL。枚举使用 TEXT CHECK；JSON 使用 Pydantic 校验结构，不存秘密。所有 FK 默认 ON DELETE RESTRICT，明确例外见第 9 节。字段名使用 snake_case。状态时间不能以系统回拨作为撤销依据，耗时使用单调时钟。

## 2. 采集与历史（4 表）

### collection_periods
- id U PK；period_key T UK（ISO week-year）；period_start_date D UK（北京时间周一）；scheduled_at M；deadline_at M；status T；is_first_period I default 0；initial_auto_used I default 0；retry_used I default 0；next_retry_at M?；finalized_at M?；created_at M；updated_at M。
- status: pending/success_normal/success_delayed/missed/exempt。CHECK retry_used BETWEEN 0 AND 3，scheduled_at < deadline_at；首次周期标志唯一（partial unique）。运行、等待重试、耗尽由任务和预算派生。启用前不生成漏采；首次手动失败不自动重试。
- 周一09:00至周六00:00左闭右开 Asia/Shanghai；实际启动扣初始机会或重试预算，手动不扣；未启动取消不扣，已启动不退。终态不因时钟回拨撤销。

### weekly_snapshots
- id U PK；period_id U FK collection_periods UK；task_id U FK tasks UK；raw_data_id U FK collection_raw_data UK；source_url T；captured_at M；committed_at M；raw_item_count I；parsed_item_count I；parser_version T；collection_type T(normal/delayed)；created_at M。
- CHECK raw_item_count > 0 AND raw_item_count = parsed_item_count。原始响应与任务尝试必须属于同一任务，由事务验证。captured_at 为通过校验的获取时间；提交成功才算成功。正常计划首次未经业务排队启动为 normal，其余 delayed。
- 成功快照不可更新删除；恢复覆盖是唯一授权的整体替换。

### weekly_snapshot_items
- id U PK；snapshot_id U FK weekly_snapshots；repository_id U FK repositories；original_rank I；original_full_name T；original_url T；original_description T?；original_language T?；stars_total I?；forks_total I?；stars_period I?；created_at M。
- UK(snapshot_id,original_rank)，rank > 0，指标非负或 NULL。解析数量校验后按原始仓库名去重保留首排名；后续身份归并通过重定向逻辑去重，历史行不更新。原始排名不重新编号。展示数量按最终身份计数。

### collection_raw_data
- id U PK；attempt_id U FK task_attempts；source_url T；http_status I；content_type T?；content_encoding T(identity/gzip)；response_body B；content_hash T；content_size I；fetched_at M；created_at M。
- SHA256 针对压缩前原始字节，size 为原始大小。保留取得的成功或失败响应，不含请求鉴权头；失败无响应则无记录。存储及读取校验哈希。原始响应不得覆盖；gzip 为初始实现选择。

## 3. 项目资料（4 表）

### repositories
- id U PK；github_repository_id I? UK（非空正数）；current_full_name T；current_owner T；current_name T；current_url T；identity_status T(provisional/confirmed/merged)；availability_status T(unknown/available/inaccessible/deleted)；availability_checked_at M?；created_at M；updated_at M。
- confirmed 必须有 GitHub ID；provisional/merged 不占用 GitHub ID。临时名称规范化后仅活动临时身份唯一，使用 lower(current_full_name) 部分唯一索引；不得以名称合并不同已知 ID。名称冲突且身份不明时保留临时身份，可靠证据后归并；旧地址歧义时不自动定位。
- 404 不直接等于删除；超时/限流不覆盖最近有效可用性结论。

### repository_names
- id U PK；repository_id U FK repositories；full_name T；normalized_name T；owner T；name T；first_seen_at M；last_seen_at M；UK(repository_id,normalized_name)。
- 名称全局不唯一。归并取最早发现与最近发现时间，搜索按最终身份去重。

### repository_metadata
- id U PK；repository_id U FK repositories；field_name T；value_json J?；value_observed_at M?；fetch_status T；last_checked_at M?；request_revision I default 0；error_code T?；UK(repository_id,field_name)。
- 字段白名单 description/language/stars/forks/license/topics/avatar_url/homepage/default_branch/github_created_at/github_updated_at；类型分别由 Pydantic 约束。fetch_status: pending/running/succeeded/failed/rate_limited/inaccessible/not_found/interrupted。
- 最新请求版本门禁；部分成功按字段提交，失败保留旧有效值及时间。明确有效空值与未知/失败区分。Stars/Forks 当前资料不覆盖历史。

### repository_redirects
- source_repository_id U PK FK repositories；target_repository_id U FK repositories；merge_reason T；merged_at M；task_id U FK tasks。
- CHECK source != target；目标必须为非 merged 最终身份；归并事务压平已有指向源的重定向，禁止环。不同已知 GitHub ID 禁止归并。源项目保留供历史 FK 使用。

## 4. 持久化任务（3 表）

### tasks
- id U PK；task_type T；status T；priority I default 0；trigger_type T；period_id U? FK collection_periods；repository_id U? FK repositories；parent_task_id U? FK tasks；idempotency_key T UK；payload_json J；scheduled_at M?；available_at M；started_at M?；finished_at M?；cancel_requested_at M?；error_code T?；error_message T?；created_at M；updated_at M。
- task_type: collection/metadata_refresh/readme_refresh/introduction_generate/chat_generate/backup/restore。
- trigger_type: scheduled/manual/retry/startup/wakeup/post_collection/configuration/pre_restore/pre_migration。
- status: queued/running/succeeded/failed/cancelled/interrupted。终态不可反转。等待重试为周期 next_retry_at 与后续 queued 任务的派生状态，不将已失败任务重新置为 running。每次真实重试新建任务并关联 parent_task_id，幂等键包含业务操作标识而非仅项目 ID。
- collection 必须有 period_id；项目增强及聊天任务必须有 repository_id。按 task_type 对 running 建部分唯一索引，分别限制 collection/chat_generate/introduction_generate 为 1；备份恢复通过维护门禁串行。领取事务同时检查聊天优先级、周期窗口、预算、已有快照及维护状态。

### task_attempts
- id U PK；task_id U FK tasks；attempt_no I；status T(running/succeeded/failed/cancelled/interrupted)；budget_consumed I default 0；budget_kind T(none/initial/retry)；started_at M；fetched_at M?；committed_at M?；finished_at M?；duration_ms I?；error_code T?；error_message T?；UK(task_id,attempt_no)。
- 一期每次任务实际启动一条执行尝试；排队取消无尝试。budget_kind 与 budget_consumed 一致；领取、扣减及尝试插入同事务。不得隐式叠加 HTTP 重试绕过预算。

### task_events
- id I PK AUTOINCREMENT；task_id U FK tasks；attempt_id U? FK task_attempts；event_type T；level T(DEBUG/INFO/WARNING/ERROR/CRITICAL)；message T；details_json J；created_at M。
- 追加式业务事件，永久保留，按 task_id/id 游标分页100条；attempt 必须属于 task。日志脱敏，独立于 structlog 诊断文件轮转。

## 5. 内容缓存（2 表）

### repository_readmes
- repository_id U PK FK repositories；content T?；content_hash T?；content_version I default 0；file_path T?；source_url T?；branch T?；fetch_status T；request_revision I default 0；fetched_at M?；checked_at M?；error_code T?。
- fetch_status: pending/running/succeeded/failed/inaccessible/not_found/rate_limited/interrupted。手动请求优先，领取时增加 revision，提交须匹配最新 revision 和最终身份；旧响应（含失败）忽略。内容变化才增加版本；明确不存在时旧缓存仅历史阅读，禁止新问答引用；失败且有旧有效缓存可按 PRD 使用。来源路径/分支变更同步更新引用。

### repository_introductions
- repository_id U PK FK repositories；content T?；content_version I default 0；source_fingerprint T?；source_readme_hash T?；source_description_hash T?；model_config_id U? FK ai_model_configs；provider T?；model_name T?；generation_status T(pending/running/succeeded/failed/cancelled/interrupted)；request_revision I default 0；generated_at M?；updated_at M；error_code T?。
- 指纹为规范化输入资料及有效 README 状态的 SHA256，Stars/Forks 不参与。新鲜度独立派生；生成途中资料变化可保存未被更新结果取代的有效输出并标待更新；空白/失败/停止不得替换旧内容。归并时选最新有效值，重新计算新鲜度。

## 6. 收藏与 AI（5 表）

### favorites
- repository_id U PK FK repositories；created_at M。
- 单用户无 user_id；重复收藏不改时间，取消不存在成功；归并保留最早时间。按成功提交顺序确定最终状态。

### chat_sessions
- id U PK；repository_id U FK repositories；title T；selected_model_id U? FK ai_model_configs；selected_model_name T?；last_message_at M?；created_at M；updated_at M。
- 默认模型只初始化新会话；历史模型删除后显式重新选择，不静默替换。

### chat_messages
- id U PK；session_id U FK chat_sessions；sequence_no I；role T(user/assistant)；content T；status T(pending/streaming/succeeded/failed/stopped/interrupted)；reply_to_message_id U? FK chat_messages；active_generation_id U? FK chat_generations；created_at M；updated_at M。
- UK(session_id,sequence_no)，sequence_no > 0；assistant 必须关联同会话 user 消息；每个 user 最多一个 assistant（部分唯一索引）；user 不关联生成记录。active_generation 必须属于该回答。循环 FK 通过先插入空引用再更新处理。

### chat_generations
- id U PK；task_id U FK tasks UK；session_id U FK chat_sessions；user_message_id U FK chat_messages；assistant_message_id U FK chat_messages；generation_type T(initial/regenerate)；status T(queued/running/succeeded/failed/stopped/interrupted)；provider T；model_name T；model_config_id U? FK ai_model_configs；model_snapshot_json J；partial_content T default ''；context_truncated I default 0；input_tokens I?；output_tokens I?；started_at M?；finished_at M?；error_code T?。
- 模型配置快照仅非敏感字段；来源消息同会话且角色正确。首次发送先原子保存问题、回答占位、任务及生成记录，再调用模型；重复发送使用任务幂等键。
- 流式部分内容定期持久化，刷新读取已保存内容及当前状态；SSE 断开不取消。停止与成功通过条件更新竞争，首次有效终态胜出。普通失败保留已保存部分；重新生成仅最后一轮，候选内容独立，成功原子替换正文及 active_generation_id，失败保留原回答及来源。删除会话后禁止迟到写入。

### chat_context_sources
- id U PK；generation_id U FK chat_generations；source_type T；source_identifier T；source_version T?；content_hash T?；source_url T?；included I；truncated I；created_at M。
- source_type: repository/readme/description/introduction/message/system_prompt；来源为历史标识而非必须存活的 FK。记录实际纳入及裁剪信息，不保存完整 Prompt 或所有旧 README 正文。归并不改历史来源。上下文按 DEC-85 裁剪，不能截断当前问题或删除历史。

## 7. 系统配置（3 表）

### app_settings
- key T PK；value_json J；revision I default 0；updated_at M。
- 白名单键：theme、sidebar_width、ai_panel_width、collection_settings、default_chat_model_id、introduction_model_id、github_settings。具体 DTO 由 API 设计定义。模型引用由服务事务校验并在删除时清理；密钥及认证头禁止写入。配置修改使用 revision 防止旧草稿覆盖。

### ai_model_configs
- id U PK；name T；provider T；base_url T；model_name T；secret_ref T?；enabled I default 1；parameters_json J；revision I default 0；connection_status T(untested/succeeded/failed)；tested_at M?；created_at M；updated_at M。
- 当前技术范围 DeepSeek/Ollama；provider 扩展不自动授权产品范围。secret_ref 仅非秘密引用；URL 不允许内嵌凭据。模型在途禁止修改删除改密钥；草稿连接测试不更新正式配置或任务。历史模型名称及快照保留。

### system_state
- id I PK CHECK(id=1)；initialized_at M；first_period_id U FK collection_periods；maintenance_mode I default 0；maintenance_reason T?；data_epoch U；scheduler_paused I default 0；updated_at M。
- 首次初始化与首周期同事务。恢复后生成新 data_epoch，旧请求和缓存失效。数据库内维护状态不是唯一恢复依据，外部恢复日志及 OS 实例锁优先。

## 8. 备份恢复（2 表）

### backup_records
- id U PK；task_id U? FK tasks；backup_type T(auto/manual)；trigger_reason T；file_name T；file_size I?；checksum T?；schema_version T?；status T(queued/running/succeeded/failed/interrupted)；created_at M；finished_at M?；error_code T?。
- 仅完整写入、校验并原子发布文件后成功；导出文件由用户管理；内部保护副本不得在恢复完成前删除。文件与记录在恢复/启动时核对，不把缺失文件显示为可恢复。

### restore_records
- id U PK；source_file_name T；source_checksum T；pre_backup_id U? FK backup_records；source_schema_version T；target_schema_version T；status T(running/succeeded/failed/interrupted)；rollback_status T(not_required/pending/succeeded/failed)；started_at M；finished_at M?；error_code T?。
- 外部恢复日志为覆盖过程权威记录，保存操作 ID、源/目标校验、前置备份路径、阶段及结果；覆盖后重新登记前置备份和恢复记录（task_id 可空），不依赖被覆盖的旧库 FK。日志原子写入并同步磁盘；恢复结果入库后才清除日志。

## 9. 关系及删除策略

```mermaid
erDiagram
 collection_periods ||--o| weekly_snapshots : owns
 collection_periods ||--o{ tasks : schedules
 tasks ||--o{ task_attempts : executes
 task_attempts ||--o{ collection_raw_data : captures
 tasks ||--o{ task_events : logs
 weekly_snapshots ||--|{ weekly_snapshot_items : contains
 repositories ||--o{ weekly_snapshot_items : appears
 repositories ||--o{ repository_names : names
 repositories ||--o{ repository_metadata : fields
 repositories ||--o| repository_readmes : caches
 repositories ||--o| repository_introductions : describes
 repositories ||--o| favorites : saves
 repositories ||--o{ chat_sessions : owns
 chat_sessions ||--o{ chat_messages : contains
 chat_sessions ||--o{ chat_generations : generates
 chat_generations ||--o{ chat_context_sources : cites
 tasks ||--o| chat_generations : runs
```

所有 FK 默认 RESTRICT；模型配置引用（sessions.selected_model_id、generations.model_config_id、introductions.model_config_id）SET NULL。会话删除采用显式事务：先安全停止并确认终态，清空消息 active_generation_id，再删来源、生成记录、assistant 消息、user 消息、会话；任务和脱敏业务事件保留，payload 不保存聊天正文。不得级联删除历史快照、项目、原始响应、周期、任务日志。归并不删除源项目；会话与收藏迁移至最终身份，历史快照和消息来源不改。快照、明细、原始响应增加 UPDATE/DELETE 拒绝触发器，迁移需受控处理。跨表语义约束由事务服务及集成测试保证。

## 10. 索引及查询

除 PK/UK 自动索引外：
- periods(status,deadline_at)；items(repository_id,snapshot_id)；names(normalized_name)；repositories(current_full_name)；redirects(target_repository_id)。
- tasks(status,available_at,priority)；tasks(period_id,task_type)；tasks(repository_id,task_type,status)；events(task_id,id)；raw(attempt_id)。
- favorites(created_at)；sessions(repository_id,last_message_at,id)；generations(session_id,started_at)；sources(generation_id)；backups(backup_type,created_at)。
- 为其余 FK 子列补索引，避免重复前缀索引；EXPLAIN QUERY PLAN 验证。
- 逻辑视图：最终身份 = COALESCE(redirect.target, item.repository_id)；按 snapshot_id + 最终身份 ROW_NUMBER ORDER BY original_rank，取第一条。有效榜单数量、累计出现次数、排名、连续状态基于该视图。漏采/豁免不参与有效序列；历史状态按目标快照之前的有效快照计算。无单独统计表。
- 搜索：Unicode casefold、空白分词、每词跨字段 AND；历史名称纳入；每词取最高匹配等级，按各等级命中数逐级降序，再最近上榜降序、原排名、ID。LIKE 参数化并转义通配符；未知指标升降序均置尾。收藏按时间降序、ID。搜索/收藏/任务20条，日志100，会话20，消息50，稳定分页。1万项目性能不达标才评估 FTS5，必须保持子串与中文语义。

## 11. 事务与并发

写入短事务，关键竞争使用 BEGIN IMMEDIATE 或等价原子条件更新；SQLAlchemy AsyncSession 每任务独立，不跨协程共享；网络/模型请求不持有写事务。
| TX | 原子范围 |
|---|---|
| 01 | 领取任务、检查窗口/维护/并发、扣预算、尝试及事件 |
| 02 | 校验任务仍 running、原始响应引用、项目、快照、明细、周期及任务/尝试成功、后置增强任务 |
| 03 | 身份归并、压平重定向、名称、收藏最早时间、会话、字段级资料及缓存；旧身份在途响应失效并按最终身份重新调度必要工作 |
| 04 | 收藏 UPSERT DO NOTHING 或 DELETE |
| 05 | README revision 条件更新及内容版本 |
| 06 | 介绍 revision 条件更新及资料指纹 |
| 07 | 用户问题、回答占位、生成、任务、来源记录 |
| 08 | 普通回答终态、正文、来源及任务终态 |
| 09 | 重新生成成功原子替换；失败只结束候选任务 |
| 10 | 停止与完成竞争，CAS WHERE status=running；迟到事件忽略 |
| 11 | 模型在途门禁、配置 revision、引用清理 |
| 12 | 会话停止后删除关联数据 |
事务失败不得记录成功；事件与业务提交一致，外部通知仅提交后发送。重启先核对成功快照，再标记未完成任务中断，按周期预算及窗口决定补偿。恢复后的即时检查仅补记漏采，不立即采集或生成（DEC-90）。

## 12. SQLite、迁移及恢复

WAL、synchronous=FULL、foreign_keys=ON、busy_timeout=5000（初始参数，正式开发测试验证）；连接级 PRAGMA 每连接设置。单数据目录 OS 文件锁，第二实例拒绝业务。数据库损坏进入维护，磁盘不足拒绝不安全写入，不自动删除历史。
运行目录 database/github_weekly.sqlite3、backups/auto、backups/manual、recovery/restore-journal.json、secrets、logs、runtime/instance.lock；全部运行数据不入 Git。
Alembic 初始 revision 创建23表、约束、索引、触发器；无旧日榜迁移。升级前一致性备份，验证 integrity_check、foreign_key_check、schema revision 及业务不变量。禁止启动时 create_all 替代迁移。
使用 SQLite Backup API 生成一致性副本，不能仅复制活跃主库文件。ZIP 含 DB+manifest（格式、schema、时间、大小、SHA256），不含密钥；检查路径穿越、大小及兼容版本。恢复：确认→校验→外部维护日志→暂停调度/安全结束写入→前置备份→暂存校验/迁移→关闭连接并安全替换→重新打开校验→中断备份内运行任务→清除旧密钥引用绑定并要求重新配置→新 data_epoch→登记结果→解除维护。失败回滚并验证，回滚失败保持维护。外部日志阶段须支持任意步骤崩溃恢复，不能将未验证的混合文件开放业务。

## 13. 需求追踪及验收

| 验收 | Given / When | Then | 追踪 |
|---|---|---|---|
| DB-AC-01/02 | 空目录初始化及迁移 | 23表、版本、FK 正确 | DATA-01～14 |
| DB-AC-03/04 | 同周期并发提交/注入事务失败 | 最多一快照，失败无半成品 | BE-AC-01/02 |
| DB-AC-05/06 | 重启、休眠、回拨、重复领取 | 预算不退不重置，单执行，截止门禁 | BE-AC-03～05 |
| DB-AC-07/08 | 临时身份归并/同名不同ID | 原始数据不改，收藏会话保留，异ID隔离 | BE-AC-06/07 |
| DB-AC-09 | 重复收藏及取消竞争 | 唯一收藏、原时间保留、最终提交状态 | DEC-81 |
| DB-AC-10/11 | 部分字段失败、旧README迟到 | 旧有效值保留，旧响应无效 | BE-AC-08/09 |
| DB-AC-12 | 介绍空白、失败、旧版本迟到 | 不覆盖有效新结果 | BE-AC-10/11 |
| DB-AC-13/14 | 重生成失败、停止完成竞争 | 原回答保留，终态唯一 | BE-AC-13/16 |
| DB-AC-15 | 删除非在途模型 | 历史保留，下次显式选择 | DEC-59/66/89 |
| DB-AC-16 | 1万项目多词查询 | 语义正确，正式端到端≤500ms，记录环境 | NFR-03 |
| DB-AC-17 | 活跃库备份及密钥扫描 | 一致性通过、无密钥 | BE-AC-17 |
| DB-AC-18/19 | 恢复失败/各阶段进程退出 | 原库或恢复库完整，未验证保持维护 | BE-AC-18/19 |
| DB-AC-20/21 | 磁盘满、第二实例 | 无虚假成功，无并行实例写入 | BE-AC-20/21 |
| DB-AC-22 | 恢复后旧请求 | data_epoch 变化，旧请求失效，不立即调度 | DEC-90 |
| DB-AC-23 | 问题保存失败、断流、服务退出 | 零模型调用或保留已保存部分，正确终态 | BE-AC-14/15 |
| DB-AC-24 | 长上下文及资料缺失 | 来源准确、裁剪提示、不删历史 | BE-AC-12/22 |

## 14. 实施边界

本文件是逻辑及约束设计，不代表 ORM、DDL、迁移或测试已执行。下一步生成 SQLAlchemy models、Alembic 初始迁移及 pytest 集成测试，验证 SQLite 版本、JSON 支持、部分索引、事务竞争、备份和搜索性能。密钥具体存储、日志轮转、流式持久化间隔及 API DTO 留专项设计。未新增产品功能、统计表、多租户或日榜兼容。
