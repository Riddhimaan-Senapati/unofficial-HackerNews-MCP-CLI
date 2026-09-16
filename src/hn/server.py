"""FastMCP server exposing the HackerNews API as MCP tools.

Run it directly for stdio transport (the default used by MCP clients like
Claude Desktop / Claude Code)::

    hn-mcp
    # or
    python -m hn.server
    # or, over HTTP:
    hn-mcp --http --port 8000
"""

from __future__ import annotations

import argparse
import json
from typing import Annotated, Any

from fastmcp import FastMCP
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field

from .client import HNClient
from .models import Comment, Item, StoryCategory, Updates, User

mcp = FastMCP(
    name="HackerNews",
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
    async with HNClient() as hn:
        stories = await hn.get_stories(category, limit=limit, offset=offset)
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
    async with HNClient() as hn:
        item = await hn.get_item(item_id)
    if item is not None and strip_html:
        return item.stripped()
    return item


@mcp.tool(
    annotations=ToolAnnotations(
        title="Get items", readOnlyHint=True, idempotentHint=True, openWorldHint=True
    )
)
async def get_items(
    item_ids: Annotated[list[int], Field(description="The item ids to fetch, in order.")],
    strip_html: Annotated[
        bool, Field(description="Return plain text instead of HTML in text and title.")
    ] = False,
) -> list[Item]:
    """Get many items in one call, preserving order and dropping missing ids."""
    async with HNClient() as hn:
        items = await hn.get_items(item_ids)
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
    async with HNClient() as hn:
        tree = await hn.get_comments(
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
    async with HNClient() as hn:
        user = await hn.get_user(username)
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
    async with HNClient() as hn:
        return await hn.get_max_item_id()


@mcp.tool(
    annotations=ToolAnnotations(
        title="Get updates", readOnlyHint=True, idempotentHint=True, openWorldHint=True
    )
)
async def get_updates() -> Updates:
    """Get the items and user profiles that changed most recently."""
    async with HNClient() as hn:
        return await hn.get_updates()


# -- resources (URI-addressable reads) -------------------------------------


@mcp.resource("hn://stories/{category}")
async def stories_resource(category: StoryCategory) -> str:
    """The current top stories for a category, as JSON."""
    async with HNClient() as hn:
        stories = await hn.get_stories(category, limit=30)
    return _dumps(stories)


@mcp.resource("hn://item/{item_id}")
async def item_resource(item_id: int) -> str:
    """A single item as JSON, or `null` when the id has no item."""
    async with HNClient() as hn:
        item = await hn.get_item(item_id)
    return _dumps(item)


@mcp.resource("hn://user/{username}")
async def user_resource(username: str) -> str:
    """A user profile as JSON, or `null` when the user is unavailable."""
    async with HNClient() as hn:
        user = await hn.get_user(username)
    return _dumps(user)


# -- prompts ---------------------------------------------------------------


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
    """Console-script entry point. Defaults to stdio transport."""
    parser = argparse.ArgumentParser(description="HackerNews FastMCP server")
    parser.add_argument("--http", action="store_true", help="Serve over HTTP instead of stdio.")
    parser.add_argument("--host", default="127.0.0.1", help="HTTP host.")
    parser.add_argument("--port", type=int, default=8000, help="HTTP port.")
    args = parser.parse_args()

    if args.http:
        mcp.run(transport="http", host=args.host, port=args.port)
    else:
        mcp.run()


if __name__ == "__main__":
    main()
