"""chat 模块接口契约，业务实现后替换明确的 501 占位。"""

from uuid import UUID
from typing import Annotated
from fastapi import APIRouter, Query
from .errors import NotImplementedAPI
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

router = APIRouter(tags=["chat"], responses={400: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}, 422: {"model": ErrorResponse}, 429: {"model": ErrorResponse}, 500: {"model": ErrorResponse}, 501: {"model": ErrorResponse}, 503: {"model": ErrorResponse}})
PageNumber = Annotated[int, Query(ge=1)]


@router.get("/repositories/{repository_id}/sessions", operation_id="list_sessions", summary="项目会话历史", response_model=Envelope[Page[Session]])
async def list_sessions(repository_id: UUID, page: PageNumber = 1) -> Envelope[Page[Session]]:
    """项目会话历史。"""
    raise NotImplementedAPI()


@router.post("/repositories/{repository_id}/sessions", operation_id="create_session", summary="新建会话", response_model=Envelope[Session], status_code=201)
async def create_session(repository_id: UUID, body: SessionCreate) -> Envelope[Session]:
    """新建会话。"""
    raise NotImplementedAPI()


@router.get("/sessions/{session_id}", operation_id="get_session", summary="会话状态", response_model=Envelope[Session])
async def get_session(session_id: UUID) -> Envelope[Session]:
    """会话状态。"""
    raise NotImplementedAPI()


@router.put("/sessions/{session_id}/model", operation_id="select_session_model", summary="切换后续请求模型", response_model=Envelope[Session])
async def select_session_model(session_id: UUID, body: SessionModel) -> Envelope[Session]:
    """切换后续请求模型。"""
    raise NotImplementedAPI()


@router.delete("/sessions/{session_id}", operation_id="delete_session", summary="安全停止后删除会话", response_model=Envelope[Deleted])
async def delete_session(session_id: UUID) -> Envelope[Deleted]:
    """安全停止后删除会话。"""
    raise NotImplementedAPI()


@router.get("/sessions/{session_id}/messages", operation_id="list_messages", summary="最近50条，向上加载", response_model=Envelope[CursorPage[Message]])
async def list_messages(session_id: UUID, before_sequence: int | None = None) -> Envelope[CursorPage[Message]]:
    """最近50条，向上加载。"""
    raise NotImplementedAPI()


@router.post("/sessions/{session_id}/messages", operation_id="send_message", summary="持久化问题后创建生成任务", response_model=Envelope[Generation], status_code=202)
async def send_message(session_id: UUID, body: SendMessage) -> Envelope[Generation]:
    """持久化问题后创建生成任务。"""
    raise NotImplementedAPI()


@router.post("/sessions/{session_id}/messages/{message_id}/regenerate", operation_id="regenerate_message", summary="最后回答重新生成", response_model=Envelope[Generation], status_code=202)
async def regenerate_message(session_id: UUID, message_id: UUID, body: OperationRequest) -> Envelope[Generation]:
    """最后回答重新生成。"""
    raise NotImplementedAPI()


@router.get("/generations/{generation_id}", operation_id="get_generation", summary="恢复已保存部分及生成状态", response_model=Envelope[Generation])
async def get_generation(generation_id: UUID) -> Envelope[Generation]:
    """恢复已保存部分及生成状态。"""
    raise NotImplementedAPI()


@router.post("/generations/{generation_id}/stop", operation_id="stop_generation", summary="停止与完成竞争", response_model=Envelope[Generation])
async def stop_generation(generation_id: UUID) -> Envelope[Generation]:
    """停止与完成竞争。"""
    raise NotImplementedAPI()
