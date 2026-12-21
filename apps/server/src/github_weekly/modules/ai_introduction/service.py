"""串行生成项目中文介绍。只在领取和保存时持有数据库写锁。"""

import asyncio
import json
import re
from hashlib import sha256

import structlog
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from github_weekly.api.errors import APIError
from github_weekly.bootstrap.runtime import Runtime
from github_weekly.infrastructure.database.connection import Database
from github_weekly.infrastructure.database.models import (
    ChatGenerations,
    Repositories,
    RepositoryIntroductions,
    RepositoryMetadata,
    RepositoryReadmes,
    TaskAttempts,
    Tasks,
)
from github_weekly.modules.scheduler import policy
from github_weekly.modules.settings.model_service import ModelService
from github_weekly.modules.settings.providers import ChatMessage, ProviderError
from github_weekly.modules.task import enrichment, queue
from github_weekly.shared.time import new_id, utc_ms

from .prompts import (
    INTRODUCTION_MAX_LENGTH,
    SYSTEM_PROMPT,
    USER_PROMPT,
)
from .readme_context import extract_readme_context

logger = structlog.get_logger(__name__)
KIND = "introduction_generate"
ACTIVE_STATUSES = ("queued", "running")


def pending_source_repositories():
    """仍有项目资料或 README 任务的项目。"""
    return select(Tasks.repository_id).where(
        Tasks.task_type.in_(enrichment.GITHUB_KINDS),
        Tasks.status.in_(ACTIVE_STATUSES),
        Tasks.repository_id.is_not(None),
    )


async def chat_in_progress(session: AsyncSession) -> bool:
    """用户问答优先于后台介绍生成。"""
    generation_id = await session.scalar(
        select(ChatGenerations.id)
        .where(ChatGenerations.status.in_(ACTIVE_STATUSES))
        .limit(1)
    )
    return generation_id is not None


async def sources(session: AsyncSession, repo: Repositories) -> tuple[str, str, str | None]:
    fields = {
        row.field_name: json.loads(row.value_json)
        for row in await session.scalars(
            select(RepositoryMetadata).where(
                RepositoryMetadata.repository_id == repo.id,
                RepositoryMetadata.field_name.in_(("description", "language", "topics", "license")),
            )
        )
        if row.value_json
    }
    description = (
        fields.get("description")
        or await session.scalar(
            text("""
        SELECT original_description FROM effective_snapshot_items
        WHERE effective_repository_id=:rid ORDER BY created_at DESC LIMIT 1
    """),
            {"rid": repo.id},
        )
        or ""
    )
    row = await session.get(RepositoryReadmes, repo.id)
    readme = row.content if row and row.content and row.fetch_status != "not_found" else ""
    # 本地模型只需概览，版本比对仍使用完整 README 的哈希。
    excerpt = extract_readme_context(readme)
    payload = json.dumps(
        {
            "repository": repo.current_full_name,
            **fields,
            "description": description,
            "readme_excerpt": excerpt,
        },
        ensure_ascii=False,
        sort_keys=True,
    )
    return (
        payload,
        sha256(description.encode()).hexdigest(),
        row.content_hash if row and readme else None,
    )


async def recover(session: AsyncSession, now: int) -> None:
    """意外退出后解除运行中标记，已有介绍继续可读。"""
    running = await session.execute(
        select(Tasks, TaskAttempts)
        .join(TaskAttempts, TaskAttempts.task_id == Tasks.id)
        .where(Tasks.task_type == KIND, Tasks.status == "running")
    )
    for task, attempt in running:
        intro = await session.get(RepositoryIntroductions, task.repository_id)
        if intro and intro.generation_status == "running":
            intro.generation_status, intro.error_code, intro.updated_at = (
                "interrupted",
                "INTERRUPTED",
                now,
            )
        queue.finish(session, task, now, "interrupted", "介绍生成中断", attempt, "INTERRUPTED")


