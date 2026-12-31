"""Command-line interface for the HackerNews API, built on argparse.

Examples::

    hn stories top              # front page
    hn stories ask --limit 5    # latest Ask HN
    hn item 8863                # a single item
    hn comments 8863            # threaded discussion
    hn user pg                  # a profile
    hn items 8863 121003        # several items at once
    hn stories top --json       # raw JSON for scripting

Exit codes: 0 success, 1 unexpected error, 2 usage error, 3 not found,
4 network error, 130 interrupted, 141 output pipe closed early.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from collections.abc import Callable, Iterator, Sequence
from datetime import UTC, datetime
from functools import cache
from typing import TYPE_CHECKING, Any, NoReturn

from . import __version__
from .enums import OutputFormat, StoryCategory, strip_html

if TYPE_CHECKING:
    from rich.console import Console
    from rich.table import Table

    from .client import HNClient
    from .models import Comment, Item, User

EXIT_USAGE = 2
EXIT_NOT_FOUND = 3
EXIT_NETWORK = 4
EXIT_INTERRUPTED = 130
EXIT_BROKEN_PIPE = 141
MAX_BATCH = 100
DEFAULT_TIMEOUT = 10.0
DOCS_URL = "https://github.com/Riddhimaan-Senapati/unofficial-HackerNews-MCP-CLI#readme"

_state: dict[str, Any] = {"timeout": DEFAULT_TIMEOUT, "json_errors": False}


@cache
def _console() -> Console:
    from rich.console import Console

    return Console()


@cache
def _err_console() -> Console:
    from rich.console import Console

    return Console(stderr=True)


def escape(text: str) -> str:
    from rich.markup import escape as rich_escape

    return rich_escape(text)


def _resolve_format(fmt: str | None, json_output: bool) -> OutputFormat:
    if json_output:
        resolved = OutputFormat.json
    elif fmt is None:
        resolved = OutputFormat.table if sys.stdout.isatty() else OutputFormat.text
    else:
        resolved = OutputFormat(fmt)
    _state["json_errors"] = resolved is OutputFormat.json
    return resolved


def _run(operation: Callable[[HNClient], Any]) -> Any:
    from .client import HNError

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
        _err_console().print("Interrupted.")
        raise SystemExit(EXIT_INTERRUPTED) from None


async def _with_client(operation: Callable[[HNClient], Any]) -> Any:
    from .client import HNClient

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
        _err_console().print(f"[bold red]Error:[/] {escape(message)}")
        if suggestion:
            _err_console().print(f"[dim]  {escape(suggestion)}[/]")
    raise SystemExit(code)


def _emit_json(obj: Any) -> None:
    _write(json.dumps(obj, default=_json_default))


def _json_default(o: Any) -> Any:
    if hasattr(o, "model_dump"):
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
    from rich.table import Table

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
        _console().print(_stories_table(category.title, stories))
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
    from rich.panel import Panel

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
    _console().print(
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
    from rich.padding import Padding

    def show(markup: str) -> None:
        _console().print(Padding(markup, (0, 0, 0, 2 * indent), expand=False))

    show(f"[green]{escape(node.by or '[deleted]')}[/] [dim]| {_relative_time(node.time)}[/]")
    text = _plain(node.text)
    if text:
        show(escape(text))
    _console().print()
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
        from rich.panel import Panel

        _console().print(Panel("\n".join(lines), title=escape(user.id), title_align="left"))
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


def _stories(args: argparse.Namespace) -> None:
    fmt = _resolve_format(args.format, args.json)
    category = StoryCategory(args.category)
    if args.offset + args.limit > category.max_limit:
        _fail(
            f"{category.title} hold at most {category.max_limit} stories.",
            f"hn stories {category.value} --limit {category.max_limit}",
            code=EXIT_USAGE,
            kind="usage",
        )
    stories_list = _run(lambda hn: hn.get_stories(category, limit=args.limit, offset=args.offset))
    _render_stories(stories_list, category, fmt)


def _item(args: argparse.Namespace) -> None:
    fmt = _resolve_format(args.format, args.json)
    result = _run(lambda hn: hn.get_item(args.item_id))
    if result is None:
        _fail(f"No item found with id {args.item_id}.", "hn stories top --json")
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


def _items(args: argparse.Namespace) -> None:
    fmt = _resolve_format(args.format, args.json)
    ids = _parse_ids(args.item_ids)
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


def _comments(args: argparse.Namespace) -> None:
    fmt = _resolve_format(args.format, args.json)
    tree = _run(
        lambda hn: hn.get_comments(
            args.item_id, max_depth=args.depth, max_per_level=args.limit, offset=args.offset
        )
    )
    _render_comments(tree, fmt)


def _user(args: argparse.Namespace) -> None:
    fmt = _resolve_format(args.format, args.json)
    result = _run(lambda hn: hn.get_user(args.username))
    if result is None:
        _fail(f"No user found with username '{args.username}'.", "hn user pg")
    _render_user(result, fmt)


def _max_item(args: argparse.Namespace) -> None:
    fmt = _resolve_format(args.format, args.json)
    result = _run(lambda hn: hn.get_max_item_id())
    if fmt is OutputFormat.json:
        _emit_json({"max_item_id": result})
        return
    _write(str(result))


def _updates(args: argparse.Namespace) -> None:
    fmt = _resolve_format(args.format, args.json)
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


def _int_range(lo: int, hi: int | None = None) -> Callable[[str], int]:
    def convert(text: str) -> int:
        try:
            value = int(text)
        except ValueError:
            raise argparse.ArgumentTypeError(f"'{text}' is not an integer") from None
        if value < lo or (hi is not None and value > hi):
            bound = f"between {lo} and {hi}" if hi is not None else f"at least {lo}"
            raise argparse.ArgumentTypeError(f"{value} is not {bound}")
        return value

    return convert


def _timeout(text: str) -> float:
    try:
        value = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"'{text}' is not a number") from None
    if value < 0.1:
        raise argparse.ArgumentTypeError(f"{value} is less than 0.1")
    return value


def _examples(*lines: str) -> str:
    return "examples:\n" + "\n".join(f"  {line}" for line in lines)


def _build_parser() -> argparse.ArgumentParser:
    formatter = argparse.RawDescriptionHelpFormatter
    parser = argparse.ArgumentParser(
        prog="hn",
        description="Unofficial HackerNews command-line client.",
        epilog=(
            "exit codes: 0 success, 1 unexpected error, 2 usage error, 3 not found,\n"
            "            4 network error, 130 interrupted, 141 output pipe closed\n\n"
            f"Docs and issues: {DOCS_URL}"
        ),
        formatter_class=formatter,
        allow_abbrev=False,
    )
    parser.add_argument("-V", "--version", action="version", version=f"hn, version {__version__}")
    parser.add_argument(
        "-t",
        "--timeout",
        type=_timeout,
        metavar="SECONDS",
        help=(
            f"seconds to wait for each API request (env: HN_TIMEOUT, default: {DEFAULT_TIMEOUT:g})"
        ),
    )

    output = argparse.ArgumentParser(add_help=False)
    output.add_argument(
        "-f",
        "--format",
        choices=[f.value for f in OutputFormat],
        help="output format; defaults to table in a terminal and text when piped",
    )
    output.add_argument("--json", action="store_true", help="shortcut for --format json")

    commands = parser.add_subparsers(title="commands", metavar="COMMAND")

    def command(
        name: str, summary: str, handler: Callable[[argparse.Namespace], None], examples: str
    ) -> argparse.ArgumentParser:
        sub = commands.add_parser(
            name,
            help=summary,
            description=summary,
            epilog=examples,
            parents=[output],
            formatter_class=formatter,
            allow_abbrev=False,
        )
        sub.set_defaults(handler=handler)
        return sub

    categories = [c.value for c in StoryCategory]
    sub = command(
        "stories",
        "Show stories from a category: top, new, best, ask, show, or job.",
        _stories,
        _examples(
            "hn stories top", "hn stories ask --limit 5", "hn stories job --offset 20 --json"
        ),
    )
    sub.add_argument("category", metavar="CATEGORY", choices=categories, help=", ".join(categories))
    sub.add_argument(
        "-n", "--limit", type=_int_range(1, 500), default=30, help="number of stories (default: 30)"
    )
    sub.add_argument(
        "--offset", type=_int_range(0), default=0, help="skip this many stories (default: 0)"
    )

    sub = command(
        "item",
        "Show a single item (story, comment, job, or poll).",
        _item,
        _examples("hn item 8863", "hn item 8863 --json"),
    )
    sub.add_argument("item_id", metavar="ID", type=_int_range(0), help="the numeric item id")

    sub = command(
        "items",
        f"Show up to {MAX_BATCH} items at once, in order, skipping ids that do not exist.",
        _items,
        _examples(
            "hn items 8863 121003", "hn stories top --json | jq '.[].id' | hn items - --json"
        ),
    )
    sub.add_argument(
        "item_ids",
        metavar="ID",
        nargs="+",
        help="item ids, or - to read whitespace-separated ids from stdin",
    )

    sub = command(
        "comments",
        "Show the threaded comment tree for an item.",
        _comments,
        _examples(
            "hn comments 8863", "hn comments 8863 --depth 2", "hn comments 8863 --format markdown"
        ),
    )
    sub.add_argument("item_id", metavar="ID", type=_int_range(0), help="id of the story or comment")
    sub.add_argument(
        "-d", "--depth", type=_int_range(0, 5), default=1, help="reply nesting depth (default: 1)"
    )
    sub.add_argument(
        "-n",
        "--limit",
        type=_int_range(1, 100),
        default=30,
        help="max comments per level (default: 30)",
    )
    sub.add_argument(
        "--offset",
        type=_int_range(0),
        default=0,
        help="skip this many top-level comments (default: 0)",
    )

    sub = command(
        "user",
        "Show a user's public profile.",
        _user,
        _examples("hn user pg", "hn user pg --json"),
    )
    sub.add_argument("username", metavar="USERNAME", help="the case-sensitive username")

    command(
        "max-item",
        "Show the id of the most recently created item.",
        _max_item,
        _examples("hn max-item", "hn max-item --json"),
    )
    command(
        "updates",
        "Show items and profiles that changed most recently.",
        _updates,
        _examples("hn updates", "hn updates --json"),
    )
    return parser


def app(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if getattr(args, "handler", None) is None:
        parser.print_help(sys.stderr)
        return EXIT_USAGE
    timeout = args.timeout
    if timeout is None:
        env = os.environ.get("HN_TIMEOUT")
        try:
            timeout = _timeout(env) if env else DEFAULT_TIMEOUT
        except argparse.ArgumentTypeError as e:
            parser.error(f"HN_TIMEOUT: {e}")
    _state["timeout"] = timeout
    _state["json_errors"] = False
    try:
        args.handler(args)
        sys.stdout.flush()
    except BrokenPipeError:
        devnull = os.open(os.devnull, os.O_WRONLY)
        os.dup2(devnull, sys.stdout.fileno())
        return EXIT_BROKEN_PIPE
    return 0


if __name__ == "__main__":
    sys.exit(app())
