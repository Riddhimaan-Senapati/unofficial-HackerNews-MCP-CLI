"""Story categories, output formats, and HTML stripping, kept free of heavy imports.

The CLI imports this at startup, so it must not import pydantic, httpx, or rich.
"""

from __future__ import annotations

import re
from enum import StrEnum
from html import unescape

_TAG_RE = re.compile(r"<[^>]+>")
_PARAGRAPH_RE = re.compile(r"<p>")
_LINK_RE = re.compile(r'<a\b[^>]*?\bhref="([^"]*)"[^>]*>(.*?)</a>', re.DOTALL)


class OutputFormat(StrEnum):
    """How the CLI renders a result. Values are the user-facing `--format` tokens."""

    table = "table"
    json = "json"
    markdown = "markdown"
    text = "text"


def _full_link(match: re.Match[str]) -> str:
    """Undo HackerNews shortening long link text to the start of the address plus "..."."""
    href, label = match.groups()
    shortened = label.endswith("...") and unescape(href).startswith(unescape(label[:-3]))
    return href if shortened else label


def strip_html(value: str | None) -> str | None:
    if value is None:
        return None
    text = _LINK_RE.sub(_full_link, value)
    text = _PARAGRAPH_RE.sub("\n\n", text)
    text = _TAG_RE.sub("", text)
    return unescape(text).strip()


class StoryCategory(StrEnum):
    """The six story-list categories, named as the CLI and MCP expose them.

    Each member's value is its user-facing token (``"top"``, ``"new"``, ...),
    which is also what both the CLI and FastMCP present to callers. The API
    endpoint stem and the documented story-list cap are derived so client,
    server, and CLI can never drift apart.
    """

    top = "top"
    new = "new"
    best = "best"
    ask = "ask"
    show = "show"
    job = "job"

    @property
    def endpoint(self) -> str:
        return _ENDPOINTS[self]

    @property
    def title(self) -> str:
        return _CATEGORY_TITLES[self]

    @property
    def max_limit(self) -> int:
        return 200 if self in {StoryCategory.ask, StoryCategory.show, StoryCategory.job} else 500


_ENDPOINTS = {
    StoryCategory.top: "topstories",
    StoryCategory.new: "newstories",
    StoryCategory.best: "beststories",
    StoryCategory.ask: "askstories",
    StoryCategory.show: "showstories",
    StoryCategory.job: "jobstories",
}

_CATEGORY_TITLES = {
    StoryCategory.top: "Top Stories",
    StoryCategory.new: "New Stories",
    StoryCategory.best: "Best Stories",
    StoryCategory.ask: "Ask HN",
    StoryCategory.show: "Show HN",
    StoryCategory.job: "Jobs",
}