async def run_one(
    db: Database, models: ModelService, stop: asyncio.Event | None = None
) -> bool:
    now = utc_ms()
    async with db.transaction(immediate=True) as session:
        if stop is not None and stop.is_set():
            return False
        # 只等当前项目的资料，其他仓库仍可继续采集。未配置时保留队列，首次配置后自动接续。
        waiting = pending_source_repositories()
        task = await session.scalar(
            select(Tasks)
            .where(
                Tasks.task_type == KIND,
                Tasks.status == "queued",
                Tasks.available_at <= now,
                Tasks.repository_id.not_in(waiting),
            )
            .order_by(Tasks.priority.desc(), Tasks.created_at, Tasks.id)
            .limit(1)
        )
        if not task or await policy.paused(session) or (stop is not None and stop.is_set()):
            return False
        repo = await session.get(Repositories, task.repository_id)
        intro = await session.get(RepositoryIntroductions, task.repository_id)
        if not repo or repo.identity_status == "merged":
            queue.finish(session, task, now, "cancelled", "项目身份已变化")
            return True
        if task.trigger_type == "post_collection" and intro and intro.content:
            queue.finish(session, task, now, "cancelled", "再次上榜复用已有中文介绍")
            return True
        model = await models.introduction_model(session)
        if not model or await chat_in_progress(session):
            return False
        payload, desc_hash, readme_hash = await sources(session, repo)
        if stop is not None and stop.is_set():
            return False
        if not intro:
            intro = RepositoryIntroductions(repository_id=repo.id, request_revision=0)
            session.add(intro)
        intro.request_revision += 1
        intro.generation_status, intro.error_code, intro.updated_at = "running", None, now
        task.status, task.started_at, task.updated_at = "running", now, now
        task.payload_json = json.dumps(
            {**json.loads(task.payload_json), "model_config_id": model.id}
        )
        attempt = TaskAttempts(
            id=str(new_id()),
            task_id=task.id,
            attempt_no=1,
            status="running",
            budget_kind="none",
            started_at=now,
        )
        session.add(attempt)
        await session.flush()
        queue.event(session, task, now, "started", "开始生成中文介绍", attempt.id)

    code = None
    content = ""
    try:
        provider = await models.provider_for(model)
        messages: list[ChatMessage] = [
            {
                "role": "system",
                "content": SYSTEM_PROMPT,
            },
            {
                "role": "user",
                "content": payload + "\n\n" + USER_PROMPT,
            },
        ]
        content = (await provider.generate(messages)).strip()
        if (
            not re.search(r"[\u4e00-\u9fff]", content)
            or re.search(
                r"</?think(?:\s[^>]*)?>",
                content,
                re.IGNORECASE,
            )
            or len(content) > INTRODUCTION_MAX_LENGTH
            or "```" in content
            or re.search(
                r"(?m)^\s*#{1,6}\s+",
                content,
            )
        ):
            code = "INVALID_INTRODUCTION"
    except (ProviderError, APIError) as exc:
        code = exc.code

    async with db.transaction(immediate=True) as session:
        current = await session.get(Tasks, task.id)
        if not current or current.status != "running":
            return True
        execution = await session.get(TaskAttempts, attempt.id)
        saved = await session.get(RepositoryIntroductions, repo.id)
        end = utc_ms()
        if (
            not saved
            or current.repository_id != repo.id
            or saved.request_revision != intro.request_revision
            or saved.generation_status != "running"
        ):
            queue.finish(session, current, end, "cancelled", "已由新结果替代", execution)
            return True
        assert execution is not None
        latest_repo = await session.get(Repositories, repo.id)

        if not code:
            if not latest_repo or latest_repo.identity_status == "merged":
                code = "INVALID_INTRODUCTION"
            else:
                latest_payload, latest_desc_hash, _ = await sources(
                    session,
                    latest_repo,
                )

                original_fields = json.loads(payload)
                latest_fields = json.loads(latest_payload)

                # README 在模型生成期间可能被后台任务刷新。
                # 有效生成结果应保留生成时的来源哈希，
                # 由查询层比较当前 README 哈希并展示待更新。
                original_fields.pop("readme_excerpt", None)
                latest_fields.pop("readme_excerpt", None)

                # 保留非 README 上下文变化的原有保护。
                if (
                    original_fields != latest_fields
                    or latest_desc_hash != desc_hash
                ):
                    code = "INVALID_INTRODUCTION"
        saved.generation_status = "failed" if code else "succeeded"
        saved.error_code, saved.updated_at = code, end
        if not code:
            execution.fetched_at = execution.committed_at = end
            if content != saved.content:
                saved.content_version += 1
            saved.content, saved.generated_at = content, end
            saved.model_config_id, saved.provider, saved.model_name = (
                model.id,
                model.provider,
                model.model_name,
            )
            saved.source_description_hash, saved.source_readme_hash = desc_hash, readme_hash
            saved.source_fingerprint = sha256((payload + (readme_hash or "")).encode()).hexdigest()
        queue.finish(
            session,
            current,
            end,
            saved.generation_status,
            "介绍生成失败，保留原内容" if code else "中文介绍已生成",
            execution,
            code,
            max(0, end - now),
        )
    return True


async def worker(
    db: Database, models: ModelService, runtime: Runtime,
    stop: asyncio.Event | None = None,
) -> None:
    while (runtime.ready if stop is None else not stop.is_set()):
        try:
            if runtime.ready and await run_one(db, models, stop):
                continue
        except Exception as exc:
            logger.error(
                "introduction.failed",
                module="ai_introduction",
                message="介绍任务中断",
                error_type=type(exc).__name__,
            )
            async with db.transaction(immediate=True) as session:
                await recover(session, utc_ms())
        if stop is None:
            await asyncio.sleep(1)
        else:
            try:
                await asyncio.wait_for(stop.wait(), timeout=1)
            except TimeoutError:
                pass
