"""周榜 API V1 公共契约。所有时间为 UTC 毫秒，周期日期为北京时间周一。"""

from __future__ import annotations

from datetime import date
from typing import Literal, TypeVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, JsonValue, SecretStr, StrictInt

PeriodStatus = Literal["pending", "success_normal", "success_delayed", "missed", "exempt"]
IntroStatus = Literal["pending", "running", "succeeded", "failed", "cancelled", "interrupted"]
FetchStatus = Literal[
    "pending",
    "running",
    "succeeded",
    "failed",
    "inaccessible",
    "not_found",
    "rate_limited",
    "interrupted",
]
TaskStatus = Literal["queued", "running", "succeeded", "failed", "cancelled", "interrupted"]
TaskType = Literal[
    "collection",
    "metadata_refresh",
    "readme_refresh",
    "introduction_generate",
    "chat_generate",
    "backup",
    "restore",
]
Provider = Literal["deepseek", "ollama", "openai_compatible"]
MessageStatus = Literal["pending", "streaming", "succeeded", "failed", "stopped", "interrupted"]
GenerationStatus = Literal["queued", "running", "succeeded", "failed", "stopped", "interrupted"]

T = TypeVar("T")


class Contract(BaseModel):
    """拒绝未知请求字段。"""

    model_config = ConfigDict(extra="forbid")


class Envelope[T](Contract):
    data: T
    data_epoch: UUID | None


class Page[T](Contract):
    items: list[T]
    total: int
    page: int
    page_size: int
    total_pages: int


class CursorPage[T](Contract):
    items: list[T]
    next_cursor: int | None
    has_more: bool


class ErrorDetail(Contract):
    code: str
    message: str
    details: dict[str, JsonValue] = Field(default_factory=dict)


class ErrorResponse(Contract):
    error: ErrorDetail
    data_epoch: UUID | None = None


class Period(Contract):
    """Period 接口数据结构。"""

    id: UUID
    period_key: str
    period_start_date: date
    scheduled_at: int
    deadline_at: int
    status: PeriodStatus
    is_first_period: bool
    initial_auto_used: bool
    retry_used: int
    next_retry_at: int | None
    finalized_at: int | None
    snapshot_id: UUID | None
    project_count: int | None


class Snapshot(Contract):
    """Snapshot 接口数据结构。"""

    id: UUID
    period_id: UUID
    captured_at: int
    committed_at: int
    collection_type: Literal["normal", "delayed"]
    project_count: int


class Metrics(Contract):
    """Metrics 接口数据结构。"""

    rank: int | None
    stars_total: int | None
    forks_total: int | None
    stars_period: int | None
    period_date: date | None


class Introduction(Contract):
    """Introduction 接口数据结构。"""

    content: str | None
    content_version: int
    generation_status: IntroStatus
    stale: bool
    generated_at: int | None
    error_code: str | None
    active_task_id: UUID | None


class Repository(Contract):
    """Repository 接口数据结构。"""

    id: UUID
    github_repository_id: int | None
    owner: str
    name: str
    full_name: str
    url: str
    avatar_url: str | None
    description: str | None
    language: str | None
    license: str | None
    topics: list[str]
    availability: Literal["unknown", "available", "inaccessible", "deleted"]
    metadata_updated_at: int | None
    introduction: Introduction
    metrics: Metrics
    favorite: bool
    favorited_at: int | None
    note_count: int = Field(default=0, ge=0)
    appearance_count: int
    consecutive_count: int
    appearance_status: Literal["first", "continuous", "again"] | None
    last_seen_date: date | None


class Weekly(Contract):
    """Weekly 接口数据结构。"""

    current_period: Period | None
    display_period: Period | None
    snapshot: Snapshot | None
    items: list[Repository]
    languages: list[LanguageCount]
    counts: AppearanceCounts
    previous_date: date | None
    next_date: date | None
    manual_collection: ActionGate


class LanguageCount(Contract):
    """LanguageCount 接口数据结构。"""

    language: str | None
    count: int


class AppearanceCounts(Contract):
    """AppearanceCounts 接口数据结构。"""

    all: int
    first: int
    continuous: int
    again: int


class ActionGate(Contract):
    """ActionGate 接口数据结构。"""

    allowed: bool
    reason_code: str | None
    message: str | None
    confirmation_required: bool


class Archive(Contract):
    """Archive 接口数据结构。"""

    periods: list[Period]


