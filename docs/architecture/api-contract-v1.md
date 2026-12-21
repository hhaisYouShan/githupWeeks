# GitHub Weekly API V1 对接契约

> **2026-12-20 受控需求修订（已确认）**：F10/P07-05 简化为数据管理：数据库信息、导出一致性备份、导入覆盖恢复。取消独立备份列表、详情、下载记录、自动周期备份及保留策略、独立预检/取消/进度接口；JSON/CSV 榜单导出移出一期。恢复前内部保护、完整性校验、失败回滚、崩溃恢复、密钥隔离及 B01～B10 保留。数据库升级前内部安全保护不属于用户自动备份功能。保留原需求编号，F10-02 改为数据库信息（复用 F09-09）；原独立预览改为本地文件选择与覆盖确认，服务端在导入请求内完成校验。目标 API 为 GET /api/v1/system/database、GET /api/v1/backup/export、POST /api/v1/backup/restore；后者 multipart file + confirm=true，成功验证后返回 200，失败返回统一错误；恢复期间复用系统状态及维护门禁，不新增进度 API。现有代码与历史测试记录不因文档修订而改变；旧范围描述如有冲突以本修订为准。


> **临时验收规则（2026-12-19，BE-01～BE-04）**：正式规则仍为北京时间周一 09:00 至周六 00:00 前；本次验收临时延长至周日 00:00 前（左闭右开）。周六允许手动采集；周一自动触发、重试预算、并发、在途跨截止提交等规则不变。涉及截止的 DEC-14/21/23/48、AC-R04/R05、AC-FINAL-01 及页面提示，验收期间将周五最后一刻/周六截止分别替换为周六最后一刻/周日截止。PROJECT-CTRL 确认验收结束后恢复正式规则。已决算历史周期不重开；当前 pending 周期启动/调度时同步截止。已豁免或漏采的验收库使用独立新测试数据目录，不删除原库。设置接口保留正式截止日 `deadline_weekday`，当前生效日由 `effective_deadline_weekday` 返回。

V1 路径前缀为 `/api/v1`，存活检查为 `/api/system/health`。F10 数据管理简化后，V1 接口契约共 58 个操作。原有 10 个数据管理操作已移除，现已实现数据库信息查询、备份导出和备份恢复 3 个操作。数据库恢复采用 multipart/form-data 上传备份文件，必须显式提交 confirm=true，恢复成功后返回新的 data_epoch。GitHub 配置、采集规则、周榜采集、项目资料、README 刷新、中文介绍和项目问答已接入。

## 公共约定

