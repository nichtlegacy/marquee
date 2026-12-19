# Contributing to marquee

For a bug, include the version, installation method and steps to reproduce it. For a feature, describe what you want to do and how the poster or Discord message should change. [Report security issues privately](SECURITY.md).

## Local checks

Use Python 3.12 or 3.13 and uv. Run these commands from the repository root.

```bash
uv sync --locked --extra dev
uv run --locked --extra dev ruff check .
uv run --locked --extra dev ruff format --check .
uv run --locked --extra dev pytest
```

For changes to the poster, run the [Chromium checks](docs/ci.md#dependencies) and inspect the English and German demo posters. Use [fictional demo artwork](docs/site.md#refresh-the-artwork) for screenshots. Keep credentials, personal library captures and webhook URLs out of issues, logs and fixtures.

## Pull requests

Explain the change and how you tested it. Add a focused test for behavior changes and update the relevant [guide](docs/README.md). If dependencies change, update and include `uv.lock`. For new strings, follow the [localization guide](docs/localization.md).
