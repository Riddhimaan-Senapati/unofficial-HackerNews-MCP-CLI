"""Tests for the async HN client, using respx to mock the Firebase API."""

from __future__ import annotations

import asyncio

import httpx
import pytest
import respx

import hn.client as client_module
from hn.client import BASE_URL, HNClient, HNError
from hn.models import StoryCategory

STORY_ITEM = {
    "id": 8863,
    "type": "story",
    "by": "dhouston",
    "time": 1175714200,
    "title": "My YC app: Dropbox",
    "url": "http://www.getdropbox.com/u/2/screencast.html",
    "score": 104,
    "descendants": 71,
    "kids": [9224, 8952],
}


@respx.mock
async def test_get_item_parses_story():
    respx.get(f"{BASE_URL}/item/8863.json").mock(return_value=httpx.Response(200, json=STORY_ITEM))
    async with HNClient() as hn:
        item = await hn.get_item(8863)
    assert item is not None
    assert item.id == 8863
    assert item.type == "story"
    assert item.score == 104
    assert item.kids == [9224, 8952]


@respx.mock
async def test_get_item_missing_returns_none():
    respx.get(f"{BASE_URL}/item/1.json").mock(return_value=httpx.Response(200, text="null"))
    async with HNClient() as hn:
        assert await hn.get_item(1) is None


@respx.mock
async def test_get_item_allows_unknown_fields():
    respx.get(f"{BASE_URL}/item/1.json").mock(
        return_value=httpx.Response(200, json={"id": 1, "type": "story", "brandNew": 42})
    )
    async with HNClient() as hn:
        item = await hn.get_item(1)
    assert item is not None
    assert item.model_dump()["brandNew"] == 42


@respx.mock
async def test_get_stories_fetches_details_up_to_limit():
    respx.get(f"{BASE_URL}/topstories.json").mock(
        return_value=httpx.Response(200, json=[8863, 100, 200])
    )
    respx.get(f"{BASE_URL}/item/8863.json").mock(return_value=httpx.Response(200, json=STORY_ITEM))
    respx.get(f"{BASE_URL}/item/100.json").mock(
        return_value=httpx.Response(200, json={"id": 100, "type": "story", "title": "B"})
    )
    async with HNClient() as hn:
        stories = await hn.get_stories(StoryCategory.top, limit=2)
    assert [s.id for s in stories] == [8863, 100]


@respx.mock
async def test_get_user():
    respx.get(f"{BASE_URL}/user/pg.json").mock(
        return_value=httpx.Response(200, json={"id": "pg", "karma": 157000, "created": 1160418092})
    )
    async with HNClient() as hn:
        user = await hn.get_user("pg")
    assert user is not None
    assert user.id == "pg"
    assert user.karma == 157000


@respx.mock
async def test_get_comments_builds_nested_tree():
    root = {"id": 1, "type": "story", "kids": [2]}
    child = {"id": 2, "type": "comment", "by": "a", "text": "hi", "kids": [3]}
    grandchild = {"id": 3, "type": "comment", "by": "b", "text": "yo"}
    respx.get(f"{BASE_URL}/item/1.json").mock(return_value=httpx.Response(200, json=root))
    respx.get(f"{BASE_URL}/item/2.json").mock(return_value=httpx.Response(200, json=child))
    respx.get(f"{BASE_URL}/item/3.json").mock(return_value=httpx.Response(200, json=grandchild))
    async with HNClient() as hn:
        tree = await hn.get_comments(1, max_depth=1)
    assert len(tree) == 1
    assert tree[0].id == 2
    assert tree[0].replies[0].id == 3
    assert tree[0].replies[0].replies == []


@respx.mock
async def test_get_comments_depth_zero_no_replies():
    root = {"id": 1, "type": "story", "kids": [2]}
    child = {"id": 2, "type": "comment", "by": "a", "text": "hi", "kids": [3]}
    respx.get(f"{BASE_URL}/item/1.json").mock(return_value=httpx.Response(200, json=root))
    respx.get(f"{BASE_URL}/item/2.json").mock(return_value=httpx.Response(200, json=child))
    async with HNClient() as hn:
        tree = await hn.get_comments(1, max_depth=0)
    assert tree[0].replies == []


@respx.mock
async def test_max_item_and_updates():
    respx.get(f"{BASE_URL}/maxitem.json").mock(return_value=httpx.Response(200, json=48907576))
    respx.get(f"{BASE_URL}/updates.json").mock(
        return_value=httpx.Response(200, json={"items": [1, 2], "profiles": ["pg"]})
    )
    async with HNClient() as hn:
        assert await hn.get_max_item_id() == 48907576
        updates = await hn.get_updates()
    assert updates.items == [1, 2]
    assert updates.profiles == ["pg"]


@respx.mock
async def test_http_error_wrapped_as_hnerror():
    respx.get(f"{BASE_URL}/item/9.json").mock(return_value=httpx.Response(500))
    async with HNClient() as hn:
        with pytest.raises(HNError):
            await hn.get_item(9)


