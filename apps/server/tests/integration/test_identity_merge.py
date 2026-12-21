"""项目身份归并专项测试，全部使用临时 SQLite 数据库。"""

from hashlib import sha256
from pathlib import Path
from uuid import UUID

import pytest
from sqlalchemy import func, select

from github_weekly.infrastructure.database.initialize import (
    initialize_database,
)
from github_weekly.infrastructure.database.models import (
    ChatSessions,
    Favorites,
    Repositories,
    RepositoryIntroductions,
    RepositoryMetadata,
    RepositoryNames,
    RepositoryReadmes,
    RepositoryRedirects,
    TaskAttempts,
    TaskEvents,
    Tasks,
)
from github_weekly.modules.ai_chat.session_service import (
    SessionService,
)
from github_weekly.modules.repository.identity import (
    IdentityConflict,
    IdentityMergeDeferred,
    confirm_identity,
)
from github_weekly.modules.repository.resolution import (
    canonical_id,
)
from github_weekly.modules.task.enrichment import (
    IDENTITY_MERGE_RETRY_SECONDS,
    _defer_identity_merge,
)
from github_weekly.shared.time import new_id, utc_ms


@pytest.fixture
async def identity_case(tmp_path: Path):
    database, _, _ = await initialize_database(
        tmp_path / "database" / "github_weekly.sqlite3"
    )

    now = utc_ms()
    source_id = str(new_id())
    target_id = str(new_id())
    task_id = str(new_id())

    try:
        async with database.transaction(immediate=True) as session:
            for repository_id, name in (
                (source_id, "old"),
                (target_id, "new"),
            ):
                session.add(
                    Repositories(
                        id=repository_id,
                        current_full_name=f"org/{name}",
                        current_owner="org",
                        current_name=name,
                        current_url=f"https://github.com/org/{name}",
                        identity_status="provisional",
                        availability_status="unknown",
                        created_at=now,
                        updated_at=now,
                    )
                )

            await session.flush()

            await confirm_identity(
                session,
                target_id,
                123456,
                "org/new",
                "https://github.com/org/new",
                now,
            )

            session.add(
                Tasks(
                    id=task_id,
                    task_type="metadata_refresh",
                    trigger_type="post_collection",
                    repository_id=source_id,
                    status="queued",
                    idempotency_key=task_id,
                    payload_json="{}",
                    available_at=now,
                    created_at=now,
                    updated_at=now,
                )
            )

        yield database, source_id, target_id, task_id, now
    finally:
        await database.close()


async def test_merge_source_only_favorite(identity_case):
    db, source, target, task, now = identity_case

    async with db.transaction(immediate=True) as session:
        session.add(
            Favorites(
                repository_id=source,
                created_at=100,
            )
        )
        await session.flush()

        result = await confirm_identity(
            session,
            source,
            123456,
            "org/new",
            "https://github.com/org/new",
            now + 1,
            task_id=task,
        )

        assert result == target

    async with db.transaction() as session:
        favorite = await session.get(Favorites, target)

        assert favorite is not None
        assert favorite.created_at == 100
        assert await session.get(Favorites, source) is None


async def test_merge_keeps_earliest_favorite(identity_case):
    db, source, target, task, now = identity_case

    async with db.transaction(immediate=True) as session:
        session.add_all(
            [
                Favorites(repository_id=source, created_at=200),
                Favorites(repository_id=target, created_at=100),
            ]
        )
        await session.flush()

        await confirm_identity(
            session,
            source,
            123456,
            "org/new",
            "https://github.com/org/new",
            now + 1,
            task_id=task,
        )

    async with db.transaction() as session:
        favorite = await session.get(Favorites, target)

        assert favorite is not None
        assert favorite.created_at == 100

        count = await session.scalar(
            select(func.count()).select_from(Favorites)
        )

        assert count == 1


