"""聚合版本化接口。"""

from fastapi import APIRouter

from . import (
    backup,
    chat,
    collection,
    events,
    favorite,
    notes,
    repository,
    search,
    settings,
    system,
    task,
    weekly,
)

router = APIRouter(prefix="/api/v1")
router.include_router(system.router)
router.include_router(weekly.router)
router.include_router(search.router)
router.include_router(favorite.router)
router.include_router(repository.router)
router.include_router(notes.router)
router.include_router(collection.router)
router.include_router(task.router)
router.include_router(settings.router)
router.include_router(chat.router)
router.include_router(backup.router)
router.include_router(events.router)
