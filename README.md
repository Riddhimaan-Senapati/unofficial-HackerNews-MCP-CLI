# unofficial-HackerNews-MCP-CLI

[![PyPI version](https://img.shields.io/pypi/v/hackernews-mcp-cli.svg?cacheSeconds=200)](https://pypi.org/project/hackernews-mcp-cli/)
[![CI](https://github.com/Riddhimaan-Senapati/unofficial-HackerNews-MCP-CLI/actions/workflows/ci.yml/badge.svg)](https://github.com/Riddhimaan-Senapati/unofficial-HackerNews-MCP-CLI/actions/workflows/ci.yml)
[![skills.sh](https://skills.sh/b/Riddhimaan-Senapati/unofficial-HackerNews-MCP-CLI)](https://skills.sh/Riddhimaan-Senapati/unofficial-HackerNews-MCP-CLI)
[![License](https://img.shields.io/github/license/Riddhimaan-Senapati/unofficial-HackerNews-MCP-CLI.svg)](LICENSE)

Read HackerNews from your terminal with `hn`, or give Claude and other MCP
clients access to it with `hn-mcp`. Both use the official
[HackerNews API](https://github.com/HackerNews/API), which is read-only and
doesn't need an API key.

## Install

You need Python 3.11+ and [uv](https://docs.astral.sh/uv/).

```bash
uv tool install hackernews-mcp-cli
```

To have a coding agent do it, install the skills and ask it to set up the
HackerNews CLI:

```bash
npx skills add Riddhimaan-Senapati/unofficial-HackerNews-MCP-CLI
```

## CLI

```bash
hn stories top --limit 10   # or new, best, ask, show, job
hn item 8863                # one story, comment, job, or poll
hn items 8863 121003        # several at once
hn comments 8863 --depth 2  # a comment thread
hn user pg                  # a profile (names are case-sensitive)
hn updates                  # recently changed items and profiles
hn max-item                 # the newest item id
```

You get tables in a terminal and plain text in a pipe. Add `--json` for scripts:

```bash
hn stories top -n 5 --json | jq -r '.[].title'
```

`hn --help` lists everything else. The [skill file](skills/hackernews/SKILL.md)
covers exit codes and JSON errors.

## MCP server

Add this to your MCP client's config:

```json
{
  "mcpServers": {
    "hackernews": { "command": "hn-mcp" }
  }
}
```

| Tool | Returns |
|------|---------|
| `get_stories` | Stories from the top, new, best, ask, show, or job list |
| `get_item` | One story, comment, job, or poll |
| `get_items` | Up to 100 items by id |
| `get_comments` | A comment thread with nested replies |
| `get_user` | A user's profile |
| `get_max_item_id` | The newest item id |
| `get_updates` | Recently changed items and profiles |

HackerNews text comes back as HTML. Pass `strip_html` to get plain text.

There are also two prompts, `daily_digest` and `thread_summary`, and JSON
resources at `hn://stories/{category}`, `hn://item/{item_id}`, and
`hn://user/{username}`.

### Over HTTP

```bash
hn-mcp --http --port 8000
```

Clients connect to `http://127.0.0.1:8000/mcp`. The server only accepts requests
for localhost unless you set `FASTAPI_PUBLIC_URL` to your public URL. It has no
authentication, so anyone who can reach it can use it.

It's a FastAPI app built with
[`app.mcp()`](https://fastapi.tiangolo.com/tutorial/mcp/), so you can also run
`hn.server:app` with any ASGI server.

## Development

```bash
uv sync
uv run hn stories top
uv run pytest
```

See [CONTRIBUTING.md](CONTRIBUTING.md) before opening a PR. [AGENTS.md](AGENTS.md)
explains how the code fits together.

## License

[MIT](LICENSE). Not affiliated with Hacker News or Y Combinator.
