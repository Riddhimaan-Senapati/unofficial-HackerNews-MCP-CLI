"""Typer CLI for the HackerNews API.

Examples::

    hn stories top              # front page
    hn stories ask --limit 5    # latest Ask HN
    hn item 8863                # a single item
    hn comments 8863            # threaded discussion
    hn user pg                  # a profile
    hn items 8863 121003        # several items at once
    hn stories top --json       # raw JSON for scripting

Exit codes: 0 success, 1 unexpected error, 2 usage error, 3 not found,
4 network error, 130 interrupted.
"""

from __future__ import annotations

import asyncio
import json
import sys
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from typing import Annotated, Any, NoReturn

import typer
from pydantic import BaseModel
from rich.console import Console
from rich.markup import escape
from rich.panel import Panel
from rich.table import Table

from . import __version__
from .client import HNClient, HNError
from .models import Comment, Item, OutputFormat, StoryCategory, User, strip_html

EXIT_USAGE = 2
EXIT_NOT_FOUND = 3
EXIT_NETWORK = 4
EXIT_INTERRUPTED = 130
MAX_BATCH = 100
DOCS_URL = "https://github.com/Riddhimaan-Senapati/unofficial-HackerNews-MCP-CLI#readme"

app = typer.Typer(
    add_completion=False,
    no_args_is_help=True,
    rich_markup_mode="rich",
    context_settings={"help_option_names": ["-h", "--help"]},
    epilog=f"Docs and issues: {DOCS_URL}",
)
console = Console()
err_console = Console(stderr=True)
_state: dict[str, Any] = {"timeout": 10.0, "json_errors": False}


def _version_callback(value: bool) -> None:
    if value:
        console.print(f"hn, version {__version__}")
        raise typer.Exit()


@app.callback()
def main(
    version: Annotated[
        bool,
        typer.Option(
            "--version", "-V", help="Show the version and exit.", callback=_version_callback
        ),
    ] = False,
    timeout: Annotated[
        float,
        typer.Option(
            "--timeout",
            "-t",
            min=0.1,
            envvar="HN_TIMEOUT",
            help="Seconds to wait for each API request.",
        ),
    ] = 10.0,
) -> None:
    """Unofficial HackerNews command-line client."""
    _state["timeout"] = timeout
    _state["json_errors"] = False


_FORMAT_OPT = Annotated[
    OutputFormat | None,
    typer.Option(
        "--format",
        "-f",
        help="Output format: table, json, markdown, or text. "
        "Defaults to table in a terminal and text when piped.",
        show_default=False,
    ),
]
_JSON_OPT = Annotated[
    bool,
    typer.Option("--json", help="Shortcut for --format json."),
]


def _resolve_format(fmt: OutputFormat | None, json_output: bool) -> OutputFormat:
    if json_output:
        fmt = OutputFormat.json
    elif fmt is None:
        fmt = OutputFormat.table if sys.stdout.isatty() else OutputFormat.text
    _state["json_errors"] = fmt is OutputFormat.json
    return fmt


def _run(operation: Callable[[HNClient], Any]) -> Any:
    try:
        return asyncio.run(_with_client(operation))
    except HNError as e:
        _fail(
            str(e),
            "Check your connection, or retry with a longer --timeout.",
            code=EXIT_NETWORK,
            kind="network",
            transient=True,
        )
    except KeyboardInterrupt:
        err_console.print("Interrupted.")
        raise typer.Exit(code=EXIT_INTERRUPTED) from None


async def _with_client(operation: Callable[[HNClient], Any]) -> Any:
    async with HNClient(timeout=_state["timeout"]) as hn:
        return await operation(hn)


def _write(text: str) -> None:
    sys.stdout.write(text.rstrip("\n") + "\n")


def _relative_time(ts: int | None) -> str:
    if ts is None:
        return "-"
    delta = datetime.now(UTC) - datetime.fromtimestamp(ts, tz=UTC)
    seconds = int(delta.total_seconds())
    if seconds < 60:
        return f"{seconds}s ago"
    if seconds < 3600:
        return f"{seconds // 60}m ago"
    if seconds < 86400:
        return f"{seconds // 3600}h ago"
    return f"{seconds // 86400}d ago"


