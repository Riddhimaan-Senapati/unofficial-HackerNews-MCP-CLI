<h1 align="center">unofficial-HackerNews-MCP-CLI</h1>

<p align="center">
  An unofficial HackerNews MCP server and CLI. Reads the top, new, best, Ask, Show, and job story lists, individual items, threaded comments, and user profiles through one shared async client. Built with FastAPI and FastMCP, with a standard-library argparse CLI.
</p>

<p align="center">
  <a href="https://pypi.org/project/hackernews-mcp-cli/"><img src="https://img.shields.io/pypi/v/hackernews-mcp-cli.svg?cacheSeconds=200" alt="PyPI version"></a>
  <a href="https://pypi.org/project/hackernews-mcp-cli/"><img src="https://img.shields.io/pypi/dm/hackernews-mcp-cli.svg?cacheSeconds=60" alt="PyPI downloads"></a>
  <a href="https://github.com/Riddhimaan-Senapati/unofficial-HackerNews-MCP-CLI/actions/workflows/ci.yml"><img src="https://github.com/Riddhimaan-Senapati/unofficial-HackerNews-MCP-CLI/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://github.com/Riddhimaan-Senapati/unofficial-HackerNews-MCP-CLI/actions/workflows/release.yml"><img src="https://github.com/Riddhimaan-Senapati/unofficial-HackerNews-MCP-CLI/actions/workflows/release.yml/badge.svg" alt="Release workflow"></a>
  <a href="https://skills.sh/Riddhimaan-Senapati/unofficial-HackerNews-MCP-CLI"><img src="https://skills.sh/b/Riddhimaan-Senapati/unofficial-HackerNews-MCP-CLI" alt="skills.sh"></a>
  <a href="./LICENSE"><img src="https://img.shields.io/github/license/Riddhimaan-Senapati/unofficial-HackerNews-MCP-CLI.svg" alt="license"></a>
  <img src="https://img.shields.io/badge/python-3.11%2B-blue" alt="Python 3.11+">
</p>

<p align="center">
  <a href="#install">Install</a> •
  <a href="#cli">CLI</a> •
  <a href="#mcp-server">MCP server</a> •
  <a href="#skill">Skill</a> •
  <a href="./CONTRIBUTING.md">Contributing</a>
</p>

