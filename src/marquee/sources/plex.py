"""Plex Media Server, read only.

The token travels in the `X-Plex-Token` header, never in a URL, so it cannot end up in logs.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from ..models import Ratings
from .http import SourceError, get_bytes, get_json, make_client

SERVICE = "Plex"


@dataclass
class Section:
    key: str
    title: str
    type: str  # "movie" | "show" | ...


def _date(s: str | None) -> date | None:
    if not s:
        return None
    try:
        return date.fromisoformat(s[:10])
    except ValueError:
        return None


def _guid(md: dict[str, Any], prefix: str) -> int | None:
    for g in md.get("Guid", []) or []:
        gid = g.get("id", "")
        if gid.startswith(prefix):
            try:
                return int(gid.split("://", 1)[1])
            except ValueError:
                return None
    return None


def parse_ratings(md: dict[str, Any]) -> Ratings:
    """Plex `Rating[]`: IMDb 0-10, TMDb and Rotten Tomatoes as tenths (8.9 = 89 %)."""
    out = Ratings()
    for r in md.get("Rating", []) or []:
        img, kind, value = r.get("image", ""), r.get("type"), r.get("value")
        if value is None:
            continue
        if img.startswith("imdb://") and kind == "audience":
            out.imdb = round(float(value), 1)
        elif img.startswith("themoviedb://") and kind == "audience":
            out.tmdb = round(float(value) * 10)
        elif img.startswith("rottentomatoes://") and kind == "critic":
            out.rt_critic = round(float(value) * 10)
            out.rt_critic_fresh = img.endswith(".ripe")
        elif img.startswith("rottentomatoes://") and kind == "audience":
            out.rt_audience = round(float(value) * 10)
            out.rt_audience_upright = img.endswith(".upright")
    return out


class PlexClient:
    def __init__(self, url: str, token: str, timeout: float = 30.0):
        self._c = make_client(url, {"X-Plex-Token": token, "Accept": "application/json"}, timeout)

    def close(self) -> None:
        self._c.close()

    def _mc(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        return get_json(self._c, SERVICE, path, params).get("MediaContainer", {})

    def identity(self) -> dict[str, Any]:
        return self._mc("/")

    def sections(self) -> list[Section]:
        return [
            Section(str(d["key"]), d["title"], d["type"])
            for d in self._mc("/library/sections").get("Directory", [])
        ]

    def resolve(self, name_or_key: str) -> Section:
        secs = self.sections()
        for s in secs:
            if s.key == str(name_or_key) or s.title == name_or_key:
                return s
        available = ", ".join(f"{s.title} ({s.key})" for s in secs) or "none"
        raise SourceError(f"Plex: library {name_or_key!r} not found. Available: {available}")

    def total(self, section: Section) -> int:
        typ = 1 if section.type == "movie" else 2
        mc = self._mc(
            f"/library/sections/{section.key}/all",
            {"type": typ, "X-Plex-Container-Start": 0, "X-Plex-Container-Size": 0},
        )
        return int(mc.get("totalSize", mc.get("size", 0)))

    def metadata(self, rating_key: str) -> dict[str, Any]:
        items = self._mc(f"/library/metadata/{rating_key}", {"includeGuids": 1}).get("Metadata", [])
        if not items:
            raise SourceError(f"Plex: no metadata for item {rating_key}")
        return items[0]

    def added_movies(self, section: Section, start: datetime, end: datetime) -> list[dict[str, Any]]:
        mc = self._mc(
            f"/library/sections/{section.key}/all",
            {
                "type": 1,
                "addedAt>>": int(start.timestamp()),
                "addedAt<<": int(end.timestamp()),
                "includeGuids": 1,
            },
        )
        return mc.get("Metadata", [])

    def added_episodes_by_show(
        self, section: Section, start: datetime, end: datetime
    ) -> dict[str, list[dict[str, Any]]]:
        mc = self._mc(
            f"/library/sections/{section.key}/all",
            {"type": 4, "addedAt>>": int(start.timestamp()), "addedAt<<": int(end.timestamp())},
        )
        by_show: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for ep in mc.get("Metadata", []):
            if ep.get("grandparentRatingKey"):
                by_show[str(ep["grandparentRatingKey"])].append(ep)
        return dict(by_show)

    def image(self, path: str, width: int, height: int) -> bytes | None:
        return get_bytes(
            self._c,
            SERVICE,
            "/photo/:/transcode",
            {"width": width, "height": height, "minSize": 1, "upscale": 1, "url": path},
        )


def guid_ids(md: dict[str, Any]) -> tuple[int | None, int | None]:
    return _guid(md, "tmdb://"), _guid(md, "tvdb://")


__all__ = ["PlexClient", "Section", "guid_ids", "parse_ratings", "_date"]
