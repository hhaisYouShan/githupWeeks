"""根据当前数据库配置计算缺失凭证，不暴露凭证内容。"""

import asyncio
import json
from uuid import UUID

import structlog
from sqlalchemy import select

from github_weekly.infrastructure.database.connection import Database
from github_weekly.infrastructure.database.models import (
    AiModelConfigs,
    AppSettings,
)
from github_weekly.infrastructure.security.secrets import SecretStore

logger = structlog.get_logger(__name__)


async def credential_exists(
    secrets: SecretStore,
    reference: str | UUID | None,
) -> bool:
    if reference is None:
        return False

    try:
        identifier = UUID(str(reference))

        return bool(
            await asyncio.to_thread(
                secrets.get,
                identifier,
            )
        )

    except Exception as exc:
        logger.warning(
            "system.credential_unavailable",
            module="system",
            error_type=type(exc).__name__,
        )
        return False


async def get_missing_credentials(
    database: Database,
    secrets: SecretStore,
) -> list[str]:
    """读取当前配置，不执行远程连接测试。"""

    async with database.transaction() as session:
        github = await session.get(
            AppSettings,
            "github_settings",
        )

        github_reference = None

        if github is not None:
            try:
                value = json.loads(
                    github.value_json
                )

                if isinstance(value, dict):
                    reference = value.get(
                        "secret_ref"
                    )

                    if isinstance(reference, str):
                        github_reference = reference

            except (ValueError, TypeError):
                logger.warning(
                    "system.github_settings_invalid",
                    module="system",
                )

        models = (
            await session.scalars(
                select(AiModelConfigs)
                .where(
                    AiModelConfigs.enabled == True,
                    AiModelConfigs.provider == "deepseek",
                )
                .order_by(AiModelConfigs.id)
            )
        ).all()

        model_references = [
            (str(model.id), model.secret_ref)
            for model in models
        ]

    # 不在数据库事务中等待系统 Keyring。
    missing: list[str] = []

    if not await credential_exists(
        secrets,
        github_reference,
    ):
        missing.append("github_token")

    for model_id, reference in model_references:
        if not await credential_exists(
            secrets,
            reference,
        ):
            missing.append(
                f"ai_model:{model_id}"
            )

    return missing
