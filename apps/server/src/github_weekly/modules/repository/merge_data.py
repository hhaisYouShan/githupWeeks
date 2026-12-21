"""项目身份归并时的资料、README 和中文介绍处理。"""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from github_weekly.infrastructure.database.models import (
    RepositoryIntroductions,
    RepositoryMetadata,
    RepositoryReadmes,
    Tasks,
)
from github_weekly.shared.time import new_id


def _time(value: int | None) -> int:
    return value if value is not None else -1


def _newer(
    source_time: int | None,
    target_time: int | None,
) -> bool:
    return _time(source_time) > _time(target_time)


async def has_inflight_content(
    session: AsyncSession,
    source_id: str,
    target_id: str,
) -> bool:
    """识别仍在执行的内容任务，防止在途结果被覆盖。"""

    repository_ids = (source_id, target_id)

    running_task = await session.scalar(
        select(Tasks.id)
        .where(
            Tasks.repository_id.in_(repository_ids),
            Tasks.task_type.in_(
                ("readme_refresh", "introduction_generate")
            ),
            Tasks.status == "running",
        )
        .limit(1)
    )

    if running_task is not None:
        return True

    running_intro = await session.scalar(
        select(RepositoryIntroductions.repository_id)
        .where(
            RepositoryIntroductions.repository_id.in_(
                repository_ids
            ),
            RepositoryIntroductions.generation_status
            == "running",
        )
        .limit(1)
    )

    if running_intro is not None:
        return True

    running_readme = await session.scalar(
        select(RepositoryReadmes.repository_id)
        .where(
            RepositoryReadmes.repository_id.in_(
                repository_ids
            ),
            RepositoryReadmes.fetch_status == "running",
        )
        .limit(1)
    )

    return running_readme is not None


async def _merge_metadata(
    session: AsyncSession,
    source_id: str,
    target_id: str,
) -> None:
    """字段值和最近获取状态分别比较。"""

    sources = (
        await session.scalars(
            select(RepositoryMetadata).where(
                RepositoryMetadata.repository_id == source_id
            )
        )
    ).all()

    if not sources:
        return

    targets = {
        row.field_name: row
        for row in await session.scalars(
            select(RepositoryMetadata).where(
                RepositoryMetadata.repository_id == target_id
            )
        )
    }

    for source in sources:
        target = targets.get(source.field_name)

        if target is None:
            session.add(
                RepositoryMetadata(
                    id=str(new_id()),
                    repository_id=target_id,
                    field_name=source.field_name,
                    value_json=source.value_json,
                    value_observed_at=source.value_observed_at,
                    fetch_status=source.fetch_status,
                    last_checked_at=source.last_checked_at,
                    request_revision=source.request_revision,
                    error_code=source.error_code,
                )
            )
            continue

        # JSON 字符串 "null" 表示 GitHub 明确返回空值。
        # SQL NULL 表示没有可以迁移的字段值。
        if (
            source.value_json is not None
            and source.value_observed_at is not None
            and (
                target.value_json is None
                or _newer(
                    source.value_observed_at,
                    target.value_observed_at,
                )
            )
        ):
            target.value_json = source.value_json
            target.value_observed_at = source.value_observed_at

        # 最近获取状态和最后有效值是独立信息。
        if _newer(
            source.last_checked_at,
            target.last_checked_at,
        ):
            target.fetch_status = source.fetch_status
            target.last_checked_at = source.last_checked_at
            target.error_code = source.error_code

        target.request_revision = max(
            target.request_revision,
            source.request_revision,
        )


