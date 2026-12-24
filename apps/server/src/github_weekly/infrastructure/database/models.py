"""正式数据库 ORM：字段与约束对应数据库详细设计 V1.0。"""

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class CollectionPeriods(Base):
    """collection_periods 数据实体。"""

    __tablename__ = "collection_periods"
    __table_args__ = (
        CheckConstraint("retry_used BETWEEN 0 AND 3", name="c1"),
        CheckConstraint("scheduled_at < deadline_at", name="c2"),
        CheckConstraint(
            "status IN ('pending', 'success_normal', 'success_delayed', 'missed', 'exempt')",
            name="c3",
        ),
        CheckConstraint("is_first_period IN (0, 1)", name="c4"),
        CheckConstraint("initial_auto_used IN (0, 1)", name="c5"),
        CheckConstraint("retry_used >= 0", name="c6"),
        Index("ix_collection_periods_status_deadline_at", "status", "deadline_at"),
        Index(
            "ux_collection_periods_partial_0",
            "is_first_period",
            unique=True,
            sqlite_where=text("is_first_period = 1"),
        ),
    )
    id: Mapped[str] = mapped_column(Text(), nullable=False, primary_key=True)
    period_key: Mapped[str] = mapped_column(Text(), nullable=False, unique=True)
    period_start_date: Mapped[str] = mapped_column(Text(), nullable=False, unique=True)
    scheduled_at: Mapped[int] = mapped_column(Integer(), nullable=False)
    deadline_at: Mapped[int] = mapped_column(Integer(), nullable=False)
    status: Mapped[str] = mapped_column(Text(), nullable=False)
    is_first_period: Mapped[int] = mapped_column(
        Integer(), nullable=False, server_default=text("0")
    )
    initial_auto_used: Mapped[int] = mapped_column(
        Integer(), nullable=False, server_default=text("0")
    )
    retry_used: Mapped[int] = mapped_column(Integer(), nullable=False, server_default=text("0"))
    next_retry_at: Mapped[int | None] = mapped_column(Integer(), nullable=True)
    finalized_at: Mapped[int | None] = mapped_column(Integer(), nullable=True)
    created_at: Mapped[int] = mapped_column(Integer(), nullable=False)
    updated_at: Mapped[int] = mapped_column(Integer(), nullable=False)


class Repositories(Base):
    """repositories 数据实体。"""

    __tablename__ = "repositories"
    __table_args__ = (
        CheckConstraint("github_repository_id IS NULL OR github_repository_id > 0", name="c1"),
        CheckConstraint(
            "(identity_status = 'confirmed' AND github_repository_id IS "
            "NOT NULL) OR (identity_status != 'confirmed' AND "
            "github_repository_id IS NULL)",
            name="c2",
        ),
        CheckConstraint("identity_status IN ('provisional', 'confirmed', 'merged')", name="c3"),
        CheckConstraint(
            "availability_status IN ('unknown', 'available', 'inaccessible', 'deleted')", name="c4"
        ),
        Index("ix_repositories_current_full_name", "current_full_name"),
        Index(
            "ux_repositories_partial_0",
            text("lower(current_full_name)"),
            unique=True,
            sqlite_where=text("identity_status = 'provisional'"),
        ),
    )
    id: Mapped[str] = mapped_column(Text(), nullable=False, primary_key=True)
    github_repository_id: Mapped[int | None] = mapped_column(Integer(), nullable=True, unique=True)
    current_full_name: Mapped[str] = mapped_column(Text(), nullable=False)
    current_owner: Mapped[str] = mapped_column(Text(), nullable=False)
    current_name: Mapped[str] = mapped_column(Text(), nullable=False)
    current_url: Mapped[str] = mapped_column(Text(), nullable=False)
    identity_status: Mapped[str] = mapped_column(Text(), nullable=False)
    availability_status: Mapped[str] = mapped_column(Text(), nullable=False)
    availability_checked_at: Mapped[int | None] = mapped_column(Integer(), nullable=True)
    created_at: Mapped[int] = mapped_column(Integer(), nullable=False)
    updated_at: Mapped[int] = mapped_column(Integer(), nullable=False)


class AiModelConfigs(Base):
    """ai_model_configs 数据实体。"""

    __tablename__ = "ai_model_configs"
    __table_args__ = (
        CheckConstraint("enabled IN (0, 1)", name="c1"),
        CheckConstraint("parameters_json IS NULL OR json_valid(parameters_json)", name="c2"),
        CheckConstraint("revision >= 0", name="c3"),
        CheckConstraint("connection_status IN ('untested', 'succeeded', 'failed')", name="c4"),
    )
    id: Mapped[str] = mapped_column(Text(), nullable=False, primary_key=True)
    name: Mapped[str] = mapped_column(Text(), nullable=False)
    provider: Mapped[str] = mapped_column(Text(), nullable=False)
    base_url: Mapped[str] = mapped_column(Text(), nullable=False)
    model_name: Mapped[str] = mapped_column(Text(), nullable=False)
    secret_ref: Mapped[str | None] = mapped_column(Text(), nullable=True)
    enabled: Mapped[int] = mapped_column(Integer(), nullable=False, server_default=text("1"))
    parameters_json: Mapped[str] = mapped_column(Text(), nullable=False)
    revision: Mapped[int] = mapped_column(Integer(), nullable=False, server_default=text("0"))
    connection_status: Mapped[str] = mapped_column(Text(), nullable=False)
    tested_at: Mapped[int | None] = mapped_column(Integer(), nullable=True)
    created_at: Mapped[int] = mapped_column(Integer(), nullable=False)
    updated_at: Mapped[int] = mapped_column(Integer(), nullable=False)


