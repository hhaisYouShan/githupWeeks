"""SSE 只读取已提交状态。重连从当前快照开始。"""

import asyncio
from collections.abc import AsyncIterator
from time import monotonic
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header, Request
from sqlalchemy import select
from starlette.responses import Response, StreamingResponse

from github_weekly.infrastructure.database.models import TaskEvents
from github_weekly.modules.ai_chat.generation import ACTIVE

from .chat import chat_service
from .errors import APIError
from .schemas import ErrorResponse, EventData, Generation
from .task import ready_database


def event(
    kind: str,
    epoch: UUID,
    *,
    generation: Generation | None = None,
    delta: str | None = None,
    task: TaskEvents | None = None,
    status: str | None = None,
) -> str:
    event_id = f"{epoch}:{kind}:{task.id if task else 0}"
    if generation:
        event_id = f"{generation.id}:{kind}:{len(generation.partial_content)}"
    data = EventData(
        event_id=event_id,
        data_epoch=epoch,
        generation_id=generation.id if generation else None,
        task_id=generation.task_id if generation else UUID(task.task_id) if task else None,
        status=generation.status if generation else task.event_type if task else status,
        delta=delta,
        partial_content=generation.partial_content if generation else None,
        error_code=generation.error_code if generation else None,
        message=task.message if task else None,
        generation=generation if kind in ("snapshot", "terminal") else None,
    )
    return f"id: {event_id}\nevent: {kind}\ndata: {data.model_dump_json()}\n\n"


def stream(events: AsyncIterator[str]) -> StreamingResponse:
    return StreamingResponse(
        events,
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


router = APIRouter(
    tags=["events"],
    responses={
        400: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        429: {"model": ErrorResponse},
        500: {"model": ErrorResponse},
        501: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
)


@router.get(
    "/events",
    operation_id="system_events",
    summary="全局状态事件",
    response_model=None,
    response_class=Response,
    responses={200: {"content": {"text/event-stream": {"schema": {"type": "string"}}}}},
)
async def system_events(
    request: Request, last_event_id: Annotated[str | None, Header()] = None
) -> Response:
    db = ready_database(request)
    runtime = request.app.state.runtime
    epoch = runtime.data_epoch

    async def changes() -> AsyncIterator[str]:
        async with db.transaction() as session:
            cursor = (
                await session.scalar(select(TaskEvents.id).order_by(TaskEvents.id.desc()).limit(1))
                or 0
            )
        yield event("snapshot", epoch, status="ready")
        sent = monotonic()
        while runtime.ready and runtime.data_epoch == epoch:
            await asyncio.sleep(1)
            if not runtime.ready or runtime.data_epoch != epoch:
                break
            async with db.transaction() as session:
                rows = await session.scalars(
                    select(TaskEvents)
                    .where(TaskEvents.id > cursor)
                    .order_by(TaskEvents.id)
                    .limit(100)
                )
            for row in rows:
                cursor = row.id
                yield event("status", epoch, task=row)
                sent = monotonic()
            if monotonic() - sent >= 15:
                yield event("heartbeat", epoch)
                sent = monotonic()
        yield event("reset", epoch, status="maintenance")

    return stream(changes())


@router.get(
    "/generations/{generation_id}/events",
    operation_id="generation_events",
    summary="生成流及断线恢复",
    response_model=None,
    response_class=Response,
    responses={200: {"content": {"text/event-stream": {"schema": {"type": "string"}}}}},
)
async def generation_events(
    request: Request, generation_id: UUID, last_event_id: Annotated[str | None, Header()] = None
) -> Response:
    service = chat_service(request)
    current = await service.get(generation_id)
    runtime = request.app.state.runtime
    epoch = runtime.data_epoch

    async def changes() -> AsyncIterator[str]:
        state = current
        yield event("snapshot", epoch, generation=state)
        sent = monotonic()
        while state.status in ACTIVE:
            if not runtime.ready or runtime.data_epoch != epoch:
                yield event("reset", epoch, status="maintenance")
                return
            await asyncio.sleep(0.1)
            if not runtime.ready or runtime.data_epoch != epoch:
                yield event("reset", epoch, status="maintenance")
                return
            previous = state.partial_content
            try:
                state = await service.get(generation_id)
            except APIError:
                yield event("reset", epoch, status="deleted")
                return
            if state.partial_content != previous:
                yield event(
                    "delta", epoch, generation=state, delta=state.partial_content[len(previous) :]
                )
                sent = monotonic()
            elif monotonic() - sent >= 15:
                yield event("heartbeat", epoch, generation=state)
                sent = monotonic()
        yield event("terminal", epoch, generation=state)

    return stream(changes())
