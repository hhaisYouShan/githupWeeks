"""项目问答与历史会话。"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Request

from github_weekly.modules.ai_chat.generation import ChatService
from github_weekly.modules.ai_chat.session_service import SessionService

from .schemas import (
    CursorPage,
    Deleted,
    Envelope,
    ErrorResponse,
    Generation,
    Message,
    OperationRequest,
    Page,
    SendMessage,
    Session,
    SessionCreate,
    SessionModel,
)
from .task import ready_database

router = APIRouter(
    tags=["chat"],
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
PageNumber = Annotated[int, Query(ge=1)]


def chat_service(request: Request) -> ChatService:
    ready_database(request)
    return request.app.state.chat


@router.get(
    "/repositories/{repository_id}/sessions",
    operation_id="list_sessions",
    summary="项目会话历史",
    response_model=Envelope[Page[Session]],
)
async def list_sessions(
    request: Request, repository_id: UUID, page: PageNumber = 1
) -> Envelope[Page[Session]]:
    """项目会话历史。"""
    service = SessionService(ready_database(request))
    return Envelope(
        data=await service.list(repository_id, page),
        data_epoch=request.app.state.runtime.data_epoch,
    )


@router.post(
    "/repositories/{repository_id}/sessions",
    operation_id="create_session",
    summary="新建会话",
    response_model=Envelope[Session],
    status_code=201,
)
async def create_session(
    request: Request, repository_id: UUID, body: SessionCreate
) -> Envelope[Session]:
    """新建会话。"""
    service = SessionService(ready_database(request))
    return Envelope(
        data=await service.create(repository_id, body.model_id),
        data_epoch=request.app.state.runtime.data_epoch,
    )


@router.get(
    "/sessions/{session_id}",
    operation_id="get_session",
    summary="会话状态",
    response_model=Envelope[Session],
)
async def get_session(request: Request, session_id: UUID) -> Envelope[Session]:
    """会话状态。"""
    service = SessionService(ready_database(request))
    return Envelope(
        data=await service.get(session_id), data_epoch=request.app.state.runtime.data_epoch
    )


@router.put(
    "/sessions/{session_id}/model",
    operation_id="select_session_model",
    summary="切换后续请求模型",
    response_model=Envelope[Session],
)
async def select_session_model(
    request: Request, session_id: UUID, body: SessionModel
) -> Envelope[Session]:
    """切换后续请求模型。"""
    service = SessionService(ready_database(request))
    return Envelope(
        data=await service.select_model(session_id, body.model_id),
        data_epoch=request.app.state.runtime.data_epoch,
    )


@router.delete(
    "/sessions/{session_id}",
    operation_id="delete_session",
    summary="安全停止后删除会话",
    response_model=Envelope[Deleted],
)
async def delete_session(request: Request, session_id: UUID) -> Envelope[Deleted]:
    """安全停止后删除会话。"""
    return Envelope(
        data=await chat_service(request).delete(session_id),
        data_epoch=request.app.state.runtime.data_epoch,
    )


@router.get(
    "/sessions/{session_id}/messages",
    operation_id="list_messages",
    summary="最近50条，向上加载",
    response_model=Envelope[CursorPage[Message]],
)
async def list_messages(
    request: Request, session_id: UUID, before_sequence: int | None = None
) -> Envelope[CursorPage[Message]]:
    """最近50条，向上加载。"""
    service = SessionService(ready_database(request))
    return Envelope(
        data=await service.messages(session_id, before_sequence),
        data_epoch=request.app.state.runtime.data_epoch,
    )


@router.post(
    "/sessions/{session_id}/messages",
    operation_id="send_message",
    summary="持久化问题后创建生成任务",
    response_model=Envelope[Generation],
    status_code=202,
)
async def send_message(
    request: Request, session_id: UUID, body: SendMessage
) -> Envelope[Generation]:
    """持久化问题后创建生成任务。"""
    return Envelope(
        data=await chat_service(request).begin(
            session_id, body.idempotency_key, question=body.content
        ),
        data_epoch=request.app.state.runtime.data_epoch,
    )


@router.post(
    "/sessions/{session_id}/messages/{message_id}/regenerate",
    operation_id="regenerate_message",
    summary="最后回答重新生成",
    response_model=Envelope[Generation],
    status_code=202,
)
async def regenerate_message(
    request: Request, session_id: UUID, message_id: UUID, body: OperationRequest
) -> Envelope[Generation]:
    """最后回答重新生成。"""
    return Envelope(
        data=await chat_service(request).begin(session_id, body.idempotency_key, target=message_id),
        data_epoch=request.app.state.runtime.data_epoch,
    )


@router.get(
    "/generations/{generation_id}",
    operation_id="get_generation",
    summary="恢复已保存部分及生成状态",
    response_model=Envelope[Generation],
)
async def get_generation(request: Request, generation_id: UUID) -> Envelope[Generation]:
    """恢复已保存部分及生成状态。"""
    return Envelope(
        data=await chat_service(request).get(generation_id),
        data_epoch=request.app.state.runtime.data_epoch,
    )


@router.post(
    "/generations/{generation_id}/stop",
    operation_id="stop_generation",
    summary="停止与完成竞争",
    response_model=Envelope[Generation],
)
async def stop_generation(request: Request, generation_id: UUID) -> Envelope[Generation]:
    """停止与完成竞争。"""
    return Envelope(
        data=await chat_service(request).get(generation_id, stop=True),
        data_epoch=request.app.state.runtime.data_epoch,
    )
