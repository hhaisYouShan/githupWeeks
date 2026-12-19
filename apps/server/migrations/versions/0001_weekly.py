"""初始周榜 Schema；冻结的 DDL，不依赖未来 ORM 版本。"""

import sqlalchemy as sa
from alembic import op

revision = "0001_weekly"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    """建立正式业务表及历史保护。"""
    op.create_table(
        "collection_periods",
        sa.Column("id", sa.Text(), nullable=False, primary_key=True),
        sa.Column("period_key", sa.Text(), nullable=False, unique=True),
        sa.Column("period_start_date", sa.Text(), nullable=False, unique=True),
        sa.Column("scheduled_at", sa.Integer(), nullable=False),
        sa.Column("deadline_at", sa.Integer(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("is_first_period", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("initial_auto_used", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("retry_used", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("next_retry_at", sa.Integer(), nullable=True),
        sa.Column("finalized_at", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.Integer(), nullable=False),
        sa.CheckConstraint("retry_used BETWEEN 0 AND 3", name="c1"),
        sa.CheckConstraint("scheduled_at < deadline_at", name="c2"),
        sa.CheckConstraint(
            "status IN ('pending', 'success_normal', 'success_delayed', 'missed', 'exempt')",
            name="c3",
        ),
        sa.CheckConstraint("is_first_period IN (0, 1)", name="c4"),
        sa.CheckConstraint("initial_auto_used IN (0, 1)", name="c5"),
        sa.CheckConstraint("retry_used >= 0", name="c6"),
    )
    op.create_index(
        "ix_collection_periods_status_deadline_at", "collection_periods", ["status", "deadline_at"]
    )
    op.execute(
        "CREATE UNIQUE INDEX ux_collection_periods_partial_0 ON "
        "collection_periods (is_first_period) WHERE is_first_period "
        "= 1"
    )
    op.create_table(
        "repositories",
        sa.Column("id", sa.Text(), nullable=False, primary_key=True),
        sa.Column("github_repository_id", sa.Integer(), nullable=True, unique=True),
        sa.Column("current_full_name", sa.Text(), nullable=False),
        sa.Column("current_owner", sa.Text(), nullable=False),
        sa.Column("current_name", sa.Text(), nullable=False),
        sa.Column("current_url", sa.Text(), nullable=False),
        sa.Column("identity_status", sa.Text(), nullable=False),
        sa.Column("availability_status", sa.Text(), nullable=False),
        sa.Column("availability_checked_at", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.Integer(), nullable=False),
        sa.CheckConstraint("github_repository_id IS NULL OR github_repository_id > 0", name="c1"),
        sa.CheckConstraint(
            "(identity_status = 'confirmed' AND github_repository_id IS "
            "NOT NULL) OR (identity_status != 'confirmed' AND "
            "github_repository_id IS NULL)",
            name="c2",
        ),
        sa.CheckConstraint("identity_status IN ('provisional', 'confirmed', 'merged')", name="c3"),
        sa.CheckConstraint(
            "availability_status IN ('unknown', 'available', 'inaccessible', 'deleted')", name="c4"
        ),
    )
    op.create_index("ix_repositories_current_full_name", "repositories", ["current_full_name"])
    op.execute(
        "CREATE UNIQUE INDEX ux_repositories_partial_0 ON "
        "repositories (lower(current_full_name)) WHERE "
        "identity_status = 'provisional'"
    )
    op.create_table(
        "ai_model_configs",
        sa.Column("id", sa.Text(), nullable=False, primary_key=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("base_url", sa.Text(), nullable=False),
        sa.Column("model_name", sa.Text(), nullable=False),
        sa.Column("secret_ref", sa.Text(), nullable=True),
        sa.Column("enabled", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("parameters_json", sa.Text(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("connection_status", sa.Text(), nullable=False),
        sa.Column("tested_at", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.Integer(), nullable=False),
        sa.CheckConstraint("enabled IN (0, 1)", name="c1"),
        sa.CheckConstraint("parameters_json IS NULL OR json_valid(parameters_json)", name="c2"),
        sa.CheckConstraint("revision >= 0", name="c3"),
        sa.CheckConstraint("connection_status IN ('untested', 'succeeded', 'failed')", name="c4"),
    )
    op.create_table(
        "tasks",
        sa.Column("id", sa.Text(), nullable=False, primary_key=True),
        sa.Column("task_type", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("priority", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("trigger_type", sa.Text(), nullable=False),
        sa.Column(
            "period_id",
            sa.Text(),
            sa.ForeignKey("collection_periods.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column(
            "repository_id",
            sa.Text(),
            sa.ForeignKey("repositories.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column(
            "parent_task_id",
            sa.Text(),
            sa.ForeignKey("tasks.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column("idempotency_key", sa.Text(), nullable=False, unique=True),
        sa.Column("payload_json", sa.Text(), nullable=False),
        sa.Column("scheduled_at", sa.Integer(), nullable=True),
        sa.Column("available_at", sa.Integer(), nullable=False),
        sa.Column("started_at", sa.Integer(), nullable=True),
        sa.Column("finished_at", sa.Integer(), nullable=True),
        sa.Column("cancel_requested_at", sa.Integer(), nullable=True),
        sa.Column("error_code", sa.Text(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.Integer(), nullable=False),
        sa.CheckConstraint("task_type != 'collection' OR period_id IS NOT NULL", name="c1"),
        sa.CheckConstraint(
            "task_type NOT IN ('metadata_refresh','readme_refresh',"
            "'introduction_generate','chat_generate') OR repository_id "
            "IS NOT NULL",
            name="c2",
        ),
        sa.CheckConstraint(
            "task_type IN ('collection', 'metadata_refresh', "
            "'readme_refresh', 'introduction_generate', 'chat_generate', "
            "'backup', 'restore')",
            name="c3",
        ),
        sa.CheckConstraint(
            "status IN ('queued', 'running', 'succeeded', 'failed', 'cancelled', 'interrupted')",
            name="c4",
        ),
        sa.CheckConstraint(
            "trigger_type IN ('scheduled', 'manual', 'retry', 'startup', "
            "'wakeup', 'post_collection', 'configuration', "
            "'pre_restore', 'pre_migration')",
            name="c5",
        ),
        sa.CheckConstraint("payload_json IS NULL OR json_valid(payload_json)", name="c6"),
    )
    op.create_index(
        "ix_tasks_status_available_at_priority", "tasks", ["status", "available_at", "priority"]
    )
    op.create_index("ix_tasks_period_id_task_type", "tasks", ["period_id", "task_type"])
    op.create_index(
        "ix_tasks_repository_id_task_type_status", "tasks", ["repository_id", "task_type", "status"]
    )
    op.create_index("ix_tasks_parent_task_id", "tasks", ["parent_task_id"])
    op.execute(
        "CREATE UNIQUE INDEX ux_tasks_partial_0 ON tasks (task_type) "
        "WHERE status = 'running' AND task_type IN "
        "('collection','chat_generate','introduction_generate')"
    )
    op.create_table(
        "task_attempts",
        sa.Column("id", sa.Text(), nullable=False, primary_key=True),
        sa.Column(
            "task_id", sa.Text(), sa.ForeignKey("tasks.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column("attempt_no", sa.Integer(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("budget_consumed", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("budget_kind", sa.Text(), nullable=False),
        sa.Column("started_at", sa.Integer(), nullable=False),
        sa.Column("fetched_at", sa.Integer(), nullable=True),
        sa.Column("committed_at", sa.Integer(), nullable=True),
        sa.Column("finished_at", sa.Integer(), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("error_code", sa.Text(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.CheckConstraint("attempt_no > 0", name="c1"),
        sa.CheckConstraint(
            "(budget_kind = 'none' AND budget_consumed = 0) OR "
            "(budget_kind != 'none' AND budget_consumed = 1)",
            name="c2",
        ),
        sa.CheckConstraint(
            "status IN ('running', 'succeeded', 'failed', 'cancelled', 'interrupted')", name="c3"
        ),
        sa.CheckConstraint("budget_consumed IN (0, 1)", name="c4"),
        sa.CheckConstraint("budget_kind IN ('none', 'initial', 'retry')", name="c5"),
        sa.CheckConstraint("duration_ms >= 0", name="c6"),
        sa.UniqueConstraint("task_id", "attempt_no"),
    )
    op.create_table(
        "collection_raw_data",
        sa.Column("id", sa.Text(), nullable=False, primary_key=True),
        sa.Column(
            "attempt_id",
            sa.Text(),
            sa.ForeignKey("task_attempts.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("source_url", sa.Text(), nullable=False),
        sa.Column("http_status", sa.Integer(), nullable=False),
        sa.Column("content_type", sa.Text(), nullable=True),
        sa.Column("content_encoding", sa.Text(), nullable=False),
        sa.Column("response_body", sa.LargeBinary(), nullable=False),
        sa.Column("content_hash", sa.Text(), nullable=False),
        sa.Column("content_size", sa.Integer(), nullable=False),
        sa.Column("fetched_at", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.Integer(), nullable=False),
        sa.CheckConstraint("http_status BETWEEN 100 AND 599", name="c1"),
        sa.CheckConstraint("content_encoding IN ('identity', 'gzip')", name="c2"),
        sa.CheckConstraint("content_size >= 0", name="c3"),
    )
    op.create_index("ix_collection_raw_data_attempt_id", "collection_raw_data", ["attempt_id"])
    op.create_table(
        "weekly_snapshots",
        sa.Column("id", sa.Text(), nullable=False, primary_key=True),
        sa.Column(
            "period_id",
            sa.Text(),
            sa.ForeignKey("collection_periods.id", ondelete="RESTRICT"),
            nullable=False,
            unique=True,
        ),
        sa.Column(
            "task_id",
            sa.Text(),
            sa.ForeignKey("tasks.id", ondelete="RESTRICT"),
            nullable=False,
            unique=True,
        ),
        sa.Column(
            "raw_data_id",
            sa.Text(),
            sa.ForeignKey("collection_raw_data.id", ondelete="RESTRICT"),
            nullable=False,
            unique=True,
        ),
        sa.Column("source_url", sa.Text(), nullable=False),
        sa.Column("captured_at", sa.Integer(), nullable=False),
        sa.Column("committed_at", sa.Integer(), nullable=False),
        sa.Column("raw_item_count", sa.Integer(), nullable=False),
        sa.Column("parsed_item_count", sa.Integer(), nullable=False),
        sa.Column("parser_version", sa.Text(), nullable=False),
        sa.Column("collection_type", sa.Text(), nullable=False),
        sa.Column("created_at", sa.Integer(), nullable=False),
        sa.CheckConstraint("raw_item_count > 0 AND raw_item_count = parsed_item_count", name="c1"),
        sa.CheckConstraint("raw_item_count >= 0", name="c2"),
        sa.CheckConstraint("parsed_item_count >= 0", name="c3"),
        sa.CheckConstraint("collection_type IN ('normal', 'delayed')", name="c4"),
    )
    op.create_table(
        "weekly_snapshot_items",
        sa.Column("id", sa.Text(), nullable=False, primary_key=True),
        sa.Column(
            "snapshot_id",
            sa.Text(),
            sa.ForeignKey("weekly_snapshots.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "repository_id",
            sa.Text(),
            sa.ForeignKey("repositories.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("original_rank", sa.Integer(), nullable=False),
        sa.Column("original_full_name", sa.Text(), nullable=False),
        sa.Column("original_url", sa.Text(), nullable=False),
        sa.Column("original_description", sa.Text(), nullable=True),
        sa.Column("original_language", sa.Text(), nullable=True),
        sa.Column("stars_total", sa.Integer(), nullable=True),
        sa.Column("forks_total", sa.Integer(), nullable=True),
        sa.Column("stars_period", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.Integer(), nullable=False),
        sa.CheckConstraint("original_rank > 0", name="c1"),
        sa.CheckConstraint("stars_total >= 0", name="c2"),
        sa.CheckConstraint("forks_total >= 0", name="c3"),
        sa.CheckConstraint("stars_period >= 0", name="c4"),
        sa.UniqueConstraint("snapshot_id", "original_rank"),
    )
    op.create_index(
        "ix_weekly_snapshot_items_repository_id_snapshot_id",
        "weekly_snapshot_items",
        ["repository_id", "snapshot_id"],
    )
    op.create_table(
        "repository_names",
        sa.Column("id", sa.Text(), nullable=False, primary_key=True),
        sa.Column(
            "repository_id",
            sa.Text(),
            sa.ForeignKey("repositories.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("full_name", sa.Text(), nullable=False),
        sa.Column("normalized_name", sa.Text(), nullable=False),
        sa.Column("owner", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("first_seen_at", sa.Integer(), nullable=False),
        sa.Column("last_seen_at", sa.Integer(), nullable=False),
        sa.UniqueConstraint("repository_id", "normalized_name"),
    )
    op.create_index("ix_repository_names_normalized_name", "repository_names", ["normalized_name"])
    op.create_table(
        "repository_metadata",
        sa.Column("id", sa.Text(), nullable=False, primary_key=True),
        sa.Column(
            "repository_id",
            sa.Text(),
            sa.ForeignKey("repositories.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("field_name", sa.Text(), nullable=False),
        sa.Column("value_json", sa.Text(), nullable=True),
        sa.Column("value_observed_at", sa.Integer(), nullable=True),
        sa.Column("fetch_status", sa.Text(), nullable=False),
        sa.Column("last_checked_at", sa.Integer(), nullable=True),
        sa.Column("request_revision", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("error_code", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "field_name IN ('description', 'language', 'stars', 'forks', "
            "'license', 'topics', 'avatar_url', 'homepage', "
            "'default_branch', 'github_created_at', 'github_updated_at')",
            name="c1",
        ),
        sa.CheckConstraint("value_json IS NULL OR json_valid(value_json)", name="c2"),
        sa.CheckConstraint(
            "fetch_status IN ('pending', 'running', 'succeeded', "
            "'failed', 'rate_limited', 'inaccessible', 'not_found', "
            "'interrupted')",
            name="c3",
        ),
        sa.CheckConstraint("request_revision >= 0", name="c4"),
        sa.UniqueConstraint("repository_id", "field_name"),
    )
    op.create_table(
        "repository_redirects",
        sa.Column(
            "source_repository_id",
            sa.Text(),
            sa.ForeignKey("repositories.id", ondelete="RESTRICT"),
            nullable=False,
            primary_key=True,
        ),
        sa.Column(
            "target_repository_id",
            sa.Text(),
            sa.ForeignKey("repositories.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("merge_reason", sa.Text(), nullable=False),
        sa.Column("merged_at", sa.Integer(), nullable=False),
        sa.Column(
            "task_id", sa.Text(), sa.ForeignKey("tasks.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.CheckConstraint("source_repository_id != target_repository_id", name="c1"),
    )
    op.create_index(
        "ix_repository_redirects_target_repository_id",
        "repository_redirects",
        ["target_repository_id"],
    )
    op.create_index("ix_repository_redirects_task_id", "repository_redirects", ["task_id"])
    op.create_table(
        "task_events",
        sa.Column("id", sa.Integer(), nullable=False, primary_key=True),
        sa.Column(
            "task_id", sa.Text(), sa.ForeignKey("tasks.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column(
            "attempt_id",
            sa.Text(),
            sa.ForeignKey("task_attempts.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column("event_type", sa.Text(), nullable=False),
        sa.Column("level", sa.Text(), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("details_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.Integer(), nullable=False),
        sa.CheckConstraint("level IN ('DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL')", name="c1"),
        sa.CheckConstraint("details_json IS NULL OR json_valid(details_json)", name="c2"),
        sqlite_autoincrement=True,
    )
    op.create_index("ix_task_events_task_id_id", "task_events", ["task_id", "id"])
    op.create_index("ix_task_events_attempt_id", "task_events", ["attempt_id"])
    op.create_table(
        "repository_readmes",
        sa.Column(
            "repository_id",
            sa.Text(),
            sa.ForeignKey("repositories.id", ondelete="RESTRICT"),
            nullable=False,
            primary_key=True,
        ),
        sa.Column("content", sa.Text(), nullable=True),
        sa.Column("content_hash", sa.Text(), nullable=True),
        sa.Column("content_version", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("file_path", sa.Text(), nullable=True),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column("branch", sa.Text(), nullable=True),
        sa.Column("fetch_status", sa.Text(), nullable=False),
        sa.Column("request_revision", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("fetched_at", sa.Integer(), nullable=True),
        sa.Column("checked_at", sa.Integer(), nullable=True),
        sa.Column("error_code", sa.Text(), nullable=True),
        sa.CheckConstraint("content_version >= 0", name="c1"),
        sa.CheckConstraint(
            "fetch_status IN ('pending', 'running', 'succeeded', "
            "'failed', 'inaccessible', 'not_found', 'rate_limited', "
            "'interrupted')",
            name="c2",
        ),
        sa.CheckConstraint("request_revision >= 0", name="c3"),
    )
    op.create_table(
        "repository_introductions",
        sa.Column(
            "repository_id",
            sa.Text(),
            sa.ForeignKey("repositories.id", ondelete="RESTRICT"),
            nullable=False,
            primary_key=True,
        ),
        sa.Column("content", sa.Text(), nullable=True),
        sa.Column("content_version", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("source_fingerprint", sa.Text(), nullable=True),
        sa.Column("source_readme_hash", sa.Text(), nullable=True),
        sa.Column("source_description_hash", sa.Text(), nullable=True),
        sa.Column(
            "model_config_id",
            sa.Text(),
            sa.ForeignKey("ai_model_configs.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("provider", sa.Text(), nullable=True),
        sa.Column("model_name", sa.Text(), nullable=True),
        sa.Column("generation_status", sa.Text(), nullable=False),
        sa.Column("request_revision", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("generated_at", sa.Integer(), nullable=True),
        sa.Column("updated_at", sa.Integer(), nullable=False),
        sa.Column("error_code", sa.Text(), nullable=True),
        sa.CheckConstraint("content_version >= 0", name="c1"),
        sa.CheckConstraint(
            "generation_status IN ('pending', 'running', 'succeeded', "
            "'failed', 'cancelled', 'interrupted')",
            name="c2",
        ),
        sa.CheckConstraint("request_revision >= 0", name="c3"),
    )
    op.create_index(
        "ix_repository_introductions_model_config_id",
        "repository_introductions",
        ["model_config_id"],
    )
    op.create_table(
        "favorites",
        sa.Column(
            "repository_id",
            sa.Text(),
            sa.ForeignKey("repositories.id", ondelete="RESTRICT"),
            nullable=False,
            primary_key=True,
        ),
        sa.Column("created_at", sa.Integer(), nullable=False),
    )
    op.create_index("ix_favorites_created_at", "favorites", ["created_at"])
    op.create_table(
        "chat_sessions",
        sa.Column("id", sa.Text(), nullable=False, primary_key=True),
        sa.Column(
            "repository_id",
            sa.Text(),
            sa.ForeignKey("repositories.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column(
            "selected_model_id",
            sa.Text(),
            sa.ForeignKey("ai_model_configs.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("selected_model_name", sa.Text(), nullable=True),
        sa.Column("last_message_at", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.Integer(), nullable=False),
    )
    op.create_index(
        "ix_chat_sessions_repository_id_last_message_at_id",
        "chat_sessions",
        ["repository_id", "last_message_at", "id"],
    )
    op.create_index("ix_chat_sessions_selected_model_id", "chat_sessions", ["selected_model_id"])
    op.create_table(
        "chat_messages",
        sa.Column("id", sa.Text(), nullable=False, primary_key=True),
        sa.Column(
            "session_id",
            sa.Text(),
            sa.ForeignKey("chat_sessions.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("sequence_no", sa.Integer(), nullable=False),
        sa.Column("role", sa.Text(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column(
            "reply_to_message_id",
            sa.Text(),
            sa.ForeignKey("chat_messages.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column(
            "active_generation_id",
            sa.Text(),
            sa.ForeignKey("chat_generations.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column("created_at", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.Integer(), nullable=False),
        sa.CheckConstraint("sequence_no > 0", name="c1"),
        sa.CheckConstraint(
            "(role = 'user' AND reply_to_message_id IS NULL AND "
            "active_generation_id IS NULL) OR (role = 'assistant' AND "
            "reply_to_message_id IS NOT NULL)",
            name="c2",
        ),
        sa.CheckConstraint("role IN ('user', 'assistant')", name="c3"),
        sa.CheckConstraint(
            "status IN ('pending', 'streaming', 'succeeded', 'failed', 'stopped', 'interrupted')",
            name="c4",
        ),
        sa.UniqueConstraint("session_id", "sequence_no"),
    )
    op.create_index(
        "ix_chat_messages_reply_to_message_id", "chat_messages", ["reply_to_message_id"]
    )
    op.create_index(
        "ix_chat_messages_active_generation_id", "chat_messages", ["active_generation_id"]
    )
    op.execute(
        "CREATE UNIQUE INDEX ux_chat_messages_partial_0 ON "
        "chat_messages (reply_to_message_id) WHERE role = 'assistant'"
    )
    op.create_table(
        "chat_generations",
        sa.Column("id", sa.Text(), nullable=False, primary_key=True),
        sa.Column(
            "task_id",
            sa.Text(),
            sa.ForeignKey("tasks.id", ondelete="RESTRICT"),
            nullable=False,
            unique=True,
        ),
        sa.Column(
            "session_id",
            sa.Text(),
            sa.ForeignKey("chat_sessions.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "user_message_id",
            sa.Text(),
            sa.ForeignKey("chat_messages.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "assistant_message_id",
            sa.Text(),
            sa.ForeignKey("chat_messages.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("generation_type", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("model_name", sa.Text(), nullable=False),
        sa.Column(
            "model_config_id",
            sa.Text(),
            sa.ForeignKey("ai_model_configs.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("model_snapshot_json", sa.Text(), nullable=False),
        sa.Column("partial_content", sa.Text(), nullable=False, server_default=sa.text("''")),
        sa.Column("context_truncated", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        sa.Column("started_at", sa.Integer(), nullable=True),
        sa.Column("finished_at", sa.Integer(), nullable=True),
        sa.Column("error_code", sa.Text(), nullable=True),
        sa.CheckConstraint("generation_type IN ('initial', 'regenerate')", name="c1"),
        sa.CheckConstraint(
            "status IN ('queued', 'running', 'succeeded', 'failed', 'stopped', 'interrupted')",
            name="c2",
        ),
        sa.CheckConstraint(
            "model_snapshot_json IS NULL OR json_valid(model_snapshot_json)", name="c3"
        ),
        sa.CheckConstraint("context_truncated IN (0, 1)", name="c4"),
        sa.CheckConstraint("input_tokens >= 0", name="c5"),
        sa.CheckConstraint("output_tokens >= 0", name="c6"),
    )
    op.create_index(
        "ix_chat_generations_session_id_started_at",
        "chat_generations",
        ["session_id", "started_at"],
    )
    op.create_index("ix_chat_generations_user_message_id", "chat_generations", ["user_message_id"])
    op.create_index(
        "ix_chat_generations_assistant_message_id", "chat_generations", ["assistant_message_id"]
    )
    op.create_index("ix_chat_generations_model_config_id", "chat_generations", ["model_config_id"])
    op.create_table(
        "chat_context_sources",
        sa.Column("id", sa.Text(), nullable=False, primary_key=True),
        sa.Column(
            "generation_id",
            sa.Text(),
            sa.ForeignKey("chat_generations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("source_type", sa.Text(), nullable=False),
        sa.Column("source_identifier", sa.Text(), nullable=False),
        sa.Column("source_version", sa.Text(), nullable=True),
        sa.Column("content_hash", sa.Text(), nullable=True),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column("included", sa.Integer(), nullable=False),
        sa.Column("truncated", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "source_type IN ('repository', 'readme', 'description', "
            "'introduction', 'message', 'system_prompt')",
            name="c1",
        ),
        sa.CheckConstraint("included IN (0, 1)", name="c2"),
        sa.CheckConstraint("truncated IN (0, 1)", name="c3"),
    )
    op.create_index(
        "ix_chat_context_sources_generation_id", "chat_context_sources", ["generation_id"]
    )
    op.create_table(
        "app_settings",
        sa.Column("key", sa.Text(), nullable=False, primary_key=True),
        sa.Column("value_json", sa.Text(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("updated_at", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "key IN ('theme', 'sidebar_width', 'ai_panel_width', "
            "'collection_settings', 'default_chat_model_id', "
            "'introduction_model_id', 'github_settings')",
            name="c1",
        ),
        sa.CheckConstraint("value_json IS NULL OR json_valid(value_json)", name="c2"),
        sa.CheckConstraint("revision >= 0", name="c3"),
    )
    op.create_table(
        "system_state",
        sa.Column("id", sa.Integer(), nullable=False, primary_key=True),
        sa.Column("initialized_at", sa.Integer(), nullable=False),
        sa.Column(
            "first_period_id",
            sa.Text(),
            sa.ForeignKey("collection_periods.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("maintenance_mode", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("maintenance_reason", sa.Text(), nullable=True),
        sa.Column("data_epoch", sa.Text(), nullable=False),
        sa.Column("scheduler_paused", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("updated_at", sa.Integer(), nullable=False),
        sa.CheckConstraint("id = 1", name="c1"),
        sa.CheckConstraint("maintenance_mode IN (0, 1)", name="c2"),
        sa.CheckConstraint("scheduler_paused IN (0, 1)", name="c3"),
    )
    op.create_index("ix_system_state_first_period_id", "system_state", ["first_period_id"])
    op.create_table(
        "backup_records",
        sa.Column("id", sa.Text(), nullable=False, primary_key=True),
        sa.Column(
            "task_id", sa.Text(), sa.ForeignKey("tasks.id", ondelete="RESTRICT"), nullable=True
        ),
        sa.Column("backup_type", sa.Text(), nullable=False),
        sa.Column("trigger_reason", sa.Text(), nullable=False),
        sa.Column("file_name", sa.Text(), nullable=False),
        sa.Column("file_size", sa.Integer(), nullable=True),
        sa.Column("checksum", sa.Text(), nullable=True),
        sa.Column("schema_version", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("created_at", sa.Integer(), nullable=False),
        sa.Column("finished_at", sa.Integer(), nullable=True),
        sa.Column("error_code", sa.Text(), nullable=True),
        sa.CheckConstraint("backup_type IN ('auto', 'manual')", name="c1"),
        sa.CheckConstraint("file_size >= 0", name="c2"),
        sa.CheckConstraint(
            "status IN ('queued', 'running', 'succeeded', 'failed', 'interrupted')", name="c3"
        ),
    )
    op.create_index(
        "ix_backup_records_backup_type_created_at", "backup_records", ["backup_type", "created_at"]
    )
    op.create_index("ix_backup_records_task_id", "backup_records", ["task_id"])
    op.create_table(
        "restore_records",
        sa.Column("id", sa.Text(), nullable=False, primary_key=True),
        sa.Column("source_file_name", sa.Text(), nullable=False),
        sa.Column("source_checksum", sa.Text(), nullable=False),
        sa.Column(
            "pre_backup_id",
            sa.Text(),
            sa.ForeignKey("backup_records.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column("source_schema_version", sa.Text(), nullable=False),
        sa.Column("target_schema_version", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("rollback_status", sa.Text(), nullable=False),
        sa.Column("started_at", sa.Integer(), nullable=False),
        sa.Column("finished_at", sa.Integer(), nullable=True),
        sa.Column("error_code", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "status IN ('running', 'succeeded', 'failed', 'interrupted')", name="c1"
        ),
        sa.CheckConstraint(
            "rollback_status IN ('not_required', 'pending', 'succeeded', 'failed')", name="c2"
        ),
    )
    op.create_index("ix_restore_records_pre_backup_id", "restore_records", ["pre_backup_id"])
    op.execute(
        "CREATE TRIGGER protect_weekly_snapshots_update BEFORE "
        "UPDATE ON weekly_snapshots BEGIN SELECT RAISE(ABORT, "
        "'immutable history'); END"
    )
    op.execute(
        "CREATE TRIGGER protect_weekly_snapshots_delete BEFORE "
        "DELETE ON weekly_snapshots BEGIN SELECT RAISE(ABORT, "
        "'immutable history'); END"
    )
    op.execute(
        "CREATE TRIGGER protect_weekly_snapshot_items_update BEFORE "
        "UPDATE ON weekly_snapshot_items BEGIN SELECT RAISE(ABORT, "
        "'immutable history'); END"
    )
    op.execute(
        "CREATE TRIGGER protect_weekly_snapshot_items_delete BEFORE "
        "DELETE ON weekly_snapshot_items BEGIN SELECT RAISE(ABORT, "
        "'immutable history'); END"
    )
    op.execute(
        "CREATE TRIGGER protect_collection_raw_data_update BEFORE "
        "UPDATE ON collection_raw_data BEGIN SELECT RAISE(ABORT, "
        "'immutable history'); END"
    )
    op.execute(
        "CREATE TRIGGER protect_collection_raw_data_delete BEFORE "
        "DELETE ON collection_raw_data BEGIN SELECT RAISE(ABORT, "
        "'immutable history'); END"
    )
    op.execute(
        "CREATE TRIGGER protect_task_events_update BEFORE UPDATE ON "
        "task_events BEGIN SELECT RAISE(ABORT, 'immutable history'); "
        "END"
    )
    op.execute(
        "CREATE TRIGGER protect_task_events_delete BEFORE DELETE ON "
        "task_events BEGIN SELECT RAISE(ABORT, 'immutable history'); "
        "END"
    )


def downgrade() -> None:
    """禁止无备份的破坏性降级。"""
    raise RuntimeError(
        "Initial schema downgrade is destructive; restore a verified backup instead."
    )
