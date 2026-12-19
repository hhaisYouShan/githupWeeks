"""常规设置、GitHub 凭证、采集规则和模型配置。"""

from uuid import UUID

from fastapi import APIRouter, Request

from github_weekly.modules.settings.general_service import GeneralSettingsService
from github_weekly.modules.settings.github_service import SettingsService
from github_weekly.modules.settings.model_service import ModelService

from .schemas import (
    CollectionSettings,
    ConnectionResult,
    Deleted,
    Envelope,
    ErrorResponse,
    GeneralSettings,
    GeneralUpdate,
    GithubSettings,
    GithubTest,
    GithubUpdate,
    ModelConfig,
    ModelDelete,
    ModelDraft,
    ModelSelection,
    ModelTest,
    ModelUpdate,
)
from .task import ready_database

router = APIRouter(
    tags=["settings"],
    responses={
        400: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        429: {"model": ErrorResponse},
        500: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
)


@router.get(
    "/settings/general",
    operation_id="get_general",
    summary="常规配置",
    response_model=Envelope[GeneralSettings],
)
async def get_general(request: Request) -> Envelope[GeneralSettings]:
    """常规配置。"""
    service = GeneralSettingsService(ready_database(request))
    return Envelope(
        data=await service.get_general(),
        data_epoch=request.app.state.runtime.data_epoch,
    )


@router.put(
    "/settings/general",
    operation_id="update_general",
    summary="保存常规配置",
    response_model=Envelope[GeneralSettings],
)
async def update_general(
    request: Request, body: GeneralUpdate
) -> Envelope[GeneralSettings]:
    """保存常规配置。"""
    service = GeneralSettingsService(ready_database(request))
    return Envelope(
        data=await service.update_general(body),
        data_epoch=request.app.state.runtime.data_epoch,
    )


@router.get(
    "/settings/github",
    operation_id="get_github",
    summary="GitHub 掩码配置",
    response_model=Envelope[GithubSettings],
)
async def get_github(request: Request) -> Envelope[GithubSettings]:
    """GitHub 掩码配置。"""
    service = SettingsService(ready_database(request), request.app.state.secrets)
    return Envelope(
        data=await service.get_github(),
        data_epoch=request.app.state.runtime.data_epoch,
    )


@router.put(
    "/settings/github",
    operation_id="update_github",
    summary="保存或清除 Token",
    response_model=Envelope[GithubSettings],
)
async def update_github(request: Request, body: GithubUpdate) -> Envelope[GithubSettings]:
    """保存或清除 Token。"""
    service = SettingsService(ready_database(request), request.app.state.secrets)
    return Envelope(
        data=await service.update_github(body),
        data_epoch=request.app.state.runtime.data_epoch,
    )


@router.post(
    "/settings/github/test",
    operation_id="test_github",
    summary="测试草稿不保存",
    response_model=Envelope[ConnectionResult],
)
async def test_github(request: Request, body: GithubTest) -> Envelope[ConnectionResult]:
    """测试草稿不保存。"""
    service = SettingsService(ready_database(request), request.app.state.secrets)
    return Envelope(
        data=await service.test_github(body),
        data_epoch=request.app.state.runtime.data_epoch,
    )


@router.get(
    "/settings/collection",
    operation_id="get_collection_settings",
    summary="只读采集规则",
    response_model=Envelope[CollectionSettings],
)
async def get_collection_settings(request: Request) -> Envelope[CollectionSettings]:
    """只读采集规则。"""
    return Envelope(
        data=SettingsService.get_collection_settings(request.app.state.clock()),
        data_epoch=request.app.state.runtime.data_epoch,
    )


@router.get(
    "/settings/models",
    operation_id="list_models",
    summary="模型列表",
    response_model=Envelope[list[ModelConfig]],
)
async def list_models(request: Request) -> Envelope[list[ModelConfig]]:
    service = ModelService(request.app.state.database, request.app.state.secrets)
    return Envelope(
        data=await service.list_models(), data_epoch=request.app.state.runtime.data_epoch
    )


@router.post(
    "/settings/models",
    operation_id="create_model",
    summary="添加模型",
    response_model=Envelope[ModelConfig],
    status_code=201,
)
async def create_model(request: Request, body: ModelDraft) -> Envelope[ModelConfig]:
    service = ModelService(request.app.state.database, request.app.state.secrets)
    return Envelope(
        data=await service.create_model(body), data_epoch=request.app.state.runtime.data_epoch
    )


@router.post(
    "/settings/models/test",
    operation_id="test_model",
    summary="测试草稿不保存",
    response_model=Envelope[ConnectionResult],
)
async def test_model(request: Request, body: ModelTest) -> Envelope[ConnectionResult]:
    service = ModelService(request.app.state.database, request.app.state.secrets)
    return Envelope(
        data=await service.test_model(body), data_epoch=request.app.state.runtime.data_epoch
    )


@router.get(
    "/settings/models/selection",
    operation_id="get_model_selection",
    summary="默认及介绍模型",
    response_model=Envelope[ModelSelection],
)
async def get_model_selection(request: Request) -> Envelope[ModelSelection]:
    service = ModelService(request.app.state.database, request.app.state.secrets)
    return Envelope(
        data=await service.get_selection(), data_epoch=request.app.state.runtime.data_epoch
    )


@router.put(
    "/settings/models/selection",
    operation_id="update_model_selection",
    summary="保存默认及介绍模型",
    response_model=Envelope[ModelSelection],
)
async def update_model_selection(
    request: Request, body: ModelSelection
) -> Envelope[ModelSelection]:
    service = ModelService(request.app.state.database, request.app.state.secrets)
    return Envelope(
        data=await service.update_selection(body), data_epoch=request.app.state.runtime.data_epoch
    )


@router.get(
    "/settings/models/{model_id}",
    operation_id="get_model",
    summary="模型配置详情",
    response_model=Envelope[ModelConfig],
)
async def get_model(request: Request, model_id: UUID) -> Envelope[ModelConfig]:
    service = ModelService(request.app.state.database, request.app.state.secrets)
    return Envelope(
        data=await service.get_model(model_id), data_epoch=request.app.state.runtime.data_epoch
    )


@router.put(
    "/settings/models/{model_id}",
    operation_id="update_model",
    summary="修改或清除密钥",
    response_model=Envelope[ModelConfig],
)
async def update_model(
    request: Request, model_id: UUID, body: ModelUpdate
) -> Envelope[ModelConfig]:
    service = ModelService(request.app.state.database, request.app.state.secrets)
    return Envelope(
        data=await service.update_model(model_id, body),
        data_epoch=request.app.state.runtime.data_epoch,
    )


@router.delete(
    "/settings/models/{model_id}",
    operation_id="delete_model",
    summary="删除模型并处理默认引用",
    response_model=Envelope[Deleted],
)
async def delete_model(request: Request, model_id: UUID, body: ModelDelete) -> Envelope[Deleted]:
    service = ModelService(request.app.state.database, request.app.state.secrets)
    return Envelope(
        data=await service.delete_model(model_id, body),
        data_epoch=request.app.state.runtime.data_epoch,
    )
