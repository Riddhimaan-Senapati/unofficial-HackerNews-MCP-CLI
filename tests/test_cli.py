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
from unittest import mock

import httpx
import pytest
import respx

from hn import __version__
from hn.cli import app
from hn.client import BASE_URL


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
    assert result.exit_code == 2
    assert "200" in result.output


def test_stories_limit_capped_per_category():
    result = runner.invoke(app, ["stories", "ask", "--limit", "250"])
    assert result.exit_code == 2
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


def test_short_help_flag():
    result = runner.invoke(app, ["-h"])
    assert result.exit_code == 0
    assert "stories" in result.output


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


def test_interrupt_exits_130(monkeypatch):
    async def interrupted(operation):
        raise KeyboardInterrupt

    monkeypatch.setattr("hn.cli._with_client", interrupted)
    result = runner.invoke(app, ["item", "1"])
    assert result.exit_code == 130
    assert "Traceback" not in result.output


def test_timeout_reads_env_var(monkeypatch):
    seen = {}

    async def capture(operation):
        from hn.cli import _state

        seen["timeout"] = _state["timeout"]

    monkeypatch.setattr("hn.cli._with_client", capture)
    runner.invoke(app, ["max-item"], env={"HN_TIMEOUT": "2.5"})
    assert seen["timeout"] == 2.5


@respx.mock
def test_items_reads_ids_from_stdin_in_order():
    for i in (2, 1):
        respx.get(f"{BASE_URL}/item/{i}.json").mock(
            return_value=httpx.Response(200, json={"id": i, "type": "story", "title": f"t{i}"})
        )
    result = runner.invoke(app, ["items", "-", "--json"], input="2\n1\n")
    assert result.exit_code == 0
    assert [i["id"] for i in json.loads(result.stdout)] == [2, 1]


def test_items_rejects_non_integer_ids():
    result = runner.invoke(app, ["items", "abc"])
    assert result.exit_code == 2


def test_items_rejects_oversized_batch():
    result = runner.invoke(app, ["items", *map(str, range(101))])
    assert result.exit_code == 2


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
