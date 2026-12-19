# GitHub Weekly API V1 对接契约

> **临时验收规则（2026-12-19，BE-01～BE-04）**：正式规则仍为北京时间周一 09:00 至周六 00:00 前；本次验收临时延长至周日 00:00 前（左闭右开）。周六允许手动采集；周一自动触发、重试预算、并发、在途跨截止提交等规则不变。涉及截止的 DEC-14/21/23/48、AC-R04/R05、AC-FINAL-01 及页面提示，验收期间将周五最后一刻/周六截止分别替换为周六最后一刻/周日截止。PROJECT-CTRL 确认验收结束后恢复正式规则。已决算历史周期不重开；当前 pending 周期启动/调度时同步截止。已豁免或漏采的验收库使用独立新测试数据目录，不删除原库。设置接口仍为 501，正式 Saturday 类型契约暂保留，验收不涉及设置接口。

状态：契约代码已提交，业务未实现；所有 V1 业务路由明确返回 HTTP 501，不返回虚假成功。运行验收待执行。前端可依据 OpenAPI 或下列字段表构建 Mock。路径前缀 /api/v1，基础存活接口仍为 /api/system/health。

## 公共约定

- JSON 成功：{ "data": ..., "data_epoch": UUID 或 null }。时间 UTC 毫秒，周期日期 Asia/Shanghai 周一 YYYY-MM-DD；未知值 null，不填零。UUID 为内部身份；归并后返回最终身份。
- 错误：{ "error": { "code": "...", "message": "...", "details": {} }, "data_epoch": null 或 UUID }。400 业务输入错误，404 不存在，409 冲突/确认/版本过期，422 参数错误，429 限流，501 尚未实现，503 维护。建议业务码 COLLECTION_WINDOW_CLOSED、COLLECTION_ALREADY_SUCCEEDED、COLLECTION_CONFIRM_REQUIRED、MODEL_IN_USE、MODEL_REQUIRED、CHAT_BUSY、CONTEXT_TOO_LARGE、REVISION_CONFLICT、IDENTITY_AMBIGUOUS、MAINTENANCE、DATA_EPOCH_CHANGED、RESTORE_INVALID、NOT_IMPLEMENTED。具体业务码待业务实现验证。
- 页码从1开始，普通列表20条，返回实际有效页码；日志100条按ID升序 after_id；消息50条按 sequence_no 升序返回，before_sequence 向上加载。周榜、归档、历史、README 不分页。language=unknown 表示未知语言，省略表示全部。
- 异步创建 202 表示已持久化受理而非成功；idempotency_key 重试复用；前端通过任务/生成状态查询。恢复成功清缓存并按新 data_epoch 丢弃旧响应。
- 密钥仅写入请求，响应仅掩码及是否配置；keep/replace/clear 明确区分，测试草稿不保存。模型通用兼容协议保留 PRD 范围，实际适配待实现。
- SSE GET 使用 Last-Event-ID，事件类型 snapshot/delta/status/terminal/reset/heartbeat；id 为不透明字符串，data 为 EventData JSON（见下）。重连先获取权威 snapshot，增量只追加未重复事件，reset 清旧增量并重读；断开不停止任务。terminal 后查询最终持久化结果；心跳不产生业务通知。事件重放能力待实现，不能假设无限保留。
- ZIP 上传 multipart 字段 file；下载备份 application/zip，导出 JSON/CSV 按 format，Content-Disposition 文件名；错误仍 JSON。预览 ID 与数据代次绑定，确认覆盖后才恢复。

## 路由清单

