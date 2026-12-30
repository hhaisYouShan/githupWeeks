"""Model read operations and non-persistent connection tests."""

import asyncio
import hmac
import json
import math
from collections.abc import Coroutine
from dataclasses import dataclass
from functools import wraps
from secrets import token_bytes
from time import monotonic, time
from typing import Any, Literal, TypeVar, cast
from uuid import UUID, uuid4

import structlog
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from github_weekly.api.errors import APIError
from github_weekly.api.schemas import (
    ConnectionResult,
    Deleted,
    ModelConfig,
    ModelDelete,
    ModelDraft,
    ModelSelection,
    ModelTest,
    ModelUpdate,
    Provider,
)
from github_weekly.infrastructure.database.connection import Database
from github_weekly.infrastructure.database.models import (
    AiModelConfigs,
    AppSettings,
    ChatGenerations,
    Tasks,
)
from github_weekly.infrastructure.security.secrets import SecretStore

from .providers import AIProvider, ProviderConfig, ProviderError, create_provider

logger = structlog.get_logger(__name__)
T = TypeVar("T")


_CONNECTION_TEST_TTL = 600
_CONNECTION_TEST_LIMIT = 256


@dataclass(frozen=True, slots=True)
class _ConnectionTestRecord:
    model_id: UUID | None
    revision: int | None
    fingerprint: bytes
    status: Literal["succeeded", "failed"]
    tested_at: int
    expires_at: float


async def _finish_mutation(operation: Coroutine[Any, Any, T]) -> T:
    """Finish DB/Keyring mutation before propagating caller cancellation."""
    task = asyncio.create_task(operation)
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        while not task.done():
            try:
                await asyncio.shield(task)
            except asyncio.CancelledError:
                continue
            except Exception:
                break
        if not task.cancelled():
            task.exception()
        raise


def _managed(method):
    """Serialize public operations and reject access to retired instances."""
    @wraps(method)
    async def call(self, *args, **kwargs):
        async with self._operation_lock:
            if self._retired:
                raise APIError(503, "MAINTENANCE_MODE", "AI 服务正在停止")
            return await _finish_mutation(method(self, *args, **kwargs))
    return call


