"""Tests for the FastMCP server, exercised via an in-memory client."""

from __future__ import annotations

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


async def test_resources_and_prompts_registered():
    async with Client(mcp) as client:
        prompts = {p.name for p in await client.list_prompts()}
        templates = {t.uri_template for t in await client.list_resource_templates()}
    assert {"daily_digest", "thread_summary"} <= prompts
    assert any(t.startswith("hn://stories/") for t in templates)
    assert any(t.startswith("hn://item/") for t in templates)
    assert any(t.startswith("hn://user/") for t in templates)


async def test_daily_digest_prompt_renders_with_category():
    async with Client(mcp) as client:
        res = await client.get_prompt("daily_digest", {"category": "ask", "limit": 3})
    text = res.messages[0].content.text
    assert "ask" in text
    assert "3" in text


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
async def test_get_item_tool_strip_html():
    respx.get(f"{BASE_URL}/item/1.json").mock(
        return_value=httpx.Response(
            200, json={"id": 1, "type": "story", "title": "<b>Hi</b>", "text": "<p>yo</p>"}
        )
    )
    async with Client(mcp) as client:
        res = await client.call_tool("get_item", {"item_id": 1, "strip_html": True})
    assert res.data.title == "Hi"
    assert res.data.text == "yo"


@respx.mock
async def test_item_resource_reads_json():
    respx.get(f"{BASE_URL}/item/8863.json").mock(return_value=httpx.Response(200, json=STORY))
    async with Client(mcp) as client:
        contents = await client.read_resource("hn://item/8863")
    assert "My YC app: Dropbox" in contents[0].text


@respx.mock
async def test_get_stories_tool_adds_links():
    respx.get(f"{BASE_URL}/topstories.json").mock(return_value=httpx.Response(200, json=[8863]))
    respx.get(f"{BASE_URL}/item/8863.json").mock(return_value=httpx.Response(200, json=STORY))
    async with Client(mcp) as client:
        res = await client.call_tool("get_stories", {"category": "top", "limit": 1})
    assert res.data[0].title == "My YC app: Dropbox"
    assert res.data[0].hn_url == "https://news.ycombinator.com/item?id=8863"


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


async def test_get_items_rejects_oversized_batch():
    async with Client(mcp) as client:
        with pytest.raises(ToolError):
            await client.call_tool("get_items", {"item_ids": list(range(101))})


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
