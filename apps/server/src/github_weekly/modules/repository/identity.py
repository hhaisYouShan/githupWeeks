"""项目身份确认与历史数据归并。"""

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from github_weekly.infrastructure.database.models import (
    ChatSessions,
    Favorites,
    Repositories,
    RepositoryNames,
    RepositoryNotes,
    RepositoryRedirects,
    Tasks,
)
from github_weekly.modules.repository.merge_data import (
    has_inflight_content,
    merge_repository_data,
)
from github_weekly.modules.task import queue
from github_weekly.shared.time import new_id


class IdentityConflict(ValueError):
    """当前观察到的 GitHub 身份无法安全关联。"""


class IdentityMergeDeferred(IdentityConflict):
    """因内容任务仍在执行，需要稍后继续身份归并。"""


async def _remember_name(
    session: AsyncSession,
    repository_id: str,
    full_name: str,
    observed_at: int,
) -> None:
    owner, name = full_name.split("/", 1)

    existing = await session.scalar(
        select(RepositoryNames).where(
            RepositoryNames.repository_id == repository_id,
            RepositoryNames.normalized_name == full_name.lower(),
        )
    )

    if existing is None:
        session.add(
            RepositoryNames(
                id=str(new_id()),
                repository_id=repository_id,
                full_name=full_name,
                normalized_name=full_name.lower(),
                owner=owner,
                name=name,
                first_seen_at=observed_at,
                last_seen_at=observed_at,
            )
        )
        return

    if observed_at >= existing.last_seen_at:
        existing.full_name = full_name
        existing.owner = owner
        existing.name = name

    existing.first_seen_at = min(
        existing.first_seen_at,
        observed_at,
    )
    existing.last_seen_at = max(
        existing.last_seen_at,
        observed_at,
    )


async def _merge_names(
    session: AsyncSession,
    source: Repositories,
    target: Repositories,
) -> None:
    """汇总项目历史名称，保留来源项目原始历史。"""

    await _remember_name(
        session,
        target.id,
        source.current_full_name,
        source.updated_at,
    )

    await session.flush()

    aliases = (
        await session.scalars(
            select(RepositoryNames).where(
                RepositoryNames.repository_id == source.id,
            )
        )
    ).all()

    for alias in aliases:
        await _remember_name(
            session,
            target.id,
            alias.full_name,
            alias.first_seen_at,
        )

        await session.flush()

        await _remember_name(
            session,
            target.id,
            alias.full_name,
            alias.last_seen_at,
        )

    await session.flush()


async def _merge_favorites(
    session: AsyncSession,
    source_id: str,
    target_id: str,
) -> None:
    """同一项目只保留一条收藏，使用最早收藏时间。"""

    source = await session.get(Favorites, source_id)

    if source is None:
        return

    target = await session.get(Favorites, target_id)

    if target is None:
        session.add(
            Favorites(
                repository_id=target_id,
                created_at=source.created_at,
            )
        )
    else:
        target.created_at = min(
            source.created_at,
            target.created_at,
        )

    await session.delete(source)
    await session.flush()


async def _merge_chat_sessions(
    session: AsyncSession,
    source_id: str,
    target_id: str,
) -> None:
    """只调整会话项目归属，保留会话及消息原始 ID。"""

    chats = (
        await session.scalars(
            select(ChatSessions).where(
                ChatSessions.repository_id == source_id,
            )
        )
    ).all()

    for chat in chats:
        chat.repository_id = target_id


async def _merge_notes(
    session: AsyncSession,
    source_id: str,
    target_id: str,
) -> None:
    await session.execute(
        update(RepositoryNotes)
        .where(
            RepositoryNotes.repository_id == source_id,
        )
        .values(
            repository_id=target_id,
        )
    )


async def _merge_active_tasks(
    session: AsyncSession,
    source_id: str,
    target_id: str,
    observed_at: int,
) -> None:
    """归并项目任务，取消重复自动任务并保留执行历史。"""

    tasks = (
        await session.scalars(
            select(Tasks)
            .where(
                Tasks.repository_id.in_(
                    (source_id, target_id)
                ),
                Tasks.status.in_(("queued", "running")),
            )
            .order_by(
                Tasks.created_at,
                Tasks.id,
            )
        )
    ).all()

    content_kinds = {
        "metadata_refresh",
        "readme_refresh",
        "introduction_generate",
    }

    for task in tasks:
        if task.repository_id == source_id:
            task.repository_id = target_id

    for kind in content_kinds:
        same_kind = [
            task
            for task in tasks
            if task.task_type == kind
        ]

        if len(same_kind) <= 1:
            continue

        running = [
            task
            for task in same_kind
            if task.status == "running"
        ]

        manual = [
            task
            for task in same_kind
            if task.status == "queued"
            and task.trigger_type != "post_collection"
        ]

        automatic = [
            task
            for task in same_kind
            if task.status == "queued"
            and task.trigger_type == "post_collection"
        ]

        if not automatic:
            continue

        # 保留正在执行或用户明确请求的任务。
        # 只有自动任务时，保留优先级最高的一项。
        if running or manual:
            redundant = automatic
        else:
            automatic.sort(
                key=lambda task: (
                    -task.priority,
                    task.available_at,
                    task.created_at,
                    task.id,
                )
            )

            redundant = automatic[1:]

        for duplicate in redundant:
            queue.finish(
                session,
                duplicate,
                observed_at,
                "cancelled",
                "项目身份归并，取消重复自动任务",
            )

    await session.flush()


