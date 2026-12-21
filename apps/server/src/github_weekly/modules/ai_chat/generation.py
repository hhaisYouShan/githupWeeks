"""单进程问答。问题先提交，模型在事务外运行，浏览器断开不影响生成。"""

import asyncio
import json
from time import monotonic
from uuid import UUID

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from github_weekly.api.errors import APIError
from github_weekly.api.schemas import Deleted, Generation
from github_weekly.infrastructure.database.connection import Database
from github_weekly.infrastructure.database.models import (
    AiModelConfigs,
    ChatContextSources,
    ChatGenerations,
    ChatMessages,
    TaskAttempts,
    Tasks,
)
from github_weekly.modules.settings.model_service import ModelService
from github_weekly.modules.settings.providers import ChatMessage, ProviderError
from github_weekly.modules.task import queue
from github_weekly.shared.time import new_id, utc_ms

from .context import build_context
from .session_service import SessionService, sources_for

ACTIVE = ("queued", "running")


async def view(db: AsyncSession, row: ChatGenerations) -> Generation:
    return Generation.model_validate(
        {
            **{
                key: getattr(row, key)
                for key in Generation.model_fields
                if key not in ("sources", "limited_context")
            },
            "limited_context": json.loads(row.model_snapshot_json).get("limited_context", False),
            "sources": await sources_for(db, row.id),
        }
    )


async def record(
    db: AsyncSession, row: ChatGenerations, status: str, code: str | None = None
) -> None:
    """调用方持有写锁并检查在途状态，成功前不动原有效回答。"""
    now = utc_ms()
    answer = await db.get(ChatMessages, row.assistant_message_id)
    assert answer is not None
    row.status, row.error_code = status, code
    if row.generation_type == "initial" or status == "succeeded":
        answer.content, answer.active_generation_id = row.partial_content, row.id
        answer.status = "streaming" if status == "running" else status
        answer.updated_at = now
    if status == "running":
        return
    row.finished_at = now
    task = await db.get(Tasks, row.task_id)
    assert task is not None
    attempt = await db.scalar(
        select(TaskAttempts).where(
            TaskAttempts.task_id == row.task_id, TaskAttempts.status == "running"
        )
    )
    message = {
        "succeeded": "回答已保存",
        "failed": "回答生成失败",
        "stopped": "已停止生成",
        "interrupted": "服务退出，回答中断",
    }[status]
    queue.finish(
        db,
        task,
        now,
        "cancelled" if status == "stopped" or task.status == "queued" else status,
        message,
        attempt,
        code,
        max(0, now - (row.started_at or now)),
    )


async def recover(db: AsyncSession) -> None:
    for row in await db.scalars(select(ChatGenerations).where(ChatGenerations.status.in_(ACTIVE))):
        await record(db, row, "interrupted", "INTERRUPTED")