| 模块 | 方法 | 路径（相对 /api/v1） | 参数 | 成功响应 data | 说明 |
|---|---|---|---|---|---|
| system | GET | `/system/status` | 无 | SystemStatus (200) | 系统维护状态及数据代次 |
| weekly | GET | `/weekly` | period_date: date \| None = None, appearance: Literal['all','first','continuous','again'] = 'all', language: str \| None = None, sort: Literal['rank','stars_period','stars_total','forks_total'] = 'rank' | Weekly (200) | 默认最新有效榜单或指定周期；unknown 表示未知语言 |
| weekly | GET | `/periods` | 无 | Archive (200) | 完整归档周期 |
| weekly | GET | `/periods/missed` | 无 | Archive (200) | 漏采周期 |
| search | GET | `/search` | q: Annotated[str, Query(min_length=1)], page: PageNumber = 1, language: str \| None = None, sort: Literal['relevance','last_seen','appearance_count','stars_total','stars_period','rank'] = 'relevance', direction: Literal['asc','desc'] = 'desc' | Page[SearchItem] (200) | 多关键词搜索 |
| favorite | GET | `/favorites` | page: PageNumber = 1, q: str \| None = None, language: str \| None = None, sort: Literal['favorited_at','stars_total'] = 'favorited_at' | Page[Repository] (200) | 收藏列表 |
| favorite | GET | `/repositories/{repository_id}/favorite` | repository_id: UUID | FavoriteState (200) | 读取真实收藏状态 |
| favorite | PUT | `/repositories/{repository_id}/favorite` | repository_id: UUID | FavoriteState (200) | 幂等收藏 |
| favorite | DELETE | `/repositories/{repository_id}/favorite` | repository_id: UUID | FavoriteState (200) | 幂等取消 |
| repository | GET | `/repositories/resolve` | owner: str, name: str, period_date: date \| None = None | Detail (200) | 名称解析及历史身份歧义处理 |
| repository | GET | `/repositories/{repository_id}` | repository_id: UUID, period_date: date \| None = None | Detail (200) | 项目详情 |
| repository | GET | `/repositories/{repository_id}/history` | repository_id: UUID | History (200) | 完整历史及缺口 |
| repository | GET | `/repositories/{repository_id}/readme` | repository_id: UUID | Readme (200) | README 缓存 |
| repository | POST | `/repositories/{repository_id}/readme/refresh` | repository_id: UUID, body: OperationRequest | TaskAccepted (202) | 手动刷新 |
| repository | POST | `/repositories/{repository_id}/introduction/regenerate` | repository_id: UUID, body: OperationRequest | TaskAccepted (202) | 重新生成介绍 |
| collection | GET | `/collection/overview` | 无 | CollectionOverview (200) | 采集管理概览 |
| collection | POST | `/collection/run` | body: ManualCollection | TaskAccepted (202) | 手动采集或确认替换在途 |
| task | GET | `/tasks` | page: PageNumber = 1, task_type: TaskType \| None = None, status: TaskStatus \| None = None, period_id: UUID \| None = None, repository_id: UUID \| None = None | Page[Task] (200) | 任务分页 |
| task | GET | `/tasks/{task_id}` | task_id: UUID | TaskDetail (200) | 任务详情 |
| task | GET | `/tasks/{task_id}/events` | task_id: UUID, after_id: int \| None = None | CursorPage[TaskEvent] (200) | 日志按ID升序每100条 |
| task | GET | `/tasks/{task_id}/raw/{raw_id}` | task_id: UUID, raw_id: UUID | RawData (200) | 脱敏原始响应 |
| task | POST | `/tasks/{task_id}/retry` | task_id: UUID, body: RetryRequest | TaskAccepted (202) | 重试指定失败任务 |
| collection | POST | `/collection/metadata/retry` | body: BatchRetry | BatchAccepted (202) | 批量重试失败资料 |
| collection | POST | `/collection/introductions/retry` | body: BatchRetry | BatchAccepted (202) | 批量重试失败介绍 |
| settings | GET | `/settings/general` | 无 | GeneralSettings (200) | 常规配置 |
| settings | PUT | `/settings/general` | body: GeneralUpdate | GeneralSettings (200) | 保存常规配置 |
| settings | GET | `/settings/github` | 无 | GithubSettings (200) | GitHub 掩码配置 |
| settings | PUT | `/settings/github` | body: GithubUpdate | GithubSettings (200) | 保存或清除 Token |
| settings | POST | `/settings/github/test` | body: GithubTest | ConnectionResult (200) | 测试草稿不保存 |
| settings | GET | `/settings/collection` | 无 | CollectionSettings (200) | 只读采集规则 |
| settings | GET | `/settings/models` | 无 | list[ModelConfig] (200) | 模型列表 |
| settings | POST | `/settings/models` | body: ModelDraft | ModelConfig (201) | 添加模型 |
| settings | POST | `/settings/models/test` | body: ModelTest | ConnectionResult (200) | 测试草稿不保存 |
| settings | GET | `/settings/models/selection` | 无 | ModelSelection (200) | 默认及介绍模型 |
| settings | PUT | `/settings/models/selection` | body: ModelSelection | ModelSelection (200) | 保存默认及介绍模型 |
| settings | GET | `/settings/models/{model_id}` | model_id: UUID | ModelConfig (200) | 模型配置详情 |
| settings | PUT | `/settings/models/{model_id}` | model_id: UUID, body: ModelUpdate | ModelConfig (200) | 修改或清除密钥 |
| settings | DELETE | `/settings/models/{model_id}` | model_id: UUID, body: ModelDelete | Deleted (200) | 删除模型并处理默认引用 |
| chat | GET | `/repositories/{repository_id}/sessions` | repository_id: UUID, page: PageNumber = 1 | Page[Session] (200) | 项目会话历史 |
| chat | POST | `/repositories/{repository_id}/sessions` | repository_id: UUID, body: SessionCreate | Session (201) | 新建会话 |
| chat | GET | `/sessions/{session_id}` | session_id: UUID | Session (200) | 会话状态 |
| chat | PUT | `/sessions/{session_id}/model` | session_id: UUID, body: SessionModel | Session (200) | 切换后续请求模型 |
| chat | DELETE | `/sessions/{session_id}` | session_id: UUID | Deleted (200) | 安全停止后删除会话 |
| chat | GET | `/sessions/{session_id}/messages` | session_id: UUID, before_sequence: int \| None = None | CursorPage[Message] (200) | 最近50条，向上加载 |
| chat | POST | `/sessions/{session_id}/messages` | session_id: UUID, body: SendMessage | Generation (202) | 持久化问题后创建生成任务 |
| chat | POST | `/sessions/{session_id}/messages/{message_id}/regenerate` | session_id: UUID, message_id: UUID, body: OperationRequest | Generation (202) | 最后回答重新生成 |
| chat | GET | `/generations/{generation_id}` | generation_id: UUID | Generation (200) | 恢复已保存部分及生成状态 |
| chat | POST | `/generations/{generation_id}/stop` | generation_id: UUID | Generation (200) | 停止与完成竞争 |
| backup | GET | `/data/info` | 无 | DatabaseInfo (200) | 数据库信息 |
| backup | GET | `/backups` | page: PageNumber = 1 | Page[Backup] (200) | 备份记录 |
| backup | POST | `/backups` | body: OperationRequest | TaskAccepted (202) | 创建备份任务 |
| backup | GET | `/backups/{backup_id}` | backup_id: UUID | Backup (200) | 备份状态 |
| backup | GET | `/backups/{backup_id}/download` | backup_id: UUID | binary (200) | 下载 ZIP |
| backup | GET | `/data/export` | format: Literal['json','csv'] = 'json' | binary (200) | 导出允许字段 |
| backup | POST | `/restores/preview` | file: Annotated[UploadFile, File()] | RestorePreview (200) | 上传 ZIP 校验预览 |
| backup | DELETE | `/restores/preview/{preview_id}` | preview_id: UUID | Deleted (200) | 取消预览 |
| backup | POST | `/restores` | body: RestoreRequest | RestoreStatus (202) | 确认覆盖恢复 |
| backup | GET | `/restores/{restore_id}` | restore_id: UUID | RestoreStatus (200) | 恢复进度 |
| events | GET | `/events` | last_event_id: Annotated[str \| None, Header()] = None | sse (200) | 全局状态事件 |
| events | GET | `/generations/{generation_id}/events` | generation_id: UUID, last_event_id: Annotated[str \| None, Header()] = None | sse (200) | 生成流及断线恢复 |