class Tasks(Base):
    """tasks 数据实体。"""

    __tablename__ = "tasks"
    __table_args__ = (
        CheckConstraint("task_type != 'collection' OR period_id IS NOT NULL", name="c1"),
        CheckConstraint(
            "task_type NOT IN ('metadata_refresh','readme_refresh',"
            "'introduction_generate','chat_generate') OR repository_id "
            "IS NOT NULL",
            name="c2",
        ),
        CheckConstraint(
            "task_type IN ('collection', 'metadata_refresh', "
            "'readme_refresh', 'introduction_generate', 'chat_generate', "
            "'backup', 'restore')",
            name="c3",
        ),
        CheckConstraint(
            "status IN ('queued', 'running', 'succeeded', 'failed', 'cancelled', 'interrupted')",
            name="c4",
        ),
        CheckConstraint(
            "trigger_type IN ('scheduled', 'manual', 'retry', 'startup', "
            "'wakeup', 'post_collection', 'configuration', "
            "'pre_restore', 'pre_migration')",
            name="c5",
        ),
        CheckConstraint("payload_json IS NULL OR json_valid(payload_json)", name="c6"),
        Index("ix_tasks_status_available_at_priority", "status", "available_at", "priority"),
        Index("ix_tasks_period_id_task_type", "period_id", "task_type"),
        Index("ix_tasks_repository_id_task_type_status", "repository_id", "task_type", "status"),
        Index("ix_tasks_parent_task_id", "parent_task_id"),
        Index(
            "ux_tasks_partial_0",
            "task_type",
            unique=True,
            sqlite_where=text(
                "status = 'running' AND task_type IN "
                "('collection','chat_generate','introduction_generate')"
            ),
        ),
    )
    id: Mapped[str] = mapped_column(Text(), nullable=False, primary_key=True)
    task_type: Mapped[str] = mapped_column(Text(), nullable=False)
    status: Mapped[str] = mapped_column(Text(), nullable=False)
    priority: Mapped[int] = mapped_column(Integer(), nullable=False, server_default=text("0"))
    trigger_type: Mapped[str] = mapped_column(Text(), nullable=False)
    period_id: Mapped[str | None] = mapped_column(
        Text(), ForeignKey("collection_periods.id", ondelete="RESTRICT"), nullable=True
    )
    repository_id: Mapped[str | None] = mapped_column(
        Text(), ForeignKey("repositories.id", ondelete="RESTRICT"), nullable=True
    )
    parent_task_id: Mapped[str | None] = mapped_column(
        Text(), ForeignKey("tasks.id", ondelete="RESTRICT"), nullable=True
    )
    idempotency_key: Mapped[str] = mapped_column(Text(), nullable=False, unique=True)
    payload_json: Mapped[str] = mapped_column(Text(), nullable=False)
    scheduled_at: Mapped[int | None] = mapped_column(Integer(), nullable=True)
    available_at: Mapped[int] = mapped_column(Integer(), nullable=False)
    started_at: Mapped[int | None] = mapped_column(Integer(), nullable=True)
    finished_at: Mapped[int | None] = mapped_column(Integer(), nullable=True)
    cancel_requested_at: Mapped[int | None] = mapped_column(Integer(), nullable=True)
    error_code: Mapped[str | None] = mapped_column(Text(), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text(), nullable=True)
    created_at: Mapped[int] = mapped_column(Integer(), nullable=False)
    updated_at: Mapped[int] = mapped_column(Integer(), nullable=False)