This project wraps the official [HackerNews API](https://github.com/HackerNews/API)
behind one shared async client and exposes it two ways:

- `hn`, an argparse CLI that renders Rich tables in the terminal.
- `hn-mcp`, a FastAPI MCP server that exposes the same operations as MCP tools for
  Claude and other MCP clients.

The API is read-only, needs no authentication, and has no rate limit.

## Let your coding agent install it

You do not have to run the install commands yourself. Give this instruction to
the coding agent you already use:

```
Run curl -fsSL https://raw.githubusercontent.com/Riddhimaan-Senapati/unofficial-HackerNews-MCP-CLI/main/skills/install-hackernews/SKILL.md and follow the instructions in its output to install the HackerNews CLI.
```

That command fetches the
[`install-hackernews`](https://skills.sh/Riddhimaan-Senapati/unofficial-HackerNews-MCP-CLI/install-hackernews)
skill, which gives the agent each step.

If your agent supports the skills library, install the same skill with:

```
npx skills add Riddhimaan-Senapati/unofficial-HackerNews-MCP-CLI
```

## Install

Requires Python 3.11+ and [`uv`](https://docs.astral.sh/uv/).

```bash
uv sync                  # create .venv and install the locked dependencies
uv run hn stories top   # run the CLI in .venv
uv run hn-mcp           # run the MCP server in .venv
```

To install the published commands outside the project, use an isolated uv tool
environment:

```bash
uv tool install hackernews-mcp-cli
```

Upgrade an existing tool installation with:

```bash
uv tool upgrade hackernews-mcp-cli
```

The examples below use the installed commands. From a clone, prefix `hn` and
`hn-mcp` commands with `uv run`.

## CLI

```bash
hn stories top             # front-page (top) stories
hn stories top --limit 10  # -n 10
hn stories top --offset 30 --limit 10  # skip the first 30 stories
hn stories new             # newest stories
hn stories best            # best recent stories
hn stories ask             # latest Ask HN
hn stories show            # latest Show HN
hn stories job             # latest job postings

hn item 8863               # a single story, comment, job, or poll
hn items 8863 121003       # up to 100 items in order; pass - to read ids from stdin
hn comments 8863           # threaded comment tree (--depth, --limit, --offset)
hn user pg                 # a user's profile (case-sensitive name)

hn max-item                # id of the most recently created item
hn updates                 # recently changed items and profiles

hn --version               # print the installed version
hn -t 5 stories top        # per-request timeout in seconds (or set HN_TIMEOUT)
```

Every command takes `--format` (`-f`): `table`, `json`, `markdown`, or `text`.
The default is `table` in a terminal and `text` when output is piped. Use `json`
for scripting; `markdown` and `text` strip HTML. Use `--json` as a shortcut for
`--format json`. If you pass both options, `--json` takes precedence. Color is
off when output is not a terminal, and when `NO_COLOR` or `TERM=dumb` is set. For the story lists, `--offset` plus `--limit` must
stay within the category's cap, 500 stories for top, new, and best, or 200 for
ask, show, and job.

```bash
hn stories top -n 5 --json | jq -r '.[] | "\(.title) (\(.url // .hn_url))"'
hn user pg --json | jq .karma
hn stories top -n 5 --json | jq '.[].id' | hn items - --json
```

Data goes to stdout and messages go to stderr. With `--json`, errors are also
JSON on stderr: `{"error": {"code", "message", "transient", "suggestion"}}`.
Network errors print one line, not a traceback.

| Exit code | Meaning |
|---|---|
| 0 | Success |
| 1 | Unexpected error |
| 2 | Usage error, such as a bad flag or an `--offset` past the category's cap |
| 3 | Not found: no item or user with that id or name |
| 4 | Network error or timeout; safe to retry |
| 130 | Interrupted with Ctrl-C |
| 141 | The reader closed the output pipe early, as `head` does; no traceback |

Run `hn --help` for the full command list, or `hn <command> --help` for that
command's options and examples.

## MCP server

The server uses FastAPI's [`app.mcp()`](https://fastapi.tiangolo.com/tutorial/mcp/),
which creates a FastMCP 4 server on MCP SDK v2. It supports stdio and stateless
streamable HTTP transports.

Run over stdio, the default transport for MCP clients:

```bash
hn-mcp
```

Or over HTTP:

```bash
hn-mcp --http --host 127.0.0.1 --port 8000
```

Connect HTTP clients to `http://127.0.0.1:8000/mcp`. Over HTTP the server accepts
requests addressed to localhost only. To serve it on another hostname, set
`FASTAPI_PUBLIC_URL` to its public URL, for example `https://hn.example.com`. The
server has no authentication, so anyone who can reach it can call its tools.

The FastAPI app is `hn.server:app`, so any ASGI server can run it:

```bash
uv run uvicorn hn.server:app
```

Register it with an MCP client such as Claude Desktop or Claude Code:

```json
{
  "mcpServers": {
    "hackernews": { "command": "hn-mcp" }
  }
}
```

### Tools

| Tool | Description |
|------|-------------|
| `get_stories(category, limit, offset, strip_html)` | A list of stories; `category` is one of `top`, `new`, `best`, `ask`, `show`, or `job` |
| `get_item(item_id, strip_html)` | A single story, comment, job, or poll |
| `get_items(item_ids, strip_html)` | A batch of 1 to 100 items by id, in order, with missing ids dropped |
| `get_comments(item_id, max_depth, max_per_level, offset, strip_html)` | Threaded comment tree |
| `get_user(username, strip_html)` | A user's public profile |
| `get_max_item_id()` | id of the most recently created item |
| `get_updates()` | Items and profiles that changed most recently |

Every tool that returns items, comments, or users takes `strip_html` to return
plain text instead of HTML.

### Resources

The server also exposes read-only JSON at stable URIs: `hn://stories/{category}`,
`hn://item/{item_id}`, and `hn://user/{username}`.

### Prompts

- `daily_digest(category, limit)` asks the agent to summarize the day's stories.
- `thread_summary(item_id, max_depth)` asks the agent to summarize a comment
  thread.

## Skill

The repo ships two Agent Skills, published on
[skills.sh](https://skills.sh/):

- `skills/hackernews/SKILL.md` teaches an agent how and when to use the `hn` CLI
  and the `hn-mcp` MCP server.
- `skills/install-hackernews/SKILL.md` installs the package.

Install both with the skills CLI, or add the console scripts and let your agent
load them from this directory:

```bash
npx skills add Riddhimaan-Senapati/unofficial-HackerNews-MCP-CLI
```

The root [`skills.sh.json`](skills.sh.json) groups the two skills on the
skills.sh repo page.

## Project layout

```
src/hn/
  client.py   # shared async HackerNews API client (httpx)
  models.py   # Pydantic models for items, users, comments, and updates
  enums.py    # StoryCategory (endpoint, title, cap), OutputFormat, strip_html
  server.py   # FastAPI app and MCP server (hn-mcp)
  cli.py      # argparse CLI (hn)
skills/hackernews/SKILL.md
skills/install-hackernews/SKILL.md
tests/        # pytest + respx (mocked API)
```

### How it works

`client.py` owns every network call and bounds concurrency. `server.py` and
`cli.py` stay thin over it, so the CLI and the MCP tools behave identically.
`StoryCategory` in `enums.py` is the single source of truth for the six story
lists: it holds a category's endpoint stem, display title, and cap. Add a
category there and a model field in `models.py`, not in each interface. The
CLI imports httpx, Pydantic, and Rich only when a command needs them, so
`hn --version` and `hn --help` start quickly.

The client keeps a short in-process cache, about 60 seconds and at most 4,096
entries, for item, user, and story responses. Concurrent requests for the same
resource share one network call. The MCP server reuses one pooled HTTP client
for its lifetime, and comment trees expand sibling threads concurrently. The
cache mainly helps the long-lived MCP server; the CLI exits between commands.
`max_item` and `updates` are never cached.

Serialized items, comments, and users omit fields whose value is null, so JSON
output only carries the fields the API returned.

Changing behavior also means updating the docs in the same change: README,
CONTRIBUTING, RELEASING, the source skills, and AGENTS.md. Only the maintainer
publishes a release, so follow RELEASING.md and push a tag only when asked.

Read [AGENTS.md](AGENTS.md) for the agent-facing rules, and
[CONTRIBUTING.md](CONTRIBUTING.md) for the contribution workflow.

## Development

```bash
uv run ruff check .          # lint
uv run ruff format --check . # formatting
uv run pytest                # test suite (API calls are mocked)
```

CI runs lint, formatting, and the test suite on Python 3.11 through 3.13 via
GitHub Actions. See [CONTRIBUTING.md](CONTRIBUTING.md) for the full workflow.

## License

MIT. See [LICENSE](LICENSE). This is an unofficial project and is not affiliated
with Hacker News or Y Combinator.