## DTO 字段

类型 `null` 表示可空；带默认值可省略；其余必填。请求 body 使用 JSON，路径 UUID 与查询参数按路由定义。

### Period

```text
id:UUID
period_key:str
period_start_date:date
scheduled_at:int
deadline_at:int
status:PeriodStatus
is_first_period:bool
initial_auto_used:bool
retry_used:int
next_retry_at:int|null
finalized_at:int|null
snapshot_id:UUID|null
project_count:int|null
```

### Snapshot

```text
id:UUID
period_id:UUID
captured_at:int
committed_at:int
collection_type:Literal['normal','delayed']
project_count:int
```

### Metrics

```text
rank:int|null
stars_total:int|null
forks_total:int|null
stars_period:int|null
period_date:date|null
```

### Introduction

```text
content:str|null
content_version:int
generation_status:IntroStatus
stale:bool
generated_at:int|null
error_code:str|null
```

### Repository

```text
id:UUID
github_repository_id:int|null
owner:str
name:str
full_name:str
url:str
avatar_url:str|null
description:str|null
language:str|null
license:str|null
availability:Literal['unknown','available','inaccessible','deleted']
metadata_updated_at:int|null
introduction:Introduction
metrics:Metrics
favorite:bool
favorited_at:int|null
appearance_count:int
consecutive_count:int
appearance_status:Literal['first','continuous','again']|null
last_seen_date:date|null
```