class ModelService:
    def __init__(self, database: Database, secrets: SecretStore) -> None:
        self.database = database
        self.secrets = secrets
        self._operation_lock = asyncio.Lock()
        self._retired = False

        self._connection_tests: dict[
            UUID,
            _ConnectionTestRecord,
        ] = {}

        self._connection_fingerprint_key = token_bytes(32)

    async def retire(self) -> None:
        self._retired = True

        async with self._operation_lock:
            self._connection_tests.clear()

    def _draft_fingerprint(
        self,
        draft: ModelDraft,
        secret_ref: str | None = None,
    ) -> bytes:
        """生成仅供当前服务实例匹配草稿的摘要。"""

        payload = {
            "name": draft.name,
            "provider": draft.provider,
            "base_url": str(draft.base_url).rstrip("/"),
            "model_name": draft.model_name,
            "enabled": draft.enabled,
            "parameters": draft.parameters,
            "key_action": draft.key_action,
            "secret_ref": (
                secret_ref
                if draft.key_action == "keep"
                else None
            ),
            "replacement_key": (
                draft.api_key.get_secret_value()
                if draft.key_action == "replace"
                and draft.api_key is not None
                else None
            ),
        }

        serialized = json.dumps(
            payload,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")

        return hmac.digest(
            self._connection_fingerprint_key,
            serialized,
            "sha256",
        )

    def _prune_connection_tests(self) -> None:
        now = monotonic()

        expired = [
            draft_id
            for draft_id, record in self._connection_tests.items()
            if record.expires_at <= now
        ]

        for draft_id in expired:
            self._connection_tests.pop(draft_id, None)

    def _remember_connection_test(
        self,
        *,
        draft_id: UUID,
        model_id: UUID | None,
        revision: int | None,
        draft: ModelDraft,
        secret_ref: str | None,
        success: bool,
    ) -> None:
        self._prune_connection_tests()

        self._connection_tests.pop(draft_id, None)

        while len(self._connection_tests) >= _CONNECTION_TEST_LIMIT:
            oldest = next(iter(self._connection_tests))
            self._connection_tests.pop(oldest, None)

        self._connection_tests[draft_id] = _ConnectionTestRecord(
            model_id=model_id,
            revision=revision,
            fingerprint=self._draft_fingerprint(
                draft,
                secret_ref,
            ),
            status="succeeded" if success else "failed",
            tested_at=int(time() * 1000),
            expires_at=monotonic() + _CONNECTION_TEST_TTL,
        )

    def _matching_connection_test(
        self,
        draft: ModelDraft,
        model_id: UUID | None = None,
        revision: int | None = None,
        secret_ref: str | None = None,
    ) -> _ConnectionTestRecord | None:
        self._prune_connection_tests()

        if draft.tested_draft_id is None:
            return None

        record = self._connection_tests.get(
            draft.tested_draft_id
        )

        if record is None:
            return None

        if record.model_id != model_id:
            return None

        if record.revision != revision:
            return None

        fingerprint = self._draft_fingerprint(
            draft,
            secret_ref,
        )

        if not hmac.compare_digest(
            record.fingerprint,
            fingerprint,
        ):
            return None

        return record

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
        chat = await session.scalar(
            select(ChatGenerations.id)
            .where(
                ChatGenerations.model_config_id == model_id,
                ChatGenerations.status.in_(["queued", "running"]),
            )
            .limit(1)
        )
        intro = await session.scalar(
            select(Tasks.id)
            .where(
                Tasks.task_type == "introduction_generate",
                Tasks.status == "running",
                func.json_extract(Tasks.payload_json, "$.model_config_id") == model_id,
            )
            .limit(1)
        )
        return chat is not None or intro is not None

    async def _view(self, session: AsyncSession, row: AiModelConfigs) -> ModelConfig:
        key = await self._key(row.secret_ref)
        return ModelConfig.model_validate(
            {
                "id": row.id,
                "name": row.name,
                "provider": row.provider,
                "base_url": row.base_url,
                "model_name": row.model_name,
                "enabled": bool(row.enabled),
                "key_configured": bool(key),
                "key_mask": "********" if key else None,
                "parameters": json.loads(row.parameters_json),
                "revision": row.revision,
                "connection_status": row.connection_status,
                "tested_at": row.tested_at,
                "in_use": await self.in_use(session, row.id),
            }
        )

    @_managed
    async def list_models(self) -> list[ModelConfig]:
        async with self.database.transaction() as session:
            rows = (
                await session.scalars(
                    select(AiModelConfigs).order_by(AiModelConfigs.created_at, AiModelConfigs.id)
                )
            ).all()
            return [await self._view(session, row) for row in rows]

    @_managed
    async def get_model(self, model_id: UUID) -> ModelConfig:
        async with self.database.transaction() as session:
            return await self._view(session, await self._find(session, model_id))

    @_managed
    async def get_selection(self) -> ModelSelection:
        async with self.database.transaction() as session:
            return await self._selection(session)

    @staticmethod
    async def introduction_resolution(
        session: AsyncSession,
    ) -> tuple[
        AiModelConfigs | None,
        Literal["MODEL_NOT_CONFIGURED", "MODEL_UNAVAILABLE"] | None,
    ]:
        """解析介绍生成模型及当前配置阻塞原因。"""
        selection = await ModelService._selection(session)

        model_id = (
            selection.introduction_model_id
            or selection.default_chat_model_id
        )

        if not model_id:
            return None, "MODEL_NOT_CONFIGURED"

        model = await session.get(
            AiModelConfigs,
            str(model_id),
        )

        if model is None or not model.enabled:
            return None, "MODEL_UNAVAILABLE"

        return model, None

    @staticmethod
    async def introduction_model(
        session: AsyncSession,
    ) -> AiModelConfigs | None:
        model, _ = await ModelService.introduction_resolution(
            session,
        )
        return model

    @_managed
    async def provider_for(self, model: AiModelConfigs, *, chat: bool = False) -> AIProvider:
        key = await self._key(model.secret_ref)
        if model.secret_ref and not key:
            raise APIError(409, "CREDENTIAL_REQUIRED", "请重新配置模型凭证")
        parameters = json.loads(model.parameters_json)
        if chat and model.provider == "ollama":
            parameters.setdefault("num_ctx", 4096)
        return create_provider(
            ProviderConfig(
                provider=cast(Provider, model.provider),
                base_url=model.base_url,
                model_name=model.model_name,
                api_key=key,
                timeout=parameters.get("timeout", 300 if model.provider == "ollama" else 60),
                parameters={"temperature": 0.2, **parameters},
            )
        )

    @_managed
    async def test_model(self, body: ModelTest) -> ConnectionResult:
        draft = body.draft
        self._validate_draft(draft)
        if (
            draft.base_url.username
            or draft.base_url.password
            or draft.base_url.query
            or draft.base_url.fragment
        ):
            raise APIError(422, "VALIDATION_ERROR", "模型地址不得包含凭证、查询参数或片段")
        key = None
        tested_revision: int | None = None
        tested_secret_ref: str | None = None

        if body.model_id is not None:
            async with self.database.transaction() as session:
                tested_row = await self._find(
                    session,
                    body.model_id,
                )

                tested_revision = tested_row.revision
                tested_secret_ref = tested_row.secret_ref

        if draft.key_action == "replace":
            if draft.api_key is None or not draft.api_key.get_secret_value():
                raise APIError(422, "VALIDATION_ERROR", "请输入模型密钥")
            key = draft.api_key.get_secret_value()
        elif draft.key_action == "keep" and body.model_id is not None:
            async with self.database.transaction() as session:
                row = await self._find(session, body.model_id)
                if row.revision != tested_revision:
                    raise APIError(
                        409,
                        "REVISION_CONFLICT",
                        "模型配置已变更，请重新测试",
                    )
                if row.provider != draft.provider or row.base_url.rstrip("/") != str(
                    draft.base_url
                ).rstrip("/"):
                    raise APIError(422, "VALIDATION_ERROR", "修改服务地址或类型时须重新指定密钥")
                key = await self._key(row.secret_ref)
                if row.secret_ref and not key:
                    raise APIError(409, "CREDENTIAL_REQUIRED", "请重新配置模型凭证")
        start = monotonic()
        error = None
        message = "连接成功"
        try:
            provider = create_provider(
                ProviderConfig(
                    provider=draft.provider,
                    base_url=str(draft.base_url),
                    model_name=draft.model_name,
                    api_key=key,
                    timeout=float(str(draft.parameters.get("timeout", 300 if draft.provider == "ollama" else 60))),
                    parameters={
                        "temperature": 0.2,
                        **{
                            k: v
                            for k, v in draft.parameters.items()
                            if isinstance(v, (int, float)) and not isinstance(v, bool)
                        },
                    },
                )
            )
            await provider.test_connection()
        except ProviderError as exc:
            error = exc.code
            message = str(exc)

        self._remember_connection_test(
            draft_id=body.draft_id,
            model_id=body.model_id,
            revision=tested_revision,
            draft=draft,
            secret_ref=tested_secret_ref,
            success=error is None,
        )

        return ConnectionResult(
            draft_id=body.draft_id,
            success=error is None,
            message=message,
            latency_ms=int((monotonic() - start) * 1000),
            error_code=error,
            rate_limit_remaining=None,
            rate_limit_reset_at=None,
        )

    @staticmethod
    def _validate_draft(draft: ModelDraft) -> None:
        if not draft.name.strip() or not draft.model_name.strip():
            raise APIError(422, "VALIDATION_ERROR", "模型名称不能为空")
        if (
            draft.base_url.username
            or draft.base_url.password
            or draft.base_url.query
            or draft.base_url.fragment
        ):
            raise APIError(422, "VALIDATION_ERROR", "模型地址不得包含凭证")
        # Parameters are persisted, so only explicitly supported non-secret keys are accepted.
        if any(
            key not in {"temperature", "top_p", "max_tokens", "num_ctx", "num_predict", "timeout"}
            for key in draft.parameters
        ):
            raise APIError(422, "VALIDATION_ERROR", "存在不支持的模型参数")
        for key, value in draft.parameters.items():
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
            ):
                raise APIError(422, "VALIDATION_ERROR", "模型参数必须是有限数值")
            if key == "temperature" and not 0 <= value <= 2:
                raise APIError(422, "VALIDATION_ERROR", "temperature 超出范围")
            if key == "top_p" and not 0 < value <= 1:
                raise APIError(422, "VALIDATION_ERROR", "top_p 超出范围")
            if key == "timeout" and not 0 < value <= 600:
                raise APIError(422, "VALIDATION_ERROR", "timeout 超出范围")
            if key in {"max_tokens", "num_ctx", "num_predict"} and (
                not isinstance(value, int) or value <= 0
            ):
                raise APIError(422, "VALIDATION_ERROR", "Token 参数必须是正整数")

    async def _cleanup_key(self, reference: UUID) -> None:
        try:
            await self._write_key(reference, None)
        except APIError:
            logger.warning("ai.credential_cleanup_failed", reference=str(reference))

    async def _write_key(self, reference: UUID, value: str | None) -> None:
        try:
            if value is None:
                await asyncio.to_thread(self.secrets.clear, reference)
            else:
                await asyncio.to_thread(self.secrets.set, reference, value)
        except Exception:
            raise APIError(500, "STORAGE_FAILURE", "模型凭证写入失败") from None

    @staticmethod
    async def _selection(session: AsyncSession) -> ModelSelection:
        default = await session.get(AppSettings, "default_chat_model_id")
        intro = await session.get(AppSettings, "introduction_model_id")
        return ModelSelection.model_validate(
            {
                "default_chat_model_id": json.loads(default.value_json) if default else None,
                "introduction_model_id": json.loads(intro.value_json) if intro else None,
                "revision": max(default.revision if default else 0, intro.revision if intro else 0),
            }
        )

    async def _save_selection(self, session: AsyncSession, body: ModelSelection) -> ModelSelection:
        current = await self._selection(session)
        if current.revision != body.revision:
            raise APIError(409, "REVISION_CONFLICT", "模型选择已变更")
        for model_id in (body.default_chat_model_id, body.introduction_model_id):
            if model_id is not None and not (await self._find(session, model_id)).enabled:
                raise APIError(409, "MODEL_NOT_CONFIGURED", "请选择启用的模型")
        revision = current.revision + 1
        for key, value in (
            ("default_chat_model_id", body.default_chat_model_id),
            ("introduction_model_id", body.introduction_model_id),
        ):
            row = await session.get(AppSettings, key)
            encoded = json.dumps(str(value) if value else None)
            if row is None:
                session.add(
                    AppSettings(
                        key=key,
                        value_json=encoded,
                        revision=revision,
                        updated_at=int(time() * 1000),
                    )
                )
            else:
                row.value_json = encoded
                row.revision = revision
                row.updated_at = int(time() * 1000)
        return body.model_copy(update={"revision": revision})

    @_managed
    async def update_selection(self, body: ModelSelection) -> ModelSelection:
        async with self.database.transaction(immediate=True) as session:
            return await self._save_selection(session, body)

    @_managed
    async def create_model(self, draft: ModelDraft) -> ModelConfig:
        return await _finish_mutation(self._create_model(draft))

    async def _create_model(self, draft: ModelDraft) -> ModelConfig:
        self._validate_draft(draft)
        model_id = uuid4()
        reference = uuid4() if draft.key_action == "replace" else None
        if reference and (draft.api_key is None or not draft.api_key.get_secret_value()):
            raise APIError(422, "VALIDATION_ERROR", "请输入模型密钥")
        try:
            async with self.database.transaction(immediate=True) as session:
                if reference and draft.api_key:
                    await self._write_key(reference, draft.api_key.get_secret_value())
                now = int(time() * 1000)

                tested = self._matching_connection_test(
                    draft,
                )

                row = AiModelConfigs(
                    id=str(model_id),
                    name=draft.name,
                    provider=draft.provider,
                    base_url=str(draft.base_url),
                    model_name=draft.model_name,
                    secret_ref=str(reference) if reference else None,
                    enabled=int(draft.enabled),
                    parameters_json=json.dumps(draft.parameters),
                    revision=0,
                    connection_status=(
                        tested.status
                        if tested is not None
                        else "untested"
                    ),
                    tested_at=(
                        tested.tested_at
                        if tested is not None
                        else None
                    ),
                    created_at=now,
                    updated_at=now,
                )
                session.add(row)
                await session.flush()
                selection = await self._selection(session)
                if draft.enabled and selection.default_chat_model_id is None:
                    await self._save_selection(
                        session, selection.model_copy(update={"default_chat_model_id": model_id})
                    )
                result = await self._view(session, row)
            return result
        except BaseException:
            if reference:
                await self._cleanup_key(reference)
            raise

    @_managed
    async def update_model(self, model_id: UUID, body: ModelUpdate) -> ModelConfig:
        return await _finish_mutation(self._update_model(model_id, body))

    async def _update_model(self, model_id: UUID, body: ModelUpdate) -> ModelConfig:
        draft = body.draft
        self._validate_draft(draft)
        new_ref = uuid4() if draft.key_action == "replace" else None
        old_ref = None
        try:
            async with self.database.transaction(immediate=True) as session:
                row = await self._find(session, model_id)
                if row.revision != body.revision:
                    raise APIError(409, "REVISION_CONFLICT", "模型配置已变更")
                if await self.in_use(session, row.id):
                    raise APIError(409, "MODEL_IN_USE", "模型正在使用")
                selection = await self._selection(session)
                if not draft.enabled and model_id in (
                    selection.default_chat_model_id,
                    selection.introduction_model_id,
                ):
                    raise APIError(409, "CONFIRMATION_REQUIRED", "请先调整模型选择")
                if (
                    draft.key_action == "keep"
                    and row.secret_ref
                    and (
                        row.provider != draft.provider
                        or row.base_url.rstrip("/") != str(draft.base_url).rstrip("/")
                    )
                ):
                    raise APIError(422, "VALIDATION_ERROR", "修改服务地址或类型时须重新指定密钥")
                tested = self._matching_connection_test(
                    draft,
                    model_id=model_id,
                    revision=row.revision,
                    secret_ref=row.secret_ref,
                )
                if new_ref:
                    if draft.api_key is None or not draft.api_key.get_secret_value():
                        raise APIError(422, "VALIDATION_ERROR", "请输入模型密钥")
                    await self._write_key(new_ref, draft.api_key.get_secret_value())
                if draft.key_action != "keep":
                    old_ref = row.secret_ref
                    row.secret_ref = str(new_ref) if new_ref else None
                connection_changed = (
                    draft.key_action != "keep"
                    or row.provider != draft.provider
                    or row.base_url.rstrip("/") != str(draft.base_url).rstrip("/")
                    or row.model_name != draft.model_name
                    or json.loads(row.parameters_json) != draft.parameters
                )
                row.name = draft.name
                row.provider = draft.provider
                row.base_url = str(draft.base_url)
                row.model_name = draft.model_name
                row.enabled = int(draft.enabled)
                row.parameters_json = json.dumps(draft.parameters)
                row.revision += 1
                if tested is not None:
                    row.connection_status = tested.status
                    row.tested_at = tested.tested_at

                elif connection_changed:
                    row.connection_status = "untested"
                    row.tested_at = None
                row.updated_at = int(time() * 1000)
                await session.flush()
                if draft.enabled and selection.default_chat_model_id is None:
                    await self._save_selection(
                        session, selection.model_copy(update={"default_chat_model_id": model_id})
                    )
                result = await self._view(session, row)
        except BaseException:
            if new_ref:
                await self._cleanup_key(new_ref)
            raise
        if old_ref:
            await self._cleanup_key(UUID(old_ref))
        return result

    @_managed
    async def delete_model(self, model_id: UUID, body: ModelDelete) -> Deleted:
        return await _finish_mutation(self._delete_model(model_id, body))

    async def _delete_model(self, model_id: UUID, body: ModelDelete) -> Deleted:
        async with self.database.transaction(immediate=True) as session:
            row = await self._find(session, model_id)
            if row.revision != body.revision:
                raise APIError(409, "REVISION_CONFLICT", "模型配置已变更")
            if await self.in_use(session, row.id):
                raise APIError(409, "MODEL_IN_USE", "模型正在使用")
            selection = await self._selection(session)
            changes = {}
            if selection.default_chat_model_id == model_id:
                other = await session.scalar(
                    select(AiModelConfigs.id)
                    .where(AiModelConfigs.id != row.id, AiModelConfigs.enabled == 1)
                    .limit(1)
                )
                if other and body.replacement_default_id is None:
                    raise APIError(409, "CONFIRMATION_REQUIRED", "请选择替代默认模型")
                changes["default_chat_model_id"] = body.replacement_default_id
            if selection.introduction_model_id == model_id:
                changes["introduction_model_id"] = body.replacement_introduction_id
            if model_id in changes.values():
                raise APIError(422, "VALIDATION_ERROR", "替代模型不能是待删除模型")
            if changes:
                await self._save_selection(session, selection.model_copy(update=changes))
            reference = row.secret_ref
            await session.delete(row)
        if reference:
            await self._cleanup_key(UUID(reference))
        return Deleted(id=model_id, deleted=True)