async def _merge_readme(
    session: AsyncSession,
    source_id: str,
    target_id: str,
) -> None:
    """保留有效 README，并独立处理最近检查状态。"""

    source = await session.get(
        RepositoryReadmes,
        source_id,
    )

    if source is None:
        return

    target = await session.get(
        RepositoryReadmes,
        target_id,
    )

    if target is None:
        session.add(
            RepositoryReadmes(
                repository_id=target_id,
                content=source.content,
                content_hash=source.content_hash,
                content_version=source.content_version,
                file_path=source.file_path,
                source_url=source.source_url,
                branch=source.branch,
                fetch_status=source.fetch_status,
                request_revision=source.request_revision,
                fetched_at=source.fetched_at,
                checked_at=source.checked_at,
                error_code=source.error_code,
            )
        )
        return

    source_check = (
        source.checked_at
        if source.checked_at is not None
        else source.fetched_at
    )

    target_check = (
        target.checked_at
        if target.checked_at is not None
        else target.fetched_at
    )

    source_has_content = bool(
        source.content and source.content_hash
    )
    target_has_content = bool(
        target.content and target.content_hash
    )

    source_is_newer = _newer(
        source.fetched_at,
        target.fetched_at,
    )

    if source_has_content and (
        not target_has_content
        or source_is_newer
    ):
        changed = target.content_hash != source.content_hash

        target.content = source.content
        target.content_hash = source.content_hash
        target.file_path = source.file_path
        target.source_url = source.source_url
        target.branch = source.branch
        target.fetched_at = source.fetched_at

        if changed:
            target.content_version = max(
                target.content_version,
                source.content_version,
            ) + 1
        else:
            target.content_version = max(
                target.content_version,
                source.content_version,
            )

    if _newer(source_check, target_check):
        target.fetch_status = source.fetch_status
        target.checked_at = source.checked_at
        target.error_code = source.error_code

    target.request_revision = max(
        target.request_revision,
        source.request_revision,
    )


async def _merge_introduction(
    session: AsyncSession,
    source_id: str,
    target_id: str,
) -> None:
    """介绍正文与模型、来源哈希作为一个整体迁移。"""

    source = await session.get(
        RepositoryIntroductions,
        source_id,
    )

    if source is None:
        return

    target = await session.get(
        RepositoryIntroductions,
        target_id,
    )

    if target is None:
        session.add(
            RepositoryIntroductions(
                repository_id=target_id,
                content=source.content,
                content_version=source.content_version,
                source_fingerprint=source.source_fingerprint,
                source_readme_hash=source.source_readme_hash,
                source_description_hash=(
                    source.source_description_hash
                ),
                model_config_id=source.model_config_id,
                provider=source.provider,
                model_name=source.model_name,
                generation_status=source.generation_status,
                request_revision=source.request_revision,
                generated_at=source.generated_at,
                updated_at=source.updated_at,
                error_code=source.error_code,
            )
        )
        return

    source_has_content = bool(
        source.content and source.content.strip()
    )

    target_has_content = bool(
        target.content and target.content.strip()
    )

    if source_has_content and (
        not target_has_content
        or _newer(
            source.generated_at,
            target.generated_at,
        )
    ):
        changed = target.content != source.content

        target.content = source.content
        target.source_fingerprint = source.source_fingerprint
        target.source_readme_hash = source.source_readme_hash
        target.source_description_hash = (
            source.source_description_hash
        )

        target.model_config_id = source.model_config_id
        target.provider = source.provider
        target.model_name = source.model_name
        target.generated_at = source.generated_at

        if changed:
            target.content_version = max(
                source.content_version,
                target.content_version,
            ) + 1
        else:
            target.content_version = max(
                source.content_version,
                target.content_version,
            )

    if source.updated_at > target.updated_at:
        target.generation_status = source.generation_status
        target.error_code = source.error_code
        target.updated_at = source.updated_at

    target.request_revision = max(
        source.request_revision,
        target.request_revision,
    )


async def merge_repository_data(
    session: AsyncSession,
    source_id: str,
    target_id: str,
) -> None:
    """复用身份归并事务，不提交独立事务。"""

    if source_id == target_id:
        raise ValueError("cannot merge repository data into itself")

    await _merge_metadata(
        session,
        source_id,
        target_id,
    )

    await _merge_readme(
        session,
        source_id,
        target_id,
    )

    await _merge_introduction(
        session,
        source_id,
        target_id,
    )

    await session.flush()