@respx.mock
async def test_get_stories_offset():
    respx.get(f"{BASE_URL}/topstories.json").mock(
        return_value=httpx.Response(200, json=[1, 2, 3, 4])
    )
    for i in (3, 4):
        respx.get(f"{BASE_URL}/item/{i}.json").mock(
            return_value=httpx.Response(200, json={"id": i, "type": "story"})
        )
    async with HNClient() as hn:
        stories = await hn.get_stories(StoryCategory.top, limit=2, offset=2)
    assert [s.id for s in stories] == [3, 4]


@respx.mock
async def test_get_comments_offset_skips_top_level():
    root = {"id": 1, "type": "story", "kids": [2, 3]}
    respx.get(f"{BASE_URL}/item/1.json").mock(return_value=httpx.Response(200, json=root))
    respx.get(f"{BASE_URL}/item/3.json").mock(
        return_value=httpx.Response(200, json={"id": 3, "type": "comment", "by": "b"})
    )
    async with HNClient() as hn:
        tree = await hn.get_comments(1, max_depth=0, offset=1)
    assert [c.id for c in tree] == [3]


@respx.mock
async def test_get_item_is_cached():
    route = respx.get(f"{BASE_URL}/item/8863.json").mock(
        return_value=httpx.Response(200, json=STORY_ITEM)
    )
    async with HNClient() as hn:
        await hn.get_item(8863)
        await hn.get_item(8863)
    assert route.call_count == 1


@respx.mock
async def test_concurrent_requests_for_same_path_are_coalesced():
    async def slow_response(request):
        await asyncio.sleep(0.01)
        return httpx.Response(200, json=STORY_ITEM)

    route = respx.get(f"{BASE_URL}/item/8863.json").mock(side_effect=slow_response)
    async with HNClient(cache_ttl=0) as hn:
        items = await hn.get_items([8863, 8863, 8863])
    assert [i.id for i in items] == [8863, 8863, 8863]
    assert route.call_count == 1


@respx.mock
async def test_get_comments_limits_every_level():
    items = {
        1: {"id": 1, "type": "story", "kids": [2, 3]},
        2: {"id": 2, "type": "comment", "kids": [4, 5]},
        4: {"id": 4, "type": "comment"},
    }
    for item_id, item in items.items():
        respx.get(f"{BASE_URL}/item/{item_id}.json").mock(
            return_value=httpx.Response(200, json=item)
        )
    async with HNClient() as hn:
        tree = await hn.get_comments(1, max_depth=1, max_per_level=1)
    assert [c.id for c in tree] == [2]
    assert [c.id for c in tree[0].replies] == [4]


@respx.mock
async def test_cache_disabled_with_zero_ttl():
    route = respx.get(f"{BASE_URL}/item/8863.json").mock(
        return_value=httpx.Response(200, json=STORY_ITEM)
    )
    async with HNClient(cache_ttl=0) as hn:
        await hn.get_item(8863)
        await hn.get_item(8863)
    assert route.call_count == 2


@respx.mock
async def test_cached_item_is_refetched_after_its_ttl():
    route = respx.get(f"{BASE_URL}/item/8863.json").mock(
        return_value=httpx.Response(200, json=STORY_ITEM)
    )
    async with HNClient(cache_ttl=0.01) as hn:
        await hn.get_item(8863)
        await asyncio.sleep(0.05)
        await hn.get_item(8863)
    assert route.call_count == 2


@respx.mock
async def test_live_endpoints_are_never_cached():
    max_item = respx.get(f"{BASE_URL}/maxitem.json").mock(return_value=httpx.Response(200, json=1))
    updates = respx.get(f"{BASE_URL}/updates.json").mock(
        return_value=httpx.Response(200, json={"items": [], "profiles": []})
    )
    async with HNClient() as hn:
        for _ in range(2):
            await hn.get_max_item_id()
            await hn.get_updates()
    assert max_item.call_count == 2
    assert updates.call_count == 2


@respx.mock
async def test_failed_coalesced_request_raises_for_every_caller():
    async def slow_failure(request):
        await asyncio.sleep(0.01)
        return httpx.Response(500)

    route = respx.get(f"{BASE_URL}/item/1.json").mock(side_effect=slow_failure)
    async with HNClient() as hn:
        results = await asyncio.gather(hn.get_item(1), hn.get_item(1), return_exceptions=True)
    assert [type(r) for r in results] == [HNError, HNError]
    assert route.call_count == 1


@respx.mock
async def test_full_cache_evicts_the_oldest_item(monkeypatch):
    monkeypatch.setattr(client_module, "MAX_CACHE_ENTRIES", 2)
    routes = {
        i: respx.get(f"{BASE_URL}/item/{i}.json").mock(
            return_value=httpx.Response(200, json={"id": i, "type": "story"})
        )
        for i in (1, 2, 3)
    }
    async with HNClient() as hn:
        for i in (1, 2, 3, 3, 2, 1):
            await hn.get_item(i)
    assert {i: route.call_count for i, route in routes.items()} == {1: 2, 2: 1, 3: 1}
