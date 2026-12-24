"""项目个人备注接口。"""

from uuid import UUID

from fastapi import APIRouter, Query, Request
from sqlalchemy import func, select, text

from github_weekly.infrastructure.database.models import (
    RepositoryNotes,
)
from github_weekly.modules.repository.resolution import (
    canonical_id,
)
from github_weekly.shared.time import new_id, utc_ms

from .errors import APIError
from .schemas import (
    Envelope,
    ErrorResponse,
    RepositoryNote,
    RepositoryNoteCreate,
    RepositoryNoteDeleted,
    RepositoryNotePage,
    RepositoryNoteUpdate,
)
from .task import ready_database


router = APIRouter(
    tags=["repository-notes"],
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


def _content(value: str) -> str:
    if not value.strip():
        raise APIError(
            422,
            "VALIDATION_ERROR",
            "备注内容不能为空",
        )

    if len(value) > 50000 or "\x00" in value:
        raise APIError(
            422,
            "VALIDATION_ERROR",
            "备注内容无效或超过50000字符",
        )

    return value


def _view(row: RepositoryNotes) -> RepositoryNote:
    return RepositoryNote.model_validate(
        row,
        from_attributes=True,
    )


@router.get(
    "/repositories/{repository_id}/notes",
    operation_id="list_repository_notes",
    response_model=Envelope[RepositoryNotePage],
)
async def list_notes(
    request: Request,
    repository_id: UUID,
    page: int = Query(default=1, ge=1, le=1000000),
) -> Envelope[RepositoryNotePage]:

    page_size = 20

    async with ready_database(request).transaction() as session:
        await session.execute(text("BEGIN"))

        rid = await canonical_id(
            session,
            repository_id,
        )

        condition = RepositoryNotes.repository_id == rid

        total = await session.scalar(
            select(func.count())
            .select_from(RepositoryNotes)
            .where(condition)
        ) or 0

        rows = (
            await session.scalars(
                select(RepositoryNotes)
                .where(condition)
                .order_by(
                    RepositoryNotes.created_at.desc(),
                    RepositoryNotes.id.desc(),
                )
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        ).all()

        data = RepositoryNotePage(
            items=[_view(row) for row in rows],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=(total + page_size - 1) // page_size,
        )

    return Envelope(
        data=data,
        data_epoch=request.app.state.runtime.data_epoch,
    )


@router.post(
    "/repositories/{repository_id}/notes",
    operation_id="create_repository_note",
    response_model=Envelope[RepositoryNote],
    status_code=201,
)
async def create_note(
    request: Request,
    repository_id: UUID,
    body: RepositoryNoteCreate,
) -> Envelope[RepositoryNote]:

    content = _content(body.content)

    async with ready_database(request).transaction(
        immediate=True
    ) as session:

        rid = await canonical_id(
            session,
            repository_id,
        )

        now = utc_ms()

        row = RepositoryNotes(
            id=str(new_id()),
            repository_id=rid,
            title=body.title.strip(),
            content=content,
            revision=0,
            created_at=now,
            updated_at=now,
        )

        session.add(row)
        await session.flush()

        data = _view(row)

    return Envelope(
        data=data,
        data_epoch=request.app.state.runtime.data_epoch,
    )


@router.put(
    "/repositories/{repository_id}/notes/{note_id}",
    operation_id="update_repository_note",
    response_model=Envelope[RepositoryNote],
)
async def update_note(
    request: Request,
    repository_id: UUID,
    note_id: UUID,
    body: RepositoryNoteUpdate,
) -> Envelope[RepositoryNote]:

    content = _content(body.content)

    async with ready_database(request).transaction(
        immediate=True
    ) as session:

        rid = await canonical_id(
            session,
            repository_id,
        )

        row = await session.get(
            RepositoryNotes,
            str(note_id),
        )

        if row is None or row.repository_id != rid:
            raise APIError(
                404,
                "NOT_FOUND",
                "备注不存在",
            )

        if row.revision != body.revision:
            raise APIError(
                409,
                "REVISION_CONFLICT",
                "备注已被修改，请刷新后重试",
            )

        if "title" in body.model_fields_set:
            row.title = body.title.strip()
        row.content = content
        row.revision += 1
        row.updated_at = utc_ms()

        await session.flush()

        data = _view(row)

    return Envelope(
        data=data,
        data_epoch=request.app.state.runtime.data_epoch,
    )


@router.delete(
    "/repositories/{repository_id}/notes/{note_id}",
    operation_id="delete_repository_note",
    response_model=Envelope[RepositoryNoteDeleted],
)
async def delete_note(
    request: Request,
    repository_id: UUID,
    note_id: UUID,
    revision: int = Query(ge=0),
) -> Envelope[RepositoryNoteDeleted]:

    async with ready_database(request).transaction(
        immediate=True
    ) as session:

        rid = await canonical_id(
            session,
            repository_id,
        )

        row = await session.get(
            RepositoryNotes,
            str(note_id),
        )

        if row is None or row.repository_id != rid:
            raise APIError(
                404,
                "NOT_FOUND",
                "备注不存在",
            )

        if row.revision != revision:
            raise APIError(
                409,
                "REVISION_CONFLICT",
                "备注已被修改，请刷新后重试",
            )

        await session.delete(row)
        await session.flush()

    return Envelope(
        data=RepositoryNoteDeleted(
            deleted=True,
            id=note_id,
        ),
        data_epoch=request.app.state.runtime.data_epoch,
    )
