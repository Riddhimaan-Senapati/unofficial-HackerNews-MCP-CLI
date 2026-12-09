# Social media CLI and MCP server features

Purpose: survey what other social media CLIs and MCP servers offer, so this
read-only HackerNews client can pick features worth implementing.

Status: a point-in-time survey. The "Current features" section describes the
project before the 0.3.0 changes (search, formats, caching, resources,
prompts, batch fetch, pagination). See the README for the current feature set.

## Current features

This repo wraps the official HackerNews API with one shared async client and
two interfaces. The inventory below cites the file that owns each behavior.

### Client (`src/hn/client.py`)

- One `HNClient` async context manager over `httpx.AsyncClient`, with a 10 s
  timeout and a `User-Agent` header (`src/hn/client.py:38`, `src/hn/client.py:49`).
- Bounded concurrency: an `asyncio.Semaphore(20)` gates every request
  (`src/hn/client.py:47`, `src/hn/client.py:72`). No retry, no backoff, and no
  `Retry-After` handling.
- Treats a missing resource as the API's literal `null`, and an empty body the
  same way, instead of raising a decode error (`src/hn/client.py:78`).
- Methods: `get_item`, `get_items` (concurrent batch, order preserved, missing
  dropped), `get_user`, `get_story_ids`, `get_stories`, `get_max_item_id`,
  `get_updates`, and `get_comments` (`src/hn/client.py:86` through
  `src/hn/client.py:164`).
- `get_comments` expands a nested tree by `max_depth` and `max_per_level`
  (`src/hn/client.py:131`).
- No cache, no offline mode, no saved items, no search.

### Models (`src/hn/models.py`)

- `Item`, `User`, `Comment`, and `Updates` Pydantic models, all with
  `extra="allow"` so new API fields never break parsing
  (`src/hn/models.py:87`, `src/hn/models.py:126`, `src/hn/models.py:146`,
  `src/hn/models.py:174`).
- `StoryCategory` is the single source of truth for the six story lists: token,
  endpoint stem, display title, and per-category cap of 500 for top, new, and
  best, or 200 for ask, show, and job (`src/hn/models.py:22`,
  `src/hn/models.py:47`, `src/hn/models.py:51`).
- Computed `hn_url` on items, users, and comments points at the canonical
  discussion page (`src/hn/models.py:70`, `src/hn/models.py:117`,
  `src/hn/models.py:140`, `src/hn/models.py:168`).
- `title`, `text`, and `about` stay as raw HTML. Only the CLI strips them.

### CLI (`src/hn/cli.py`)

- Typer app with `--version` and `no_args_is_help` (`src/hn/cli.py:35`,
  `src/hn/cli.py:50`).
- Commands: `stories <category>` with `--limit`, `item <id>`,
  `comments <id>` with `--depth` (0-5) and `--limit` (1-100), `user <name>`,
  `max-item`, and `updates` (`src/hn/cli.py:148`, `src/hn/cli.py:174`,
  `src/hn/cli.py:220`, `src/hn/cli.py:257`, `src/hn/cli.py:288`,
  `src/hn/cli.py:298`).
- `--json` on every command emits compact JSON for piping into `jq`
  (`src/hn/cli.py:64`, `src/hn/cli.py:106`).
- Rich tables for story lists and Rich panels for items and users
  (`src/hn/cli.py:117`, `src/hn/cli.py:204`, `src/hn/cli.py:284`).
- Relative timestamps and a regex HTML stripper with entity unescape
  (`src/hn/cli.py:77`, `src/hn/cli.py:91`).
- Failures print an error plus a suggested next command and exit non-zero
  (`src/hn/cli.py:99`).
- Each command has an `epilog` with examples (`src/hn/cli.py:146`).

### MCP server (`src/hn/server.py`)

- FastMCP server named `HackerNews` with server-level instructions
  (`src/hn/server.py:24`).
- Tools: `get_stories`, `get_item`, `get_comments`, `get_user`,
  `get_max_item_id`, and `get_updates` (`src/hn/server.py:37` through
  `src/hn/server.py:113`).