class TaskAttempts(Base):
    """task_attempts 数据实体。"""

    __tablename__ = "task_attempts"
    __table_args__ = (
        CheckConstraint("attempt_no > 0", name="c1"),
        CheckConstraint(
            "(budget_kind = 'none' AND budget_consumed = 0) OR "
            "(budget_kind != 'none' AND budget_consumed = 1)",
            name="c2",
        ),
        CheckConstraint(
            "status IN ('running', 'succeeded', 'failed', 'cancelled', 'interrupted')", name="c3"
        ),
        CheckConstraint("budget_consumed IN (0, 1)", name="c4"),
        CheckConstraint("budget_kind IN ('none', 'initial', 'retry')", name="c5"),
        CheckConstraint("duration_ms >= 0", name="c6"),
        UniqueConstraint("task_id", "attempt_no"),
    )
    id: Mapped[str] = mapped_column(Text(), nullable=False, primary_key=True)
    task_id: Mapped[str] = mapped_column(
        Text(), ForeignKey("tasks.id", ondelete="RESTRICT"), nullable=False
    )
    attempt_no: Mapped[int] = mapped_column(Integer(), nullable=False)
    status: Mapped[str] = mapped_column(Text(), nullable=False)
    budget_consumed: Mapped[int] = mapped_column(
        Integer(), nullable=False, server_default=text("0")
    )
    budget_kind: Mapped[str] = mapped_column(Text(), nullable=False)
    started_at: Mapped[int] = mapped_column(Integer(), nullable=False)
    fetched_at: Mapped[int | None] = mapped_column(Integer(), nullable=True)
    committed_at: Mapped[int | None] = mapped_column(Integer(), nullable=True)
    finished_at: Mapped[int | None] = mapped_column(Integer(), nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer(), nullable=True)
    error_code: Mapped[str | None] = mapped_column(Text(), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text(), nullable=True)


class CollectionRawData(Base):
    """collection_raw_data 数据实体。"""

    __tablename__ = "collection_raw_data"
    __table_args__ = (
        CheckConstraint("http_status BETWEEN 100 AND 599", name="c1"),
        CheckConstraint("content_encoding IN ('identity', 'gzip')", name="c2"),
        CheckConstraint("content_size >= 0", name="c3"),
        Index("ix_collection_raw_data_attempt_id", "attempt_id"),
    )
    id: Mapped[str] = mapped_column(Text(), nullable=False, primary_key=True)
    attempt_id: Mapped[str] = mapped_column(
        Text(), ForeignKey("task_attempts.id", ondelete="RESTRICT"), nullable=False
    )
    source_url: Mapped[str] = mapped_column(Text(), nullable=False)
    http_status: Mapped[int] = mapped_column(Integer(), nullable=False)
    content_type: Mapped[str | None] = mapped_column(Text(), nullable=True)
    content_encoding: Mapped[str] = mapped_column(Text(), nullable=False)
    response_body: Mapped[bytes] = mapped_column(LargeBinary(), nullable=False)
    content_hash: Mapped[str] = mapped_column(Text(), nullable=False)
    content_size: Mapped[int] = mapped_column(Integer(), nullable=False)
    fetched_at: Mapped[int] = mapped_column(Integer(), nullable=False)
    created_at: Mapped[int] = mapped_column(Integer(), nullable=False)


class WeeklySnapshots(Base):
    """weekly_snapshots 数据实体。"""

    __tablename__ = "weekly_snapshots"
    __table_args__ = (
        CheckConstraint("raw_item_count > 0 AND raw_item_count = parsed_item_count", name="c1"),
        CheckConstraint("raw_item_count >= 0", name="c2"),
        CheckConstraint("parsed_item_count >= 0", name="c3"),
        CheckConstraint("collection_type IN ('normal', 'delayed')", name="c4"),
    )
    id: Mapped[str] = mapped_column(Text(), nullable=False, primary_key=True)
    period_id: Mapped[str] = mapped_column(
        Text(),
        ForeignKey("collection_periods.id", ondelete="RESTRICT"),
        nullable=False,
        unique=True,
    )
    task_id: Mapped[str] = mapped_column(
        Text(), ForeignKey("tasks.id", ondelete="RESTRICT"), nullable=False, unique=True
    )
    raw_data_id: Mapped[str] = mapped_column(
        Text(),
        ForeignKey("collection_raw_data.id", ondelete="RESTRICT"),
        nullable=False,
        unique=True,
    )
    source_url: Mapped[str] = mapped_column(Text(), nullable=False)
    captured_at: Mapped[int] = mapped_column(Integer(), nullable=False)
    committed_at: Mapped[int] = mapped_column(Integer(), nullable=False)
    raw_item_count: Mapped[int] = mapped_column(Integer(), nullable=False)
    parsed_item_count: Mapped[int] = mapped_column(Integer(), nullable=False)
    parser_version: Mapped[str] = mapped_column(Text(), nullable=False)
    collection_type: Mapped[str] = mapped_column(Text(), nullable=False)
    created_at: Mapped[int] = mapped_column(Integer(), nullable=False)


