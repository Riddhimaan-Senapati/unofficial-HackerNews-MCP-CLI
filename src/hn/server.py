"""FastAPI app exposing the HackerNews API as MCP tools, resources, and prompts."""

from __future__ import annotations

import argparse
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Any

from fastapi import FastAPI
from fastmcp import FastMCP
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field

from . import __version__
from .client import HNClient
from .models import Comment, Item, StoryCategory, Updates, User

_shared: HNClient | None = None


def _hn() -> HNClient:
    global _shared
    if _shared is None:
        _shared = HNClient()
    return _shared


@asynccontextmanager
async def _lifespan(_server: FastMCP) -> AsyncIterator[None]:
    global _shared
    try:
        yield
    finally:
        if _shared is not None:
            client, _shared = _shared, None
            await client.aclose()


app = FastAPI(title="HackerNews", version=__version__)

mcp = app.mcp(
    lifespan=_lifespan,
    mask_error_details=False,
    instructions=(
        "Tools for the official HackerNews API. Use `get_stories` for the front "
        "page and category lists (top/new/best/ask/show/job), `get_item` for a "
        "single story/comment/job/poll, `get_items` for a batch of ids, "
        "`get_comments` for a threaded discussion, and `get_user` for profiles. "
        "Item and comment `text` fields contain HTML; pass `strip_html` for plain "
        "text. Timestamps are Unix epoch seconds."
    ),
)


def _dumps(obj: Any) -> str:
    def default(o: Any) -> Any:
        if isinstance(o, BaseModel):
            return o.model_dump(exclude_none=True)
        raise TypeError

    return json.dumps(obj, default=default)


@mcp.tool(
    annotations=ToolAnnotations(
        title="Get stories", readOnlyHint=True, idempotentHint=True, openWorldHint=True
    )
)
async def get_stories(
    category: Annotated[
        StoryCategory,
        Field(description="Which list: top, new, best, ask, show, or job stories."),
    ] = StoryCategory.top,
    limit: Annotated[
        int,
        Field(ge=1, le=500, description="How many stories to return (1-500)."),
    ] = 30,
    offset: Annotated[
        int,
        Field(ge=0, description="Skip this many stories from the top of the list."),
    ] = 0,
    strip_html: Annotated[
        bool, Field(description="Return plain text instead of HTML in text and title.")
    ] = False,
) -> list[Item]:
    """Get a list of HackerNews stories from a category, with full details.

    'top', 'new' and 'best' draw from up to 500 stories; 'ask', 'show' and
    'job' from up to 200. Each result includes title, url, score, author,
    comment count and the canonical HN discussion link.
    """
    stories = await _hn().get_stories(category, limit=limit, offset=offset)
    return [s.stripped() for s in stories] if strip_html else stories


@mcp.tool(
    annotations=ToolAnnotations(
        title="Get item", readOnlyHint=True, idempotentHint=True, openWorldHint=True
    )
)
async def get_item(
    item_id: Annotated[int, Field(description="The item's numeric id.")],
    strip_html: Annotated[
        bool, Field(description="Return plain text instead of HTML in text and title.")
    ] = False,
) -> Item | None:
    """Get a single HackerNews item (story, comment, job, poll, or poll option).

    Returns null if no item exists with that id.
    """
    item = await _hn().get_item(item_id)
    if item is not None and strip_html:
        return item.stripped()
    return item


@mcp.tool(
    annotations=ToolAnnotations(
        title="Get items", readOnlyHint=True, idempotentHint=True, openWorldHint=True
    )
)
async def get_items(
    item_ids: Annotated[
        list[int],
        Field(min_length=1, max_length=100, description="The item ids to fetch, in order (1-100)."),
    ],
    strip_html: Annotated[
        bool, Field(description="Return plain text instead of HTML in text and title.")
    ] = False,
) -> list[Item]:
    """Get many items in one call, preserving order and dropping missing ids."""
    items = await _hn().get_items(item_ids)
    return [i.stripped() for i in items] if strip_html else items


