"""Tests for the FastMCP server, exercised via an in-memory client."""

from __future__ import annotations

import json

import httpx
import pytest
import respx
from fastmcp import Client
from fastmcp.exceptions import ToolError

from hn import __version__
from hn.client import BASE_URL
from hn.server import app, mcp

STORY = {
    "id": 8863,
    "type": "story",
    "by": "dhouston",
    "title": "My YC app: Dropbox",
    "score": 104,
    "descendants": 71,
}


def _mock(path: str, payload: object) -> None:
    respx.get(f"{BASE_URL}/{path}.json").mock(return_value=httpx.Response(200, json=payload))


async def test_all_tools_registered():
    async with Client(mcp) as client:
        names = {t.name for t in await client.list_tools()}
    assert names == {
        "get_stories",
        "get_item",
        "get_items",
        "get_comments",
        "get_user",
        "get_max_item_id",
        "get_updates",
    }


@respx.mock
async def test_get_items_batch_tool():
    respx.get(f"{BASE_URL}/item/1.json").mock(
        return_value=httpx.Response(200, json={"id": 1, "type": "story", "title": "A"})
    )
    respx.get(f"{BASE_URL}/item/2.json").mock(
        return_value=httpx.Response(200, json={"id": 2, "type": "story", "title": "B"})
    )
    async with Client(mcp) as client:
        res = await client.call_tool("get_items", {"item_ids": [1, 2]})
    assert [i.id for i in res.data] == [1, 2]


@respx.mock
async def test_get_item_tool_missing_returns_none():
    respx.get(f"{BASE_URL}/item/1.json").mock(return_value=httpx.Response(200, text="null"))
    async with Client(mcp) as client:
        res = await client.call_tool("get_item", {"item_id": 1})
    assert res.data is None


@respx.mock
async def test_get_user_tool():
    respx.get(f"{BASE_URL}/user/pg.json").mock(
        return_value=httpx.Response(200, json={"id": "pg", "karma": 157000})
    )
    async with Client(mcp) as client:
        res = await client.call_tool("get_user", {"username": "pg"})
    assert res.data.id == "pg"
    assert res.data.hn_url == "https://news.ycombinator.com/user?id=pg"


@respx.mock
async def test_get_comments_tool_returns_typed_tree():
    root = {"id": 1, "type": "story", "kids": [2]}
    child = {"id": 2, "type": "comment", "by": "a", "text": "hi", "kids": [3]}
    grandchild = {"id": 3, "type": "comment", "by": "b", "text": "yo"}
    respx.get(f"{BASE_URL}/item/1.json").mock(return_value=httpx.Response(200, json=root))
    respx.get(f"{BASE_URL}/item/2.json").mock(return_value=httpx.Response(200, json=child))
    respx.get(f"{BASE_URL}/item/3.json").mock(return_value=httpx.Response(200, json=grandchild))
    async with Client(mcp) as client:
        res = await client.call_tool("get_comments", {"item_id": 1, "max_depth": 1})
    tree = res.structured_content["result"]
    assert tree[0]["id"] == 2
    assert tree[0]["replies"][0]["id"] == 3


async def test_fastapi_app_serves_mcp_over_http():
    request = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "test", "version": "1"},
        },
    }
    transport = httpx.ASGITransport(app=app)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=transport, base_url="http://localhost") as client,
    ):
        res = await client.post(
            "/mcp", json=request, headers={"Accept": "application/json, text/event-stream"}
        )
    assert res.status_code == 200
    assert f'"version":"{__version__}"' in res.text.replace(" ", "")
    assert "HackerNews" in res.text


@respx.mock
async def test_api_failures_reach_the_client_unmasked():
    respx.get(f"{BASE_URL}/item/1.json").mock(return_value=httpx.Response(500))
    async with Client(mcp) as client:
        with pytest.raises(ToolError, match="Request to 'item/1.json' failed"):
            await client.call_tool("get_item", {"item_id": 1})


@pytest.mark.parametrize(
    ("name", "args", "expected"),
    [
        ("daily_digest", {"category": "ask", "limit": 3}, ["category 'ask'", "limit 3"]),
        ("thread_summary", {"item_id": 8863, "max_depth": 4}, ["item 8863", "max_depth 4"]),
    ],
)
async def test_prompts_pass_their_arguments_to_the_agent(name, args, expected):
    async with Client(mcp) as client:
        res = await client.get_prompt(name, args)
    for fragment in expected:
        assert fragment in res.messages[0].content.text