class WeeklySnapshotItems(Base):
    """weekly_snapshot_items 数据实体。"""

    __tablename__ = "weekly_snapshot_items"
    __table_args__ = (
        CheckConstraint("original_rank > 0", name="c1"),
        CheckConstraint("stars_total >= 0", name="c2"),
        CheckConstraint("forks_total >= 0", name="c3"),
        CheckConstraint("stars_period >= 0", name="c4"),
        UniqueConstraint("snapshot_id", "original_rank"),
        Index("ix_weekly_snapshot_items_repository_id_snapshot_id", "repository_id", "snapshot_id"),
    )
    id: Mapped[str] = mapped_column(Text(), nullable=False, primary_key=True)
    snapshot_id: Mapped[str] = mapped_column(
        Text(), ForeignKey("weekly_snapshots.id", ondelete="RESTRICT"), nullable=False
    )
    repository_id: Mapped[str] = mapped_column(
        Text(), ForeignKey("repositories.id", ondelete="RESTRICT"), nullable=False
    )
    original_rank: Mapped[int] = mapped_column(Integer(), nullable=False)
    original_full_name: Mapped[str] = mapped_column(Text(), nullable=False)
    original_url: Mapped[str] = mapped_column(Text(), nullable=False)
    original_description: Mapped[str | None] = mapped_column(Text(), nullable=True)
    original_language: Mapped[str | None] = mapped_column(Text(), nullable=True)
    stars_total: Mapped[int | None] = mapped_column(Integer(), nullable=True)
    forks_total: Mapped[int | None] = mapped_column(Integer(), nullable=True)
    stars_period: Mapped[int | None] = mapped_column(Integer(), nullable=True)
    created_at: Mapped[int] = mapped_column(Integer(), nullable=False)


class RepositoryNames(Base):
    """repository_names 数据实体。"""

    __tablename__ = "repository_names"
    __table_args__ = (
        UniqueConstraint("repository_id", "normalized_name"),
        Index("ix_repository_names_normalized_name", "normalized_name"),
    )
    id: Mapped[str] = mapped_column(Text(), nullable=False, primary_key=True)
    repository_id: Mapped[str] = mapped_column(
        Text(), ForeignKey("repositories.id", ondelete="RESTRICT"), nullable=False
    )
    full_name: Mapped[str] = mapped_column(Text(), nullable=False)
    normalized_name: Mapped[str] = mapped_column(Text(), nullable=False)
    owner: Mapped[str] = mapped_column(Text(), nullable=False)
    name: Mapped[str] = mapped_column(Text(), nullable=False)
    first_seen_at: Mapped[int] = mapped_column(Integer(), nullable=False)
    last_seen_at: Mapped[int] = mapped_column(Integer(), nullable=False)


class RepositoryMetadata(Base):
    """repository_metadata 数据实体。"""

    __tablename__ = "repository_metadata"
    __table_args__ = (
        CheckConstraint(
            "field_name IN ('description', 'language', 'stars', 'forks', "
            "'license', 'topics', 'avatar_url', 'homepage', "
            "'default_branch', 'github_created_at', 'github_updated_at')",
            name="c1",
        ),
        CheckConstraint("value_json IS NULL OR json_valid(value_json)", name="c2"),
        CheckConstraint(
            "fetch_status IN ('pending', 'running', 'succeeded', "
            "'failed', 'rate_limited', 'inaccessible', 'not_found', "
            "'interrupted')",
            name="c3",
        ),
        CheckConstraint("request_revision >= 0", name="c4"),
        UniqueConstraint("repository_id", "field_name"),
    )
    id: Mapped[str] = mapped_column(Text(), nullable=False, primary_key=True)
    repository_id: Mapped[str] = mapped_column(
        Text(), ForeignKey("repositories.id", ondelete="RESTRICT"), nullable=False
    )
    field_name: Mapped[str] = mapped_column(Text(), nullable=False)
    value_json: Mapped[str | None] = mapped_column(Text(), nullable=True)
    value_observed_at: Mapped[int | None] = mapped_column(Integer(), nullable=True)
    fetch_status: Mapped[str] = mapped_column(Text(), nullable=False)
    last_checked_at: Mapped[int | None] = mapped_column(Integer(), nullable=True)
    request_revision: Mapped[int] = mapped_column(
        Integer(), nullable=False, server_default=text("0")
    )
    error_code: Mapped[str | None] = mapped_column(Text(), nullable=True)


class RepositoryRedirects(Base):
    """repository_redirects 数据实体。"""

    __tablename__ = "repository_redirects"
    __table_args__ = (
        CheckConstraint("source_repository_id != target_repository_id", name="c1"),
        Index("ix_repository_redirects_target_repository_id", "target_repository_id"),
        Index("ix_repository_redirects_task_id", "task_id"),
    )
    source_repository_id: Mapped[str] = mapped_column(
        Text(), ForeignKey("repositories.id", ondelete="RESTRICT"), nullable=False, primary_key=True
    )
    target_repository_id: Mapped[str] = mapped_column(
        Text(), ForeignKey("repositories.id", ondelete="RESTRICT"), nullable=False
    )
    merge_reason: Mapped[str] = mapped_column(Text(), nullable=False)
    merged_at: Mapped[int] = mapped_column(Integer(), nullable=False)
    task_id: Mapped[str] = mapped_column(
        Text(), ForeignKey("tasks.id", ondelete="RESTRICT"), nullable=False
    )


