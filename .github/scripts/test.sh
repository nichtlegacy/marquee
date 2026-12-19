#!/bin/sh
set -eu

python -m pip install --quiet uv==0.9.28
uv sync --locked --extra dev --python "$(command -v python)"
export PATH="$PWD/.venv/bin:$PATH"

ruff check .
ruff format --check .
python -m playwright install --with-deps --only-shell chromium
MARQUEE_BROWSER_TESTS=1 pytest

locales=$(python -c "from marquee import i18n; print(' '.join(i18n.available()))")
for locale in $locales; do
  marquee demo --locale "$locale" --out "demo-$locale.png"
done