class HistoryPoint(Contract):
    """HistoryPoint 接口数据结构。"""

    period: Period
    metrics: Metrics | None
    appearance_status: Literal["first", "continuous", "again"] | None


class History(Contract):
    """History 接口数据结构。"""

    repository_id: UUID
    appearance_count: int
    consecutive_count: int
    best_rank: int | None
    first_seen_date: date | None
    last_seen_date: date | None
    points: list[HistoryPoint]


class Readme(Contract):
    """Readme 接口数据结构。"""

    repository_id: UUID
    markdown: str | None
    translation: dict[str, str] | None = None
    translation_revision: int = 0
    content_version: int
    content_hash: str | None
    source_url: str | None
    file_path: str | None
    branch: str | None
    fetch_status: FetchStatus
    fetched_at: int | None
    checked_at: int | None
    usable_for_chat: bool
    error_code: str | None
    active_task_id: UUID | None
    manual_refresh_active: bool


class Detail(Contract):
    """Detail 接口数据结构。"""

    repository: Repository
    source_period: Period | None
    aliases: list[str]
    readme: Readme
    metadata_fields: list[MetadataField]
    metadata_refresh_active: bool
    chat_gate: ActionGate


class MetadataField(Contract):
    """MetadataField 接口数据结构。"""

    field_name: str
    fetch_status: FetchStatus
    value_observed_at: int | None
    last_checked_at: int | None
    error_code: str | None


class SearchItem(Contract):
    """SearchItem 接口数据结构。"""

    repository: Repository
    matches: list[Match]


class Match(Contract):
    """Match 接口数据结构。"""

    keyword: str
    field: str
    text: str
    start: int
    end: int


class FavoriteState(Contract):
    """FavoriteState 接口数据结构。"""

    repository_id: UUID
    favorite: bool
    favorited_at: int | None


class Task(Contract):
    """Task 接口数据结构。"""

    id: UUID
    task_type: TaskType
    status: TaskStatus
    trigger_type: str
    period_id: UUID | None
    repository_id: UUID | None
    repository_full_name: str | None = None
    parent_task_id: UUID | None
    scheduled_at: int | None
    available_at: int
    started_at: int | None
    finished_at: int | None
    error_code: str | None
    error_message: str | None
    retry: ActionGate


class TaskAttempt(Contract):
    """TaskAttempt 接口数据结构。"""

    id: UUID
    attempt_no: int
    status: TaskStatus
    budget_kind: Literal["none", "initial", "retry"]
    started_at: int
    fetched_at: int | None
    committed_at: int | None
    finished_at: int | None
    duration_ms: int | None
    error_code: str | None


class TaskDetail(Contract):
    """TaskDetail 接口数据结构。"""

    task: Task
    attempts: list[TaskAttempt]
    raw_data_ids: list[UUID]
    snapshot_id: UUID | None
    raw_item_count: int | None
    parsed_item_count: int | None
    unique_item_count: int | None
    validation_status: Literal["pending", "passed", "failed"]
    recovery_message: str | None


class TaskEvent(Contract):
    """TaskEvent 接口数据结构。"""

    id: int
    attempt_id: UUID | None
    event_type: str
    level: str
    message: str
    created_at: int
    details: dict[str, JsonValue]


class RawData(Contract):
    """RawData 接口数据结构。"""

    id: UUID
    source_url: str
    http_status: int
    content_type: str | None
    content_hash: str
    content_size: int
    fetched_at: int
    text: str


IntroductionWaitingReason = Literal[
    "MODEL_NOT_CONFIGURED",
    "MODEL_UNAVAILABLE",
    "METADATA_PENDING",
    "CHAT_IN_PROGRESS",
    "SYSTEM_PAUSED",
    "QUEUED",
]


class CollectionOverview(Contract):
    """CollectionOverview 接口数据结构。"""

    current_period: Period | None
    next_scheduled_at: int | None
    last_collection: Task | None
    active_collection: Task | None
    manual_collection: ActionGate
    retry_remaining: int
    metadata: WorkCounts
    introductions: WorkCounts
    introduction_revision: int = 0
    introduction_waiting_reasons: dict[
        IntroductionWaitingReason,
        int,
    ] = Field(default_factory=dict)


class WorkCounts(Contract):
    """WorkCounts 接口数据结构。"""

    queued: int
    running: int
    succeeded: int
    failed: int
    partial: int


class TaskAccepted(Contract):
    """TaskAccepted 接口数据结构。"""

    task_id: UUID
    status: TaskStatus


class BatchAccepted(Contract):
    """BatchAccepted 接口数据结构。"""

    task_ids: list[UUID]