- Tool parameters use `Annotated` plus `Field` descriptions and bounds, and
  tools return Pydantic models, so MCP clients get structured output
  (`src/hn/server.py:38`, `src/hn/server.py:46`).
- Transports: stdio by default, HTTP via `--http --host --port`
  (`src/hn/server.py:116`).
- No resources, no prompts, no tool annotations, no sampling, no SSE transport.

### Packaging and docs

- MIT license, Python 3.11+, deps `fastmcp`, `httpx`, `typer`, `rich`,
  `pydantic`; console scripts `hn` and `hn-mcp` (`pyproject.toml:1`,
  `pyproject.toml:18`).
- Tests use `pytest` plus `respx` for the client and server, and
  `typer.testing.CliRunner` for the CLI (`AGENTS.md:64`).
- The `skills/hackernews/SKILL.md` skill teaches agents when and how to use
  both interfaces (`skills/hackernews/SKILL.md:1`).

## Surveyed tools

Each entry names the platform, the interface, license and language when the
source states them, and the features that matter to a read-only client.

### HackerNews official API

- Platform: HackerNews. Interface: HTTP backend. License: MIT. Language: none
  (docs repo).
- Backend this repo wraps. Confirms no rate limit, the `null` sentinel, the six
  story lists, and that search is absent (`https://github.com/HackerNews/API`).
- Newest lists: top and new return up to 500, best up to 500, ask and show and
  job up to 200. Live data is `maxitem` and `updates`.

### HN Search by Algolia

- Platform: HackerNews. Interface: search service and Rails app. Language:
  Ruby. License: not stated in the README.
- Full-text search over `title`, `story_text`, `comment_text`, `url`, and
  `author`, plus `created_at_i`, `points`, and `num_comments`, with tags for
  item type and author. This is the concrete path to search for HN, which the
  official API lacks (`https://raw.githubusercontent.com/algolia/hn-search/master/README.md`).
- The public API docs page at `https://hn.algolia.com/api` requires JavaScript,
  so the request and response shape could not be read from the primary page.

### mcp-hackernews by YinTokey

- Platform: HackerNews. Interface: MCP (stdio). Language: Python. License: not
  stated in the README.
- One tool that searches top stories, published on PyPI as `mcp-hackernews`
  (`https://raw.githubusercontent.com/YinTokey/mcp_hackernews/main/README.md`,
  `https://registry.modelcontextprotocol.io/v0/servers?search=hackernews&limit=20`).

### Hacker News MCP by UnClick

- Platform: HackerNews. Interface: MCP (stdio via npx). License: Apache-2.0.
  Language: TypeScript.
- Seven tools: `hn_top_stories`, `hn_new_stories`, `hn_best_stories`,
  `hn_ask_hn`, `hn_show_hn`, `hn_item`, and `hn_user`. Describes itself as
  search and read, with no API key
  (`https://raw.githubusercontent.com/malamutemayhem/unclick/main/packages/standalone/hackernews-mcp/README.md`).

### pipeworx Hacker News, Lemmy, Lobsters, and Mastodon MCP servers

- Platforms: HackerNews, Lemmy, lobste.rs, Mastodon. Interface: MCP over
  streamable HTTP. Language and license: not stated in the registry entry.
- The Hacker News, Lemmy, and Lobsters entries describe search and read of
  stories and discussions. The Mastodon entry describes public Mastodon data
  through `mastodon.social` with no auth.
- Tool names were not verified. Details come from registry descriptions only
  (`https://registry.modelcontextprotocol.io/v0/servers?search=lobsters&limit=6`,
  `https://registry.modelcontextprotocol.io/v0/servers?search=lemmy&limit=6`,
  `https://registry.modelcontextprotocol.io/v0/servers?search=mastodon&limit=6`).

### twty

- Platform: X (Twitter). Interface: CLI and MCP. Language: Go. License: none
  declared; the GitHub API reports `license: null`
  (`https://api.github.com/repos/mattn/twty`).
