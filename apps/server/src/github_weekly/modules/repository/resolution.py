"""跨模块统一项目身份解析。"""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from github_weekly.api.errors import APIError
from github_weekly.infrastructure.database.models import (
    Repositories,
    RepositoryRedirects,
)


async def canonical_id(
    session: AsyncSession,
    repository_id: UUID,
) -> str:
    """跟随持久化重定向，返回最终有效项目 ID。"""

    current = str(repository_id)
    visited: set[str] = set()

    while current not in visited:
        visited.add(current)

        repo = await session.get(
            Repositories,
            current,
        )

        if repo is None:
            if len(visited) == 1:
                raise APIError(
                    404,
                    "REPOSITORY_NOT_FOUND",
                    "项目不存在",
                )

            raise APIError(
                500,
                "INTERNAL_ERROR",
                "项目身份重定向目标不存在",
            )

        redirect = await session.get(
            RepositoryRedirects,
            current,
        )

        if redirect is None:
            if repo.identity_status == "merged":
                raise APIError(
                    500,
                    "INTERNAL_ERROR",
                    "已归并项目缺少身份重定向",
                )

            return current

        current = redirect.target_repository_id

    raise APIError(
        500,
        "INTERNAL_ERROR",
        "项目身份重定向异常",
    )
