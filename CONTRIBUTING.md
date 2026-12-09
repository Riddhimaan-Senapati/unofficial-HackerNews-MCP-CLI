# Contributing

Thanks for your interest in improving **unofficial-HackerNews-MCP-CLI**!

## Development setup

Requires Python 3.11+ and [`uv`](https://docs.astral.sh/uv/).

```bash
uv sync --dev        # install runtime + dev dependencies
```

## Before you open a PR

Run the same checks CI runs:

```bash
uv run ruff check .          # lint
uv run ruff format --check . # formatting (drop --check to auto-format)
uv run pytest -q             # tests (all API calls are mocked)
```

CI runs the test suite on Python 3.11 through 3.13, so keep changes compatible
across those versions.

## Updating dependencies

`pyproject.toml` defines the direct dependency minimums. `uv.lock` records the
complete environment. Use uv for both files:

```bash
uv lock --upgrade
uv sync --locked
uv tree --outdated --depth 1
```

The final command should list no newer direct dependencies.

## Guidelines

- Keep the CLI (`src/hn/cli.py`) and MCP server (`src/hn/server.py`) thin. They
  should delegate to the shared async client in `src/hn/client.py` so the two
  interfaces never drift.
- Tests mock the HackerNews API with `respx`; don't make real network calls in
  tests.
- Keep `--json` equivalent to `--format json` on every CLI command.
- FastMCP uses MCP SDK v2. Use snake_case protocol fields such as
  `uri_template`. Do not rely on the temporary camelCase compatibility bridge.
- The HackerNews API is read-only. This project intentionally exposes no write
  or authenticated operations.
- Update the docs in the same change as a behavior change. The project docs are
  README, CONTRIBUTING, RELEASING, the skills under `skills/`, skills.sh.json,
  and AGENTS.md. Never land a behavior change without its doc update.
- Read [AGENTS.md](AGENTS.md) for the agent-facing rules and the full picture of
  how the modules layer.
- Only the maintainer publishes. Do not bump the version, create a tag, or push
  a release tag on your own. Publishing uploads to PyPI and follows
  RELEASING.md; it happens only when explicitly asked.

## Releasing

Maintainers publish to PyPI by pushing a version tag. See
[RELEASING.md](RELEASING.md) for the full process.

## Reporting bugs and requesting features

Open an issue with clear reproduction steps or a description of the desired
behavior.