### Weekly

```text
current_period:Period|null
display_period:Period|null
snapshot:Snapshot|null
items:list[Repository]
languages:list[LanguageCount]
counts:AppearanceCounts
previous_date:date|null
next_date:date|null
manual_collection:ActionGate
```

### LanguageCount

```text
language:str|null
count:int
```

### AppearanceCounts

```text
all:int
first:int
continuous:int
again:int
```

### ActionGate

```text
allowed:bool
reason_code:str|null
message:str|null
confirmation_required:bool
```

### Archive

```text
periods:list[Period]
```

### HistoryPoint

```text
period:Period
metrics:Metrics|null
appearance_status:Literal['first','continuous','again']|null
```

### History

```text
repository_id:UUID
appearance_count:int
consecutive_count:int
best_rank:int|null
first_seen_date:date|null
last_seen_date:date|null
points:list[HistoryPoint]
```

### Readme

```text
repository_id:UUID
markdown:str|null
content_version:int
content_hash:str|null
source_url:str|null
file_path:str|null
branch:str|null
fetch_status:FetchStatus
fetched_at:int|null
checked_at:int|null
usable_for_chat:bool
error_code:str|null
active_task_id:UUID|null
```

### Detail

```text
repository:Repository
source_period:Period|null
aliases:list[str]
readme:Readme
metadata_fields:list[MetadataField]
chat_gate:ActionGate
```

### MetadataField

```text
field_name:str
fetch_status:FetchStatus
value_observed_at:int|null
last_checked_at:int|null
error_code:str|null
```

### SearchItem

```text
repository:Repository
matches:list[Match]
```

### Match

```text
keyword:str
field:str
text:str
start:int
end:int
```

### FavoriteState

```text
repository_id:UUID
favorite:bool
favorited_at:int|null
```

### Task

```text
id:UUID
task_type:TaskType
status:TaskStatus
trigger_type:str
period_id:UUID|null
repository_id:UUID|null
parent_task_id:UUID|null
scheduled_at:int|null
available_at:int
started_at:int|null
finished_at:int|null
error_code:str|null
error_message:str|null
retry:ActionGate
```

