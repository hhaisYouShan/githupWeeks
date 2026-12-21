from github_weekly.modules.ai_introduction.readme_context import (
    extract_readme_context,
)


def test_empty_readme():
    assert extract_readme_context("") == ""


def test_extract_features_after_long_installation():
    content = (
        "# Example\n"
        "A useful development tool.\n"
        "## Installation\n"
        + "pip install example\n" * 1000
        + "\n## Features\n"
        "Supports workflow orchestration and memory management."
    )

    result = extract_readme_context(content)

    assert "workflow orchestration" in result
    assert "memory management" in result


def test_extract_chinese_sections():
    content = (
        "# 项目名称\n"
        "智能体开发框架\n"
        "## 核心功能\n"
        "支持工具调用和任务编排。\n"
        "## 使用场景\n"
        "用于企业知识助手。\n"
    )

    result = extract_readme_context(content)

    assert "工具调用" in result
    assert "企业知识助手" in result


def test_skip_fenced_code():
    content = (
        "# Example\n"
        "Introduction\n"
        "```python\n"
        "print('secret-marker')\n"
        "```\n"
        "## Features\n"
        "Memory support\n"
    )

    result = extract_readme_context(content)

    assert "secret-marker" not in result
    assert "Memory support" in result


def test_limit_readme_context():
    result = extract_readme_context(
        "project content " * 20000,
        max_chars=500,
    )

    assert len(result) <= 500


def test_remove_images_and_html():
    content = (
        "# Example\n"
        "![badge](https://example.com/badge.svg)\n"
        "<strong>Useful project</strong>\n"
    )

    result = extract_readme_context(content)

    assert "badge.svg" not in result
    assert "<strong>" not in result
    assert "Useful project" in result


def test_context_is_deterministic():
    content = (
        "# Example\n"
        "Introduction\n"
        "## Features\n"
        "Feature A\n"
    )

    assert (
        extract_readme_context(content)
        == extract_readme_context(content)
    )
