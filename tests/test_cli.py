"""Tests for the argparse CLI, exercising the non-interactive path and output formats."""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
from collections.abc import Callable, Sequence
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import dataclass
from importlib.metadata import version
from unittest import mock

import httpx
import pytest
import respx

from hn.cli import _console, app
from hn.client import BASE_URL

SHORTENED_LINK = (
    '<a href="https:&#x2F;&#x2F;example.com&#x2F;long&#x2F;path" rel="nofollow">'
    "https:&#x2F;&#x2F;example.com&#x2F;lo...</a>"
)


@dataclass
class Result:
    exit_code: int
    stdout: str
    stderr: str

    @property
    def output(self) -> str:
        return self.stdout + self.stderr


class CliRunner:
    def invoke(
        self,
        entry: Callable[[Sequence[str]], int],
        args: Sequence[str],
        *,
        env: dict[str, str] | None = None,
        input: str = "",
    ) -> Result:
        out, err = io.StringIO(), io.StringIO()
        with (
            mock.patch.dict(os.environ, env or {}),
            mock.patch("sys.stdin", io.StringIO(input)),
            redirect_stdout(out),
            redirect_stderr(err),
        ):
            try:
                code = entry(list(args))
            except SystemExit as e:
                code = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
        return Result(code, out.getvalue(), err.getvalue())


runner = CliRunner()


@pytest.fixture
def narrow_terminal(monkeypatch):
    """Render tables 30 columns wide. The console is cached, so rebuild it on both sides."""
    monkeypatch.setenv("COLUMNS", "30")
    _console.cache_clear()
    yield
    _console.cache_clear()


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


@respx.mock
def test_wrapped_replies_keep_their_indent(narrow_terminal):
    items = {
        1: {"id": 1, "type": "story", "kids": [2]},
        2: {"id": 2, "type": "comment", "by": "alice", "text": "Root", "kids": [3]},
        3: {
            "id": 3,
            "type": "comment",
            "by": "bob",
            "text": "one two three four five six seven eight nine ten<p>[b]last[/b]",
            "kids": [4],
        },
        4: {
            "id": 4,
            "type": "comment",
            "by": "carol",
            "text": "alpha beta gamma delta epsilon zeta",
        },
    }
    for item_id, item in items.items():
        respx.get(f"{BASE_URL}/item/{item_id}.json").mock(
            return_value=httpx.Response(200, json=item)
        )

    result = runner.invoke(app, ["comments", "1", "--depth", "2", "--format", "table"])

    assert result.exit_code == 0
    assert [line.rstrip() for line in result.stdout.splitlines()] == [
        "alice | -",
        "Root",
        "",
        "  bob | -",
        "  one two three four five six",
        "  seven eight nine ten",
        "",
        "  [b]last[/b]",
        "",
        "    carol | -",
        "    alpha beta gamma delta",
        "    epsilon zeta",
        "",
    ]


@respx.mock
def test_piped_output_defaults_to_plain_text():
    respx.get(f"{BASE_URL}/topstories.json").mock(return_value=httpx.Response(200, json=[8863]))
    respx.get(f"{BASE_URL}/item/8863.json").mock(
        return_value=httpx.Response(200, json={"id": 8863, "type": "story", "title": "Dropbox"})
    )
    result = runner.invoke(app, ["stories", "top", "--limit", "1"])
    assert result.exit_code == 0
    assert "1. Dropbox" in result.stdout
    assert "┃" not in result.stdout


@respx.mock
def test_missing_item_exits_3():
    respx.get(f"{BASE_URL}/item/1.json").mock(return_value=httpx.Response(200, json=None))
    result = runner.invoke(app, ["item", "1"])
    assert result.exit_code == 3
    assert result.stdout == ""


@respx.mock
def test_network_error_is_clean_and_exits_4():
    respx.get(f"{BASE_URL}/item/1.json").mock(side_effect=httpx.ConnectError("boom"))
    result = runner.invoke(app, ["item", "1"])
    assert result.exit_code == 4
    assert "Traceback" not in result.output
    assert "--timeout" in result.stderr