### TaskAttempt

```text
id:UUID
attempt_no:int
status:TaskStatus
budget_kind:Literal['none','initial','retry']
started_at:int
fetched_at:int|null
committed_at:int|null
finished_at:int|null
duration_ms:int|null
error_code:str|null
```

### TaskDetail

```text
task:Task
attempts:list[TaskAttempt]
raw_data_ids:list[UUID]
snapshot_id:UUID|null
raw_item_count:int|null
parsed_item_count:int|null
unique_item_count:int|null
validation_status:Literal['pending','passed','failed']
recovery_message:str|null
```

### TaskEvent

```text
id:int
attempt_id:UUID|null
event_type:str
level:str
message:str
created_at:int
details:dict[str,JsonValue]
```

### RawData

```text
id:UUID
source_url:str
http_status:int
content_type:str|null
content_hash:str
content_size:int
fetched_at:int
text:str
```

### CollectionOverview

```text
current_period:Period|null
next_scheduled_at:int|null
last_collection:Task|null
active_collection:Task|null
manual_collection:ActionGate
retry_remaining:int
metadata:WorkCounts
introductions:WorkCounts
```

### WorkCounts

```text
queued:int
running:int
succeeded:int
failed:int
partial:int
```

### TaskAccepted

```text
task_id:UUID
status:TaskStatus
```

### BatchAccepted

```text
task_ids:list[UUID]
```

### ManualCollection

```text
idempotency_key:UUID
replace_running_task_id:UUID|null=None
```

### RetryRequest

```text
idempotency_key:UUID
replace_running_task_id:UUID|null=None
```

### OperationRequest

```text
idempotency_key:UUID
```

### BatchRetry

```text
idempotency_key:UUID
task_ids:list[UUID]|null=None
```

### SystemStatus

```text
data_epoch:UUID|null
ready:bool
maintenance_mode:bool
maintenance_reason:str|null
active_restore_id:UUID|null
missing_credentials:list[str]
```

### GeneralSettings

```text
theme:Literal['light','dark','system']
sidebar_width:int|null
ai_panel_width:int|null
revision:int
```

### GeneralUpdate

```text
theme:Literal['light','dark','system']
sidebar_width:int|null=None
ai_panel_width:int|null=None
revision:int
```

### GithubSettings

```text
token_configured:bool
token_mask:str|null
revision:int
```

### GithubUpdate

```text
revision:int
token_action:Literal['keep','replace','clear']
token:SecretStr|null=None
```

### GithubTest

```text
token:SecretStr|null=None
use_saved_token:bool=False
draft_id:UUID
```

### ConnectionResult

```text
draft_id:UUID
success:bool
message:str
latency_ms:int|null
error_code:str|null
rate_limit_remaining:int|null
rate_limit_reset_at:int|null
```

### CollectionSettings

```text
timezone:Literal['Asia/Shanghai']
scheduled_weekday:Literal['Monday']
scheduled_time:Literal['09:00']
deadline_weekday:Literal['Saturday']
deadline_time:Literal['00:00']
retry_minutes:list[int]
next_scheduled_at:int|null
```

### ModelConfig

```text
id:UUID
name:str
provider:Provider
base_url:str
model_name:str
enabled:bool
key_configured:bool
key_mask:str|null
parameters:dict[str,JsonValue]
revision:int
connection_status:Literal['untested','succeeded','failed']
tested_at:int|null
in_use:bool
```

### ModelDraft

```text
name:str
provider:Provider
base_url:HttpUrl
model_name:str
enabled:bool=True
parameters:dict[str,JsonValue]=Field(default_factory=dict)
key_action:Literal['keep','replace','clear']='keep'
api_key:SecretStr|null=None
```

### ModelUpdate

```text
revision:int
draft:ModelDraft
```

### ModelTest

```text
draft_id:UUID
model_id:UUID|null=None
draft:ModelDraft
```