async def test_merge_preserves_multiple_chat_sessions(identity_case):
    db, source, target, task, now = identity_case

    chat_ids = [str(new_id()) for _ in range(3)]

    async with db.transaction(immediate=True) as session:
        for index, chat_id in enumerate(chat_ids):
            session.add(
                ChatSessions(
                    id=chat_id,
                    repository_id=source,
                    title=f"历史会话 {index}",
                    created_at=100 + index,
                    updated_at=200 + index,
                )
            )

        await session.flush()

        await confirm_identity(
            session,
            source,
            123456,
            "org/new",
            "https://github.com/org/new",
            now + 1,
            task_id=task,
        )

    async with db.transaction() as session:
        for index, chat_id in enumerate(chat_ids):
            chat = await session.get(ChatSessions, chat_id)

            assert chat is not None
            assert chat.repository_id == target
            assert chat.title == f"历史会话 {index}"
            assert chat.created_at == 100 + index
            assert chat.updated_at == 200 + index


async def test_merge_is_idempotent(identity_case):
    db, source, target, task, now = identity_case

    async with db.transaction(immediate=True) as session:
        for offset in (1, 2, 3):
            result = await confirm_identity(
                session,
                source,
                123456,
                "org/new",
                "https://github.com/org/new",
                now + offset,
                task_id=task,
            )

            assert result == target

    async with db.transaction() as session:
        redirects = await session.scalar(
            select(func.count()).select_from(
                RepositoryRedirects
            )
        )

        assert redirects == 1

        redirect = await session.get(
            RepositoryRedirects,
            source,
        )

        assert redirect is not None
        assert redirect.target_repository_id == target
        assert redirect.task_id == task
        assert redirect.merged_at == now + 1


async def test_merge_preserves_names_and_active_task(identity_case):
    db, source, target, task, now = identity_case

    async with db.transaction(immediate=True) as session:
        await confirm_identity(
            session,
            source,
            123456,
            "org/new",
            "https://github.com/org/new",
            now + 1,
            task_id=task,
        )

    async with db.transaction() as session:
        aliases = (
            await session.scalars(
                select(RepositoryNames.normalized_name).where(
                    RepositoryNames.repository_id == target,
                )
            )
        ).all()

        assert "org/old" in aliases
        assert "org/new" in aliases

        active = await session.get(Tasks, task)

        assert active is not None
        assert active.repository_id == target
        assert active.status == "queued"

        original = await session.get(Repositories, source)

        assert original is not None
        assert original.identity_status == "merged"
        assert original.github_repository_id is None


async def test_different_confirmed_ids_cannot_merge(identity_case):
    db, source, target, task, now = identity_case

    async with db.transaction(immediate=True) as session:
        await confirm_identity(
            session,
            source,
            654321,
            "org/old",
            "https://github.com/org/old",
            now + 1,
        )

        with pytest.raises(IdentityConflict):
            await confirm_identity(
                session,
                source,
                123456,
                "org/new",
                "https://github.com/org/new",
                now + 2,
                task_id=task,
            )

    async with db.transaction() as session:
        original = await session.get(Repositories, source)
        canonical = await session.get(Repositories, target)

        assert original is not None
        assert canonical is not None
        assert original.github_repository_id == 654321
        assert canonical.github_repository_id == 123456
        assert await session.get(
            RepositoryRedirects,
            source,
        ) is None


async def test_merge_requires_valid_task(identity_case):
    db, source, target, task, now = identity_case

    async with db.transaction(immediate=True) as session:
        with pytest.raises(IdentityConflict):
            await confirm_identity(
                session,
                source,
                123456,
                "org/new",
                "https://github.com/org/new",
                now + 1,
            )

        with pytest.raises(IdentityConflict):
            await confirm_identity(
                session,
                source,
                123456,
                "org/new",
                "https://github.com/org/new",
                now + 1,
                task_id=str(new_id()),
            )

        original = await session.get(Repositories, source)

        assert original is not None
        assert original.identity_status == "provisional"

        assert await session.get(
            RepositoryRedirects,
            source,
        ) is None


