
"""常规设置、GitHub 凭证及只读采集规则。"""

import asyncio
import json
from time import monotonic
from uuid import UUID, uuid4

import httpx
import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from github_weekly.api.errors import APIError
from github_weekly.api.schemas import (
    CollectionSettings,
    ConnectionResult,
    GeneralSettings,
    GeneralUpdate,
    GithubSettings,
    GithubTest,
    GithubUpdate,
)
from github_weekly.infrastructure.database.connection import Database
from github_weekly.infrastructure.database.models import AppSettings
from github_weekly.infrastructure.security.secrets import SecretStore
from github_weekly.modules.scheduler import policy
from github_weekly.shared.time import utc_ms

logger = structlog.get_logger(__name__)

GENERAL_KEYS = ("theme", "sidebar_width", "ai_panel_width")
GITHUB_SETTINGS_KEY = "github_settings"
GITHUB_RATE_LIMIT_URL = "https://api.github.com/rate_limit"
GITHUB_TIMEOUT_SECONDS = 30
TOKEN_MASK = "********"


class SettingsService:
    """统一处理系统设置的读取、更新及凭证管理。"""

    def __init__(
        self,
        database: Database,
        secrets: SecretStore,
    ) -> None:
        self.database = database
        self.secrets = secrets

    @staticmethod
    async def _require_setting(
        session: AsyncSession,
        key: str,
    ) -> AppSettings:
        row = await session.get(AppSettings, key)
        if row is None:
            raise APIError(
                500,
                "STORAGE_FAILURE",
                "系统配置记录缺失",
            )
        return row

    @staticmethod
    def _check_revision(
        current: int,
        expected: int,
    ) -> None:
        if expected < 0:
            raise APIError(
                422,
                "VALIDATION_ERROR",
                "配置版本无效",
            )
        if current != expected:
            raise APIError(
                409,
                "REVISION_CONFLICT",
                "配置已变更，请重新加载后保存",
            )

    @staticmethod
    def _validate_width(value: int | None) -> None:
        if value is not None and value <= 0:
            raise APIError(
                422,
                "VALIDATION_ERROR",
                "面板宽度必须为正整数或空值",
            )

    @staticmethod
    def _validate_token(value: str) -> str:
        token = value.strip()

        if not token:
            raise APIError(
                422,
                "VALIDATION_ERROR",
                "请输入 GitHub Token",
            )

        if any(
            char.isspace()
            or ord(char) < 33
            or ord(char) > 126
            for char in token
        ):
            raise APIError(
                422,
                "VALIDATION_ERROR",
                "GitHub Token 格式无效",
            )

        return token

    # ---------------------------------------------------------
    # 常规设置
    # ---------------------------------------------------------

    async def _general_rows(
        self,
        session: AsyncSession,
    ) -> dict[str, AppSettings]:
        return {
            key: await self._require_setting(session, key)
            for key in GENERAL_KEYS
        }

    @staticmethod
    def _general_view(
        rows: dict[str, AppSettings],
    ) -> GeneralSettings:
        try:
            return GeneralSettings.model_validate(
                {
                    "theme": json.loads(
                        rows["theme"].value_json
                    ),
                    "sidebar_width": json.loads(
                        rows["sidebar_width"].value_json
                    ),
                    "ai_panel_width": json.loads(
                        rows["ai_panel_width"].value_json
                    ),
                    "revision": max(
                        row.revision for row in rows.values()
                    ),
                }
            )
        except ValueError:
            raise APIError(
                500,
                "STORAGE_FAILURE",
                "常规配置数据无效",
            ) from None

    async def get_general(self) -> GeneralSettings:
        async with self.database.transaction() as session:
            rows = await self._general_rows(session)
            return self._general_view(rows)

    async def update_general(
        self,
        body: GeneralUpdate,
    ) -> GeneralSettings:
        self._validate_width(body.sidebar_width)
        self._validate_width(body.ai_panel_width)

        async with self.database.transaction(
            immediate=True
        ) as session:
            rows = await self._general_rows(session)
            current = self._general_view(rows)

            self._check_revision(
                current.revision,
                body.revision,
            )

            # 未提供的可选字段保持原值；
            # 显式传入 null 则恢复默认宽度。
            sidebar_width = (
                body.sidebar_width
                if "sidebar_width" in body.model_fields_set
                else current.sidebar_width
            )
            ai_panel_width = (
                body.ai_panel_width
                if "ai_panel_width" in body.model_fields_set
                else current.ai_panel_width
            )

            revision = current.revision + 1
            now = utc_ms()

            values = {
                "theme": body.theme,
                "sidebar_width": sidebar_width,
                "ai_panel_width": ai_panel_width,
            }

            for key, value in values.items():
                row = rows[key]
                row.value_json = json.dumps(value)
                row.revision = revision
                row.updated_at = now

            return self._general_view(rows)

    # ---------------------------------------------------------
    # GitHub 凭证
    # ---------------------------------------------------------

    @staticmethod
    def _github_reference(
        row: AppSettings,
    ) -> UUID | None:
        try:
            value = json.loads(row.value_json)

            if not isinstance(value, dict):
                raise ValueError("Invalid settings")

            reference = value.get("secret_ref")

            if reference is None:
                return None

            if not isinstance(reference, str):
                raise ValueError("Invalid reference")

            return UUID(reference)

        except (ValueError, TypeError):
            raise APIError(
                500,
                "STORAGE_FAILURE",
                "GitHub 凭证配置无效",
            ) from None

    async def _read_secret(
        self,
        reference: UUID | None,
    ) -> str | None:
        if reference is None:
            return None

        try:
            return await asyncio.to_thread(
                self.secrets.get,
                reference,
            )
        except Exception:
            raise APIError(
                500,
                "STORAGE_FAILURE",
                "GitHub 凭证读取失败",
            ) from None

    async def _write_secret(
        self,
        reference: UUID,
        token: str,
    ) -> None:
        try:
            await asyncio.to_thread(
                self.secrets.set,
                reference,
                token,
            )
        except Exception:
            raise APIError(
                500,
                "STORAGE_FAILURE",
                "GitHub 凭证保存失败",
            ) from None

    async def _delete_secret(self, reference: UUID) -> None:
        """显式清除必须确认凭证已移除，不能把存储错误当作成功。"""
        try:
            await asyncio.to_thread(self.secrets.clear, reference)
            if await self._read_secret(reference) is not None:
                raise ValueError("凭证仍存在")
        except Exception:
            raise APIError(500, "STORAGE_FAILURE", "GitHub 凭证清除失败") from None

    async def _cleanup_secret(self, reference: UUID) -> None:
        """清理已失效的引用，不改变已提交的操作结果。"""
        try:
            await self._delete_secret(reference)
        except APIError:
            logger.warning(
                "github.credential_cleanup_failed",
                module="settings",
                message="清理已失效的 GitHub 凭证失败",
                error_code="STORAGE_FAILURE",
            )

    async def _github_view(
        self,
        row: AppSettings,
    ) -> GithubSettings:
        reference = self._github_reference(row)
        token = await self._read_secret(reference)

        return GithubSettings(
            token_configured=bool(token),
            token_mask=TOKEN_MASK if token else None,
            revision=row.revision,
        )

    async def get_github(self) -> GithubSettings:
        async with self.database.transaction() as session:
            row = await self._require_setting(
                session,
                GITHUB_SETTINGS_KEY,
            )
            return await self._github_view(row)

    async def get_saved_github_token(self) -> str | None:
        """仅供服务端 GitHub REST 请求读取当前有效凭证。

        不得通过 API 响应、日志或任务 payload 暴露。
        每次新请求读取一次，在途请求保留原凭证。
        """
        async with self.database.transaction() as session:
            row = await self._require_setting(
                session,
                GITHUB_SETTINGS_KEY,
            )
            return await self._read_secret(
                self._github_reference(row)
            )

    async def update_github(
        self,
        body: GithubUpdate,
    ) -> GithubSettings:
        """按配置版本更新凭证，SQLite 只保存系统凭证库的引用。"""
        token: str | None = None

        if body.token_action == "replace":
            if body.token is None:
                raise APIError(
                    422,
                    "VALIDATION_ERROR",
                    "请输入 GitHub Token",
                )

            token = self._validate_token(
                body.token.get_secret_value()
            )

        elif body.token is not None:
            raise APIError(
                422,
                "VALIDATION_ERROR",
                "当前凭证操作不接受新 Token",
            )

        new_reference: UUID | None = None
        old_reference: UUID | None = None
        cleared_token: str | None = None

        try:
            async with self.database.transaction(
                immediate=True
            ) as session:
                row = await self._require_setting(
                    session,
                    GITHUB_SETTINGS_KEY,
                )

                self._check_revision(
                    row.revision,
                    body.revision,
                )

                old_reference = self._github_reference(row)

                if body.token_action == "keep":
                    return await self._github_view(row)

                if token is not None:
                    new_reference = uuid4()

                    # 先写入新凭证，再切换数据库引用。
                    # 不直接覆盖旧 Keyring 记录。
                    await self._write_secret(
                        new_reference,
                        token,
                    )

                    # 写入后验证可读取，避免提交无效引用。
                    saved = await self._read_secret(
                        new_reference
                    )

                    if saved != token:
                        raise APIError(
                            500,
                            "STORAGE_FAILURE",
                            "GitHub 凭证保存校验失败",
                        )

                row.value_json = json.dumps(
                    {
                        "secret_ref": (
                            str(new_reference)
                            if new_reference is not None
                            else None
                        )
                    }
                )
                row.revision += 1
                row.updated_at = utc_ms()

                # P07-02-E05 要求清除失败保留旧配置。先检查数据库写入，
                # 再删除旧凭证，提交失败时仅使用内存中的旧值补偿。
                if body.token_action == "clear" and old_reference is not None:
                    await session.flush()
                    cleared_token = await self._read_secret(old_reference)
                    if cleared_token is not None:
                        await self._delete_secret(old_reference)

                result = GithubSettings(
                    token_configured=new_reference is not None,
                    token_mask=(
                        TOKEN_MASK
                        if new_reference is not None
                        else None
                    ),
                    revision=row.revision,
                )

        except BaseException:
            if new_reference is not None:
                await self._cleanup_secret(new_reference)
            if cleared_token is not None and old_reference is not None:
                if await self._read_secret(old_reference) is None:
                    await self._write_secret(old_reference, cleared_token)
            raise

        if body.token_action == "replace" and old_reference is not None:
            await self._cleanup_secret(old_reference)

        logger.info(
            "github.settings_updated",
            module="settings",
            message="GitHub 凭证配置已更新",
            revision=result.revision,
            token_configured=result.token_configured,
        )
        return result

    # ---------------------------------------------------------
    # GitHub 草稿连接测试
    # ---------------------------------------------------------

    @staticmethod
    def _header_integer(
        headers: httpx.Headers,
        name: str,
    ) -> int | None:
        value = headers.get(name)

        if (
            value is None
            or not value.isascii()
            or not value.isdecimal()
            or len(value) > 12
        ):
            return None

        return int(value)

    async def test_github(
        self,
        body: GithubTest,
    ) -> ConnectionResult:
        """DEC-89 只测试本次选定的凭证，匿名测试不回退到已保存的 Token。"""
        if body.use_saved_token and body.token is not None:
            raise APIError(
                422,
                "VALIDATION_ERROR",
                "不能同时使用已保存凭证和草稿凭证",
            )

        token: str | None = None

        if body.use_saved_token:
            token = await self.get_saved_github_token()

            if not token:
                raise APIError(
                    409,
                    "CREDENTIAL_REQUIRED",
                    "尚未配置有效的 GitHub Token",
                )

        elif body.token is not None:
            draft = body.token.get_secret_value()

            if draft.strip():
                token = self._validate_token(draft)

        headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": "GitHub-Weekly",
        }

        if token:
            headers["Authorization"] = f"Bearer {token}"

        start = monotonic()
        remaining: int | None = None
        reset_at: int | None = None
        error_code: str | None = None
        message = "GitHub 连接成功"

        try:
            async with asyncio.timeout(
                GITHUB_TIMEOUT_SECONDS
            ):
                async with httpx.AsyncClient(
                    timeout=GITHUB_TIMEOUT_SECONDS,
                    follow_redirects=False,
                    trust_env=False,
                ) as client:
                    response = await client.get(
                        GITHUB_RATE_LIMIT_URL,
                        headers=headers,
                    )

            remaining = self._header_integer(
                response.headers,
                "X-RateLimit-Remaining",
            )

            reset = self._header_integer(
                response.headers,
                "X-RateLimit-Reset",
            )

            if reset is not None:
                reset_at = reset * 1000

            status = response.status_code

            if status == 401:
                error_code = "UPSTREAM_FORBIDDEN"
                message = "GitHub Token 无效或已失效"

            elif status == 429 or (
                status == 403
                and (
                    remaining == 0
                    or response.headers.get("Retry-After")
                    is not None
                )
            ):
                error_code = "RATE_LIMITED"
                message = "GitHub 请求受到限流"

            elif status == 403:
                error_code = "UPSTREAM_FORBIDDEN"
                message = "GitHub 拒绝访问，请检查凭证权限"

            elif status != 200:
                error_code = "UPSTREAM_HTTP_ERROR"
                message = "GitHub 返回非成功状态"

            else:
                try:
                    payload = response.json()
                    core = payload["resources"]["core"]

                    core_remaining = core["remaining"]
                    core_reset = core["reset"]

                    if (
                        type(core_remaining) is not int
                        or type(core_reset) is not int
                        or core_remaining < 0
                        or core_reset < 0
                    ):
                        raise ValueError("Invalid rate limit")

                    if remaining is None:
                        remaining = core_remaining

                    if reset_at is None:
                        reset_at = core_reset * 1000

                except (
                    ValueError,
                    TypeError,
                    KeyError,
                    IndexError,
                ):
                    error_code = "UPSTREAM_HTTP_ERROR"
                    message = "GitHub 限流响应格式无效"

        except (TimeoutError, httpx.TimeoutException):
            error_code = "UPSTREAM_TIMEOUT"
            message = "GitHub 连接超时"

        except httpx.RequestError:
            error_code = "UPSTREAM_UNAVAILABLE"
            message = "GitHub 网络连接失败"

        duration_ms = round((monotonic() - start) * 1000)
        log = logger.info if error_code is None else logger.warning
        log(
            "github.connection_tested",
            module="settings",
            message=message,
            duration_ms=duration_ms,
            error_code=error_code,
        )
        return ConnectionResult(
            draft_id=body.draft_id,
            success=error_code is None,
            message=message,
            latency_ms=duration_ms,
            error_code=error_code,
            rate_limit_remaining=remaining,
            rate_limit_reset_at=reset_at,
        )

    # ---------------------------------------------------------
    # 只读采集规则
    # ---------------------------------------------------------

    @staticmethod
    def get_collection_settings(
        now: int,
    ) -> CollectionSettings:
        return CollectionSettings(
            timezone="Asia/Shanghai",
            scheduled_weekday="Monday",
            scheduled_time="09:00",
            deadline_weekday="Saturday",
            effective_deadline_weekday=policy.deadline_weekday(),
            deadline_time="00:00",
            retry_minutes=list(policy.RETRY_MINUTES),
            next_scheduled_at=policy.next_scheduled_at(now),
        )
