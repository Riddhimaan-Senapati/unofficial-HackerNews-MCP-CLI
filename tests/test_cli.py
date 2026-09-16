"""Tests for the Typer CLI, exercising the non-interactive path and output formats."""

from __future__ import annotations

import json

import httpx
import pytest
import respx
from typer.testing import CliRunner

from hn import __version__
from hn.cli import app
from hn.client import BASE_URL

runner = CliRunner()


def test_version():
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert __version__ in result.output


def test_help_lists_stories_command():
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "stories" in result.output


@respx.mock
def test_stories_table_happy_path():
    respx.get(f"{BASE_URL}/topstories.json").mock(return_value=httpx.Response(200, json=[8863]))
    respx.get(f"{BASE_URL}/item/8863.json").mock(
        return_value=httpx.Response(
            200,
            json={"id": 8863, "type": "story", "title": "My YC app: Dropbox", "score": 104},
        )
    )
    result = runner.invoke(app, ["stories", "top", "--limit", "1"])
    assert result.exit_code == 0
    assert "My YC app: Dropbox" in result.output


@respx.mock
def test_stories_json_is_serializable():
    respx.get(f"{BASE_URL}/topstories.json").mock(return_value=httpx.Response(200, json=[8863]))
    respx.get(f"{BASE_URL}/item/8863.json").mock(
        return_value=httpx.Response(
            200,
            json={"id": 8863, "type": "story", "title": "Dropbox", "score": 104},
        )
    )
    result = runner.invoke(app, ["stories", "top", "--limit", "1", "--format", "json"])
    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload[0]["hn_url"] == "https://news.ycombinator.com/item?id=8863"


@respx.mock
def test_json_shortcut_works_on_every_command():
    respx.get(f"{BASE_URL}/topstories.json").mock(return_value=httpx.Response(200, json=[700001]))
    respx.get(f"{BASE_URL}/item/700001.json").mock(
        return_value=httpx.Response(200, json={"id": 700001, "type": "story"})
    )
    respx.get(f"{BASE_URL}/item/700002.json").mock(
        return_value=httpx.Response(200, json={"id": 700002, "type": "story"})
    )
    respx.get(f"{BASE_URL}/user/json-shortcut.json").mock(
        return_value=httpx.Response(200, json={"id": "json-shortcut", "created": 1})
    )
    respx.get(f"{BASE_URL}/maxitem.json").mock(return_value=httpx.Response(200, json=700003))
    respx.get(f"{BASE_URL}/updates.json").mock(
        return_value=httpx.Response(200, json={"items": [700003], "profiles": []})
    )

    commands = [
        ["stories", "top", "--limit", "1", "--format", "text", "--json"],
        ["item", "700001", "--json"],
        ["comments", "700002", "--json"],
        ["user", "json-shortcut", "--json"],
        ["max-item", "--json"],
        ["updates", "--json"],
    ]

    for command in commands:
        result = runner.invoke(app, command)
        assert result.exit_code == 0, result.output
        json.loads(result.stdout)


@respx.mock
def test_stories_markdown_format():
    respx.get(f"{BASE_URL}/topstories.json").mock(return_value=httpx.Response(200, json=[8863]))
    respx.get(f"{BASE_URL}/item/8863.json").mock(
        return_value=httpx.Response(
            200, json={"id": 8863, "type": "story", "title": "Dropbox", "score": 104}
        )
    )
    result = runner.invoke(app, ["stories", "top", "--limit", "1", "--format", "markdown"])
    assert result.exit_code == 0
    assert result.stdout.startswith("# Top Stories")
    assert "[Dropbox](" in result.stdout


@respx.mock
def test_stories_text_format_strips_html():
    respx.get(f"{BASE_URL}/topstories.json").mock(return_value=httpx.Response(200, json=[8863]))
    respx.get(f"{BASE_URL}/item/8863.json").mock(
        return_value=httpx.Response(
            200, json={"id": 8863, "type": "story", "title": "<b>Dropbox</b>", "score": 104}
        )
    )
    result = runner.invoke(app, ["stories", "top", "--limit", "1", "--format", "text"])
    assert result.exit_code == 0
    assert "1. Dropbox" in result.stdout
    assert "<b>" not in result.stdout


def test_format_rejects_unknown_value():
    result = runner.invoke(app, ["stories", "top", "--format", "yaml"])
    assert result.exit_code != 0


def test_stories_offset_beyond_cap_fails():
    result = runner.invoke(app, ["stories", "ask", "--offset", "200", "--limit", "30"])
    assert result.exit_code == 1
    assert "200" in result.output


def test_stories_limit_capped_per_category():
    result = runner.invoke(app, ["stories", "ask", "--limit", "250"])
    assert result.exit_code == 1
    assert "200" in result.output
    assert "hn stories ask --limit 200" in result.output


def test_stories_requires_category():
    result = runner.invoke(app, ["stories"])
    assert result.exit_code != 0
    assert "CATEGORY" in result.output or "missing" in result.output.lower()


@pytest.mark.parametrize(
    ("fmt", "expected"),
    [
        (
            "text",
            "alice (-)\nRoot\n  bob (-)\n  Child\n    carol (-)\n    Leaf\n",
        ),
        (
            "markdown",
            "- alice (-)\n  > Root\n  - bob (-)\n    > Child\n    - carol (-)\n      > Leaf\n",
        ),
    ],
)
@respx.mock
def test_comments_nested_output(fmt: str, expected: str):
    items = {
        1: {"id": 1, "type": "story", "kids": [2]},
        2: {"id": 2, "type": "comment", "by": "alice", "text": "<p>Root</p>", "kids": [3]},
        3: {"id": 3, "type": "comment", "by": "bob", "text": "Child", "kids": [4]},
        4: {"id": 4, "type": "comment", "by": "carol", "text": "<i>Leaf</i>"},
    }
    for item_id, item in items.items():
        respx.get(f"{BASE_URL}/item/{item_id}.json").mock(
            return_value=httpx.Response(200, json=item)
        )

    result = runner.invoke(app, ["comments", "1", "--depth", "2", "--format", fmt])

    assert result.exit_code == 0
    assert result.stdout == expected