async def test_merge_rollback_preserves_user_data(identity_case):
    db, source, target, task, now = identity_case

    async with db.transaction(immediate=True) as session:
        session.add(
            Favorites(
                repository_id=source,
                created_at=100,
            )
        )

    with pytest.raises(RuntimeError, match="rollback test"):
        async with db.transaction(immediate=True) as session:
            await confirm_identity(
                session,
                source,
                123456,
                "org/new",
                "https://github.com/org/new",
                now + 1,
                task_id=task,
            )

            raise RuntimeError("rollback test")

    async with db.transaction() as session:
        original = await session.get(Repositories, source)

        assert original is not None
        assert original.identity_status == "provisional"

        assert await session.get(Favorites, source) is not None
        assert await session.get(Favorites, target) is None

        assert await session.get(
            RepositoryRedirects,
            source,
        ) is None

        original_task = await session.get(Tasks, task)

        assert original_task is not None
        assert original_task.repository_id == source


async def test_merge_does_not_discard_independent_readme(identity_case):
    from hashlib import sha256

    db, source, target, task, now = identity_case

    content = "Independent README content"
    digest = sha256(content.encode()).hexdigest()

    async with db.transaction(immediate=True) as session:
        session.add(
            RepositoryReadmes(
                repository_id=source,
                content=content,
                content_version=1,
                content_hash=digest,
                fetch_status="succeeded",
                fetched_at=now,
                checked_at=now,
            )
        )

        await session.flush()

        result = await confirm_identity(
            session,
            source,
            123456,
            "org/new",
            "https://github.com/org/new",
            now + 1,
            task_id=task,
        )

        assert result == target

    async with db.transaction() as session:
        original = await session.get(
            RepositoryReadmes,
            source,
        )

        merged = await session.get(
            RepositoryReadmes,
            target,
        )

        assert original is not None
        assert original.content == content
        assert original.content_hash == digest

        assert merged is not None
        assert merged.content == content
        assert merged.content_hash == digest
        assert merged.content_version == 1

        repository = await session.get(
            Repositories,
            source,
        )

        assert repository is not None
        assert repository.identity_status == "merged"

        redirect = await session.get(
            RepositoryRedirects,
            source,
        )

        assert redirect is not None
        assert redirect.target_repository_id == target


async def _confirm_merge(session, source, task, now):
    return await confirm_identity(
        session,
        source,
        123456,
        "org/new",
        "https://github.com/org/new",
        now + 1,
        task_id=task,
    )


def _readme_row(repository_id, content, version, stamp):
    return RepositoryReadmes(
        repository_id=repository_id,
        content=content,
        content_hash=sha256(content.encode()).hexdigest(),
        content_version=version,
        fetch_status="succeeded",
        fetched_at=stamp,
        checked_at=stamp,
        request_revision=version,
    )


def _intro_row(repository_id, content, version, stamp, digest):
    return RepositoryIntroductions(
        repository_id=repository_id,
        content=content,
        content_version=version,
        generation_status="succeeded",
        request_revision=version,
        generated_at=stamp,
        updated_at=stamp,
        source_readme_hash=digest,
        source_description_hash=f"description-{digest}",
        source_fingerprint=f"fingerprint-{digest}",
        provider="ollama",
        model_name="qwen2.5",
    )


async def test_merge_newer_source_readme(identity_case):
    db, source, target, task, now = identity_case

    async with db.transaction(immediate=True) as session:
        session.add_all(
            [
                _readme_row(source, "new content", 3, now),
                _readme_row(target, "old content", 5, now - 100),
            ]
        )

        await session.flush()
        await _confirm_merge(session, source, task, now)

    async with db.transaction() as session:
        row = await session.get(RepositoryReadmes, target)

        assert row is not None
        assert row.content == "new content"
        assert row.content_version == 6
        assert row.content_hash == sha256(
            b"new content"
        ).hexdigest()

        assert row.request_revision == 5


async def test_merge_keeps_newer_target_readme(identity_case):
    db, source, target, task, now = identity_case

    async with db.transaction(immediate=True) as session:
        session.add_all(
            [
                _readme_row(source, "old content", 2, now - 100),
                _readme_row(target, "new content", 4, now),
            ]
        )

        await session.flush()
        await _confirm_merge(session, source, task, now)

    async with db.transaction() as session:
        row = await session.get(RepositoryReadmes, target)

        assert row is not None
        assert row.content == "new content"
        assert row.content_version == 4


