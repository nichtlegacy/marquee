"""Fetch every picture the poster needs and inline it as a data URI.

The page is rendered offline from a single HTML string, so the browser never talks to Plex
or TMDb and no token can leak into a request the browser makes.
"""

from __future__ import annotations

import base64
import logging
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from .config import Config
from .models import NextUp, Title
from .sources.plex import PlexClient
from .sources.tmdb import TmdbClient

log = logging.getLogger("marquee.images")
LOGO_DIR = Path(__file__).parent / "render" / "assets" / "logos"


def data_uri(raw: bytes, mime: str) -> str:
    return f"data:{mime};base64,{base64.b64encode(raw).decode()}"


def _mime(raw: bytes) -> str:
    if raw[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "image/webp"
    return "image/jpeg"


def logos() -> dict[str, str]:
    return {p.stem: data_uri(p.read_bytes(), "image/svg+xml") for p in LOGO_DIR.glob("*.svg")}


@dataclass
class HeroArt:
    backdrop: str | None = None
    logo: str | None = None
    soft: bool = False  # backdrop is the poster: show it blurred


class ImageFetcher:
    def __init__(self, cfg: Config, plex: PlexClient, tmdb: TmdbClient):
        self.cfg, self.plex, self.tmdb = cfg, plex, tmdb

    def _asset(self, t: Title) -> bytes | None:
        p = self.cfg.posters
        if not p.asset_dir:
            return None
        fields = {
            "asset_dir": p.asset_dir.rstrip("/"),
            "kind_plural": "movies" if t.kind == "movie" else "shows",
            "tmdb": t.tmdb_id or "none",
            "tvdb": t.tvdb_id or "none",
            "library": t.library,
            "title": t.title,
            "year": t.year or "",
        }
        for pattern in p.asset_patterns:
            try:
                path = Path(pattern.format(**fields))
            except (KeyError, IndexError):
                continue
            if path.is_file():
                return path.read_bytes()
        return None

    def poster(self, t: Title) -> str | None:
        source = self.cfg.posters.source
        raw: bytes | None = None
        if source == "assets":
            raw = self._asset(t)
        if raw is None and source in ("assets", "tmdb") and t.tmdb_id:
            path = self.tmdb.poster_path("movie" if t.kind == "movie" else "tv", t.tmdb_id)
            raw = self.tmdb.image(path, "w342") if path else None
        if raw is None and t.thumb:
            raw = self.plex.image(t.thumb, 300, 450)
        return data_uri(raw, _mime(raw)) if raw else None

    def hero(self, t: Title) -> HeroArt:
        """Backdrop: TMDb (text-free first) -> Plex background -> the poster, blurred.
        Logo: TMDb in `image_languages`, otherwise none and the title is set as text."""
        media = "movie" if t.kind == "movie" else "tv"
        art = HeroArt()
        if t.tmdb_id:
            bp = self.tmdb.backdrop_path(media, t.tmdb_id)
            raw = self.tmdb.image(bp, "w1280") if bp else None
            art.backdrop = data_uri(raw, _mime(raw)) if raw else None
            lp = self.tmdb.logo_path(media, t.tmdb_id)
            raw = self.tmdb.image(lp, "w500") if lp else None
            art.logo = data_uri(raw, _mime(raw)) if raw else None
        if not art.backdrop and t.art:
            raw = self.plex.image(t.art, 1280, 720)
            art.backdrop = data_uri(raw, _mime(raw)) if raw else None
        if not art.backdrop:
            art.backdrop, art.soft = self.poster(t), True
        return art

    def still(self, n: NextUp) -> str | None:
        bp = self.tmdb.backdrop_path("movie" if n.kind == "movie" else "tv", n.tmdb_id)
        raw = self.tmdb.image(bp, "w780") if bp else None
        return data_uri(raw, _mime(raw)) if raw else None

    def posters(self, titles: list[Title]) -> dict[str, str | None]:
        with ThreadPoolExecutor(max_workers=8) as pool:
            return dict(zip([t.rating_key for t in titles], pool.map(self.poster, titles), strict=True))

    def stills(self, items: list[NextUp]) -> list[str | None]:
        with ThreadPoolExecutor(max_workers=4) as pool:
            return list(pool.map(self.still, items))
