"""按章节优先级提取中文介绍所需的 README 内容。"""

import re


MAX_INPUT_CHARS = 120_000
MAX_CONTEXT_CHARS = 6_000

_HEADING = re.compile(
    r"^#{1,6}\s+(.+?)\s*#*\s*$"
)

_FENCE = re.compile(r"^\s*(`{3,}|~{3,})")

_IMAGE = re.compile(
    r"!\\?\[[^\]]*\]\([^)\n]*\)"
)

_LINK = re.compile(
    r"\[([^\]\n]+)\]\([^)\n]*\)"
)

_HTML = re.compile(r"<[^>\n]+>")

_PRIORITY = (
    "overview",
    "introduction",
    "about",
    "what is",
    "why",
    "feature",
    "capabilities",
    "highlights",
    "architecture",
    "use case",
    "how it works",
    "example",
    "概述",
    "简介",
    "介绍",
    "特性",
    "功能",
    "特点",
    "架构",
    "使用场景",
    "应用场景",
    "工作原理",
    "使用示例",
)

_LOW_PRIORITY = (
    "installation",
    "install",
    "configuration",
    "requirements",
    "contributing",
    "contributors",
    "sponsor",
    "donate",
    "license",
    "changelog",
    "acknowledgement",
    "table of contents",
    "安装",
    "配置",
    "贡献",
    "赞助",
    "许可证",
    "更新日志",
    "目录",
)


def _clean_line(line: str) -> str:
    line = _IMAGE.sub("", line)
    line = _LINK.sub(r"\1", line)
    line = _HTML.sub("", line)
    line = re.sub(r"\s+", " ", line)
    return line.strip()


def _priority(title: str, position: int) -> int:
    normalized = title.casefold()

    if any(word in normalized for word in _LOW_PRIORITY):
        return 3

    if any(word in normalized for word in _PRIORITY):
        return 0

    if position == 0:
        return 1

    return 2


def extract_readme_context(
    content: str,
    max_chars: int = MAX_CONTEXT_CHARS,
) -> str:
    if not content or max_chars <= 0:
        return ""

    sections: list[tuple[str, list[str]]] = []

    title = ""
    lines: list[str] = []

    fence_char = ""
    fence_length = 0

    for raw in content[:MAX_INPUT_CHARS].splitlines():
        fence = _FENCE.match(raw)

        if fence:
            marker = fence.group(1)

            if not fence_char:
                fence_char = marker[0]
                fence_length = len(marker)
            elif (
                marker[0] == fence_char
                and len(marker) >= fence_length
            ):
                fence_char = ""
                fence_length = 0

            continue

        if fence_char:
            continue

        heading = _HEADING.match(raw)

        if heading:
            if lines:
                sections.append((title, lines))

            title = _clean_line(heading.group(1))
            lines = []
            continue

        cleaned = _clean_line(raw)

        if cleaned:
            lines.append(cleaned)

    if lines:
        sections.append((title, lines))

    if not sections:
        return ""

    ranked = sorted(
        enumerate(sections),
        key=lambda item: (
            _priority(item[1][0], item[0]),
            item[0],
        ),
    )

    selected: list[str] = []
    seen: set[str] = set()

    # 保留开头简介，降低纯关键词排序丢失项目定位的风险。
    opening = "\n".join(sections[0][1])[:900]

    if opening:
        selected.append(opening)

    for position, (heading, body) in ranked:
        if _priority(heading, position) == 3:
            continue

        text = "\n".join(body)

        if position == 0 and text.startswith(opening):
            text = text[len(opening):].strip()

        if not text:
            continue

        excerpt = text[:1600]

        if excerpt in seen:
            continue

        seen.add(excerpt)

        block = (
            f"{heading}\n{excerpt}"
            if heading
            else excerpt
        )

        selected.append(block)

        if sum(map(len, selected)) >= max_chars:
            break

    return "\n\n".join(selected)[:max_chars].strip()
