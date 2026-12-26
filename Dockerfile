# syntax=docker/dockerfile:1.7
FROM python:3.15-slim-bookworm AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH=/app/.venv/bin:$PATH \
    PLAYWRIGHT_BROWSERS_PATH=/opt/ms-playwright \
    MARQUEE_CONFIG=/config/config.yml \
    HOME=/tmp

WORKDIR /app

# System libraries for Chromium's headless shell only. `playwright install --with-deps` would add
# Xvfb and five CJK/fallback font families we never use (~600 MB).
# List: Playwright's chromium deps for Debian 12 (nativeDeps); check with `ldd` when Playwright moves.
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      libasound2 libatk-bridge2.0-0 libatk1.0-0 libatspi2.0-0 libcairo2 libcups2 libdbus-1-3 \
      libdrm2 libgbm1 libglib2.0-0 libnspr4 libnss3 libpango-1.0-0 libx11-6 libxcb1 \
      libxcomposite1 libxdamage1 libxext6 libxfixes3 libxkbcommon0 libxrandr2 \
      libfontconfig1 libfreetype6 libatomic1 fonts-inter fonts-noto-core tzdata \
 && rm -rf /var/lib/apt/lists/*

FROM base AS builder
COPY --from=ghcr.io/astral-sh/uv:0.9.28 /uv /bin/uv
ENV UV_PYTHON_DOWNLOADS=never UV_NO_CACHE=1
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project \
 && playwright install --only-shell chromium

# Changes to the app reuse the browser and the locked dependencies.
COPY README.md LICENSE NOTICE config.example.yml ./
COPY src ./src
RUN uv sync --locked --no-dev --no-editable

FROM base
RUN useradd --uid 10001 --create-home --home-dir /home/marquee marquee \
 && mkdir -p /data /config \
 && chown marquee:marquee /data
COPY --from=builder /opt/ms-playwright /opt/ms-playwright
COPY --from=builder /app/.venv /app/.venv
COPY LICENSE NOTICE ./

ARG VERSION=dev
ARG REVISION=unknown
LABEL org.opencontainers.image.title="marquee" \
      org.opencontainers.image.description="Weekly 'new on Plex' poster for Discord" \
      org.opencontainers.image.licenses="MIT" \
      org.opencontainers.image.version="${VERSION}" \
      org.opencontainers.image.revision="${REVISION}"

USER 10001
VOLUME ["/data"]
HEALTHCHECK --interval=5m --timeout=20s --start-period=30m \
  CMD ["marquee", "healthcheck", "--allow-fresh"]
ENTRYPOINT ["marquee"]
CMD ["serve"]