@respx.mock
def test_json_mode_reports_errors_as_json_on_stderr():
    respx.get(f"{BASE_URL}/item/1.json").mock(side_effect=httpx.ConnectError("boom"))
    result = runner.invoke(app, ["item", "1", "--json"])
    assert result.exit_code == 4
    assert result.stdout == ""
    error = json.loads(result.stderr)["error"]
    assert error["code"] == "network"
    assert error["transient"] is True


@respx.mock
def test_items_reads_ids_from_stdin_in_order():
    for i in (2, 1):
        respx.get(f"{BASE_URL}/item/{i}.json").mock(
            return_value=httpx.Response(200, json={"id": i, "type": "story", "title": f"t{i}"})
        )
    result = runner.invoke(app, ["items", "-", "--json"], input="2\n1\n")
    assert result.exit_code == 0
    assert [i["id"] for i in json.loads(result.stdout)] == [2, 1]


def test_cli_import_skips_heavy_dependencies():
    code = "import sys, hn.cli; print(sorted({'httpx', 'pydantic', 'rich'} & set(sys.modules)))"
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "[]"


def test_no_arguments_prints_help_and_exits_2():
    result = runner.invoke(app, [])
    assert result.exit_code == 2
    assert "COMMAND" in result.stderr


def test_invalid_timeout_env_is_a_usage_error():
    result = runner.invoke(app, ["max-item"], env={"HN_TIMEOUT": "soon"})
    assert result.exit_code == 2
    assert "HN_TIMEOUT" in result.stderr


def test_out_of_range_option_is_a_usage_error():
    result = runner.invoke(app, ["comments", "1", "--depth", "9"])
    assert result.exit_code == 2
    assert "between 0 and 5" in result.stderr


@respx.mock
def test_closed_output_pipe_exits_quietly():
    respx.get(f"{BASE_URL}/topstories.json").mock(return_value=httpx.Response(200, json=[1]))
    respx.get(f"{BASE_URL}/item/1.json").mock(
        return_value=httpx.Response(200, json={"id": 1, "type": "story", "title": "t"})
    )
    read_fd, write_fd = os.pipe()
    os.close(read_fd)
    saved = os.dup(1)
    os.dup2(write_fd, 1)
    try:
        with open(1, "w", closefd=False) as closed_stdout, mock.patch("sys.stdout", closed_stdout):
            code = app(["stories", "top", "-n", "1", "--json"])
    finally:
        os.dup2(saved, 1)
        os.close(saved)
        os.close(write_fd)
    assert code == 141


def test_version_matches_the_installed_package():
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert result.stdout == f"hn, version {version('hackernews-mcp-cli')}\n"


@respx.mock
def test_stories_table_shows_each_field():
    respx.get(f"{BASE_URL}/topstories.json").mock(return_value=httpx.Response(200, json=[8863]))
    respx.get(f"{BASE_URL}/item/8863.json").mock(
        return_value=httpx.Response(
            200,
            json={
                "id": 8863,
                "type": "story",
                "by": "dhouston",
                "title": "Dropbox [beta]",
                "score": 104,
                "descendants": 71,
            },
        )
    )
    result = runner.invoke(app, ["stories", "top", "--limit", "1", "--format", "table"])
    assert result.exit_code == 0
    row = next(line for line in result.stdout.splitlines() if "Dropbox" in line)
    cells = [cell.strip() for cell in row.strip("│").split("│")]
    assert cells == ["1", "Dropbox [beta]", "104", "dhouston", "71", "-", "8863"]