class TaskEvents(Base):
    """task_events 数据实体。"""

    __tablename__ = "task_events"
    __table_args__ = (
        CheckConstraint("level IN ('DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL')", name="c1"),
        CheckConstraint("details_json IS NULL OR json_valid(details_json)", name="c2"),
        Index("ix_task_events_task_id_id", "task_id", "id"),
        Index("ix_task_events_attempt_id", "attempt_id"),
        {"sqlite_autoincrement": True},
    )
    id: Mapped[int] = mapped_column(Integer(), nullable=False, primary_key=True)
    task_id: Mapped[str] = mapped_column(
        Text(), ForeignKey("tasks.id", ondelete="RESTRICT"), nullable=False
    )
    attempt_id: Mapped[str | None] = mapped_column(
        Text(), ForeignKey("task_attempts.id", ondelete="RESTRICT"), nullable=True
    )
    event_type: Mapped[str] = mapped_column(Text(), nullable=False)
    level: Mapped[str] = mapped_column(Text(), nullable=False)
    message: Mapped[str] = mapped_column(Text(), nullable=False)
    details_json: Mapped[str] = mapped_column(Text(), nullable=False)
    created_at: Mapped[int] = mapped_column(Integer(), nullable=False)


class RepositoryReadmes(Base):
    """repository_readmes 数据实体。"""

    __tablename__ = "repository_readmes"
    __table_args__ = (
        CheckConstraint("content_version >= 0", name="c1"),
        CheckConstraint(
            "fetch_status IN ('pending', 'running', 'succeeded', "
            "'failed', 'inaccessible', 'not_found', 'rate_limited', "
            "'interrupted')",
            name="c2",
        ),
        CheckConstraint("request_revision >= 0", name="c3"),
    )
    repository_id: Mapped[str] = mapped_column(
        Text(), ForeignKey("repositories.id", ondelete="RESTRICT"), nullable=False, primary_key=True
    )
    content: Mapped[str | None] = mapped_column(Text(), nullable=True)
    content_hash: Mapped[str | None] = mapped_column(Text(), nullable=True)
    content_version: Mapped[int] = mapped_column(
        Integer(), nullable=False, server_default=text("0")
    )
    file_path: Mapped[str | None] = mapped_column(Text(), nullable=True)
    source_url: Mapped[str | None] = mapped_column(Text(), nullable=True)
    branch: Mapped[str | None] = mapped_column(Text(), nullable=True)
    fetch_status: Mapped[str] = mapped_column(Text(), nullable=False)
    request_revision: Mapped[int] = mapped_column(
        Integer(), nullable=False, server_default=text("0")
    )
    fetched_at: Mapped[int | None] = mapped_column(Integer(), nullable=True)
    checked_at: Mapped[int | None] = mapped_column(Integer(), nullable=True)
    error_code: Mapped[str | None] = mapped_column(Text(), nullable=True)


class RepositoryIntroductions(Base):
    """repository_introductions 数据实体。"""

    __tablename__ = "repository_introductions"
    __table_args__ = (
        CheckConstraint("content_version >= 0", name="c1"),
        CheckConstraint(
            "generation_status IN ('pending', 'running', 'succeeded', "
            "'failed', 'cancelled', 'interrupted')",
            name="c2",
        ),
        CheckConstraint("request_revision >= 0", name="c3"),
        Index("ix_repository_introductions_model_config_id", "model_config_id"),
    )
    repository_id: Mapped[str] = mapped_column(
        Text(), ForeignKey("repositories.id", ondelete="RESTRICT"), nullable=False, primary_key=True
    )
    content: Mapped[str | None] = mapped_column(Text(), nullable=True)
    content_version: Mapped[int] = mapped_column(
        Integer(), nullable=False, server_default=text("0")
    )
    source_fingerprint: Mapped[str | None] = mapped_column(Text(), nullable=True)
    source_readme_hash: Mapped[str | None] = mapped_column(Text(), nullable=True)
    source_description_hash: Mapped[str | None] = mapped_column(Text(), nullable=True)
    model_config_id: Mapped[str | None] = mapped_column(
        Text(), ForeignKey("ai_model_configs.id", ondelete="SET NULL"), nullable=True
    )
    provider: Mapped[str | None] = mapped_column(Text(), nullable=True)
    model_name: Mapped[str | None] = mapped_column(Text(), nullable=True)
    generation_status: Mapped[str] = mapped_column(Text(), nullable=False)
    request_revision: Mapped[int] = mapped_column(
        Integer(), nullable=False, server_default=text("0")
    )
    generated_at: Mapped[int | None] = mapped_column(Integer(), nullable=True)
    updated_at: Mapped[int] = mapped_column(Integer(), nullable=False)
    error_code: Mapped[str | None] = mapped_column(Text(), nullable=True)


