# Contributing

Read [AGENTS.md](AGENTS.md) and [Writing Style](docs/WRITING_STYLE.md). Use the [developer installation profile](docs/INSTALLATION.md). Run pytest, Ruff, Bun tests, TypeScript and Oxlint before opening a pull request.

Use temporary workspaces and loopback pages in tests. Record which checks used a real browser, model or OS adapter in [Progress](docs/PROGRESS.md). Keep provider keys, session data and private captures out of commits.

For software changes targeting main, check the current source, tags and published versions, update `VERSION` and `CHANGELOG.md`, then run `python scripts/version.py check`. The [release procedure](docs/RELEASING.md) covers verification, authorization and distribution.