class ManualCollection(Contract):
    """ManualCollection 接口数据结构。"""

    idempotency_key: UUID
    replace_running_task_id: UUID | None = None


class RetryRequest(Contract):
    """RetryRequest 接口数据结构。"""

    idempotency_key: UUID
    replace_running_task_id: UUID | None = None


class OperationRequest(Contract):
    """OperationRequest 接口数据结构。"""

    idempotency_key: UUID


class BatchRetry(Contract):
    """BatchRetry 接口数据结构。"""

    idempotency_key: UUID
    task_ids: list[UUID] | None = None


class SystemStatus(Contract):
    """SystemStatus 接口数据结构。"""

    data_epoch: UUID | None
    ready: bool
    maintenance_mode: bool
    maintenance_reason: str | None
    active_restore_id: UUID | None
    missing_credentials: list[str]


class GeneralSettings(Contract):
    """GeneralSettings 接口数据结构。"""

    theme: Literal["light", "dark", "system"]
    sidebar_width: int | None
    ai_panel_width: int | None
    revision: int


class GeneralUpdate(Contract):
    """GeneralUpdate 接口数据结构。"""

    theme: Literal["light", "dark", "system"]
    sidebar_width: StrictInt | None = None
    ai_panel_width: StrictInt | None = None
    revision: StrictInt


class GithubSettings(Contract):
    """GithubSettings 接口数据结构。"""

    token_configured: bool
    token_mask: str | None
    revision: int


class GithubUpdate(Contract):
    """GithubUpdate 接口数据结构。"""

    revision: StrictInt
    token_action: Literal["keep", "replace", "clear"]
    token: SecretStr | None = None


class GithubTest(Contract):
    """GithubTest 接口数据结构。"""

    token: SecretStr | None = None
    use_saved_token: bool = Field(default=False, strict=True)
    draft_id: UUID


class ConnectionResult(Contract):
    """ConnectionResult 接口数据结构。"""

    draft_id: UUID
    success: bool
    message: str
    latency_ms: int | None
    error_code: str | None
    rate_limit_remaining: int | None
    rate_limit_reset_at: int | None


class CollectionSettings(Contract):
    """CollectionSettings 接口数据结构。"""

    timezone: Literal["Asia/Shanghai"]
    scheduled_weekday: Literal["Monday"]
    scheduled_time: Literal["09:00"]
    deadline_weekday: Literal["Saturday"]
    effective_deadline_weekday: Literal["Saturday", "Sunday"]
    deadline_time: Literal["00:00"]
    retry_minutes: list[int]
    next_scheduled_at: int | None


class ModelConfig(Contract):
    """ModelConfig 接口数据结构。"""

    id: UUID
    name: str
    provider: Provider
    base_url: str
    model_name: str
    enabled: bool
    key_configured: bool
    key_mask: str | None
    parameters: dict[str, JsonValue]
    revision: int
    connection_status: Literal["untested", "succeeded", "failed"]
    tested_at: int | None
    in_use: bool


class ModelDraft(Contract):
    """ModelDraft 接口数据结构。"""

    name: str
    provider: Provider
    base_url: HttpUrl
    model_name: str
    enabled: bool = True
    parameters: dict[str, JsonValue] = Field(default_factory=dict)
    key_action: Literal["keep", "replace", "clear"] = "keep"
    api_key: SecretStr | None = None
    tested_draft_id: UUID | None = None


class ModelUpdate(Contract):
    """ModelUpdate 接口数据结构。"""

    revision: int
    draft: ModelDraft


class ModelTest(Contract):
    """ModelTest 接口数据结构。"""

    draft_id: UUID
    model_id: UUID | None = None
    draft: ModelDraft


class ModelSelection(Contract):
    """ModelSelection 接口数据结构。"""

    default_chat_model_id: UUID | None
    introduction_model_id: UUID | None
    revision: int


class ModelDelete(Contract):
    """ModelDelete 接口数据结构。"""

    revision: int
    replacement_default_id: UUID | None = None
    replacement_introduction_id: UUID | None = None


class Session(Contract):
    """Session 接口数据结构。"""

    id: UUID
    repository_id: UUID
    title: str
    selected_model_id: UUID | None
    selected_model_name: str | None
    last_message_at: int | None
    created_at: int
    updated_at: int
    active_generation_id: UUID | None
    requires_model_selection: bool


class SessionCreate(Contract):
    """SessionCreate 接口数据结构。"""

    model_id: UUID | None = None