def _fail(
    message: str,
    suggestion: str | None = None,
    *,
    code: int = EXIT_NOT_FOUND,
    kind: str = "not_found",
    transient: bool = False,
) -> NoReturn:
    if _state["json_errors"]:
        error = {"code": kind, "message": message, "transient": transient}
        if suggestion:
            error["suggestion"] = suggestion
        sys.stderr.write(json.dumps({"error": error}) + "\n")
    else:
        err_console.print(f"[bold red]Error:[/] {escape(message)}")
        if suggestion:
            err_console.print(f"[dim]  {escape(suggestion)}[/]")
    raise typer.Exit(code=code)


def _emit_json(obj: Any) -> None:
    _write(json.dumps(obj, default=_json_default))


def _json_default(o: Any) -> Any:
    if isinstance(o, BaseModel):
        return o.model_dump(exclude_none=True)
    raise TypeError(f"Object of type {type(o).__name__} is not JSON serializable")


def _plain(value: str | None) -> str:
    return strip_html(value) or ""


def _meta_text(item: Item) -> str:
    parts = []
    if item.score is not None:
        parts.append(f"{item.score} points")
    if item.by:
        parts.append(f"by {item.by}")
    if item.descendants is not None:
        parts.append(f"{item.descendants} comments")
    parts.append(_relative_time(item.time))
    return " | ".join(parts)


def _stories_table(title: str, stories: list[Item]) -> Table:
    table = Table(title=title, title_justify="left", expand=True, header_style="bold cyan")
    table.add_column("#", justify="right", style="dim", no_wrap=True)
    table.add_column("Title", style="bold", ratio=3)
    table.add_column("Score", justify="right", no_wrap=True)
    table.add_column("By", no_wrap=True)
    table.add_column("Cmts", justify="right", no_wrap=True)
    table.add_column("Age", justify="right", no_wrap=True, style="dim")
    table.add_column("ID", justify="right", style="dim", no_wrap=True)

    for i, s in enumerate(stories, start=1):
        title_text = escape(s.title or "(untitled)")
        link = s.url or s.hn_url or ""
        table.add_row(
            str(i),
            f"[link={link}]{title_text}[/link]",
            str(s.score if s.score is not None else "-"),
            escape(s.by or "-"),
            str(s.descendants if s.descendants is not None else "-"),
            _relative_time(s.time),
            str(s.id),
        )
    return table


def _render_stories(stories: list[Item], category: StoryCategory, fmt: OutputFormat) -> None:
    if fmt is OutputFormat.json:
        _emit_json(stories)
        return
    if not stories:
        _write(f"No stories found in {category.title}.")
        return
    if fmt is OutputFormat.table:
        console.print(_stories_table(category.title, stories))
        return
    if fmt is OutputFormat.markdown:
        lines = [f"# {category.title}", ""]
        for s in stories:
            link = s.url or s.hn_url or ""
            lines.append(f"- [{_plain(s.title) or '(untitled)'}]({link}) ({_meta_text(s)})")
        _write("\n".join(lines))
        return
    lines = []
    for i, s in enumerate(stories, start=1):
        lines.append(f"{i}. {_plain(s.title) or '(untitled)'}")
        link = s.url or s.hn_url or ""
        if link:
            lines.append(f"   {link}")
        lines.append(f"   {_meta_text(s)}")
    _write("\n".join(lines))


def _render_item(item: Item, fmt: OutputFormat) -> None:
    if fmt is OutputFormat.json:
        _emit_json(item)
        return
    if fmt is OutputFormat.table:
        _print_item_panel(item)
        return
    title = _plain(item.title) or f"{(item.type or 'item').title()} {item.id}"
    lines = [f"# {title}", "", _meta_text(item)]
    if item.url:
        lines.append(item.url)
    if item.hn_url:
        lines.append(item.hn_url)
    body = _plain(item.text)
    if body:
        lines.append("")
        lines.append(body)
    _write("\n".join(lines))


def _print_item_panel(item: Item) -> None:
    header = escape(item.title or f"{(item.type or 'item').title()} {item.id}")
    meta = " | ".join(
        part
        for part in [
            f"[cyan]{item.score} points[/]" if item.score is not None else "",
            f"by [green]{escape(item.by)}[/]" if item.by else "",
            _relative_time(item.time),
            f"{item.descendants} comments" if item.descendants is not None else "",
        ]
        if part
    )
    body_parts = []
    if item.url:
        body_parts.append(f"[link={item.url}]{escape(item.url)}[/link]")
    if item.text:
        body_parts.append(escape(_plain(item.text)))
    if item.hn_url:
        body_parts.append(f"[dim]{item.hn_url}[/dim]")
    console.print(
        Panel(
            "\n\n".join(body_parts),
            title=header,
            subtitle=meta,
            title_align="left",
            subtitle_align="left",
        )
    )


