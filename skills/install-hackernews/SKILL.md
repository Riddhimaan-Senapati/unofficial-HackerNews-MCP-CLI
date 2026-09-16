---
name: install-hackernews
description: >-
  Install or upgrade the `hn` CLI and its MCP server with uv. Use when asked to
  set up `hn`, `hackernews-mcp-cli`, or the HackerNews MCP server.
license: MIT
---

# Install HackerNews CLI

Install the `hackernews-mcp-cli` package. It provides two commands, `hn` for
the terminal and `hn-mcp` for MCP clients.

Follow the steps in order. Run each command and report what it prints.

## 1. Check uv

Use uv for installation and execution.

```bash
uv --version
```

If uv is missing, stop and tell the user to install uv.

## 2. Install the package

Install the commands in an isolated uv tool environment.

```bash
uv tool install hackernews-mcp-cli
```

If uv reports that the tool is already installed, upgrade it:

```bash
uv tool upgrade hackernews-mcp-cli
```

## 3. Verify

```bash
hn --version
hn-mcp --help
```

The output starts with `hn, version`. If the shell cannot find `hn`, the install
directory is not on PATH. Run `uv tool update-shell` and ask the user to reopen
the shell.

## 4. Try it

Fetch the front page to confirm the network works.

```bash
hn stories top --limit 5 --json
```

## 5. Register the MCP server

Do this step only if the user wants the HackerNews tools inside an MCP client,
such as Claude Desktop or Claude Code. Add the server to the client's MCP
config.

```json
{
  "mcpServers": {
    "hackernews": { "command": "hn-mcp" }
  }
}
```

## Other ways to run it

Run the CLI without installing it.

```bash
uvx --from hackernews-mcp-cli hn stories top
```

Serve the MCP server over HTTP instead of stdio.

```bash
hn-mcp --http --host 127.0.0.1 --port 8000
```

## Troubleshooting

- `hn: command not found` after `uv tool install`. The tool directory is not on
  PATH. Run `uv tool update-shell`, then reopen the shell.
- uv is missing. Install uv, then repeat step 1.
- A stale version. Run `uv tool upgrade hackernews-mcp-cli`, then repeat step
  3.
