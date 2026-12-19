"""Model read operations and non-persistent connection tests."""
import asyncio
import json
from time import monotonic
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from github_weekly.api.errors import APIError
from github_weekly.api.schemas import ConnectionResult, ModelConfig, ModelSelection, ModelTest
from github_weekly.infrastructure.database.connection import Database
from github_weekly.infrastructure.database.models import (
    AiModelConfigs, AppSettings, ChatGenerations, RepositoryIntroductions,
)
from github_weekly.infrastructure.security.secrets import SecretStore
from .providers import ProviderConfig, ProviderError, create_provider


class ModelService:
    def __init__(self, database: Database, secrets: SecretStore) -> None:
        self.database = database
        self.secrets = secrets

    async def _key(self, reference: str | None) -> str | None:
        if reference is None:
            return None
        try:
            return await asyncio.to_thread(self.secrets.get, UUID(reference))
        except Exception:
            raise APIError(500, "STORAGE_FAILURE", "模型凭证读取失败") from None

    @staticmethod
    async def _find(session: AsyncSession, model_id: UUID) -> AiModelConfigs:
        row = await session.get(AiModelConfigs, str(model_id))
        if row is None:
            raise APIError(404, "MODEL_NOT_FOUND", "模型不存在")
        return row

    @staticmethod
    async def in_use(session: AsyncSession, model_id: str) -> bool:
        chat = await session.scalar(select(ChatGenerations.id).where(
            ChatGenerations.model_config_id == model_id,
            ChatGenerations.status.in_(["queued", "running"]),
        ).limit(1))
        intro = await session.scalar(select(RepositoryIntroductions.repository_id).where(
            RepositoryIntroductions.model_config_id == model_id,
            RepositoryIntroductions.generation_status == "running",
        ).limit(1))
        return chat is not None or intro is not None

    async def _view(self, session: AsyncSession, row: AiModelConfigs) -> ModelConfig:
        key = await self._key(row.secret_ref)
        return ModelConfig.model_validate({
            "id": row.id, "name": row.name, "provider": row.provider,
            "base_url": row.base_url, "model_name": row.model_name,
            "enabled": bool(row.enabled), "key_configured": bool(key),
            "key_mask": "********" if key else None,
            "parameters": json.loads(row.parameters_json), "revision": row.revision,
            "connection_status": row.connection_status, "tested_at": row.tested_at,
            "in_use": await self.in_use(session, row.id),
        })

    async def list_models(self) -> list[ModelConfig]:
        async with self.database.transaction() as session:
            rows = (await session.scalars(select(AiModelConfigs).order_by(
                AiModelConfigs.created_at, AiModelConfigs.id
            ))).all()
            return [await self._view(session, row) for row in rows]

    async def get_model(self, model_id: UUID) -> ModelConfig:
        async with self.database.transaction() as session:
            return await self._view(session, await self._find(session, model_id))

    async def get_selection(self) -> ModelSelection:
        async with self.database.transaction() as session:
            default = await session.get(AppSettings, "default_chat_model_id")
            intro = await session.get(AppSettings, "introduction_model_id")
            return ModelSelection.model_validate({
                "default_chat_model_id": json.loads(default.value_json) if default else None,
                "introduction_model_id": json.loads(intro.value_json) if intro else None,
                "revision": max(default.revision if default else 0, intro.revision if intro else 0),
            })

    async def test_model(self, body: ModelTest) -> ConnectionResult:
        draft = body.draft
        if draft.base_url.username or draft.base_url.password or draft.base_url.query or draft.base_url.fragment:
            raise APIError(422, "VALIDATION_ERROR", "模型地址不得包含凭证、查询参数或片段")
        key = None
        if draft.key_action == "replace":
            if draft.api_key is None or not draft.api_key.get_secret_value():
                raise APIError(422, "VALIDATION_ERROR", "请输入模型密钥")
            key = draft.api_key.get_secret_value()
        elif draft.key_action == "keep" and body.model_id is not None:
            async with self.database.transaction() as session:
                row = await self._find(session, body.model_id)
                if row.provider != draft.provider or row.base_url.rstrip("/") != str(draft.base_url).rstrip("/"):
                    raise APIError(422, "VALIDATION_ERROR", "修改服务地址或类型时须重新指定密钥")
                key = await self._key(row.secret_ref)
        start = monotonic()
        error = None
        message = "连接成功"
        try:
            provider = create_provider(ProviderConfig(
                provider=draft.provider, base_url=str(draft.base_url),
                model_name=draft.model_name, api_key=key,
            ))
            await provider.test_connection()
        except ProviderError as exc:
            error = exc.code
            message = str(exc)
        return ConnectionResult(
            draft_id=body.draft_id, success=error is None, message=message,
            latency_ms=int((monotonic() - start) * 1000), error_code=error,
            rate_limit_remaining=None, rate_limit_reset_at=None,
        )
