
"""常规设置查询及带 revision 控制的原子更新。"""

import json

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from github_weekly.api.errors import APIError
from github_weekly.api.schemas import GeneralSettings, GeneralUpdate
from github_weekly.infrastructure.database.connection import Database
from github_weekly.infrastructure.database.models import AppSettings
from github_weekly.shared.time import utc_ms

GENERAL_KEYS = (
    "theme",
    "sidebar_width",
    "ai_panel_width",
)


class GeneralSettingsService:
    """管理主题及面板宽度的持久化配置。"""

    def __init__(self, database: Database) -> None:
        self.database = database

    @staticmethod
    async def _load_rows(
        session: AsyncSession,
    ) -> dict[str, AppSettings]:
        """使用单次 SELECT 读取完整常规设置快照。"""
        result = await session.scalars(
            select(AppSettings).where(
                AppSettings.key.in_(GENERAL_KEYS)
            )
        )
        rows = {row.key: row for row in result.all()}

        if any(key not in rows for key in GENERAL_KEYS):
            raise APIError(
                500,
                "STORAGE_FAILURE",
                "常规配置记录缺失",
            )

        return rows

    @staticmethod
    def _to_settings(
        rows: dict[str, AppSettings],
    ) -> GeneralSettings:
        """将数据库记录转换为 API 契约。"""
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
        except (ValueError, TypeError):
            raise APIError(
                500,
                "STORAGE_FAILURE",
                "常规配置数据无效",
            ) from None

    async def get_general(self) -> GeneralSettings:
        """读取当前已保存的常规设置。"""
        async with self.database.transaction() as session:
            rows = await self._load_rows(session)
            return self._to_settings(rows)

    async def update_general(
        self,
        body: GeneralUpdate,
    ) -> GeneralSettings:
        """校验版本并在同一写事务中保存常规设置。"""
        async with self.database.transaction(
            immediate=True
        ) as session:
            rows = await self._load_rows(session)
            current = self._to_settings(rows)

            if body.revision != current.revision:
                raise APIError(
                    409,
                    "REVISION_CONFLICT",
                    "常规配置已变更，请重新加载后保存",
                )

            # 省略宽度字段时保留当前值。
            # 显式传入 null 时清除自定义宽度。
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

            values: dict[str, str | int | None] = {
                "theme": body.theme,
                "sidebar_width": sidebar_width,
                "ai_panel_width": ai_panel_width,
            }

            revision = current.revision + 1
            now = utc_ms()

            for key, value in values.items():
                row = rows[key]
                row.value_json = json.dumps(value)
                row.revision = revision
                row.updated_at = now

            # 在事务内部完成 DTO 构建。
            # 事务退出并提交成功后，调用方才能获得结果。
            return self._to_settings(rows)