async def test_merge_equal_readme_does_not_increment(identity_case):
    db, source, target, task, now = identity_case

    async with db.transaction(immediate=True) as session:
        session.add_all(
            [
                _readme_row(source, "same content", 3, now),
                _readme_row(target, "same content", 5, now - 100),
            ]
        )

        await session.flush()
        await _confirm_merge(session, source, task, now)

    async with db.transaction() as session:
        row = await session.get(RepositoryReadmes, target)

        assert row is not None
        assert row.content == "same content"
        assert row.content_version == 5


async def test_merge_readme_failure_preserves_cached_content(
    identity_case,
):
    db, source, target, task, now = identity_case

    async with db.transaction(immediate=True) as session:
        session.add(
            _readme_row(
                target,
                "cached content",
                2,
                now - 100,
            )
        )

        session.add(
            RepositoryReadmes(
                repository_id=source,
                fetch_status="failed",
                content_version=0,
                request_revision=3,
                checked_at=now,
                error_code="NETWORK_ERROR",
            )
        )

        await session.flush()
        await _confirm_merge(session, source, task, now)

    async with db.transaction() as session:
        row = await session.get(RepositoryReadmes, target)

        assert row is not None
        assert row.content == "cached content"
        assert row.content_version == 2
        assert row.fetch_status == "failed"
        assert row.error_code == "NETWORK_ERROR"


async def test_merge_newer_introduction_preserves_sources(
    identity_case,
):
    db, source, target, task, now = identity_case

    async with db.transaction(immediate=True) as session:
        session.add_all(
            [
                _intro_row(
                    source,
                    "新的中文介绍",
                    2,
                    now,
                    "source-hash",
                ),
                _intro_row(
                    target,
                    "原有中文介绍",
                    5,
                    now - 100,
                    "target-hash",
                ),
            ]
        )

        await session.flush()
        await _confirm_merge(session, source, task, now)

    async with db.transaction() as session:
        row = await session.get(
            RepositoryIntroductions,
            target,
        )

        assert row is not None
        assert row.content == "新的中文介绍"
        assert row.content_version == 6
        assert row.source_readme_hash == "source-hash"

        assert (
            row.source_description_hash
            == "description-source-hash"
        )

        assert (
            row.source_fingerprint
            == "fingerprint-source-hash"
        )

        assert row.model_name == "qwen2.5"
        assert row.provider == "ollama"
        assert row.generated_at == now


async def test_merge_failed_introduction_preserves_valid_text(
    identity_case,
):
    db, source, target, task, now = identity_case

    async with db.transaction(immediate=True) as session:
        session.add(
            _intro_row(
                target,
                "原有有效介绍",
                4,
                now - 100,
                "original",
            )
        )

        session.add(
            RepositoryIntroductions(
                repository_id=source,
                generation_status="failed",
                request_revision=5,
                content_version=0,
                updated_at=now,
                error_code="INVALID_INTRODUCTION",
            )
        )

        await session.flush()
        await _confirm_merge(session, source, task, now)

    async with db.transaction() as session:
        row = await session.get(
            RepositoryIntroductions,
            target,
        )

        assert row is not None
        assert row.content == "原有有效介绍"
        assert row.content_version == 4
        assert row.source_readme_hash == "original"
        assert row.generation_status == "failed"
        assert row.error_code == "INVALID_INTRODUCTION"


async def test_merge_metadata_uses_field_observation_time(
    identity_case,
):
    db, source, target, task, now = identity_case

    async with db.transaction(immediate=True) as session:
        for repository_id, value, timestamp in (
            (source, '"new description"', now),
            (target, '"old description"', now - 100),
        ):
            session.add(
                RepositoryMetadata(
                    id=str(new_id()),
                    repository_id=repository_id,
                    field_name="description",
                    value_json=value,
                    value_observed_at=timestamp,
                    fetch_status="succeeded",
                    last_checked_at=timestamp,
                    request_revision=1,
                )
            )

        await session.flush()
        await _confirm_merge(session, source, task, now)

    async with db.transaction() as session:
        row = await session.scalar(
            select(RepositoryMetadata).where(
                RepositoryMetadata.repository_id == target,
                RepositoryMetadata.field_name == "description",
            )
        )

        assert row is not None
        assert row.value_json == '"new description"'
        assert row.value_observed_at == now


