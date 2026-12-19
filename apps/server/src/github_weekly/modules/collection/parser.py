"""官方周榜解析与完整性校验；不负责网络、重试或数据库写入。"""

import re
from dataclasses import dataclass

import structlog
from bs4 import BeautifulSoup, Tag

logger = structlog.get_logger(__name__)
NAME = re.compile(r"/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)/?")
NUMBER = re.compile(r"([0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\s+stars? this week)?", re.I)


class TrendingValidationError(ValueError):
    """DEC-35：异常页面或身份无法解析时拒绝整份榜单。"""


@dataclass(frozen=True)
class TrendingItem:
    """保存原始排名及当期指标，未知值与零分开。"""

    rank: int
    full_name: str
    url: str
    description: str | None
    language: str | None
    stars_total: int | None
    forks_total: int | None
    stars_period: int | None


@dataclass(frozen=True)
class ParsedTrending:
    """数量按去重前记录，条目按首次出现保留。"""

    raw_count: int
    parsed_count: int
    items: tuple[TrendingItem, ...]


def _number(node: Tag | None) -> int | None:
    if node is None:
        return None
    match = NUMBER.fullmatch(node.get_text(" ", strip=True))
    if not match:
        return None
    digits = match[1].replace(",", "")
    # 缩写、异常数字都按未知处理，防止写入超出 SQLite 有符号整数范围。
    if len(digits) > 19:
        return None
    value = int(digits)
    return value if value < 2**63 else None


def _text(node: Tag | None) -> str | None:
    return node.get_text(" ", strip=True) or None if node else None


def _parse_item(row: Tag, rank: int) -> TrendingItem:
    anchor = row.select_one("h2 a[href]")
    href = anchor.get("href") if anchor else None
    if not isinstance(href, str):
        raise TrendingValidationError("仓库地址缺失")
    match = NAME.fullmatch(href)
    if not match or any(part in {".", ".."} for part in match[1].split("/")):
        raise TrendingValidationError("仓库地址无效")
    name = match[1]
    stars = row.select_one(f'a[href="/{name}/stargazers"]')
    forks = row.select_one(f'a[href="/{name}/forks"]')
    period = next(
        (
            node
            for node in row.select("span.d-inline-block.float-sm-right")
            if "this week" in node.get_text(" ", strip=True).lower()
        ),
        None,
    )
    return TrendingItem(
        rank,
        name,
        "https://github.com/" + name,
        _text(row.select_one("p")),
        _text(row.select_one('[itemprop="programmingLanguage"]')),
        _number(stars),
        _number(forks),
        _number(period),
    )


def parse_trending(html: bytes) -> ParsedTrending:
    """先完整解析每个原始条目，再按临时完整名称去重。

    Args:
        html: 官方周榜原始响应字节。

    Returns:
        原始数量、解析数量及保留首排名的有效条目。

    Raises:
        TrendingValidationError: 空榜、异常页或任一条目无法解析。
    """
    soup = BeautifulSoup(html, "lxml")
    title = (_text(soup.title) or "").casefold()
    if any(term in title for term in ("sign in", "too many requests", "rate limit")):
        raise TrendingValidationError("登录页或限流页")
    # 两种标记独立核对，避免页面结构部分变化后只解析剩余的正常行。
    rows = soup.select("article, .Box-row")
    if not rows:
        raise TrendingValidationError("空榜或异常页面")
    # DEC-35：不得跳过坏行后将剩余项目作为成功榜单。
    parsed = [
        _parse_item(row, rank)
        for rank, row in enumerate(rows, 1)
        if row.name == "article" and "Box-row" in row.get_attribute_list("class")
    ]
    if len(parsed) != len(rows):
        raise TrendingValidationError("原始条目与解析数量不一致")
    unique: dict[str, TrendingItem] = {}
    for item in parsed:
        key = item.full_name.casefold()
        if key in unique:
            logger.warning(
                "collection.duplicate",
                module="collection",
                message="发现重复仓库，保留首排名",
                rank=item.rank,
            )
        else:
            unique[key] = item
    return ParsedTrending(len(rows), len(parsed), tuple(unique.values()))