def _render_comments(tree: list[Comment], fmt: OutputFormat) -> None:
    if fmt is OutputFormat.json:
        _emit_json(tree)
        return
    if not tree:
        _write("No comments found.")
        return
    if fmt is OutputFormat.table:
        for node in tree:
            _print_comment(node, indent=0)
        return
    _write("\n".join(_comment_lines(tree, markdown=fmt is OutputFormat.markdown)))


def _comment_lines(tree: list[Comment], *, markdown: bool, indent: int = 0) -> Iterator[str]:
    pad = "  " * indent
    for node in tree:
        author = node.by or "[deleted]"
        if markdown:
            yield f"{pad}- {author} ({_relative_time(node.time)})"
            for line in _plain(node.text).splitlines():
                if line:
                    yield f"{pad}  > {line}"
        else:
            yield f"{pad}{author} ({_relative_time(node.time)})"
            for line in _plain(node.text).splitlines():
                yield f"{pad}{line}"
        yield from _comment_lines(node.replies, markdown=markdown, indent=indent + 1)


def _print_comment(node: Comment, indent: int) -> None:
    pad = "  " * indent
    console.print(
        f"{pad}[green]{escape(node.by or '[deleted]')}[/] [dim]| {_relative_time(node.time)}[/]"
    )
    text = _plain(node.text)
    if text:
        for line in text.splitlines():
            console.print(f"{pad}{escape(line)}")
    console.print()
    for reply in node.replies:
        _print_comment(reply, indent + 1)


def _render_user(user: User, fmt: OutputFormat) -> None:
    if fmt is OutputFormat.json:
        _emit_json(user)
        return
    created = (
        datetime.fromtimestamp(user.created, tz=UTC).strftime("%Y-%m-%d") if user.created else "-"
    )
    if fmt is OutputFormat.table:
        lines = [
            f"[bold]karma[/]: {user.karma if user.karma is not None else '-'}",
            f"[bold]created[/]: {created}",
            f"[bold]submissions[/]: {len(user.submitted) if user.submitted else 0}",
        ]
        if user.about:
            lines.append("")
            lines.append(escape(_plain(user.about)))
        if user.hn_url:
            lines.append(f"\n[dim]{user.hn_url}[/dim]")
        console.print(Panel("\n".join(lines), title=escape(user.id), title_align="left"))
        return
    out = [
        f"# {user.id}",
        "",
        f"karma: {user.karma if user.karma is not None else '-'}",
        f"created: {created}",
        f"submissions: {len(user.submitted) if user.submitted else 0}",
    ]
    if user.hn_url:
        out.append(user.hn_url)
    if user.about:
        out.extend(["", _plain(user.about)])
    _write("\n".join(out))


@app.command(
    epilog=(
        "Examples:\n"
        "  hn stories top\n"
        "  hn stories ask --limit 5\n"
        "  hn stories job --offset 20 --json"
    )
)
def stories(
    category: Annotated[
        StoryCategory, typer.Argument(help="Which list: top, new, best, ask, show, or job.")
    ],
    limit: Annotated[
        int, typer.Option("--limit", "-n", min=1, max=500, help="Number of stories.")
    ] = 30,
    offset: Annotated[int, typer.Option("--offset", min=0, help="Skip this many stories.")] = 0,
    fmt: _FORMAT_OPT = None,
    json_output: _JSON_OPT = False,
) -> None:
    """Show stories from a category: top, new, best, ask, show, or job."""
    fmt = _resolve_format(fmt, json_output)
    if offset + limit > category.max_limit:
        _fail(
            f"{category.title} hold at most {category.max_limit} stories.",
            f"hn stories {category.value} --limit {category.max_limit}",
            code=EXIT_USAGE,
            kind="usage",
        )
    stories_list = _run(lambda hn: hn.get_stories(category, limit=limit, offset=offset))
    _render_stories(stories_list, category, fmt)


@app.command(epilog="Examples:\n  hn item 8863\n  hn item 8863 --json")
def item(
    item_id: Annotated[int, typer.Argument(help="The numeric item id.")],
    fmt: _FORMAT_OPT = None,
    json_output: _JSON_OPT = False,
) -> None:
    """Show a single item (story, comment, job, or poll)."""
    fmt = _resolve_format(fmt, json_output)
    result = _run(lambda hn: hn.get_item(item_id))
    if result is None:
        _fail(f"No item found with id {item_id}.", "hn stories top --json")
    _render_item(result, fmt)