class ChatService:
    def __init__(self, database: Database, models: ModelService):
        self.database = database
        self.models = models
        self.jobs: dict[str, asyncio.Task[None]] = {}
        self._admission = asyncio.Lock()
        self._accepting = True

    async def begin(
        self, session_id: UUID, key: UUID, *, question: str = "", target: UUID | None = None
    ) -> Generation:
        async with self._admission:
            if not self._accepting:
                raise APIError(503, "MAINTENANCE_MODE", "AI 服务正在停止")
            return await self._begin(session_id, key, question=question, target=target)

    async def _begin(
        self, session_id: UUID, key: UUID, *, question: str = "", target: UUID | None = None
    ) -> Generation:
        kind = "regenerate" if target else "initial"
        if not target and not question.strip():
            raise APIError(422, "VALIDATION_ERROR", "请输入问题")
        async with self.database.transaction(immediate=True) as db:
            session = await SessionService.find(db, session_id)
            previous = await db.scalar(
                select(Tasks.id).where(Tasks.idempotency_key == f"chat:{key}")
            )
            if previous:
                old = await db.scalar(
                    select(ChatGenerations).where(ChatGenerations.task_id == previous)
                )
                if old and old.session_id == session.id and old.generation_type == kind:
                    saved = await db.get(ChatMessages, old.user_message_id)
                    if (target and old.assistant_message_id == str(target)) or (
                        not target and saved and saved.content == question
                    ):
                        return await view(db, old)
                raise APIError(409, "IDEMPOTENCY_CONFLICT", "请求标识已用于其他问题")
            if await db.scalar(
                select(ChatGenerations.id).where(ChatGenerations.status.in_(ACTIVE)).limit(1)
            ):
                raise APIError(409, "GENERATION_RUNNING", "已有回答正在生成，请稍后再试")
            model = (
                await db.get(AiModelConfigs, session.selected_model_id)
                if session.selected_model_id
                else None
            )
            if not model or not model.enabled:
                raise APIError(409, "MODEL_NOT_CONFIGURED", "请选择可用模型")
            last = await db.scalar(
                select(ChatMessages)
                .where(ChatMessages.session_id == session.id)
                .order_by(ChatMessages.sequence_no.desc())
                .limit(1)
            )
            now = utc_ms()
            if target:
                if not last or last.role != "assistant" or last.id != str(target):
                    raise APIError(409, "NOT_LAST_ANSWER", "只能重新生成最后一轮回答")
                answer = last
                user = await db.get(ChatMessages, answer.reply_to_message_id)
                assert user is not None and user.session_id == session.id
            else:
                seq = last.sequence_no + 1 if last else 1
                user = ChatMessages(
                    id=str(new_id()),
                    session_id=session.id,
                    sequence_no=seq,
                    role="user",
                    content=question,
                    status="succeeded",
                    created_at=now,
                    updated_at=now,
                )
                answer = ChatMessages(
                    id=str(new_id()),
                    session_id=session.id,
                    sequence_no=seq + 1,
                    role="assistant",
                    content="",
                    status="pending",
                    reply_to_message_id=user.id,
                    created_at=now,
                    updated_at=now,
                )
                if not last:
                    session.title = " ".join(question.split())[:40]
                db.add(user)
                await db.flush()
                db.add(answer)
            messages, sources, truncated, limited = await build_context(
                db, session, model, user.content, user.sequence_no
            )
            session.last_message_at = session.updated_at = now
            session.selected_model_name = model.name
            task = Tasks(
                id=str(new_id()),
                task_type="chat_generate",
                status="running",
                priority=30,
                trigger_type="manual",
                repository_id=session.repository_id,
                idempotency_key=f"chat:{key}",
                payload_json="{}",
                available_at=now,
                started_at=now,
                created_at=now,
                updated_at=now,
            )
            db.add(task)
            await db.flush()
            attempt = TaskAttempts(
                id=str(new_id()),
                task_id=task.id,
                attempt_no=1,
                status="running",
                budget_kind="none",
                started_at=now,
            )
            row = ChatGenerations(
                id=str(new_id()),
                task_id=task.id,
                session_id=session.id,
                user_message_id=user.id,
                assistant_message_id=answer.id,
                generation_type=kind,
                status="running",
                provider=model.provider,
                model_name=model.model_name,
                model_config_id=model.id,
                model_snapshot_json=json.dumps(
                    {
                        "name": model.name,
                        "parameters": json.loads(model.parameters_json),
                        "limited_context": limited,
                    }
                ),
                partial_content="",
                context_truncated=int(truncated),
                started_at=now,
            )
            db.add_all([attempt, row])
            await db.flush()
            queue.event(db, task, now, "started", "开始回答项目问题", attempt.id)
            for source in sources:
                db.add(
                    ChatContextSources(
                        id=str(new_id()),
                        generation_id=row.id,
                        created_at=now,
                        **source.model_dump(),
                    )
                )
            if not target:
                answer.active_generation_id = row.id
            result = await view(db, row)

        job = asyncio.create_task(self._run(row.id, model, messages))
        self.jobs[row.id] = job
        job.add_done_callback(lambda _: self.jobs.pop(row.id, None))
        return result

    async def _run(self, gid: str, model: AiModelConfigs, messages: list[ChatMessage]) -> None:
        content = ""
        saved_at = 0.0
        code = None
        try:
            provider = await self.models.provider_for(model, chat=True)
            stream = provider.stream(messages)
            try:
                async for piece in stream:
                    content += piece
                    if monotonic() - saved_at >= 0.08:
                        if not await self._save(gid, content, "running"):
                            return
                        saved_at = monotonic()
            finally:
                close = getattr(stream, "aclose", None)
                if close is not None:
                    await close()
            if not content.strip():
                code = "INCOMPLETE_RESPONSE"
        except (ProviderError, APIError) as exc:
            code = exc.code
        except Exception:
            code = "UPSTREAM_UNAVAILABLE"
        try:
            await self._save(gid, content, "failed" if code else "succeeded", code)
        except Exception:
            # 本次内容提交失败，只保留已经写入的片段。
            await self._save(gid, None, "failed", "SAVE_FAILED")

    async def _save(
        self, gid: str, content: str | None, status: str, code: str | None = None
    ) -> bool:
        async with self.database.transaction(immediate=True) as db:
            row = await db.get(ChatGenerations, gid)
            if not row or row.status not in ACTIVE:
                return False
            if content is not None:
                row.partial_content = content
            await record(db, row, status, code)
            return True

    async def get(self, generation_id: UUID, *, stop: bool = False) -> Generation:
        async with self._admission:
            if not self._accepting:
                raise APIError(503, "MAINTENANCE_MODE", "AI 服务正在停止")
            return await self._get(generation_id, stop=stop)

    async def _get(self, generation_id: UUID, *, stop: bool = False) -> Generation:
        gid = str(generation_id)
        async with self.database.transaction(immediate=stop) as db:
            row = await db.get(ChatGenerations, gid)
            if not row:
                raise APIError(404, "GENERATION_NOT_FOUND", "该回答不存在")
            if stop and row.status in ACTIVE:
                await record(db, row, "stopped")
            result = await view(db, row)
        if stop and gid in self.jobs:
            job = self.jobs[gid]
            job.cancel()
            await asyncio.gather(job, return_exceptions=True)
        return result

    async def delete(self, session_id: UUID) -> Deleted:
        async with self._admission:
            if not self._accepting:
                raise APIError(503, "MAINTENANCE_MODE", "AI 服务正在停止")
            return await self._delete(session_id)

    async def _delete(self, session_id: UUID) -> Deleted:
        async with self.database.transaction(immediate=True) as db:
            session = await SessionService.find(db, session_id)
            gid = await SessionService.active(db, session.id)
            if gid:
                row = await db.get(ChatGenerations, gid)
                assert row is not None
                await record(db, row, "stopped")
            # 消息与生成记录互相引用，先解开引用再按外键顺序删除。
            messages = ChatMessages.session_id == session.id
            generations = ChatGenerations.session_id == session.id
            await db.execute(update(ChatMessages).where(messages).values(active_generation_id=None))
            ids = select(ChatGenerations.id).where(generations)
            await db.execute(
                delete(ChatContextSources).where(ChatContextSources.generation_id.in_(ids))
            )
            await db.execute(delete(ChatGenerations).where(generations))
            await db.execute(delete(ChatMessages).where(messages, ChatMessages.role == "assistant"))
            await db.execute(delete(ChatMessages).where(messages))
            await db.delete(session)
        if gid and gid in self.jobs:
            job = self.jobs[gid]
            job.cancel()
            await asyncio.gather(job, return_exceptions=True)
        return Deleted(id=session_id, deleted=True)

    def close_admission(self) -> None:
        self._accepting = False

    async def drain(self, timeout: float = 30.0) -> None:
        """Close admission, wait for active jobs, then persist interrupted states."""
        self._accepting = False
        async with asyncio.timeout(timeout):
            async with self._admission:
                jobs = list(self.jobs.values())
            if jobs:
                await asyncio.wait(jobs)
            async with self.database.transaction(immediate=True) as db:
                await recover(db)

    async def shutdown(self) -> None:
        self._accepting = False
        async with self._admission:
            jobs = list(self.jobs.values())
        for job in jobs:
            job.cancel()
        await asyncio.gather(*jobs, return_exceptions=True)
        async with self.database.transaction(immediate=True) as db:
            await recover(db)