- CLI: home timeline, user timeline, list timeline, search tweets, read a tweet
  by URL or id, replies and mentions, polling mode with an interval, OAuth 2.0
  with PKCE (`https://github.com/mattn/twty`).
- MCP mode `twty -mcp` is read-only by default. Tools include `get_timeline`,
  `search_tweets`, `get_mentions`, `get_user_tweets`, and `get_list_tweets`.
  Posting tools are hidden unless the operator passes `-allow-post`.
- `twty -read URL` exists so an assistant can read a tweet that the site
  refuses to serve directly, and it expands `t.co` links
  (`https://github.com/mattn/twty`).
- The README lists more tools than the fetch captured; the tail was truncated.

### reddit-user-mcp

- Platform: Reddit. Interface: MCP. Language: TypeScript. License: not stated
  in the README.
- Tools: `get_user_posts`, `get_user_comments`, `get_post_comments`,
  `hide_comment`, `reply_to_comment`, and `post_comment`. Auth is a long-lived
  API key through the Reddable service
  (`https://raw.githubusercontent.com/BigVik193/reddit-user-mcp/main/README.md`).

### RTV (Reddit Terminal Viewer)

- Platform: Reddit. Interface: TUI. Language: Python. License: MIT. Status:
  archived and no longer maintained
  (`https://raw.githubusercontent.com/michael-lazar/rtv/master/README.md`).
- Navigation by subreddit, multireddit, user, and domain, for example
  `/front`, `/r/programming/controversial`, `/u/me`, and `/domain/github.com`.
- Expand and collapse comment threads, sort controls, configurable themes,
  media opening through mailcap, and clipboard copy of submission links.

### goat

- Platform: Bluesky and the wider AT Protocol. Interface: CLI. Language: Go.
  License: dual MIT and Apache-2.0
  (`https://raw.githubusercontent.com/bluesky-social/goat/main/README.md`).
- Most commands use public APIs and need no auth. It can resolve an identity,
  list an account's record collections, fetch a record as JSON, export a repo
  or blobs, and verify syntax.
- The `firehose` command subscribes to the full network stream, with an `--ops`
  variant that unpacks one line per record. The README shows `jq` pipelines
  over those lines.
- `goat xrpc query` and `goat xrpc procedure` make raw API calls against a host
  or the user's PDS, authenticated or not.

### toot

- Platform: Mastodon. Interface: CLI and TUI. Language: Python. License:
  GPL-3.0 (`https://github.com/ihabunek/toot`).
- Posting, replies, deletion, media uploads, spoiler text, sensitive content,
  and search over statuses, accounts, and hashtags.
- Timelines through `toot timelines home`, plus following, muting, blocking,
  and switching between multiple authenticated accounts.
- The TUI is deprecated in favor of a separate tool, `tooi`.

### slack-mcp-server

- Platform: Slack. Interface: MCP. Language: Go. License: MIT
  (`https://github.com/korotovsky/slack-mcp-server`).
- Transports: stdio, SSE, and HTTP, with proxy support.
- Auth: OAuth tokens or a stealth browser session with no installed app.
- `conversations_history` and `conversations_replies` paginate by cursor or by
  time window (`1d`, `1w`, `1m`). `conversations_search_messages` filters by
  channel, user, content, and date (`filter_date_before`, `filter_date_after`,
  `filter_date_on`, `filter_date_during`).
- Unread messages across channels come back with priority sorting, mention
  filtering, and a mark-as-read path.
- Posting, reactions, and message writes are disabled by default and gated by
  environment variables. Users and channels are cached for speed.

### telegram-mcp

- Platform: Telegram. Interface: MCP. Language: Go. License: MIT
  (`https://github.com/chaindead/telegram-mcp`).
- Tools: `tg_me`, `tg_dialogs` (optional unread filter), `tg_read` (mark read),
  `tg_dialog` (retrieve messages from one dialog), and `tg_send` (drafts).
