"""search 模块接口契约，业务实现后替换明确的 501 占位。"""

from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request

from github_weekly.modules.snapshot.queries import _items, periods

from .errors import APIError
from .schemas import (
    Envelope,
    ErrorResponse,
    Match,
    Page,
    SearchItem,
)
from .task import ready_database

router = APIRouter(
    tags=["search"],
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


@router.get(
    "/search",
    operation_id="search",
    summary="多关键词搜索",
    response_model=Envelope[Page[SearchItem]],
)
async def search(
    request: Request,
    q: Annotated[str, Query(min_length=1)],
    page: PageNumber = 1,
    language: str | None = None,
    sort: Literal[
        "relevance", "last_seen", "appearance_count", "stars_total", "stars_period", "rank"
    ] = "relevance",
    direction: Literal["asc", "desc"] = "desc",
) -> Envelope[Page[SearchItem]]:
    """多关键词搜索。"""
    keywords = list(dict.fromkeys(q.casefold().split()))
    if not keywords:
        raise APIError(422, "VALIDATION_ERROR", "请输入搜索关键词")
    async with ready_database(request).transaction() as session:
        seen = set()
        results: list[tuple[tuple[int, ...], SearchItem]] = []
        for period in await periods(session):
            if not period.snapshot_id:
                continue
            for item in await _items(session, period.snapshot_id, period.period_start_date):
                if item.id in seen:
                    continue
                seen.add(item.id)
                if language is not None and (item.language or "").casefold() != language.casefold():
                    continue
                fields = [
                    ("full_name", item.full_name),
                    ("description", item.description or ""),
                    ("introduction", item.introduction.content or ""),
                    ("language", item.language or ""),
                ]
                matches: list[Match] = []
                levels = [0] * len(fields)
                for keyword in keywords:
                    best = None
                    for index, (field, value) in enumerate(fields):
                        start = value.lower().find(keyword)
                        if start >= 0:
                            matches.append(
                                Match(
                                    keyword=keyword,
                                    field=field,
                                    text=value,
                                    start=start,
                                    end=start + len(keyword),
                                )
                            )
                            if best is None:
                                best = index
                    if best is None:
                        break
                    levels[best] += 1
                else:
                    results.append((tuple(levels), SearchItem(repository=item, matches=matches)))
        results.sort(key=lambda pair: str(pair[1].repository.id))
        if sort == "relevance":
            results.sort(key=lambda pair: pair[0], reverse=direction == "desc")
        else:

            def metric(pair: tuple[tuple[int, ...], SearchItem]) -> int | None:
                item = pair[1].repository
                if sort == "last_seen":
                    return item.last_seen_date.toordinal() if item.last_seen_date else None
                if sort == "appearance_count":
                    return item.appearance_count
                if sort == "stars_total":
                    return item.metrics.stars_total
                if sort == "stars_period":
                    return item.metrics.stars_period
                return item.metrics.rank

            results.sort(key=lambda pair: metric(pair) or 0, reverse=direction == "desc")
            results.sort(key=lambda pair: metric(pair) is None)
        total = len(results)
        data = Page[SearchItem](
            items=[pair[1] for pair in results[(page - 1) * 20 : page * 20]],
            total=total,
            page=page,
            page_size=20,
            total_pages=(total + 19) // 20,
        )
    return Envelope(data=data, data_epoch=request.app.state.runtime.data_epoch)