- JSON 成功：{ "data": ..., "data_epoch": UUID 或 null }。时间 UTC 毫秒，周期日期 Asia/Shanghai 周一 YYYY-MM-DD；未知值 null，不填零。UUID 为内部身份；归并后返回最终身份。
- 错误：{ "error": { "code": "...", "message": "...", "details": {} }, "data_epoch": null 或 UUID }。400 业务输入错误，404 不存在，409 冲突/确认/版本过期，422 参数错误，429 限流，501 尚未实现，503 维护。建议业务码 COLLECTION_WINDOW_CLOSED、COLLECTION_ALREADY_SUCCEEDED、COLLECTION_CONFIRM_REQUIRED、MODEL_IN_USE、MODEL_REQUIRED、CHAT_BUSY、CONTEXT_TOO_LARGE、REVISION_CONFLICT、IDENTITY_AMBIGUOUS、MAINTENANCE、DATA_EPOCH_CHANGED、RESTORE_INVALID、NOT_IMPLEMENTED。具体业务码待业务实现验证。
- 页码从1开始，普通列表20条，返回实际有效页码；日志100条按ID升序 after_id；消息50条按 sequence_no 升序返回，before_sequence 向上加载。周榜、归档、历史、README 不分页。language=unknown 表示未知语言，省略表示全部。
- 异步创建 202 表示已持久化受理而非成功；idempotency_key 重试复用；前端通过任务/生成状态查询。恢复成功清缓存并按新 data_epoch 丢弃旧响应。
- 密钥仅写入请求，响应仅掩码及是否配置；keep/replace/clear 明确区分，测试草稿不保存。本机 Ollama 已实测，云端模型未实测。
- 问答发送或重生成返回 202 后，使用生成 ID 订阅事件。相同请求重试复用幂等键，同一时间只允许生成一条回答。重新生成仅针对最后一条助手消息，成功后替换原回答。
- SSE 数据使用 EventData。重连可携带 Last-Event-ID，每次连接从当前 snapshot 恢复，不回放历史片段。生成流的 delta 包含新增文本和已保存全文 partial_content，按全文替换显示即可。terminal 包含最终 generation。断开连接不停止生成，删除会话后在途订阅收到 reset。
- 全局 /events 从连接时的状态开始推送新任务事件 status。等待期间发送 heartbeat，心跳不触发业务通知。
- ZIP 上传 multipart 字段 file 与 confirm=true；下载 application/zip，Content-Disposition 文件名；错误仍 JSON。服务端校验后才允许覆盖。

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
| notes | GET | `/repositories/{repository_id}/notes` | repository_id: UUID, page: PageNumber = 1 | RepositoryNotePage (200) | 项目备注分页（按创建时间倒序） |
| notes | POST | `/repositories/{repository_id}/notes` | repository_id: UUID, body: RepositoryNoteCreate | RepositoryNote (201) | 新建个人备注 |
| notes | PUT | `/repositories/{repository_id}/notes/{note_id}` | repository_id: UUID, note_id: UUID, body: RepositoryNoteUpdate | RepositoryNote (200) | 更新备注（乐观锁 revision） |
| notes | DELETE | `/repositories/{repository_id}/notes/{note_id}` | repository_id: UUID, note_id: UUID, revision: int | RepositoryNoteDeleted (200) | 删除备注（乐观锁 revision） |
| collection | GET | `/collection/overview` | 无 | CollectionOverview (200) | 采集管理概览 |
| collection | GET | `/collection/live-preview` | 无 | LiveTrendingPreview (200) | 只读实时预览，返回 fetched_at、source_url 和 items，不写历史快照 |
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
| backup | GET | `/system/database` | 无 | DatabaseInfo (200) | 数据库信息 |
| backup | GET | `/backup/export` | 无 | binary application/zip (200) | 下载一致性备份 |
| backup | POST | `/backup/restore` | multipart file, confirm=true | 恢复结果及新 data_epoch (200) | 校验、保护、覆盖及验证 |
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
active_task_id:UUID|null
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
topics:list[str]
availability:Literal['unknown','available','inaccessible','deleted']
metadata_updated_at:int|null
introduction:Introduction
metrics:Metrics
favorite:bool
favorited_at:int|null
note_count:int=0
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
manual_refresh_active:bool
```

### Detail

```text
repository:Repository
source_period:Period|null
aliases:list[str]
readme:Readme
metadata_fields:list[MetadataField]
metadata_refresh_active:bool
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

### RepositoryNote

项目个人备注，仅保存在本地数据库，不进入 AI 介绍或问答上下文，不发送给第三方。

```text
id:UUID
repository_id:UUID
content:str
revision:int
created_at:int
updated_at:int
```

### RepositoryNoteCreate

```text
content:str=Field(min_length=1,max_length=10000)
```

### RepositoryNoteUpdate

```text
content:str=Field(min_length=1,max_length=10000)
revision:StrictInt=Field(ge=0)
```

乐观锁：`revision` 不匹配返回 409 `REVISION_CONFLICT`。

### RepositoryNotePage

```text
items:list[RepositoryNote]
total:int
page:int
page_size:int
total_pages:int
```

### RepositoryNoteDeleted

```text
deleted:bool
id:UUID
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
introduction_revision:int=0
introduction_waiting_reasons:Record<string, number>
```

### WorkCounts

```text
queued:int
running:int
succeeded:int
failed:int
partial:int
```

### 中文介绍排队原因

GET /api/v1/collection/overview

CollectionOverview 新增字段：

introduction_waiting_reasons: Record<string, number>

统计范围与 introductions.queued 一致，
按每个项目最后一次有效介绍任务统计。
每个排队任务只归入一个等待原因。
没有排队任务时返回空对象。

| 枚举 | 中文含义 |
|---|---|
| MODEL_NOT_CONFIGURED | 未配置介绍生成模型及默认问答模型 |
| MODEL_UNAVAILABLE | 已选模型不存在或已禁用 |
| METADATA_PENDING | 等待项目资料或 README 采集 |
| CHAT_IN_PROGRESS | 等待用户问答结束 |
| SYSTEM_PAUSED | 系统暂停 |
| QUEUED | 正常排队或尚未到执行时间 |

判断优先级为系统暂停、尚未到执行时间、项目资料等待、
模型配置状态、用户问答、正常排队。

模型配置状态不包含实时网络探测结果。

响应示例：

    {
      "introductions": {
        "queued": 15,
        "running": 0,
        "succeeded": 0,
        "failed": 0,
        "partial": 0
      },
      "introduction_waiting_reasons": {
        "MODEL_NOT_CONFIGURED": 12,
        "METADATA_PENDING": 3
      }
    }

配置可用模型后，后台消费者将自动领取已有符合条件的任务。