- Auth is a separate `auth` step that stores a session. The README markets
  prompt examples for summarizing and triaging unread messages.

### linkedin-mcp-server

- Platform: LinkedIn. Interface: MCP. Language: Python. License: Apache-2.0
  (`https://github.com/stickerdaniel/linkedin-mcp-server`).
- Read tools: `get_person_profile` with explicit section selection,
  `get_my_profile`, `get_inbox`, `get_conversation`, `search_conversations`,
  `search_companies`, `get_company_profile`, `get_company_posts`,
  `get_company_employees`, `search_jobs`, `get_saved_jobs`, `search_people`,
  `get_job_details`, `get_feed`, and `search_posts` with a recency filter
  (`past-24h`, `past-week`, `past-month`).
- Write tools: `connect_with_person`, `send_message`, and `close_session`.
  Runs against a local logged-in browser session.

### mcp-discord

- Platform: Discord. Interface: MCP. Language: TypeScript (Node). License: MIT
  (`https://raw.githubusercontent.com/barryyip0625/mcp-discord/main/README.md`).
- Transports: stdio and streamable HTTP.
- Read tools: `discord_search_messages`, `discord_read_messages` with `before`,
  `after`, and `around` bounds that accept snowflake ids or ISO 8601 dates,
  `discord_list_pinned_messages`, `discord_list_forum_threads`,
  `discord_get_forum_post`, `discord_list_servers`, `discord_get_server_info`,
  `discord_list_members`, and `discord_get_member`.

### YouTube Transcript AI and mcp-youtube

- Platform: YouTube. Interface: MCP. Language and license: not stated in the
  registry entries.
- YouTube Transcript AI fetches the full transcript of a video as clean text,
  with no API key (`https://registry.modelcontextprotocol.io/v0/servers?search=youtube&limit=8`).
- `mcp-youtube` advertises token-optimized, structured YouTube data through
  Smithery. Tool names were not verified.

### MCP reference servers (Fetch)

- Platform: agnostic web. Interface: MCP. Language: TypeScript. License:
  Apache-2.0 for new contributions and MIT for existing code
  (`https://raw.githubusercontent.com/modelcontextprotocol/servers/main/README.md`).
- The Fetch server converts web content to efficient LLM-usable text, which is
  the canonical pattern for stripping HTML before it reaches a model.

## Feature matrix

Legend: Y = present, partial = limited or indirect, blank = absent. `ours` is
this repo. HN MCP columns cover YinTokey and UnClick together.

| Feature | ours | twty | slack-mcp | telegram-mcp | linkedin-mcp | mcp-discord | goat | toot | RTV | HN MCPs |
|---------|------|------|-----------|--------------|--------------|-------------|------|------|-----|---------|
| Story or post lists by category | Y | Y | Y | partial | partial | Y | Y | Y | Y | Y |
| Full-text search | | Y | Y | | Y | Y | | Y | Y | Y |
| Date or recency filters | | | Y | partial | Y | Y | | | | |
| Author or user filter | partial | Y | Y | | Y | Y | | | Y | |
| Cursor pagination | | | Y | | | Y | | | | |
| Sort control | | | Y | | | | | | Y | |
| JSON output | Y | Y | Y | Y | Y | Y | Y | | | Y |
| Batch fetch by ids | Y | | | | | | partial | | | |
| Threaded or nested comments | Y | | Y | partial | | Y | | | Y | |
| HTML stripping | CLI only | | | | | | | | | |
| Saved or bookmarked items | | | | | Y | partial | | | | |
| Unread or notifications | | | Y | Y | | | | | | |
| Caching | | | Y | | | | | | | |
| Offline or snapshot export | | | | | | | Y | | | |
| Multi-account | | | | | | | partial | Y | | |
| Auth flow | none | OAuth | OAuth | session | browser | bot token | app password | OAuth | OAuth | none |
| Write actions | none | gated | gated | gated | Y | Y | Y | Y | Y | none |
| MCP resources | | | | | | | | | | |
| MCP prompts | | | | partial | | | | | | |
| Tool annotations | | | | | | | | | | |
| Structured output | Y | | partial | partial | partial | partial | | | | partial |
| Multiple transports | stdio, HTTP | stdio | stdio, SSE, HTTP | stdio | stdio | stdio, HTTP | none | none | none | stdio |
| Read-only safe default | Y | Y | Y | partial | | | | | | Y |

