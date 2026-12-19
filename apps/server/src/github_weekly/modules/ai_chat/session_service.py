"""Chat session persistence using the existing schema."""

import json
from time import time
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from github_weekly.api.errors import APIError
from github_weekly.api.schemas import CursorPage, Message, Page, Session
from github_weekly.infrastructure.database.connection import Database
from github_weekly.infrastructure.database.models import (
    AiModelConfigs,
    AppSettings,
    ChatContextSources,
    ChatGenerations,
    ChatMessages,
    ChatSessions,
    Repositories,
)


class SessionService:
    def __init__(self, database: Database) -> None:
        self.database = database

    @staticmethod
    async def find(db: AsyncSession, session_id: UUID) -> ChatSessions:
        row = await db.get(ChatSessions, str(session_id))
        if row is None:
            raise APIError(404, "SESSION_NOT_FOUND", "会话不存在")
        return row

    @staticmethod
    async def active(db: AsyncSession, session_id: str) -> str | None:
        return await db.scalar(
            select(ChatGenerations.id)
            .where(
                ChatGenerations.session_id == session_id,
                ChatGenerations.status.in_(["queued", "running"]),
            )
            .limit(1)
        )

    async def view(self, db: AsyncSession, row: ChatSessions) -> Session:
        model = (
            await db.get(AiModelConfigs, row.selected_model_id) if row.selected_model_id else None
        )
        return Session.model_validate(
            {
                "id": row.id,
                "repository_id": row.repository_id,
                "title": row.title,
                "selected_model_id": row.selected_model_id,
                "selected_model_name": row.selected_model_name,
                "last_message_at": row.last_message_at,
                "created_at": row.created_at,
                "updated_at": row.updated_at,
                "active_generation_id": await self.active(db, row.id),
                "requires_model_selection": model is None or not model.enabled,
            }
        )

    async def create(self, repository_id: UUID, model_id: UUID | None) -> Session:
        async with self.database.transaction(immediate=True) as db:
            if await db.get(Repositories, str(repository_id)) is None:
                raise APIError(404, "REPOSITORY_NOT_FOUND", "项目不存在")
            if model_id is None:
                setting = await db.get(AppSettings, "default_chat_model_id")
                value = json.loads(setting.value_json) if setting else None
                model_id = UUID(value) if value else None
            model = await db.get(AiModelConfigs, str(model_id)) if model_id else None
            if model_id and (model is None or not model.enabled):
                raise APIError(409, "MODEL_NOT_CONFIGURED", "请选择可用模型")
            now = int(time() * 1000)
            row = ChatSessions(
                id=str(uuid4()),
                repository_id=str(repository_id),
                title="新会话",
                selected_model_id=model.id if model else None,
                selected_model_name=model.name if model else None,
                created_at=now,
                updated_at=now,
            )
            db.add(row)
            await db.flush()
            return await self.view(db, row)

    async def get(self, session_id: UUID) -> Session:
        async with self.database.transaction() as db:
            return await self.view(db, await self.find(db, session_id))

    async def list(self, repository_id: UUID, page: int) -> Page[Session]:
        async with self.database.transaction() as db:
            if await db.get(Repositories, str(repository_id)) is None:
                raise APIError(404, "REPOSITORY_NOT_FOUND", "项目不存在")
            condition = ChatSessions.repository_id == str(repository_id)
            total = (
                await db.scalar(select(func.count()).select_from(ChatSessions).where(condition))
                or 0
            )
            rows = (
                await db.scalars(
                    select(ChatSessions)
                    .where(condition)
                    .order_by(
                        ChatSessions.last_message_at.desc(),
                        ChatSessions.created_at.desc(),
                        ChatSessions.id,
                    )
                    .offset((page - 1) * 20)
                    .limit(20)
                )
            ).all()
            return Page[Session](
                items=[await self.view(db, row) for row in rows],
                total=total,
                page=page,
                page_size=20,
                total_pages=(total + 19) // 20,
            )

    async def select_model(self, session_id: UUID, model_id: UUID) -> Session:
        async with self.database.transaction(immediate=True) as db:
            row = await self.find(db, session_id)
            if await self.active(db, row.id):
                raise APIError(409, "GENERATION_RUNNING", "生成中不可切换模型")
            model = await db.get(AiModelConfigs, str(model_id))
            if model is None or not model.enabled:
                raise APIError(409, "MODEL_NOT_CONFIGURED", "请选择可用模型")
            row.selected_model_id = model.id
            row.selected_model_name = model.name
            row.updated_at = int(time() * 1000)
            return await self.view(db, row)

    async def messages(self, session_id: UUID, before: int | None) -> CursorPage[Message]:
        async with self.database.transaction() as db:
            await self.find(db, session_id)
            query = select(ChatMessages).where(ChatMessages.session_id == str(session_id))
            if before is not None:
                query = query.where(ChatMessages.sequence_no < before)
            rows = (
                await db.scalars(query.order_by(ChatMessages.sequence_no.desc()).limit(51))
            ).all()
            items = []
            for row in reversed(rows[:50]):
                generation = (
                    await db.get(ChatGenerations, row.active_generation_id)
                    if row.active_generation_id
                    else None
                )
                sources = (
                    (
                        await db.scalars(
                            select(ChatContextSources).where(
                                ChatContextSources.generation_id == generation.id
                            )
                        )
                    ).all()
                    if generation
                    else []
                )
                items.append(
                    Message.model_validate(
                        {
                            "id": row.id,
                            "session_id": row.session_id,
                            "sequence_no": row.sequence_no,
                            "role": row.role,
                            "content": row.content,
                            "status": row.status,
                            "reply_to_message_id": row.reply_to_message_id,
                            "active_generation_id": row.active_generation_id,
                            "created_at": row.created_at,
                            "updated_at": row.updated_at,
                            "model_name": generation.model_name if generation else None,
                            "sources": [
                                {
                                    "source_type": s.source_type,
                                    "source_identifier": s.source_identifier,
                                    "source_version": s.source_version,
                                    "content_hash": s.content_hash,
                                    "source_url": s.source_url,
                                    "included": bool(s.included),
                                    "truncated": bool(s.truncated),
                                }
                                for s in sources
                            ],
                        }
                    )
                )
            return CursorPage[Message](
                items=items,
                has_more=len(rows) > 50,
                next_cursor=items[0].sequence_no if len(rows) > 50 else None,
            )
