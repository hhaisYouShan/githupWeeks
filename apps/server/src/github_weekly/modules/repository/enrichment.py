"""周榜后置资料及 README。仅在提交结果时打开短写事务。"""

import json
from hashlib import sha256

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from github_weekly.infrastructure.database.models import (
    Repositories,
    RepositoryMetadata,
    RepositoryReadmes,
    Tasks,
)
from github_weekly.infrastructure.github.repository import GitHubFetchError, ReadmeFile
from github_weekly.modules.collection.parser import NAME
from github_weekly.modules.repository.identity import (
    IdentityConflict,
    IdentityMergeDeferred,
    confirm_identity,
)
from github_weekly.shared.time import new_id

MISSING = object()


def _fields(data: dict[str, object]) -> dict[str, object]:
    """GitHub 明确返回 null 表示没有该字段值；缺失、类型错误则保留旧值。"""
    owner, license_info = data.get("owner"), data.get("license")
    values = {
        "description": data.get("description", MISSING),
        "language": data.get("language", MISSING),
        "stars": data.get("stargazers_count"),
        "forks": data.get("forks_count"),
        "topics": data.get("topics"),
        "avatar_url": owner.get("avatar_url") if isinstance(owner, dict) else None,
        "license": license_info.get("spdx_id", MISSING)
        if isinstance(license_info, dict)
        else data.get("license", MISSING),
        "homepage": data.get("homepage", MISSING),
        "default_branch": data.get("default_branch"),
        "github_created_at": data.get("created_at"),
        "github_updated_at": data.get("updated_at"),
    }
    for key, value in values.items():
        if key in {"stars", "forks"}:
            valid = type(value) is int and value >= 0
        elif key == "topics":
            valid = isinstance(value, list) and all(isinstance(v, str) for v in value)
        elif key in {"description", "language", "homepage", "license"}:
            valid = value is None or isinstance(value, str)
        else:
            valid = isinstance(value, str) and bool(value.strip())
        if not valid:
            values[key] = MISSING
    return values


async def _identify(
    session: AsyncSession, repo: Repositories, task: Tasks, data: dict[str, object], now: int
) -> Repositories:
    github_id, name = data.get("id"), data.get("full_name")
    if (
        type(github_id) is not int
        or not 0 < github_id < 2**63
        or not isinstance(name, str)
        or not NAME.fullmatch("/" + name)
        or name.endswith("/")
    ):
        raise GitHubFetchError("failed", "INVALID_REPOSITORY_IDENTITY")

    # 再次上榜时快照先创建临时记录。只有 ID 一致且临时记录没有独立资料时
    canonical_id = await confirm_identity(
        session,
        repo.id,
        github_id,
        name,
        "https://github.com/" + name,
        now,
        task_id=task.id,
    )

    canonical = await session.get(
        Repositories,
        canonical_id,
    )

    if canonical is None:
        raise RuntimeError("confirmed repository disappeared")

    return canonical


async def save_metadata(
    session: AsyncSession, task: Tasks, result: dict[str, object] | GitHubFetchError, now: int
) -> str | None:
    repo = await session.get(Repositories, task.repository_id)
    if not repo or repo.identity_status == "merged":
        return "IDENTITY_CONFLICT"
    if isinstance(result, dict):
        try:
            repo = await _identify(session, repo, task, result, now)
        except IdentityMergeDeferred:
            return "IDENTITY_MERGE_DEFERRED"
        except IdentityConflict:
            return "IDENTITY_CONFLICT"
        except GitHubFetchError as exc:
            result = exc
    failed = isinstance(result, GitHubFetchError)
    if not failed or result.status == "inaccessible":
        repo.availability_status = "inaccessible" if failed else "available"
        repo.availability_checked_at = now
    fields = _fields(result if isinstance(result, dict) else {})
    previous = {
        row.field_name: row
        for row in await session.scalars(
            select(RepositoryMetadata).where(RepositoryMetadata.repository_id == repo.id)
        )
    }
    code = result.code if isinstance(result, GitHubFetchError) else None
    for key, value in fields.items():
        row = previous.get(key)
        if not row:
            row = RepositoryMetadata(
                id=str(new_id()), repository_id=repo.id, field_name=key, request_revision=0
            )
            session.add(row)
        row.request_revision += 1
        row.last_checked_at = now
        if value is not MISSING:
            row.value_json = json.dumps(value, ensure_ascii=False)
            row.value_observed_at = now
            row.fetch_status, row.error_code = "succeeded", None
        elif isinstance(result, GitHubFetchError):
            row.fetch_status, row.error_code = result.status, result.code
        else:
            row.fetch_status, row.error_code = "failed", "INVALID_METADATA_FIELD"
            code = "METADATA_PARTIAL"
    return code


def save_readme(
    row: RepositoryReadmes, result: ReadmeFile | GitHubFetchError, now: int
) -> str | None:
    row.checked_at = now
    if isinstance(result, GitHubFetchError):
        row.fetch_status, row.error_code = result.status, result.code
        return result.code
    digest = sha256(result.content.encode()).hexdigest()
    if digest != row.content_hash:
        row.content, row.content_hash = result.content, digest
        row.content_version += 1
        row.fetched_at = now
    row.branch, row.file_path, row.source_url = result.branch, result.path, result.source_url
    row.fetch_status, row.error_code = "succeeded", None
    return None
