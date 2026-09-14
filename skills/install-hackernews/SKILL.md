---
name: install-hackernews
description: >-
  Installs the hackernews-mcp-cli command-line client and its MCP server. Use
  when asked to "install HackerNews CLI", "set up hn", "install
  hackernews-mcp-cli", or "add the HackerNews MCP server".
license: MIT
author:
  name: Riddhimaan Senapati
  url: https://github.com/Riddhimaan-Senapati
---

# Install HackerNews CLI

Install the `hackernews-mcp-cli` package. It provides two commands, `hn` for
the terminal and `hn-mcp` for MCP clients.

Follow the steps in order. Run each command and report what it prints.

## 1. Check Python

The package needs Python 3.10 or newer.

```bash
python --version
```

If Python is missing or older than 3.10, stop and tell the user to install a
newer Python.

## 2. Install the package

Use `uv` when it is available. It needs no setup and puts the `hn` and `hn-mcp`
commands on the user's PATH.

```bash
uv tool install hackernews-mcp-cli
```

If `uv` is missing but `pipx` is present, use `pipx`.

```bash
pipx install hackernews-mcp-cli
```

If neither is present, install into the active environment.

```bash
python -m pip install hackernews-mcp-cli
```

## 3. Verify

```bash
hn --version
```

The output looks like `hn, version 0.2.0`. If the shell cannot find `hn`, the
install directory is not on PATH. Run `uv tool update-shell` and ask the user to
reopen the shell.

## 4. Try it

Fetch the front page to confirm the network works.

```bash
hn stories top --limit 5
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
- `error: externally-managed-environment` from `pip`. Do not use `sudo`. Use
  `uv tool install` or `pipx install` instead.
- Python older than 3.10. Install a newer Python and repeat step 2.
- A stale version. Compare `hn --version` with the version on
  <https://pypi.org/project/hackernews-mcp-cli/>.