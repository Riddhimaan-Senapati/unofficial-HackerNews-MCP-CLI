---
name: hackernews
description: >-
  Browse HackerNews with the `hn` CLI or its MCP server. Use for current story
  lists, items, comment threads, user profiles, updates, or JSON output for
  scripts.
license: MIT
---

# HackerNews CLI and MCP

A read-only client for the official HackerNews API
(https://github.com/HackerNews/API). It ships two entry points over one shared
async client, so both behave the same way:

- `hn`, an argparse CLI with Rich tables, for terminal use.
- `hn-mcp`, a FastAPI MCP server exposing the same operations as MCP tools, for
  MCP clients like Claude Desktop.

The API needs no authentication and has no rate limit. Timestamps are Unix
epoch seconds. The `title`, `text`, and `about` fields contain HTML.

## Setup

From the project root (uses `uv`):

```bash
uv sync
```

Run both commands through uv so they use the project's locked `.venv`:

```bash
uv run hn stories top
uv run hn-mcp
```

The examples below use installed commands. From a clone, prefix each command
with `uv run`.

## CLI usage

Every command takes `--format` (`-f`): `table`, `json`, `markdown`, or `text`.
The default is `table` in a terminal and `text` when output is piped. Use
`--json` as a shortcut for `--format json`. If you pass both options, `--json`
takes precedence. Markdown and text output strip HTML. `-t`/`--timeout` (or
`HN_TIMEOUT`) sets the per-request timeout in seconds.

Exit codes: 0 success, 1 unexpected error, 2 usage error, 3 not found, 4
network error (safe to retry), 130 interrupted, 141 output pipe closed early
(for example by `head`). With `--json`, errors are JSON
on stderr with `code`, `message`, `transient`, and `suggestion` keys.

### Story lists

```bash
hn stories top                 # front-page (top) stories, 30 by default
hn stories top --limit 10      # or -n 10
hn stories top --offset 30 --limit 10   # skip the first 30
hn stories new                 # newest stories
hn stories best                # best recent stories
hn stories ask                 # latest Ask HN posts
hn stories show                # latest Show HN posts
hn stories job                 # latest job postings
```

The top, new, and best lists draw from up to 500 stories. The ask, show, and job
lists draw from up to 200. `--offset` plus `--limit` must stay within the
category's cap, or the CLI exits with code 2 and a suggestion.

### A single item

```bash
hn item 8863           # story, comment, job, or poll by id
hn items 8863 121003   # up to 100 items in order, missing ids skipped
echo "8863 121003" | hn items - --json   # ids from stdin
```

### A comment thread

```bash
hn comments 8863               # top-level comments + one level of replies
hn comments 8863 --depth 2     # nest replies 2 levels deep (-d)
hn comments 8863 --limit 50    # up to 50 comments per level (-n)
hn comments 8863 --offset 10   # skip the first 10 top-level comments
```

`--depth 0` shows only top-level comments (no replies expanded). Depth is
capped at 5, and limit is capped at 100 per level. These caps bound the number
of API calls.

### A user

```bash
hn user pg             # profile: karma, account age, submission count, about
```

Usernames are **case-sensitive**.

### Live data

```bash
hn max-item            # id of the most recently created item
hn updates             # items and profiles that changed most recently
```

### Scripting examples

```bash
# Titles + links of the top 5 stories
hn stories top -n 5 --json | jq -r '.[] | "\(.title) | \(.url // .hn_url)"'

# pg's karma
hn user pg --json | jq .karma

# Score of a specific story
hn item 8863 --json | jq .score
```

## MCP server usage

Run over stdio (the default for MCP clients):

```bash
hn-mcp
```

Or over HTTP:

```bash
hn-mcp --http --host 127.0.0.1 --port 8000
```

Connect HTTP clients to `http://127.0.0.1:8000/mcp`. To serve it on a hostname
other than localhost, set `FASTAPI_PUBLIC_URL` to its public URL.

Register it with an MCP client by pointing at the `hn-mcp` command (stdio). For
example, in a Claude Desktop or Claude Code MCP config:

```json
{
  "mcpServers": {
    "hackernews": { "command": "hn-mcp" }
  }
}
```

### Tools exposed

| Tool | Purpose |
|------|---------|
| `get_stories(category, limit, offset, strip_html)` | Story list; category is one of `top`, `new`, `best`, `ask`, `show`, or `job` |
| `get_item(item_id, strip_html)` | One story, comment, job, or poll (null if missing) |
| `get_items(item_ids, strip_html)` | A batch of 1 to 100 items by id, in order, with missing ids dropped |
| `get_comments(item_id, max_depth, max_per_level, offset, strip_html)` | Threaded comment tree |
| `get_user(username, strip_html)` | Public profile (null if no public activity) |
| `get_max_item_id()` | id of the newest item |
| `get_updates()` | Recently changed items and profiles |

Every item and story result includes an `hn_url` pointing at the canonical
`news.ycombinator.com` discussion page. Item, comment, and user tools take
`strip_html` to return plain text instead of HTML.

### Resources

Read-only JSON at stable URIs:

- `hn://stories/{category}`
- `hn://item/{item_id}`
- `hn://user/{username}`

### Prompts

- `daily_digest(category, limit)` asks the agent to summarize the day's stories.
- `thread_summary(item_id, max_depth)` asks the agent to summarize a comment
  thread.

## Notes and gotchas

- Missing data returns `null`, not an error. Unknown item ids and users without
  public activity come back as `null`; the CLI exits with code 3 and a message.
- HTML lives in the text fields. The `text`, `title`, and `about` fields may
  contain HTML entities and tags. The CLI strips them for display, and
  `--format markdown` and `--format text` strip them too; the MCP tools take
  `strip_html`, while `--format json` and the resources preserve them raw.
- HackerNews shortens the visible text of long links. Plain text output, from the
  CLI or from `strip_html`, shows the full address instead.
- The client keeps a short in-process cache, about 60 seconds, for item, user,
  and story responses. It mainly helps the long-lived MCP server. `max_item` and
  `updates` are never cached.
- Fields the API left unset are omitted from JSON output rather than sent as
  `null`. Check for a key's presence, not for a `null` value.
- `get_stories` sends one request per story, so a large `--limit` means many
  requests. The requests run concurrently, so keep the limit modest.
- The official API has no full-text search. To find a story, you need its id,
  or you scan a category list.
