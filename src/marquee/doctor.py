"""One-shot setup diagnostics. Only GET remote services, never print their payloads or URLs."""

from __future__ import annotations

import os
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from typing import Literal
from zoneinfo import ZoneInfoNotFoundError

import httpx

from .config import Config, ConfigError, load_config
from .demo import demo_config, render_demo
from .discord import API, _webhook_parts
from .state import load_state
from .weeks import live_window


@dataclass(frozen=True)
class Check:
    status: Literal["PASS", "FAIL", "SKIP"]
    name: str
    detail: str = ""


def _browser() -> Check:
    try:
        with TemporaryDirectory() as tmp:
            image = render_demo(demo_config(), Path(tmp) / "demo.png")
        if image.startswith(b"\x89PNG\r\n\x1a\n"):
            return Check("PASS", "Chromium", "rendered a demo poster")
    except Exception:
        # Playwright exceptions can contain paths, environment settings and browser output.
        pass
    return Check(
        "FAIL",
        "Chromium",
        "check writable temporary storage and install the matching browser "
        "(python -m playwright install --with-deps --only-shell chromium) or rebuild the image",
    )


def _storage(cfg: Config, current_week: str | None) -> Check:
    directory = Path(cfg.state_dir)
    try:
        with NamedTemporaryFile(dir=directory, prefix=".marquee-doctor-") as probe:
            probe.write(b"ok")
            probe.flush()
    except (OSError, ValueError):
        return Check("FAIL", "State", f"check state_dir exists and is writable by UID {os.getuid()}")
    try:
        if (directory / "state.json").is_dir():
            return Check("FAIL", "State", "state.json must be a file")
        state = load_state(directory)
        current = state.weeks.get(current_week) if current_week else None
        if current and current.post_uncertain and cfg.discord:
            webhook_id, _ = _webhook_parts(cfg.discord.webhook_url)
            if not current.webhook_id or current.webhook_id == webhook_id:
                return Check(
                    "FAIL", "State", "unconfirmed Discord post. Check the channel and follow docs/discord.md"
                )
    except (OSError, ValueError, TypeError, AttributeError):
        return Check("FAIL", "State", "check state.json permissions and JSON format. Preserve a backup.")
    return Check("PASS", "State", "temporary write succeeded")


def _get(url: str, headers: dict[str, str], key: str) -> dict | str:
    """A single probe, no redirects or retries. Never forward a key to another host."""
    try:
        response = httpx.get(
            url, headers={"Accept": "application/json", **headers}, timeout=6, follow_redirects=False
        )
        if response.status_code in (401, 403):
            return f"HTTP {response.status_code}, check credentials and permissions"
        if response.status_code == 429:
            return "HTTP 429, wait before retrying"
        if response.is_redirect:
            return "redirect, configure the final service URL"
        if response.status_code != 200:
            return f"HTTP {response.status_code}, check the service URL and availability"
        data = response.json()
        if isinstance(data, dict) and key in data:
            return data
    except httpx.TimeoutException:
        return "request timed out, check routing and service availability"
    except (httpx.HTTPError, httpx.InvalidURL, UnicodeError):
        return "check URL, DNS, TLS and network access from this machine"
    except ValueError:
        pass
    return "unexpected response, check the API URL and reverse proxy"


def _services(cfg: Config) -> Iterator[Check]:
    plex = _get(f"{cfg.plex.url}/library/sections", {"X-Plex-Token": cfg.plex.token}, "MediaContainer")
    if isinstance(plex, str):
        yield Check("FAIL", "Plex", plex)
        yield Check("SKIP", "Libraries", "Plex unavailable")
    else:
        container = plex["MediaContainer"]
        sections = container.get("Directory", []) if isinstance(container, dict) else []
        if not isinstance(sections, list):
            sections = []
        yield Check("PASS", "Plex", "library endpoint reachable")
        for i, lib in enumerate(cfg.libraries, 1):
            section = next(
                (
                    s
                    for s in sections
                    if isinstance(s, dict) and lib.plex in (s.get("title"), str(s.get("key")))
                ),
                None,
            )
            name = f"Library {i}"
            if section is None:
                yield Check("FAIL", name, "check title or key with marquee libraries and verify Plex access")
            elif section.get("type") not in ("movie", "show"):
                yield Check("FAIL", name, "choose a movie or show library")
            elif lib.arr and cfg.arr[lib.arr].type != ("radarr" if section["type"] == "movie" else "sonarr"):
                yield Check("FAIL", name, "use Radarr for movies and Sonarr for shows")
            else:
                yield Check("PASS", name, section["type"])

    def probe(name: str, url: str, headers: dict[str, str], key: str) -> Check:
        result = _get(url, headers, key)
        return Check("FAIL", name, result) if isinstance(result, str) else Check("PASS", name)

    yield probe(
        "TMDb",
        "https://api.themoviedb.org/3/configuration",
        {"Authorization": f"Bearer {cfg.tmdb.read_token}"},
        "images",
    )
    if not cfg.arr:
        yield Check("SKIP", "Radarr/Sonarr", "not configured")
    for name, arr in cfg.arr.items():
        yield probe(
            f"{arr.type} ({name})", f"{arr.url}/api/v3/system/status", {"X-Api-Key": arr.api_key}, "version"
        )
    if cfg.seerr:
        yield probe(
            "Seerr", f"{cfg.seerr.url}/api/v1/request?take=1", {"X-Api-Key": cfg.seerr.api_key}, "results"
        )
    else:
        yield Check("SKIP", "Seerr", "not configured")
    if cfg.discord:
        webhook_id, token = _webhook_parts(cfg.discord.webhook_url)
        yield probe("Discord", f"{API}/webhooks/{webhook_id}/{token}", {}, "channel_id")
    else:
        yield Check("SKIP", "Discord", "render only")


def diagnose(path: str, *, offline: bool) -> Iterator[Check]:
    try:
        cfg = load_config(path)
    except ConfigError as exc:
        yield Check("FAIL", "Config", str(exc))
        yield _browser()
        yield Check("SKIP", "Storage and services", "fix the configuration first")
        return

    yield Check("PASS", "Config")
    try:
        current_week = live_window(datetime.now(UTC), cfg.timezone, cfg.schedule.rollover_hour).key
        yield Check("PASS", "Timezone")
    except (ZoneInfoNotFoundError, ValueError):
        current_week = None
        yield Check("FAIL", "Timezone", "use an IANA timezone and install tzdata")
    yield _storage(cfg, current_week)
    if cfg.posters.source == "assets":
        folder = Path(cfg.posters.asset_dir or "")
        if folder.is_dir() and os.access(folder, os.R_OK | os.X_OK):
            yield Check("PASS", "Poster assets")
        else:
            yield Check("FAIL", "Poster assets", "check posters.asset_dir mount and read permissions")
    yield _browser()
    if offline:
        yield Check("SKIP", "Services", "offline mode")
    else:
        yield from _services(cfg)
