"""官方周榜解析与完整性校验；不负责网络、重试或数据库写入。"""
import re
from dataclasses import dataclass
from urllib.parse import urlsplit

from bs4 import BeautifulSoup, Tag
import structlog

logger = structlog.get_logger(__name__)
NAME = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
NUMBER = re.compile(r"\d{1,3}(?:,\d{3})+|\d+")


class TrendingValidationError(ValueError):
    """DEC-35：异常页面或身份无法解析时拒绝整份榜单。"""


@dataclass(frozen=True)
class TrendingItem:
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
    raw_count: int
    parsed_count: int
    items: tuple[TrendingItem, ...]


def _number(node: Tag | None) -> int | None:
    if node is None:
        return None
    match = NUMBER.search(node.get_text(" ", strip=True))
    return int(match.group().replace(",", "")) if match else None


def _text(node: Tag | None) -> str | None:
    return node.get_text(" ", strip=True) or None if node else None


def _parse_item(row: Tag, rank: int) -> TrendingItem:
    anchor = row.select_one("h2 a[href]")
    href = anchor.get("href") if anchor else None
    if not isinstance(href, str):
        raise TrendingValidationError("仓库地址缺失")
    parts = urlsplit(href)
    name = parts.path.strip("/")
    if (parts.scheme or parts.netloc or parts.query or parts.fragment
            or not href.startswith("/") or not NAME.fullmatch(name)
            or any(part in {".", ".."} for part in name.split("/"))):
        raise TrendingValidationError("仓库地址无效")
    stars = row.select_one('a[href$="/stargazers"]')
    forks = row.select_one('a[href$="/forks"]')
    period = next((node for node in row.select("span.d-inline-block.float-sm-right")
                   if "stars this week" in node.get_text(" ", strip=True).lower()), None)
    return TrendingItem(rank, name, "https://github.com/" + name,
                        _text(row.select_one("p")), _text(row.select_one('[itemprop="programmingLanguage"]')),
                        _number(stars), _number(forks), _number(period))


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
    rows = soup.select("article.Box-row")
    if not rows:
        raise TrendingValidationError("空榜或异常页面")
    # DEC-35：不得跳过坏行后将剩余项目作为成功榜单。
    parsed = [_parse_item(row, rank) for rank, row in enumerate(rows, 1)]
    if len(parsed) != len(rows):
        raise TrendingValidationError("原始条目与解析数量不一致")
    unique: dict[str, TrendingItem] = {}
    for item in parsed:
        key = item.full_name.casefold()
        if key in unique:
            logger.warning("collection.duplicate", module="collection", message="发现重复仓库，保留首排名", rank=item.rank)
        else:
            unique[key] = item
    return ParsedTrending(len(rows), len(parsed), tuple(unique.values()))