class SessionModel(Contract):
    """SessionModel 接口数据结构。"""

    model_id: UUID


class Message(Contract):
    """Message 接口数据结构。"""

    id: UUID
    session_id: UUID
    sequence_no: int
    role: Literal["user", "assistant"]
    content: str
    status: MessageStatus
    reply_to_message_id: UUID | None
    active_generation_id: UUID | None
    created_at: int
    updated_at: int
    sources: list[ContextSource]
    model_name: str | None


class ContextSource(Contract):
    """ContextSource 接口数据结构。"""

    source_type: Literal[
        "repository", "readme", "description", "introduction", "message", "system_prompt"
    ]
    source_identifier: str
    source_version: str | None
    content_hash: str | None
    source_url: str | None
    included: bool
    truncated: bool


class SendMessage(Contract):
    """SendMessage 接口数据结构。"""

    content: str = Field(min_length=1)
    idempotency_key: UUID


class Generation(Contract):
    """Generation 接口数据结构。"""

    id: UUID
    task_id: UUID
    session_id: UUID
    user_message_id: UUID
    assistant_message_id: UUID
    generation_type: Literal["initial", "regenerate"]
    status: GenerationStatus
    partial_content: str
    model_name: str
    context_truncated: bool
    limited_context: bool
    sources: list[ContextSource]
    error_code: str | None
    started_at: int | None
    finished_at: int | None


class DatabaseInfo(Contract):
    """DatabaseInfo 接口数据结构。"""

    schema_version: str | None
    size_bytes: int | None
    snapshot_count: int | None
    repository_count: int | None
    favorite_count: int | None
    session_count: int | None


class Backup(Contract):
    """Backup 接口数据结构。"""

    id: UUID
    task_id: UUID | None
    backup_type: Literal["auto", "manual"]
    file_name: str
    file_size: int | None
    checksum: str | None
    schema_version: str | None
    status: TaskStatus
    created_at: int
    finished_at: int | None
    error_code: str | None
    downloadable: bool


class RestoreResult(Contract):
    """同步覆盖恢复成功结果。"""

    id: UUID
    status: Literal["succeeded"]
    data_epoch: UUID
    missing_credentials: list[str]


class RestorePreview(Contract):
    """RestorePreview 接口数据结构。"""

    preview_id: UUID
    file_name: str
    checksum: str
    schema_version: str
    compatible: bool
    counts: DatabaseInfo
    active_task_count: int
    warnings: list[str]
    expires_at: int
    data_epoch: UUID


class RestoreRequest(Contract):
    """RestoreRequest 接口数据结构。"""

    preview_id: UUID
    confirm_overwrite: Literal[True]
    idempotency_key: UUID


class RestoreStatus(Contract):
    """RestoreStatus 接口数据结构。"""

    id: UUID
    status: Literal["running", "succeeded", "failed", "interrupted"]
    phase: str
    rollback_status: Literal["not_required", "pending", "succeeded", "failed"]
    error_code: str | None
    data_epoch: UUID | None


class Deleted(Contract):
    """Deleted 接口数据结构。"""

    id: UUID
    deleted: bool


class RepositoryNote(Contract):
    """项目个人备注。"""

    title: str

    id: UUID
    repository_id: UUID
    content: str
    revision: int
    created_at: int
    updated_at: int


class RepositoryNoteCreate(Contract):
    """创建个人备注。"""

    title: str = Field(default="", max_length=120, pattern=r"^[^\r\n\x00]*$")
    content: str = Field(
        min_length=1,
        max_length=50000,
    )


class RepositoryNoteUpdate(Contract):
    """更新个人备注。"""

    title: str = Field(default="", max_length=120, pattern=r"^[^\r\n\x00]*$")
    content: str = Field(
        min_length=1,
        max_length=50000,
    )

    revision: StrictInt = Field(ge=0)


class RepositoryNotePage(Contract):
    items: list[RepositoryNote]
    total: int
    page: int
    page_size: int
    total_pages: int


class RepositoryNoteDeleted(Contract):
    deleted: bool
    id: UUID


class EventData(Contract):
    """EventData 接口数据结构。"""

    event_id: str
    data_epoch: UUID
    generation_id: UUID | None
    task_id: UUID | None
    status: str | None
    delta: str | None
    partial_content: str | None
    error_code: str | None
    message: str | None
    generation: Generation | None


# 允许前向引用的复合响应模型在模块加载完成后解析。
for _model in Contract.__subclasses__():
    _model.model_rebuild()