async def _merge_identity(
    session: AsyncSession,
    source: Repositories,
    target: Repositories,
    observed_at: int,
    task_id: str | None,
) -> None:
    """在调用方写事务内归并临时项目与已确认项目。"""

    if source.id == target.id:
        raise IdentityConflict("cannot merge repository into itself")

    if source.identity_status != "provisional":
        raise IdentityConflict("source identity is not provisional")

    if source.github_repository_id is not None:
        raise IdentityConflict("source already owns a GitHub ID")

    if target.identity_status != "confirmed":
        raise IdentityConflict("target identity is not confirmed")

    if target.github_repository_id is None:
        raise IdentityConflict("target GitHub ID is missing")

    if not task_id:
        raise IdentityConflict("identity merge requires task_id")

    task = await session.get(Tasks, task_id)

    if task is None:
        raise IdentityConflict("identity merge task not found")

    if task.repository_id not in (None, source.id, target.id):
        raise IdentityConflict("identity merge task belongs to another repository")

    source_redirect = await session.get(
        RepositoryRedirects,
        source.id,
    )

    if source_redirect is not None:
        raise IdentityConflict("source repository already redirected")

    target_redirect = await session.get(
        RepositoryRedirects,
        target.id,
    )

    if target_redirect is not None:
        raise IdentityConflict("target repository already redirected")

    incoming_redirect = await session.scalar(
        select(RepositoryRedirects.source_repository_id)
        .where(
            RepositoryRedirects.target_repository_id == source.id,
        )
        .limit(1)
    )

    if incoming_redirect is not None:
        raise IdentityConflict("source repository has incoming redirects")

    # 所有可能触发业务拒绝的检查必须在写入之前完成。
    if await has_inflight_content(
        session,
        source.id,
        target.id,
    ):
        raise IdentityMergeDeferred(
            "repository content is being refreshed"
        )

    await merge_repository_data(
        session,
        source.id,
        target.id,
    )

    await _merge_names(session, source, target)

    await _merge_favorites(
        session,
        source.id,
        target.id,
    )

    await _merge_chat_sessions(
        session,
        source.id,
        target.id,
    )

    await _merge_notes(
        session,
        source.id,
        target.id,
    )

    await _merge_active_tasks(
        session,
        source.id,
        target.id,
        observed_at,
    )

    source.identity_status = "merged"
    source.github_repository_id = None
    source.updated_at = max(source.updated_at, observed_at)

    session.add(
        RepositoryRedirects(
            source_repository_id=source.id,
            target_repository_id=target.id,
            merge_reason="github_repository_id",
            merged_at=observed_at,
            task_id=task_id,
        )
    )

    await session.flush()


async def confirm_identity(
    session: AsyncSession,
    repository_id: str,
    github_repository_id: int,
    full_name: str,
    url: str,
    observed_at: int,
    *,
    task_id: str | None = None,
) -> str:
    """确认 GitHub 身份，必要时归并至已确认项目。"""

    owner, separator, name = full_name.partition("/")

    if (
        type(github_repository_id) is not int
        or not 0 < github_repository_id < 2**63
        or not separator
        or not owner
        or not name
        or "/" in name
    ):
        raise ValueError("invalid GitHub repository identity")

    repo = await session.get(Repositories, repository_id)

    if repo is None:
        raise LookupError("repository not found")

    if repo.identity_status == "merged":
        redirect = await session.get(
            RepositoryRedirects,
            repository_id,
        )

        if redirect is None:
            raise IdentityConflict("merged repository has no redirect")

        resolved = await session.get(
            Repositories,
            redirect.target_repository_id,
        )

        if (
            resolved is None
            or resolved.identity_status != "confirmed"
            or resolved.github_repository_id != github_repository_id
        ):
            raise IdentityConflict("redirect target identity mismatch")

        # 允许相同身份重复确认，不重复迁移业务数据。
        repo = resolved

    if (
        repo.github_repository_id is not None
        and repo.github_repository_id != github_repository_id
    ):
        raise IdentityConflict(
            "different known GitHub IDs cannot be merged"
        )

    other = await session.scalar(
        select(Repositories).where(
            Repositories.github_repository_id == github_repository_id,
        )
    )

    if other is not None and other.id != repo.id:
        await _merge_identity(
            session,
            repo,
            other,
            observed_at,
            task_id,
        )
        repo = other

    await _remember_name(
        session,
        repo.id,
        repo.current_full_name,
        repo.updated_at,
    )

    await session.flush()

    await _remember_name(
        session,
        repo.id,
        full_name,
        observed_at,
    )

    repo.github_repository_id = github_repository_id
    repo.identity_status = "confirmed"

    if observed_at >= repo.updated_at:
        repo.current_full_name = full_name
        repo.current_owner = owner
        repo.current_name = name
        repo.current_url = url
        repo.updated_at = observed_at

    await session.flush()

    return repo.id
