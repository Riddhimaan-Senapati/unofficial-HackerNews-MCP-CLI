# AGENTS.md

Guidance for AI coding agents working in this repository. Follow these rules
unless the task says otherwise.

## What this is

A read-only client for the official HackerNews API. One shared async client
backs two entry points:

- `hn`, an argparse CLI (`src/hn/cli.py`) for the terminal.
- `hn-mcp`, a FastAPI app (`src/hn/server.py`) whose `app.mcp()` creates a
  FastMCP 4 server on MCP SDK v2. It exposes
  the same operations as MCP tools, read-only resources, and prompts.

The layers, in order:

- `src/hn/client.py` owns every network call. Keep the CLI and the server thin
  over it, so the two interfaces never drift. It handles the bounded concurrency,
  the API's `null` sentinel for missing resources, coalescing of concurrent
  requests for the same path, and a short, bounded in-process cache (about 60
  seconds, 4,096 entries) for item, user, and story responses. `max_item` and
  `updates` are never cached. `server.py` reuses one `HNClient` through
  `_hn()`, and the FastMCP lifespan closes it.
- `server.py` creates `mcp` with FastAPI's `app.mcp()`. Stdio runs `mcp.run()`, and
  `--http` serves `app` with uvicorn at `/mcp`. Keep `mask_error_details=False`:
  `app.mcp()` masks errors by default, which hides `HNError` messages from
  clients. FastAPI dependencies do not apply to MCP tools.
- Optional model fields use `exclude_if=_is_none` so null fields are omitted
  from output while the output schema stays typed. Add it to new optional
  fields too.
- `src/hn/models.py` holds the Pydantic models. `src/hn/enums.py` holds
  `StoryCategory`, `OutputFormat`, and `strip_html`; `models.py` re-exports
  them. `StoryCategory` is the single source of truth for the six story lists
  (its endpoint stem, display title, and story-list cap). Add a category in
  `enums.py` and a model field in `models.py`, not in each interface.
- Keep `hn` startup fast. `cli.py` imports only the standard library and
  `enums.py` at module level; import `rich`, `client.py`, and `models.py` inside the function
  that needs them, with type-only imports under `TYPE_CHECKING`. `enums.py`
  must not import pydantic, httpx, or rich. Check with
  `python -X importtime -c "import hn.cli"`.
- `src/hn/cli.py` does formatting and wire-up only. Every command takes
  `--format` (table in a terminal, text when piped), and `--json` is a shortcut
  for `--format json`. Report failures through `_fail` with the `EXIT_*` code
  that fits, never a traceback; `_run` already maps `HNError` to exit 4 and
  Ctrl-C to 130, and `app` maps a closed output pipe to 141. Keep the exit codes stable: scripts and agents depend on them. `src/hn/server.py`
  does the same over MCP and also exposes
  `hn://` resources and the `daily_digest` and `thread_summary` prompts.
- `skills/` holds the agent-facing skills and is the source of truth:
  `hackernews` for using the CLI and MCP server, and `install-hackernews` for
  installing them. The copies under `.claude/skills/` and `.agents/skills/` are
  local installs from the skills CLI; edit the source, not the copies. The root
  `skills-lock.json` records that install, and `skills.sh.json` groups the
  skills on the skills.sh repo page.

The tools, resources, and CLI are read-only by design. The API has no
authentication and no rate limit. Timestamps are Unix epoch seconds. The
`title`, `text`, and `about` fields contain HTML.

## Commands

```bash
uv sync                          # install dependencies
uv run hn stories top            # run the CLI
uv run hn-mcp                    # run the MCP server
uv run ruff check .              # lint
uv run ruff format .             # format (`ruff format --check .` in CI)
uv run pytest                    # tests, every API call mocked with respx
uv build                         # build dist/ artifacts (gitignored)
```

Upgrade and verify dependencies with uv:

```bash
uv lock --upgrade
uv sync --locked
uv tree --outdated --depth 1
```

Install the skill (regenerates the local copies and `skills-lock.json`):

```bash
npx skills add Riddhimaan-Senapati/unofficial-HackerNews-MCP-CLI
```

## Change rules

- When behavior changes, update the docs in the same change: `README.md`,
  `CONTRIBUTING.md`, `RELEASING.md`, `skills/`, `skills.sh.json`, and this
  file. Do not ship a behavior change without its doc update.
- Change the smallest file that solves the problem. Do not add a layer or an
  abstraction for one call site.
- Name the real command, flag, file, or symbol, not a description of it.
- Keep the CLI and the MCP server calling the same client methods. If a method
  changes in `client.py`, update both callers in that change.
- FastMCP 4 uses MCP SDK v2 field names. Use snake_case fields such as
  `uri_template`, and do not depend on the camelCase compatibility bridge.
- Add or update tests for behavior changes. Client and server tests mock the
  API with `respx`. CLI tests use the `CliRunner` in
  `tests/test_cli.py`, which calls `hn.cli.app(argv)` with redirected streams.
- Add a CLI command with `command(...)` in `_build_parser`, and use `_int_range`
  for bounded integers so range errors exit with code 2. Do not add a CLI
  framework dependency: argparse keeps startup fast.

## Release rule

- Do not bump the version, create a tag, or push a tag (`vX.Y.Z`) unless the
  user explicitly asks to publish. Publishing uploads to PyPI. Treat a version
  bump or a tag push as pending explicit instruction.
- When told to publish, follow `RELEASING.md`. Keep `pyproject.toml`,
  `src/hn/__init__.py`, and the bug-report placeholder version in sync. Run
  `uv build` and the checks, commit and push `main`, then tag and push.

## Writing style

Prose in this repository follows the poteto-mode standards. Apply these skills:

- `/technical-writing` and `/unslop` to any prose you write or edit.
- `/no-comments` before a review.
- `/unslop` in place of `/deslop` before a commit, since deslop is a
  cursor-team-kit skill and is not available in this opencode setup.

Rules to follow: plain words, active voice, instructions as commands, no em
dashes, no slashes between words in prose, serial commas, and the same name for
the same thing everywhere.
