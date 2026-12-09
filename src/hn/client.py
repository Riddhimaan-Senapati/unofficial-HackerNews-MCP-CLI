"""Async HackerNews API client shared by the FastMCP server and the Typer CLI."""

from __future__ import annotations

import asyncio
import time
from types import TracebackType
from typing import Any

import httpx

from .models import Comment, Item, StoryCategory, Updates, User

BASE_URL = "https://hacker-news.firebaseio.com/v0"

DEFAULT_CACHE_TTL = 60.0
MAX_CACHE_ENTRIES = 4096

_cache: dict[str, tuple[float, Any]] = {}


def clear_cache() -> None:
    _cache.clear()


def _cache_get(key: str) -> tuple[bool, Any]:
    entry = _cache.get(key)
    if entry is None:
        return False, None
    deadline, value = entry
    if deadline < time.monotonic():
        _cache.pop(key, None)
        return False, None
    return True, value


def _cache_put(key: str, value: Any, ttl: float) -> None:
    if key not in _cache and len(_cache) >= MAX_CACHE_ENTRIES:
        now = time.monotonic()
        for k in [k for k, (deadline, _) in _cache.items() if deadline < now]:
            del _cache[k]
        while len(_cache) >= MAX_CACHE_ENTRIES:
            del _cache[next(iter(_cache))]
    _cache[key] = (time.monotonic() + ttl, value)


class HNError(RuntimeError):
    """Raised when the HackerNews API returns an unexpected response."""


class HNClient:
    """Async client for the HackerNews API, used as an async context manager."""

    def __init__(
        self,
        base_url: str = BASE_URL,
        *,
        timeout: float = 10.0,
        concurrency: int = 20,
        cache_ttl: float = DEFAULT_CACHE_TTL,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.cache_ttl = cache_ttl
        self._semaphore = asyncio.Semaphore(concurrency)
        self._inflight: dict[str, asyncio.Future[Any]] = {}
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(
            timeout=timeout,
            headers={"User-Agent": "unofficial-hackernews-mcp-cli"},
            limits=httpx.Limits(max_connections=concurrency, max_keepalive_connections=concurrency),
        )

    async def __aenter__(self) -> HNClient:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def _get_json(self, path: str, *, cache: bool = True) -> Any:
        use_cache = cache and self.cache_ttl > 0
        if use_cache:
            hit, value = _cache_get(path)
            if hit:
                return value
        pending = self._inflight.get(path)
        if pending is not None:
            await asyncio.wait([pending])
            if pending.cancelled():
                return await self._get_json(path, cache=cache)
            return pending.result()
        future: asyncio.Future[Any] = asyncio.get_running_loop().create_future()
        self._inflight[path] = future
        try:
            value = await self._fetch(path)
        except asyncio.CancelledError:
            future.cancel()
            raise
        except Exception as e:
            future.set_exception(e)
            future.exception()
            raise
        else:
            future.set_result(value)
        finally:
            self._inflight.pop(path, None)
        if use_cache:
            _cache_put(path, value, self.cache_ttl)
        return value

    async def _fetch(self, path: str) -> Any:
        async with self._semaphore:
            try:
                resp = await self._client.get(f"{self.base_url}/{path}")
                resp.raise_for_status()
            except httpx.HTTPError as e:
                raise HNError(f"Request to '{path}' failed: {e}") from e
            if not resp.content.strip():
                return None
            return resp.json()

    async def get_item(self, item_id: int) -> Item | None:
        data = await self._get_json(f"item/{item_id}.json")
        if data is None:
            return None
        return Item.model_validate(data)

    async def get_items(self, item_ids: list[int]) -> list[Item]:
        results = await asyncio.gather(*(self.get_item(i) for i in item_ids))
        return [item for item in results if item is not None]

    async def get_user(self, username: str) -> User | None:
        data = await self._get_json(f"user/{username}.json")
        if data is None:
            return None
        return User.model_validate(data)

    async def get_story_ids(self, which: StoryCategory) -> list[int]:
        data = await self._get_json(f"{which.endpoint}.json")
        return data or []

    async def get_stories(
        self, which: StoryCategory, limit: int = 30, offset: int = 0
    ) -> list[Item]:
        ids = await self.get_story_ids(which)
        return await self.get_items(ids[offset : offset + limit])

    async def get_max_item_id(self) -> int:
        data = await self._get_json("maxitem.json", cache=False)
        return int(data)

    async def get_updates(self) -> Updates:
        data = await self._get_json("updates.json", cache=False) or {}
        return Updates.model_validate(data)

    async def get_comments(
        self,
        item_id: int,
        *,
        max_depth: int = 1,
        max_per_level: int = 30,
        offset: int = 0,
    ) -> list[Comment]:
        root = await self.get_item(item_id)
        if root is None or not root.kids:
            return []
        return await self._expand_kids(root.kids[offset:], max_depth, max_per_level)

    async def _expand_kids(
        self, kids: list[int], max_depth: int, max_per_level: int
    ) -> list[Comment]:
        children = await self.get_items(kids[:max_per_level])
        nodes = [
            Comment(
                id=child.id,
                by=child.by,
                time=child.time,
                text=child.text,
                kids=child.kids,
                deleted=child.deleted,
                dead=child.dead,
            )
            for child in children
        ]
        if max_depth > 0:
            expandable = [node for node in nodes if node.kids]
            subtrees = await asyncio.gather(
                *(self._expand_kids(node.kids, max_depth - 1, max_per_level) for node in expandable)
            )
            for node, replies in zip(expandable, subtrees, strict=True):
                node.replies = replies
        return nodes