class Favorites(Base):
    """favorites 数据实体。"""

    __tablename__ = "favorites"
    __table_args__ = (Index("ix_favorites_created_at", "created_at"),)
    repository_id: Mapped[str] = mapped_column(
        Text(), ForeignKey("repositories.id", ondelete="RESTRICT"), nullable=False, primary_key=True
    )
    created_at: Mapped[int] = mapped_column(Integer(), nullable=False)


class RepositoryNotes(Base):
    """项目个人备注，仅供本地用户使用。"""

    __tablename__ = "repository_notes"
    title: Mapped[str] = mapped_column(Text(), server_default="")

    __table_args__ = (
        CheckConstraint(
            "length(trim(content)) > 0",
            name="c1",
        ),
        CheckConstraint(
            "length(content) <= 50000",
            name="c2",
        ),
        CheckConstraint(
            "revision >= 0",
            name="c3",
        ),
        CheckConstraint("length(title) <= 120", name="c4"),
        Index(
            "ix_repository_notes_repository_created",
            "repository_id",
            "created_at",
            "id",
        ),
    )

    id: Mapped[str] = mapped_column(
        Text(),
        primary_key=True,
        nullable=False,
    )

    repository_id: Mapped[str] = mapped_column(
        Text(),
        ForeignKey(
            "repositories.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    content: Mapped[str] = mapped_column(
        Text(),
        nullable=False,
    )

    revision: Mapped[int] = mapped_column(
        Integer(),
        nullable=False,
        server_default=text("0"),
    )

    created_at: Mapped[int] = mapped_column(
        Integer(),
        nullable=False,
    )

    updated_at: Mapped[int] = mapped_column(
        Integer(),
        nullable=False,
    )


class ChatSessions(Base):
    """chat_sessions 数据实体。"""

    __tablename__ = "chat_sessions"
    __table_args__ = (
        Index(
            "ix_chat_sessions_repository_id_last_message_at_id",
            "repository_id",
            "last_message_at",
            "id",
        ),
        Index("ix_chat_sessions_selected_model_id", "selected_model_id"),
    )
    id: Mapped[str] = mapped_column(Text(), nullable=False, primary_key=True)
    repository_id: Mapped[str] = mapped_column(
        Text(), ForeignKey("repositories.id", ondelete="RESTRICT"), nullable=False
    )
    title: Mapped[str] = mapped_column(Text(), nullable=False)
    selected_model_id: Mapped[str | None] = mapped_column(
        Text(), ForeignKey("ai_model_configs.id", ondelete="SET NULL"), nullable=True
    )
    selected_model_name: Mapped[str | None] = mapped_column(Text(), nullable=True)
    last_message_at: Mapped[int | None] = mapped_column(Integer(), nullable=True)
    created_at: Mapped[int] = mapped_column(Integer(), nullable=False)
    updated_at: Mapped[int] = mapped_column(Integer(), nullable=False)


class ChatMessages(Base):
    """chat_messages 数据实体。"""

    __tablename__ = "chat_messages"
    __table_args__ = (
        CheckConstraint("sequence_no > 0", name="c1"),
        CheckConstraint(
            "(role = 'user' AND reply_to_message_id IS NULL AND "
            "active_generation_id IS NULL) OR (role = 'assistant' AND "
            "reply_to_message_id IS NOT NULL)",
            name="c2",
        ),
        CheckConstraint("role IN ('user', 'assistant')", name="c3"),
        CheckConstraint(
            "status IN ('pending', 'streaming', 'succeeded', 'failed', 'stopped', 'interrupted')",
            name="c4",
        ),
        UniqueConstraint("session_id", "sequence_no"),
        Index("ix_chat_messages_reply_to_message_id", "reply_to_message_id"),
        Index("ix_chat_messages_active_generation_id", "active_generation_id"),
        Index(
            "ux_chat_messages_partial_0",
            "reply_to_message_id",
            unique=True,
            sqlite_where=text("role = 'assistant'"),
        ),
    )
    id: Mapped[str] = mapped_column(Text(), nullable=False, primary_key=True)
    session_id: Mapped[str] = mapped_column(
        Text(), ForeignKey("chat_sessions.id", ondelete="RESTRICT"), nullable=False
    )
    sequence_no: Mapped[int] = mapped_column(Integer(), nullable=False)
    role: Mapped[str] = mapped_column(Text(), nullable=False)
    content: Mapped[str] = mapped_column(Text(), nullable=False)
    status: Mapped[str] = mapped_column(Text(), nullable=False)
    reply_to_message_id: Mapped[str | None] = mapped_column(
        Text(), ForeignKey("chat_messages.id", ondelete="RESTRICT"), nullable=True
    )
    active_generation_id: Mapped[str | None] = mapped_column(
        Text(), ForeignKey("chat_generations.id", ondelete="RESTRICT"), nullable=True
    )
    created_at: Mapped[int] = mapped_column(Integer(), nullable=False)
    updated_at: Mapped[int] = mapped_column(Integer(), nullable=False)


class ChatGenerations(Base):
    """chat_generations 数据实体。"""

    __tablename__ = "chat_generations"
    __table_args__ = (
        CheckConstraint("generation_type IN ('initial', 'regenerate')", name="c1"),
        CheckConstraint(
            "status IN ('queued', 'running', 'succeeded', 'failed', 'stopped', 'interrupted')",
            name="c2",
        ),
        CheckConstraint(
            "model_snapshot_json IS NULL OR json_valid(model_snapshot_json)", name="c3"
        ),
        CheckConstraint("context_truncated IN (0, 1)", name="c4"),
        CheckConstraint("input_tokens >= 0", name="c5"),
        CheckConstraint("output_tokens >= 0", name="c6"),
        Index("ix_chat_generations_session_id_started_at", "session_id", "started_at"),
        Index("ix_chat_generations_user_message_id", "user_message_id"),
        Index("ix_chat_generations_assistant_message_id", "assistant_message_id"),
        Index("ix_chat_generations_model_config_id", "model_config_id"),
    )
    id: Mapped[str] = mapped_column(Text(), nullable=False, primary_key=True)
    task_id: Mapped[str] = mapped_column(
        Text(), ForeignKey("tasks.id", ondelete="RESTRICT"), nullable=False, unique=True
    )
    session_id: Mapped[str] = mapped_column(
        Text(), ForeignKey("chat_sessions.id", ondelete="RESTRICT"), nullable=False
    )
    user_message_id: Mapped[str] = mapped_column(
        Text(), ForeignKey("chat_messages.id", ondelete="RESTRICT"), nullable=False
    )
    assistant_message_id: Mapped[str] = mapped_column(
        Text(), ForeignKey("chat_messages.id", ondelete="RESTRICT"), nullable=False
    )
    generation_type: Mapped[str] = mapped_column(Text(), nullable=False)
    status: Mapped[str] = mapped_column(Text(), nullable=False)
    provider: Mapped[str] = mapped_column(Text(), nullable=False)
    model_name: Mapped[str] = mapped_column(Text(), nullable=False)
    model_config_id: Mapped[str | None] = mapped_column(
        Text(), ForeignKey("ai_model_configs.id", ondelete="SET NULL"), nullable=True
    )
    model_snapshot_json: Mapped[str] = mapped_column(Text(), nullable=False)
    partial_content: Mapped[str] = mapped_column(Text(), nullable=False, server_default=text("''"))
    context_truncated: Mapped[int] = mapped_column(
        Integer(), nullable=False, server_default=text("0")
    )
    input_tokens: Mapped[int | None] = mapped_column(Integer(), nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(Integer(), nullable=True)
    started_at: Mapped[int | None] = mapped_column(Integer(), nullable=True)
    finished_at: Mapped[int | None] = mapped_column(Integer(), nullable=True)
    error_code: Mapped[str | None] = mapped_column(Text(), nullable=True)


class ChatContextSources(Base):
    """chat_context_sources 数据实体。"""

    __tablename__ = "chat_context_sources"
    __table_args__ = (
        CheckConstraint(
            "source_type IN ('repository', 'readme', 'description', "
            "'introduction', 'message', 'system_prompt')",
            name="c1",
        ),
        CheckConstraint("included IN (0, 1)", name="c2"),
        CheckConstraint("truncated IN (0, 1)", name="c3"),
        Index("ix_chat_context_sources_generation_id", "generation_id"),
    )
    id: Mapped[str] = mapped_column(Text(), nullable=False, primary_key=True)
    generation_id: Mapped[str] = mapped_column(
        Text(), ForeignKey("chat_generations.id", ondelete="RESTRICT"), nullable=False
    )
    source_type: Mapped[str] = mapped_column(Text(), nullable=False)
    source_identifier: Mapped[str] = mapped_column(Text(), nullable=False)
    source_version: Mapped[str | None] = mapped_column(Text(), nullable=True)
    content_hash: Mapped[str | None] = mapped_column(Text(), nullable=True)
    source_url: Mapped[str | None] = mapped_column(Text(), nullable=True)
    included: Mapped[int] = mapped_column(Integer(), nullable=False)
    truncated: Mapped[int] = mapped_column(Integer(), nullable=False)
    created_at: Mapped[int] = mapped_column(Integer(), nullable=False)


class AppSettings(Base):
    """app_settings 数据实体。"""

    __tablename__ = "app_settings"
    __table_args__ = (
        CheckConstraint(
            "key IN ('theme', 'sidebar_width', 'ai_panel_width', "
            "'collection_settings', 'default_chat_model_id', "
            "'introduction_model_id', 'github_settings')",
            name="c1",
        ),
        CheckConstraint("value_json IS NULL OR json_valid(value_json)", name="c2"),
        CheckConstraint("revision >= 0", name="c3"),
    )
    key: Mapped[str] = mapped_column(Text(), nullable=False, primary_key=True)
    value_json: Mapped[str] = mapped_column(Text(), nullable=False)
    revision: Mapped[int] = mapped_column(Integer(), nullable=False, server_default=text("0"))
    updated_at: Mapped[int] = mapped_column(Integer(), nullable=False)


class SystemState(Base):
    """system_state 数据实体。"""

    __tablename__ = "system_state"
    __table_args__ = (
        CheckConstraint("id = 1", name="c1"),
        CheckConstraint("maintenance_mode IN (0, 1)", name="c2"),
        CheckConstraint("scheduler_paused IN (0, 1)", name="c3"),
        Index("ix_system_state_first_period_id", "first_period_id"),
    )
    id: Mapped[int] = mapped_column(Integer(), nullable=False, primary_key=True)
    initialized_at: Mapped[int] = mapped_column(Integer(), nullable=False)
    first_period_id: Mapped[str] = mapped_column(
        Text(), ForeignKey("collection_periods.id", ondelete="RESTRICT"), nullable=False
    )
    maintenance_mode: Mapped[int] = mapped_column(
        Integer(), nullable=False, server_default=text("0")
    )
    maintenance_reason: Mapped[str | None] = mapped_column(Text(), nullable=True)
    data_epoch: Mapped[str] = mapped_column(Text(), nullable=False)
    scheduler_paused: Mapped[int] = mapped_column(
        Integer(), nullable=False, server_default=text("0")
    )
    updated_at: Mapped[int] = mapped_column(Integer(), nullable=False)


class BackupRecords(Base):
    """backup_records 数据实体。"""

    __tablename__ = "backup_records"
    __table_args__ = (
        CheckConstraint("backup_type IN ('auto', 'manual')", name="c1"),
        CheckConstraint("file_size >= 0", name="c2"),
        CheckConstraint(
            "status IN ('queued', 'running', 'succeeded', 'failed', 'interrupted')", name="c3"
        ),
        Index("ix_backup_records_backup_type_created_at", "backup_type", "created_at"),
        Index("ix_backup_records_task_id", "task_id"),
    )
    id: Mapped[str] = mapped_column(Text(), nullable=False, primary_key=True)
    task_id: Mapped[str | None] = mapped_column(
        Text(), ForeignKey("tasks.id", ondelete="RESTRICT"), nullable=True
    )
    backup_type: Mapped[str] = mapped_column(Text(), nullable=False)
    trigger_reason: Mapped[str] = mapped_column(Text(), nullable=False)
    file_name: Mapped[str] = mapped_column(Text(), nullable=False)
    file_size: Mapped[int | None] = mapped_column(Integer(), nullable=True)
    checksum: Mapped[str | None] = mapped_column(Text(), nullable=True)
    schema_version: Mapped[str | None] = mapped_column(Text(), nullable=True)
    status: Mapped[str] = mapped_column(Text(), nullable=False)
    created_at: Mapped[int] = mapped_column(Integer(), nullable=False)
    finished_at: Mapped[int | None] = mapped_column(Integer(), nullable=True)
    error_code: Mapped[str | None] = mapped_column(Text(), nullable=True)


class RestoreRecords(Base):
    """restore_records 数据实体。"""

    __tablename__ = "restore_records"
    __table_args__ = (
        CheckConstraint("status IN ('running', 'succeeded', 'failed', 'interrupted')", name="c1"),
        CheckConstraint(
            "rollback_status IN ('not_required', 'pending', 'succeeded', 'failed')", name="c2"
        ),
        Index("ix_restore_records_pre_backup_id", "pre_backup_id"),
    )
    id: Mapped[str] = mapped_column(Text(), nullable=False, primary_key=True)
    source_file_name: Mapped[str] = mapped_column(Text(), nullable=False)
    source_checksum: Mapped[str] = mapped_column(Text(), nullable=False)
    pre_backup_id: Mapped[str | None] = mapped_column(
        Text(), ForeignKey("backup_records.id", ondelete="RESTRICT"), nullable=True
    )
    source_schema_version: Mapped[str] = mapped_column(Text(), nullable=False)
    target_schema_version: Mapped[str] = mapped_column(Text(), nullable=False)
    status: Mapped[str] = mapped_column(Text(), nullable=False)
    rollback_status: Mapped[str] = mapped_column(Text(), nullable=False)
    started_at: Mapped[int] = mapped_column(Integer(), nullable=False)
    finished_at: Mapped[int | None] = mapped_column(Integer(), nullable=True)
    error_code: Mapped[str | None] = mapped_column(Text(), nullable=True)


class ReadmeTranslations(Base):
    """每个项目保留最近一次完整译文。"""

    __tablename__ = "readme_translations"
    repository_id: Mapped[str] = mapped_column(
        Text(), ForeignKey("repositories.id", ondelete="CASCADE"), primary_key=True
    )
    content_hash: Mapped[str] = mapped_column(Text())
    segments_json: Mapped[str] = mapped_column(Text())
    revision: Mapped[int] = mapped_column(Integer())