### ModelSelection

```text
default_chat_model_id:UUID|null
introduction_model_id:UUID|null
revision:int
```

### ModelDelete

```text
revision:int
replacement_default_id:UUID|null=None
replacement_introduction_id:UUID|null=None
```

### Session

```text
id:UUID
repository_id:UUID
title:str
selected_model_id:UUID|null
selected_model_name:str|null
last_message_at:int|null
created_at:int
updated_at:int
active_generation_id:UUID|null
requires_model_selection:bool
```

### SessionCreate

```text
model_id:UUID|null=None
```

### SessionModel

```text
model_id:UUID
```

### Message

```text
id:UUID
session_id:UUID
sequence_no:int
role:Literal['user','assistant']
content:str
status:MessageStatus
reply_to_message_id:UUID|null
active_generation_id:UUID|null
created_at:int
updated_at:int
sources:list[ContextSource]
model_name:str|null
```

### ContextSource

```text
source_type:Literal['repository','readme','description','introduction','message','system_prompt']
source_identifier:str
source_version:str|null
content_hash:str|null
source_url:str|null
included:bool
truncated:bool
```

### SendMessage

```text
content:str=Field(min_length=1)
idempotency_key:UUID
```

### Generation

```text
id:UUID
task_id:UUID
session_id:UUID
user_message_id:UUID
assistant_message_id:UUID
generation_type:Literal['initial','regenerate']
status:GenerationStatus
partial_content:str
model_name:str
context_truncated:bool
limited_context:bool
sources:list[ContextSource]
error_code:str|null
started_at:int|null
finished_at:int|null
```

### DatabaseInfo

```text
schema_version:str|null
size_bytes:int|null
snapshot_count:int|null
repository_count:int|null
favorite_count:int|null
session_count:int|null
```

### Backup

```text
id:UUID
task_id:UUID|null
backup_type:Literal['auto','manual']
file_name:str
file_size:int|null
checksum:str|null
schema_version:str|null
status:TaskStatus
created_at:int
finished_at:int|null
error_code:str|null
downloadable:bool
```

### RestorePreview

```text
preview_id:UUID
file_name:str
checksum:str
schema_version:str
compatible:bool
counts:DatabaseInfo
active_task_count:int
warnings:list[str]
expires_at:int
data_epoch:UUID
```

### RestoreRequest

```text
preview_id:UUID
confirm_overwrite:Literal[True]
idempotency_key:UUID
```

### RestoreStatus

```text
id:UUID
status:Literal['running','succeeded','failed','interrupted']
phase:str
rollback_status:Literal['not_required','pending','succeeded','failed']
error_code:str|null
data_epoch:UUID|null
```

### Deleted

```text
id:UUID
deleted:bool
```

### EventData

```text
event_id:str
data_epoch:UUID
generation_id:UUID|null
task_id:UUID|null
status:str|null
delta:str|null
partial_content:str|null
error_code:str|null
message:str|null
generation:Generation|null
```

## 枚举

- PeriodStatus: pending / success_normal / success_delayed / missed / exempt
- IntroStatus: pending / running / succeeded / failed / cancelled / interrupted
- FetchStatus: pending / running / succeeded / failed / inaccessible / not_found / rate_limited / interrupted
- TaskStatus: queued / running / succeeded / failed / cancelled / interrupted
- TaskType: collection / metadata_refresh / readme_refresh / introduction_generate / chat_generate / backup / restore
- Provider: deepseek / ollama / openai_compatible
- MessageStatus: pending / streaming / succeeded / failed / stopped / interrupted
- GenerationStatus: queued / running / succeeded / failed / stopped / interrupted

## 前端对接

启动后访问 /docs 和 /openapi.json。生成 TypeScript 客户端前须先运行契约测试；当前没有已生成且验证的客户端。不要将 501 当作空数据或成功，Mock 仅在前端明确的开发模式使用。
