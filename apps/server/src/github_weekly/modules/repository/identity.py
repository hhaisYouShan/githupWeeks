from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from github_weekly.infrastructure.database.models import Repositories, RepositoryNames
from github_weekly.shared.time import new_id


class IdentityConflict(ValueError):
    """The observed GitHub identity cannot safely be attached to this record."""


async def _remember_name(
    session: AsyncSession, repository_id: str, full_name: str, observed_at: int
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
    existing.first_seen_at = min(existing.first_seen_at, observed_at)
    existing.last_seen_at = max(existing.last_seen_at, observed_at)


async def confirm_identity(
    session: AsyncSession,
    repository_id: str,
    github_repository_id: int,
    full_name: str,
    url: str,
    observed_at: int,
) -> str:
    """Confirm one identity inside the caller's write transaction."""
    owner, separator, name = full_name.partition("/")
    if github_repository_id <= 0 or not separator or not owner or not name or "/" in name:
        raise ValueError("invalid GitHub repository identity")
    repo = await session.get(Repositories, repository_id)
    if repo is None:
        raise LookupError("repository not found")
    if repo.identity_status == "merged":
        raise IdentityConflict("merged repository requires resolution")
    if repo.github_repository_id is not None and repo.github_repository_id != github_repository_id:
        raise IdentityConflict("different known GitHub IDs cannot be merged")
    other = await session.scalar(
        select(Repositories).where(Repositories.github_repository_id == github_repository_id)
    )
    if other is not None and other.id != repository_id:
        raise IdentityConflict("existing identity requires a history-preserving merge")
    await _remember_name(session, repo.id, repo.current_full_name, repo.updated_at)
    await _remember_name(session, repo.id, full_name, observed_at)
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