async def test_merge_metadata_failure_keeps_last_valid_value(
    identity_case,
):
    db, source, target, task, now = identity_case

    async with db.transaction(immediate=True) as session:
        session.add_all(
            [
                RepositoryMetadata(
                    id=str(new_id()),
                    repository_id=target,
                    field_name="stars",
                    value_json="100",
                    value_observed_at=now - 100,
                    fetch_status="succeeded",
                    last_checked_at=now - 100,
                    request_revision=1,
                ),
                RepositoryMetadata(
                    id=str(new_id()),
                    repository_id=source,
                    field_name="stars",
                    value_json=None,
                    value_observed_at=None,
                    fetch_status="failed",
                    last_checked_at=now,
                    request_revision=2,
                    error_code="NETWORK_ERROR",
                ),
            ]
        )

        await session.flush()
        await _confirm_merge(session, source, task, now)

    async with db.transaction() as session:
        row = await session.scalar(
            select(RepositoryMetadata).where(
                RepositoryMetadata.repository_id == target,
                RepositoryMetadata.field_name == "stars",
            )
        )

        assert row is not None
        assert row.value_json == "100"
        assert row.value_observed_at == now - 100
        assert row.fetch_status == "failed"
        assert row.error_code == "NETWORK_ERROR"


async def test_merge_rejects_running_introduction(identity_case):
    db, source, target, task, now = identity_case

    async with db.transaction(immediate=True) as session:
        session.add(
            RepositoryIntroductions(
                repository_id=source,
                generation_status="running",
                request_revision=1,
                content_version=0,
                updated_at=now,
            )
        )

        session.add(
            Favorites(
                repository_id=source,
                created_at=100,
            )
        )

        await session.flush()

        with pytest.raises(IdentityConflict):
            await _confirm_merge(session, source, task, now)

    async with db.transaction() as session:
        repository = await session.get(
            Repositories,
            source,
        )

        assert repository is not None
        assert repository.identity_status == "provisional"

        assert await session.get(
            Favorites,
            source,
        ) is not None

        assert await session.get(
            Favorites,
            target,
        ) is None

        assert await session.get(
            RepositoryRedirects,
            source,
        ) is None


async def test_merge_data_transaction_rollback(identity_case):
    db, source, target, task, now = identity_case

    async with db.transaction(immediate=True) as session:
        session.add_all(
            [
                _readme_row(source, "source data", 3, now),
                _readme_row(target, "target data", 2, now - 100),
                _intro_row(
                    source,
                    "来源中文介绍",
                    2,
                    now,
                    "source",
                ),
            ]
        )

    with pytest.raises(RuntimeError, match="forced rollback"):
        async with db.transaction(immediate=True) as session:
            await _confirm_merge(session, source, task, now)
            raise RuntimeError("forced rollback")

    async with db.transaction() as session:
        original = await session.get(
            RepositoryReadmes,
            source,
        )

        canonical = await session.get(
            RepositoryReadmes,
            target,
        )

        assert original is not None
        assert original.content == "source data"

        assert canonical is not None
        assert canonical.content == "target data"
        assert canonical.content_version == 2

        assert await session.get(
            RepositoryIntroductions,
            target,
        ) is None

        assert await session.get(
            RepositoryRedirects,
            source,
        ) is None


async def test_old_repository_id_resolves_to_target(identity_case):
    db, source, target, task, now = identity_case

    async with db.transaction(immediate=True) as session:
        await _confirm_merge(session, source, task, now)

    async with db.transaction() as session:
        assert await canonical_id(
            session,
            UUID(source),
        ) == target

        assert await canonical_id(
            session,
            UUID(target),
        ) == target


