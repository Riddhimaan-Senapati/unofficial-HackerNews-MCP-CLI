# Releasing

> **Only publish at the maintainer's explicit request.** Do not bump the
> version, create a tag, or push a release tag on your own. A release uploads to
> PyPI; agents and contributors must get explicit instruction first.

This project publishes to [PyPI](https://pypi.org/project/hackernews-mcp-cli/)
through GitHub Actions. Pushing a version tag such as `v0.1.0` triggers
[`.github/workflows/release.yml`](.github/workflows/release.yml), which builds
the package, uploads it to PyPI, and creates a GitHub Release.

Publishing uses PyPI [Trusted Publishing](https://docs.pypi.org/trusted-publishers/)
(OIDC). PyPI trusts this repository and workflow directly, so there is no API
token or secret stored in the repo.

## Cutting a release

Keep the version in [`pyproject.toml`](pyproject.toml),
[`src/hn/__init__.py`](src/hn/__init__.py), and the package-version placeholder
in [`.github/ISSUE_TEMPLATE/bug_report.yml`](.github/ISSUE_TEMPLATE/bug_report.yml)
in sync with the tag.

1. Bump all three version locations.
2. Refresh the lockfile and run the release checks:

   ```bash
   uv lock
   uv sync --locked
   uv run ruff check .
   uv run ruff format --check .
   uv run pytest -q
   uv build
   ```

3. Commit and push `main`.
4. Tag and push:

   ```bash
   git tag v0.2.0
   git push origin v0.2.0
   ```

Pushing the tag runs the release workflow, which:

1. builds the sdist and wheel with `uv build`,
2. publishes them to PyPI via Trusted Publishing,
3. creates a GitHub Release with generated notes and the built files attached.

Track progress under the repository's Actions tab, in the Release workflow.

PyPI rejects re-uploading a version that already exists, so every release needs
a new version number.

## Verifying

After the workflow finishes:

```bash
uvx --from hackernews-mcp-cli hn --help
uvx --from hackernews-mcp-cli hn stories top --json
uvx --from hackernews-mcp-cli hn-mcp --help
```

## Notes

- To rehearse on TestPyPI, register the same pending publisher at
  [test.pypi.org](https://test.pypi.org), then temporarily add
  `with: { repository-url: https://test.pypi.org/legacy/ }` to the
  `pypa/gh-action-pypi-publish` step.
- Token fallback if you ever stop using OIDC: create a scoped token at pypi.org
  under Account, API tokens, store it as the `PYPI_API_TOKEN` repository secret,
  and add `with: { password: ${{ secrets.PYPI_API_TOKEN }} }` to the publish
  step. Trusted Publishing is the recommended default.