@mcp.tool(
    annotations=ToolAnnotations(
        title="Get comments", readOnlyHint=True, idempotentHint=True, openWorldHint=True
    )
)
async def get_comments(
    item_id: Annotated[int, Field(description="Id of the story or comment to expand.")],
    max_depth: Annotated[
        int,
        Field(ge=0, le=5, description="Reply nesting depth (0 = top-level comments only)."),
    ] = 1,
    max_per_level: Annotated[
        int,
        Field(ge=1, le=100, description="Max comments to expand per level."),
    ] = 30,
    offset: Annotated[
        int,
        Field(ge=0, description="Skip this many top-level comments."),
    ] = 0,
    strip_html: Annotated[
        bool, Field(description="Return plain text instead of HTML in comment bodies.")
    ] = False,
) -> list[Comment]:
    """Get the threaded comment tree for an item.

    Each comment includes a nested `replies` list bounded by `max_depth` and
    `max_per_level`. Comment `text` is HTML unless `strip_html` is set.
    """
    tree = await _hn().get_comments(
        item_id, max_depth=max_depth, max_per_level=max_per_level, offset=offset
    )
    return [c.stripped() for c in tree] if strip_html else tree


@mcp.tool(
    annotations=ToolAnnotations(
        title="Get user", readOnlyHint=True, idempotentHint=True, openWorldHint=True
    )
)
async def get_user(
    username: Annotated[str, Field(description="The exact, case-sensitive HackerNews username.")],
    strip_html: Annotated[
        bool, Field(description="Return plain text instead of HTML in `about`.")
    ] = False,
) -> User | None:
    """Get a HackerNews user's public profile (karma, about, created, submissions).

    Returns null if the user has no public activity or does not exist.
    """
    user = await _hn().get_user(username)
    if user is not None and strip_html:
        return user.stripped()
    return user


@mcp.tool(
    annotations=ToolAnnotations(
        title="Get max item id", readOnlyHint=True, idempotentHint=True, openWorldHint=True
    )
)
async def get_max_item_id() -> int:
    """Get the id of the most recently created item, useful for walking all items."""
    return await _hn().get_max_item_id()


@mcp.tool(
    annotations=ToolAnnotations(
        title="Get updates", readOnlyHint=True, idempotentHint=True, openWorldHint=True
    )
)
async def get_updates() -> Updates:
    """Get the items and user profiles that changed most recently."""
    return await _hn().get_updates()


@mcp.resource("hn://stories/{category}")
async def stories_resource(category: StoryCategory) -> str:
    """The current top stories for a category, as JSON."""
    stories = await _hn().get_stories(category, limit=30)
    return _dumps(stories)


@mcp.resource("hn://item/{item_id}")
async def item_resource(item_id: int) -> str:
    """A single item as JSON, or `null` when the id has no item."""
    item = await _hn().get_item(item_id)
    return _dumps(item)


@mcp.resource("hn://user/{username}")
async def user_resource(username: str) -> str:
    """A user profile as JSON, or `null` when the user is unavailable."""
    user = await _hn().get_user(username)
    return _dumps(user)


@mcp.prompt
def daily_digest(category: str = "top", limit: int = 5) -> str:
    """Write a prompt that asks the agent to summarize the day's stories.

    `category` is the token the agent should pass to `get_stories` (top, new,
    best, ask, show, or job). It stays a plain string so the prompt renders.
    """
    return (
        f"Use get_stories with category '{category}' and limit {limit}. "
        "Summarize each story in one sentence, then call out the two most "
        "discussed and why."
    )


@mcp.prompt
def thread_summary(item_id: int, max_depth: int = 2) -> str:
    """Write a prompt that asks the agent to summarize a comment thread."""
    return (
        f"Use get_comments on item {item_id} with max_depth {max_depth}. "
        "Summarize the main reactions, name the strongest counterpoint, and "
        "list any links people shared."
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="HackerNews MCP server")
    parser.add_argument("--http", action="store_true", help="Serve over HTTP instead of stdio.")
    parser.add_argument("--host", default="127.0.0.1", help="HTTP host.")
    parser.add_argument("--port", type=int, default=8000, help="HTTP port.")
    args = parser.parse_args()

    if args.http:
        import uvicorn

        uvicorn.run(app, host=args.host, port=args.port)
    else:
        mcp.run()


if __name__ == "__main__":
    main()
