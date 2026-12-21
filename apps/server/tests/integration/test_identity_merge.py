"""项目身份归并专项测试，全部使用临时 SQLite 数据库。"""

from pathlib import Path

import pytest
from sqlalchemy import func, select

from github_weekly.infrastructure.database.initialize import (
    initialize_database,
)
from github_weekly.infrastructure.database.models import (
    ChatSessions,
    Favorites,
    Repositories,
    RepositoryNames,
    RepositoryReadmes,
    RepositoryRedirects,
    Tasks,
)
from github_weekly.modules.repository.identity import (
    IdentityConflict,
    confirm_identity,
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
    db, source, target, task, now = identity_case

    from hashlib import sha256

    content = "Independent README content"

    async with db.transaction(immediate=True) as session:
        session.add(
            RepositoryReadmes(
                repository_id=source,
                content=content,
                content_version=1,
                content_hash=sha256(content.encode()).hexdigest(),
                fetch_status="succeeded",
                fetched_at=now,
            )
        )

        await session.flush()

        with pytest.raises(IdentityConflict):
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
        readme = await session.get(
            RepositoryReadmes,
            source,
        )

        assert readme is not None
        assert readme.content == content

        original = await session.get(Repositories, source)

        assert original is not None
        assert original.identity_status == "provisional"

        assert await session.get(
            RepositoryRedirects,
            source,
        ) is None