## Opportunities for this project

Prioritized for a read-only client that mainly serves agents. Effort is a
rough signal: small means one file and a few tests, medium means a client
method plus both interfaces and tests, large means new state or a new surface.

1. Full-text search over HN through the Algolia HN Search API. Rationale: the
   official API has no search (`skills/hackernews/SKILL.md:158`), and every HN
   MCP competitor that matters offers it. The Algolia index already covers
   title, story text, comment text, url, author, points, comment count, and
   date (`https://raw.githubusercontent.com/algolia/hn-search/master/README.md`).
   Add `hn search <query>` and a `search_stories` tool. Effort: medium.
   Inspired by UnClick's HN MCP search and YinTokey's single search tool.

2. Output format flag beyond `--json`, with server-side HTML stripping.
   Rationale: `text`, `title`, and `about` are HTML and agents pay tokens for
   tags (`AGENTS.md:34`). The MCP Fetch reference server exists only to convert
   web content into clean text for models
   (`https://raw.githubusercontent.com/modelcontextprotocol/servers/main/README.md`).
   Add `--format markdown|text|table|json` and a `strip_html` option on the
   tools. Effort: small.

3. Caching with a short TTL on story lists, items, and users. Rationale:
   `get_stories` makes one request per story (`skills/hackernews/SKILL.md:156`),
   so repeated agent calls re-fetch the same documents. slack-mcp-server caches
   users and channels for speed (`https://github.com/korotovsky/slack-mcp-server`).
   Effort: medium.

4. MCP resources and prompts. Rationale: the client exposes only tools today
   (`src/hn/server.py:37`). Expose read-only resources such as `hn://stories/top`
   and `hn://item/{id}`, plus prompts like a daily digest and a thread summary.
   The MCP Everything reference server demonstrates prompts and resources
   (`https://raw.githubusercontent.com/modelcontextprotocol/servers/main/README.md`),
   and telegram-mcp ships digest-style prompt examples
   (`https://github.com/chaindead/telegram-mcp`). Effort: medium.

5. Tool annotations and richer schemas. Rationale: all tools are read-only, so
   `readOnlyHint` and a title help clients and reviewers
   (`src/hn/server.py:36`). The repo already returns structured output, which
   puts it ahead of most surveyed servers
   (`https://raw.githubusercontent.com/malamutemayhem/unclick/main/packages/standalone/hackernews-mcp/README.md`).
   Effort: small.

6. Cursor pagination for story lists and comment trees. Rationale: the current
   caps bound API calls but stop the caller (`src/hn/cli.py:225`,
   `src/hn/models.py:47`). slack-mcp-server paginates by cursor and by window
   (`https://github.com/korotovsky/slack-mcp-server`), and mcp-discord reads
   with `before`, `after`, `around`
   (`https://raw.githubusercontent.com/barryyip0625/mcp-discord/main/README.md`).
   Effort: medium.

7. Date and keyword filters on `updates` and `new`. Rationale: `updates` dumps
   raw id lists with no filter (`src/hn/cli.py:298`). Slack filters by date,
   user, and content; LinkedIn filters posts by recency
   (`https://github.com/stickerdaniel/linkedin-mcp-server`). Effort: medium.

8. Local saved items and a reading list. Rationale: read-only still allows a
   local store. LinkedIn exposes `get_saved_jobs`
   (`https://github.com/stickerdaniel/linkedin-mcp-server`), Slack tracks unread
   and mark-as-read (`https://github.com/korotovsky/slack-mcp-server`), and the
   Reddit MCP can hide comments
   (`https://raw.githubusercontent.com/BigVik193/reddit-user-mcp/main/README.md`).
   Effort: medium.