async def test_chat_creation_resolves_merged_repository(
    identity_case,
):
    db, source, target, task, now = identity_case

    async with db.transaction(immediate=True) as session:
        await _confirm_merge(session, source, task, now)

    service = SessionService(db)

    created = await service.create(
        UUID(source),
        None,
    )

    assert str(created.repository_id) == target

    async with db.transaction() as session:
        persisted = await session.get(
            ChatSessions,
            str(created.id),
        )

        assert persisted is not None
        assert persisted.repository_id == target


async def test_chat_listing_resolves_merged_repository(
    identity_case,
):
    db, source, target, task, now = identity_case

    async with db.transaction(immediate=True) as session:
        await _confirm_merge(session, source, task, now)

    service = SessionService(db)

    first = await service.create(UUID(source), None)
    second = await service.create(UUID(target), None)

    source_page = await service.list(UUID(source), 1)
    target_page = await service.list(UUID(target), 1)

    assert source_page.total == 2
    assert target_page.total == 2

    expected = {first.id, second.id}

    assert {
        item.id for item in source_page.items
    } == expected

    assert {
        item.id for item in target_page.items
    } == expected


async def test_merge_deduplicates_automatic_introductions(
    identity_case,
):
    db, source, target, task, now = identity_case

    first = str(new_id())
    second = str(new_id())

    async with db.transaction(immediate=True) as session:
        for job_id, repository_id, priority in (
            (first, source, 10),
            (second, target, 20),
        ):
            session.add(
                Tasks(
                    id=job_id,
                    task_type="introduction_generate",
                    trigger_type="post_collection",
                    repository_id=repository_id,
                    status="queued",
                    priority=priority,
                    idempotency_key=job_id,
                    payload_json="{}",
                    available_at=now,
                    created_at=now,
                    updated_at=now,
                )
            )

        await session.flush()

        await _confirm_merge(session, source, task, now)

    async with db.transaction() as session:
        original = await session.get(Tasks, first)
        retained = await session.get(Tasks, second)

        assert original is not None
        assert retained is not None

        assert original.repository_id == target
        assert retained.repository_id == target

        assert original.status == "cancelled"
        assert retained.status == "queued"

        count = await session.scalar(
            select(func.count())
            .select_from(Tasks)
            .where(
                Tasks.repository_id == target,
                Tasks.task_type == "introduction_generate",
                Tasks.status == "queued",
            )
        )

        assert count == 1

        event_count = await session.scalar(
            select(func.count())
            .select_from(TaskEvents)
            .where(TaskEvents.task_id == first)
        )

        assert event_count is not None
        assert event_count >= 1


async def test_merge_deferral_has_distinct_exception(
    identity_case,
):
    db, source, target, task, now = identity_case

    async with db.transaction(immediate=True) as session:
        session.add(
            RepositoryIntroductions(
                repository_id=target,
                generation_status="running",
                request_revision=1,
                content_version=0,
                updated_at=now,
            )
        )

        await session.flush()

        with pytest.raises(IdentityMergeDeferred):
            await _confirm_merge(
                session,
                source,
                task,
                now,
            )

        assert await session.get(
            RepositoryRedirects,
            source,
        ) is None


async def test_identity_defer_preserves_task_and_attempt(
    identity_case,
):
    db, source, target, task_id, now = identity_case

    attempt_id = str(new_id())

    async with db.transaction(immediate=True) as session:
        task = await session.get(Tasks, task_id)

        assert task is not None

        task.status = "running"
        task.started_at = now

        attempt = TaskAttempts(
            id=attempt_id,
            task_id=task_id,
            attempt_no=1,
            budget_kind="none",
            started_at=now,
            status="running",
        )

        session.add(attempt)
        await session.flush()

        deferred = _defer_identity_merge(
            session,
            task,
            attempt,
            now + 100,
        )

        assert deferred is True

    async with db.transaction() as session:
        saved_task = await session.get(
            Tasks,
            task_id,
        )

        saved_attempt = await session.get(
            TaskAttempts,
            attempt_id,
        )

        assert saved_task is not None
        assert saved_attempt is not None

        assert saved_task.status == "queued"
        assert saved_task.started_at is None
        assert saved_task.finished_at is None

        assert saved_task.available_at == (
            now
            + 100
            + IDENTITY_MERGE_RETRY_SECONDS[0] * 1000
        )

        assert saved_attempt.status == "interrupted"
        assert saved_attempt.attempt_no == 1
        assert saved_attempt.finished_at == now + 100

        event = await session.scalar(
            select(TaskEvents).where(
                TaskEvents.task_id == task_id,
                TaskEvents.event_type
                == "identity_merge_deferred",
            )
        )

        assert event is not None