介绍生成期间 README 更新时，保留成功生成的内容和实际使用的
来源哈希，查询层根据最新来源哈希展示待更新状态。

### 中文介绍内容刷新

CollectionOverview 新增 introduction_revision，整数类型。

该字段取最近一次中文介绍生成成功事件 ID，
不存在成功事件时返回 0。

前端同时比较任务统计及 introduction_revision，
识别任务数量未变化但中文介绍重新生成成功的情况。

该版本标识与系统 data_epoch 配合使用。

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

`revision` 必须为整数，旧版本返回 409。`replace` 必须提供非空 Token，`keep` 和 `clear` 不接受新 Token。读取接口只返回配置状态、固定掩码和版本。

```text
revision:int
token_action:Literal['keep','replace','clear']
token:SecretStr|null=None
```

### GithubTest

`use_saved_token` 必须为布尔值。为真时只使用已存凭证，不能同时传草稿。为假时使用当前草稿，不传 Token 则匿名访问。测试不保存配置。用 `draft_id` 关联当前草稿，凭证错误、限流和网络故障通过 `ConnectionResult` 返回。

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

只读规则使用北京时间。正式截止为周六，临时验收时生效截止为周日，均不含截止时刻。`next_scheduled_at` 为下一次周一 09:00 的 UTC 毫秒时间戳，与采集概览共用计算逻辑，不含重试。

```text
timezone:Literal['Asia/Shanghai']
scheduled_weekday:Literal['Monday']
scheduled_time:Literal['09:00']
deadline_weekday:Literal['Saturday']
effective_deadline_weekday:Literal['Saturday','Sunday']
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
tested_draft_id:UUID|null=None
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

### 模型连接测试结果关联

ModelDraft 新增可选字段 tested_draft_id（UUID）。

客户端完成模型草稿连接测试后，
可以在保存相同配置时提交对应的 draft_id。

服务端验证测试结果与模型 ID、配置版本、连接参数、
凭证操作及模型配置是否一致。

临时测试结果有效期为 600 秒，
最多保留 256 条记录。

配置变化、测试结果过期、跨模型使用及服务重启后，
未保存的临时结果失效。

正式保存成功后，connection_status 和 tested_at
通过模型配置表持久化。

未测试的新模型保持 untested。
已测试成功的模型保存为 succeeded。
已测试失败的模型保存为 failed。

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

## 个人备注与数据库升级

个人备注（`repository_notes`）仅供本地用户使用，同一项目允许多条备注，按创建时间倒序分页。备注正文不进入项目列表、详情、中文介绍或 AI 问答的上下文；仅在 `GET /repositories/{repository_id}/notes` 及对应编辑接口返回。列表接口通过 `Repository.note_count` 返回备注数量，不逐项目单独请求备注正文。删除、更新使用乐观锁 `revision`，冲突返回 409 `REVISION_CONFLICT`。备注仅在本地备份中保留，导出备份时备注随数据库一并导出，恢复时按时间点语义覆盖。

数据库 Schema 版本从 `0002_effective_items` 升级至 `0003_repository_notes`。启动时对旧库执行受控升级：先在隔离候选副本中完成迁移，验证与正式新建 0003 Schema 一致后再安全替换，保留原有快照、收藏、会话、模型、设置、任务及凭证引用；失败保留可打开的 0002 原库，崩溃后下次启动可恢复。导入备份同时接受 0002 与 0003 两种版本，0002 备份在临时候选库内升级至 0003 后再进入恢复事务。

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

周榜和详情的 `introduction.active_task_id` 非空时可轮询更新。未配置模型时保留自动任务，返回 `MODEL_NOT_CONFIGURED` 和空的 `active_task_id`。首次选择可用模型后自动继续。优先展示已有中文介绍，缺失时回退到项目原文。`stale` 表示生成后资料有变化，可手动重新生成。

介绍批量重试只处理各项目最近失败或中断的介绍任务。单项重新生成和批量重试都不触发周榜采集。

详情有 `metadata_refresh_active` 或 README 的 `active_task_id` 时可轮询更新。自动获取期间允许手动刷新，`manual_refresh_active` 为真时禁用重复刷新。正文未变只更新 `checked_at`，获取失败保留旧正文和 `fetched_at`。

资料概览按项目的最新任务计数。部分成功的任务状态为 `failed`，错误码为 `METADATA_PARTIAL`，单独计入 `partial`。批量重试省略 `task_ids` 时处理所有最近失败、中断或部分成功的资料任务，指定列表时只处理其中仍可重试的任务。

启动后可通过 `/docs` 和 `/openapi.json` 核对接口。`make api-generate` 从实际路由生成前端类型，HTTP 501 应展示未实现状态。