9. A digest or watch command over `updates`. Rationale: agents ask for "what
   changed." Telegram markets unread triage and summarization prompts, and Slack
   ranks unread by importance (`https://github.com/chaindead/telegram-mcp`).
   A `hn updates --since` plus an MCP prompt would cover it. Effort: large.

10. Retry with backoff and `Retry-After` support. Rationale: `_get_json` raises
    on any `HTTPError` with no retry (`src/hn/client.py:76`). slack-mcp-server
    supports proxy and token refresh paths, and a polite client should back off.
    Effort: small.

11. Expose the existing batch fetch as a tool. Rationale: `get_items` already
    batches concurrently (`src/hn/client.py:93`) but no interface calls it
    directly. A `get_items(item_ids)` tool saves round trips for agents.
    Inspired by goat fetching multiple records and by Discord list calls.
    Effort: small.

12. SSE transport alongside HTTP and stdio. Rationale: slack-mcp-server offers
    stdio, SSE, and HTTP
    (`https://github.com/korotovsky/slack-mcp-server`), and mcp-discord offers
    stdio and streamable HTTP. FastMCP makes this a small change to
    `server.py:main`. Effort: small.

13. Offline snapshots for story lists. Rationale: goat can export a repo or
    blob set for offline use
    (`https://raw.githubusercontent.com/bluesky-social/goat/main/README.md`).
    A cached snapshot makes the CLI usable on a plane and gives tests a real
    fixture. Effort: large.

## Sources

Repo files read:

- `README.md`
- `AGENTS.md`
- `pyproject.toml`
- `src/hn/__init__.py`
- `src/hn/client.py`
- `src/hn/models.py`
- `src/hn/cli.py`
- `src/hn/server.py`
- `skills/hackernews/SKILL.md`

External sources read:

- https://github.com/HackerNews/API
- https://raw.githubusercontent.com/algolia/hn-search/master/README.md
- https://hn.algolia.com/api (could not read: page requires JavaScript)
- https://registry.modelcontextprotocol.io/v0/servers?search=hackernews&limit=20
- https://raw.githubusercontent.com/YinTokey/mcp_hackernews/main/README.md
- https://raw.githubusercontent.com/malamutemayhem/unclick/main/packages/standalone/hackernews-mcp/README.md
- https://registry.modelcontextprotocol.io/v0/servers?search=reddit&limit=10
- https://raw.githubusercontent.com/BigVik193/reddit-user-mcp/main/README.md
- https://raw.githubusercontent.com/michael-lazar/rtv/master/README.md
- https://raw.githubusercontent.com/bluesky-social/goat/main/README.md
- https://raw.githubusercontent.com/bluesky-social/indigo/main/cmd/goat/README.md (moved)
- https://github.com/ihabunek/toot
- https://github.com/mattn/twty
- https://api.github.com/repos/mattn/twty
- https://github.com/korotovsky/slack-mcp-server
- https://github.com/chaindead/telegram-mcp
- https://github.com/stickerdaniel/linkedin-mcp-server
- https://raw.githubusercontent.com/barryyip0625/mcp-discord/main/README.md
- https://raw.githubusercontent.com/barryyip0625/discord-mcp/main/README.md (404)
- https://registry.modelcontextprotocol.io/v0/servers?search=mastodon&limit=6
- https://registry.modelcontextprotocol.io/v0/servers?search=bluesky&limit=6
- https://registry.modelcontextprotocol.io/v0/servers?search=lemmy&limit=6
- https://registry.modelcontextprotocol.io/v0/servers?search=lobsters&limit=6
- https://registry.modelcontextprotocol.io/v0/servers?search=youtube&limit=8
- https://raw.githubusercontent.com/modelcontextprotocol/servers/main/README.md
- https://raw.githubusercontent.com/michael-lazar/rtv/master/README.rst (404)