async def test_identity_defer_has_retry_limit(
    identity_case,
):
    db, source, target, task_id, now = identity_case

    async with db.transaction(immediate=True) as session:
        task = await session.get(Tasks, task_id)

        assert task is not None

        task.status = "running"
        task.started_at = now

        attempt = TaskAttempts(
            id=str(new_id()),
            task_id=task_id,
            attempt_no=len(
                IDENTITY_MERGE_RETRY_SECONDS
            ) + 1,
            budget_kind="none",
            started_at=now,
            status="running",
        )

        session.add(attempt)
        await session.flush()

        deferred = _defer_identity_merge(
            session,
            task,
            attempt,
            now + 100,
        )

        assert deferred is False
        assert task.status == "running"
        assert attempt.status == "running"


async def test_identity_merge_resumes_after_content_finishes(
    identity_case,
    monkeypatch,
):
    from unittest.mock import AsyncMock, Mock

    import httpx

    from github_weekly.modules.task import enrichment

    db, source, target, task_id, now = identity_case

    async with db.transaction(immediate=True) as session:
        session.add(
            RepositoryIntroductions(
                repository_id=target,
                generation_status="running",
                request_revision=1,
                content_version=0,
                updated_at=now,
            )
        )

    metadata = {
        "id": 123456,
        "full_name": "org/new",
        "description": "Repository description",
        "language": "Python",
        "stargazers_count": 100,
        "forks_count": 12,
        "topics": ["python"],
        "owner": {
            "avatar_url": "https://example.com/avatar.png",
        },
        "license": {
            "spdx_id": "MIT",
        },
        "homepage": None,
        "default_branch": "main",
        "created_at": "2025-01-01T00:00:00Z",
        "updated_at": "2026-01-01T00:00:00Z",
    }

    fetch_metadata = AsyncMock(return_value=metadata)

    monkeypatch.setattr(
        enrichment.github,
        "fetch_metadata",
        fetch_metadata,
    )

    monkeypatch.setattr(
        enrichment.policy,
        "paused",
        AsyncMock(return_value=False),
    )

    settings = Mock()
    settings.get_saved_github_token = AsyncMock(
        return_value=None,
    )

    async with httpx.AsyncClient() as client:
        assert await enrichment.run_one(
            db,
            settings,
            client,
            False,
        )

        async with db.transaction() as session:
            original = await session.get(Tasks, task_id)

            assert original is not None
            assert original.status == "queued"
            assert original.available_at > now

            assert await session.get(
                RepositoryRedirects,
                source,
            ) is None

        # 模拟内容任务结束及延迟到期。
        async with db.transaction(immediate=True) as session:
            intro = await session.get(
                RepositoryIntroductions,
                target,
            )

            assert intro is not None
            intro.generation_status = "succeeded"

            pending = await session.get(Tasks, task_id)
            assert pending is not None
            pending.available_at = now

        assert await enrichment.run_one(
            db,
            settings,
            client,
            False,
        )

    async with db.transaction() as session:
        completed = await session.get(
            Tasks,
            task_id,
        )

        assert completed is not None
        assert completed.status == "succeeded"
        assert completed.repository_id == target

        redirect = await session.get(
            RepositoryRedirects,
            source,
        )

        assert redirect is not None
        assert redirect.target_repository_id == target

        attempts = (
            await session.scalars(
                select(TaskAttempts)
                .where(
                    TaskAttempts.task_id == task_id,
                )
                .order_by(TaskAttempts.attempt_no)
            )
        ).all()

        assert len(attempts) == 2
        assert attempts[0].attempt_no == 1
        assert attempts[0].status == "interrupted"
        assert attempts[1].attempt_no == 2
        assert attempts[1].status == "succeeded"

    assert fetch_metadata.await_count == 2