@respx.mock
async def test_resources_read_as_json():
    _mock("askstories", [8863])
    _mock("item/8863", STORY)
    _mock("user/pg", {"id": "pg", "karma": 5})
    story = {**STORY, "hn_url": "https://news.ycombinator.com/item?id=8863"}
    expected = {
        "hn://stories/ask": [story],
        "hn://item/8863": story,
        "hn://user/pg": {
            "id": "pg",
            "karma": 5,
            "hn_url": "https://news.ycombinator.com/user?id=pg",
        },
    }
    async with Client(mcp) as client:
        for uri, payload in expected.items():
            contents = await client.read_resource(uri)
            assert json.loads(contents[0].text) == payload, uri


@respx.mock
async def test_get_stories_tool_applies_category_offset_and_limit():
    _mock("jobstories", [1, 2, 3])
    _mock("item/2", {"id": 2, "type": "job"})
    async with Client(mcp) as client:
        res = await client.call_tool("get_stories", {"category": "job", "offset": 1, "limit": 1})
    assert [story.id for story in res.data] == [2]


@respx.mock
async def test_get_comments_tool_applies_its_limits():
    _mock("item/1", {"id": 1, "type": "story", "kids": [2, 3, 4]})
    _mock("item/3", {"id": 3, "type": "comment", "kids": [5]})
    args = {"item_id": 1, "offset": 1, "max_per_level": 1, "max_depth": 0}
    async with Client(mcp) as client:
        res = await client.call_tool("get_comments", args)
    tree = res.structured_content["result"]
    assert [comment["id"] for comment in tree] == [3]
    assert tree[0]["replies"] == []


@pytest.mark.parametrize(
    ("tool", "args", "field"),
    [
        ("get_stories", {}, "text"),
        ("get_item", {"item_id": 1}, "text"),
        ("get_items", {"item_ids": [1]}, "text"),
        ("get_comments", {"item_id": 9}, "text"),
        ("get_user", {"username": "pg"}, "about"),
    ],
)
@respx.mock
async def test_strip_html_is_opt_in_on_every_text_tool(tool, args, field):
    _mock("topstories", [1])
    _mock("item/9", {"id": 9, "type": "story", "kids": [1]})
    _mock("item/1", {"id": 1, "type": "comment", "text": "<i>a</i> &amp; b"})
    _mock("user/pg", {"id": "pg", "about": "<i>a</i> &amp; b"})

    async def value(**extra):
        res = await client.call_tool(tool, {**args, **extra})
        result = res.structured_content
        result = result.get("result", result)
        return (result[0] if isinstance(result, list) else result)[field]

    async with Client(mcp) as client:
        assert await value() == "<i>a</i> &amp; b"
        assert await value(strip_html=True) == "a & b"


@respx.mock
async def test_live_tools_return_the_api_values():
    _mock("maxitem", 42)
    _mock("updates", {"items": [1, 2], "profiles": ["pg"]})
    async with Client(mcp) as client:
        max_item = await client.call_tool("get_max_item_id", {})
        updates = await client.call_tool("get_updates", {})
    assert max_item.data == 42
    assert updates.structured_content == {"items": [1, 2], "profiles": ["pg"]}


@respx.mock
async def test_get_items_rejects_oversized_batch_before_any_request():
    # Answer every request, so only the batch limit can raise.
    respx.get(url__startswith=BASE_URL).mock(return_value=httpx.Response(200, json=None))
    async with Client(mcp) as client:
        with pytest.raises(ToolError):
            await client.call_tool("get_items", {"item_ids": list(range(101))})
    assert respx.calls.call_count == 0


@respx.mock
async def test_strip_html_keeps_full_link_addresses():
    link = (
        '<a href="https:&#x2F;&#x2F;example.com&#x2F;long&#x2F;path" rel="nofollow">'
        "https:&#x2F;&#x2F;example.com&#x2F;lo...</a>"
    )
    _mock("item/1", {"id": 1, "type": "story", "kids": [2]})
    _mock("item/2", {"id": 2, "type": "comment", "text": link})
    async with Client(mcp) as client:
        res = await client.call_tool("get_comments", {"item_id": 1, "strip_html": True})
    assert res.structured_content["result"][0]["text"] == "https://example.com/long/path"