def _parse_ids(raw: list[str]) -> list[int]:
    tokens = sys.stdin.read().split() if raw == ["-"] else raw
    try:
        ids = [int(t) for t in tokens]
    except ValueError as e:
        _fail(
            f"Item ids must be integers: {e}.",
            "hn items 8863 121003",
            code=EXIT_USAGE,
            kind="usage",
        )
    if not 1 <= len(ids) <= MAX_BATCH:
        _fail(
            f"Pass between 1 and {MAX_BATCH} item ids (got {len(ids)}).",
            "hn items 8863 121003",
            code=EXIT_USAGE,
            kind="usage",
        )
    return ids


@app.command(
    epilog=(
        "Examples:\n"
        "  hn items 8863 121003\n"
        "  hn stories top --json | jq '.[].id' | hn items - --json"
    )
)
def items(
    item_ids: Annotated[
        list[str],
        typer.Argument(help="Item ids, or - to read whitespace-separated ids from stdin."),
    ],
    fmt: _FORMAT_OPT = None,
    json_output: _JSON_OPT = False,
) -> None:
    """Show up to 100 items at once, in order, skipping ids that do not exist."""
    fmt = _resolve_format(fmt, json_output)
    ids = _parse_ids(item_ids)
    found = _run(lambda hn: hn.get_items(ids))
    if fmt is OutputFormat.json:
        _emit_json(found)
        return
    if not found:
        _fail("None of those ids has an item.", "hn stories top")
    for i, it in enumerate(found):
        if i and fmt is not OutputFormat.table:
            _write("")
        _render_item(it, fmt)


@app.command(
    epilog=(
        "Examples:\n"
        "  hn comments 8863\n"
        "  hn comments 8863 --depth 2\n"
        "  hn comments 8863 --format markdown"
    )
)
def comments(
    item_id: Annotated[int, typer.Argument(help="Id of the story or comment.")],
    depth: Annotated[
        int, typer.Option("--depth", "-d", min=0, max=5, help="Reply nesting depth.")
    ] = 1,
    limit: Annotated[
        int, typer.Option("--limit", "-n", min=1, max=100, help="Max comments per level.")
    ] = 30,
    offset: Annotated[
        int, typer.Option("--offset", min=0, help="Skip this many top-level comments.")
    ] = 0,
    fmt: _FORMAT_OPT = None,
    json_output: _JSON_OPT = False,
) -> None:
    """Show the threaded comment tree for an item."""
    fmt = _resolve_format(fmt, json_output)
    tree = _run(
        lambda hn: hn.get_comments(item_id, max_depth=depth, max_per_level=limit, offset=offset)
    )
    _render_comments(tree, fmt)


@app.command(epilog="Examples:\n  hn user pg\n  hn user pg --json")
def user(
    username: Annotated[str, typer.Argument(help="The case-sensitive username.")],
    fmt: _FORMAT_OPT = None,
    json_output: _JSON_OPT = False,
) -> None:
    """Show a user's public profile."""
    fmt = _resolve_format(fmt, json_output)
    result = _run(lambda hn: hn.get_user(username))
    if result is None:
        _fail(f"No user found with username '{username}'.", "hn user pg")
    _render_user(result, fmt)


@app.command(epilog="Examples:\n  hn max-item\n  hn max-item --json")
def max_item(fmt: _FORMAT_OPT = None, json_output: _JSON_OPT = False) -> None:
    """Show the id of the most recently created item."""
    fmt = _resolve_format(fmt, json_output)
    result = _run(lambda hn: hn.get_max_item_id())
    if fmt is OutputFormat.json:
        _emit_json({"max_item_id": result})
        return
    _write(str(result))


@app.command(epilog="Examples:\n  hn updates\n  hn updates --json")
def updates(fmt: _FORMAT_OPT = None, json_output: _JSON_OPT = False) -> None:
    """Show items and profiles that changed most recently."""
    fmt = _resolve_format(fmt, json_output)
    result = _run(lambda hn: hn.get_updates())
    if fmt is OutputFormat.json:
        _emit_json(result)
        return
    _write(
        f"Changed items ({len(result.items)}): "
        + ", ".join(str(i) for i in result.items[:20])
        + (" ..." if len(result.items) > 20 else "")
    )
    _write(
        f"Changed profiles ({len(result.profiles)}): "
        + ", ".join(result.profiles[:20])
        + (" ..." if len(result.profiles) > 20 else "")
    )


if __name__ == "__main__":
    app()