@respx.mock
def test_json_shortcut_overrides_format_on_every_command():
    story = {"id": 1, "type": "story", "kids": [2]}
    comment = {"id": 2, "type": "comment", "by": "a", "text": "<i>hi</i>"}
    story_out = {**story, "hn_url": "https://news.ycombinator.com/item?id=1"}
    comment_out = {
        "id": 2,
        "by": "a",
        "text": "<i>hi</i>",
        "replies": [],
        "hn_url": "https://news.ycombinator.com/item?id=2",
    }
    responses = {
        "topstories": [1],
        "item/1": story,
        "item/2": comment,
        "user/pg": {"id": "pg", "karma": 5},
        "maxitem": 3,
        "updates": {"items": [3], "profiles": ["pg"]},
    }
    for path, payload in responses.items():
        respx.get(f"{BASE_URL}/{path}.json").mock(return_value=httpx.Response(200, json=payload))

    expected = {
        ("stories", "top"): [story_out],
        ("item", "1"): story_out,
        ("items", "1"): [story_out],
        ("comments", "1"): [comment_out],
        ("user", "pg"): {
            "id": "pg",
            "karma": 5,
            "hn_url": "https://news.ycombinator.com/user?id=pg",
        },
        ("max-item",): {"max_item_id": 3},
        ("updates",): {"items": [3], "profiles": ["pg"]},
    }
    for command, payload in expected.items():
        result = runner.invoke(app, [*command, "--format", "text", "--json"])
        assert result.exit_code == 0, result.output
        assert json.loads(result.stdout) == payload, command


@pytest.mark.parametrize(
    ("category", "endpoint", "cap"),
    [
        ("top", "topstories", 500),
        ("new", "newstories", 500),
        ("best", "beststories", 500),
        ("ask", "askstories", 200),
        ("show", "showstories", 200),
        ("job", "jobstories", 200),
    ],
)
@respx.mock
def test_each_category_reads_its_own_list_up_to_its_cap(category: str, endpoint: str, cap: int):
    route = respx.get(f"{BASE_URL}/{endpoint}.json").mock(return_value=httpx.Response(200, json=[]))

    at_cap = runner.invoke(app, ["stories", category, "--offset", str(cap - 1), "--limit", "1"])
    assert at_cap.exit_code == 0
    assert route.call_count == 1

    past_cap = runner.invoke(app, ["stories", category, "--offset", str(cap), "--limit", "1"])
    assert past_cap.exit_code == 2
    assert f"hn stories {category} --limit {cap}" in past_cap.stderr
    assert route.call_count == 1


@pytest.mark.parametrize(
    ("args", "env", "seconds"),
    [
        (["max-item"], {}, 10.0),
        (["max-item"], {"HN_TIMEOUT": "2.5"}, 2.5),
        (["--timeout", "4", "max-item"], {"HN_TIMEOUT": "2.5"}, 4.0),
    ],
)
@respx.mock
def test_timeout_reaches_the_request(args, env, seconds, monkeypatch):
    monkeypatch.delenv("HN_TIMEOUT", raising=False)
    route = respx.get(f"{BASE_URL}/maxitem.json").mock(return_value=httpx.Response(200, json=1))
    result = runner.invoke(app, args, env=env)
    assert result.exit_code == 0
    assert route.calls.last.request.extensions["timeout"]["read"] == seconds


@respx.mock
def test_interrupt_during_a_request_exits_130():
    def interrupt(request):
        raise KeyboardInterrupt

    respx.get(f"{BASE_URL}/item/1.json").mock(side_effect=interrupt)
    result = runner.invoke(app, ["item", "1"])
    assert result.exit_code == 130
    assert result.stdout == ""


@pytest.mark.parametrize(
    ("args", "stdin"),
    [(["abc"], ""), ([str(i) for i in range(101)], ""), (["-"], "")],
    ids=["non-integer", "over-100", "empty-stdin"],
)
@respx.mock
def test_items_rejects_bad_ids_before_any_request(args: list[str], stdin: str):
    result = runner.invoke(app, ["items", *args], input=stdin)
    assert result.exit_code == 2
    assert respx.calls.call_count == 0


@pytest.mark.parametrize("fmt", ["table", "text", "markdown"])
@respx.mock
def test_shortened_links_show_the_full_address(fmt: str):
    responses = {
        "item/1": {"id": 1, "type": "story", "text": SHORTENED_LINK, "kids": [2]},
        "item/2": {"id": 2, "type": "comment", "by": "a", "text": SHORTENED_LINK},
        "user/pg": {"id": "pg", "about": SHORTENED_LINK},
    }
    for path, payload in responses.items():
        respx.get(f"{BASE_URL}/{path}.json").mock(return_value=httpx.Response(200, json=payload))
    for command in (["item", "1"], ["comments", "1"], ["user", "pg"]):
        result = runner.invoke(app, [*command, "--format", fmt])
        assert "https://example.com/long/path" in result.stdout, command
