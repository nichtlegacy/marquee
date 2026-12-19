"""Seerr / Overseerr / Jellyseerr: who asked for what. Used as a small bonus in the ranking."""

from __future__ import annotations

import logging
from collections import defaultdict

from .http import SourceError, get_json, make_client

log = logging.getLogger("marquee.seerr")
PAGE = 100


class SeerrClient:
    def __init__(self, url: str, api_key: str):
        self._c = make_client(f"{url}/api/v1", {"X-Api-Key": api_key, "Accept": "application/json"})

    def close(self) -> None:
        self._c.close()

    def check(self) -> str:
        return get_json(self._c, "Seerr", "/status").get("version", "?")

    def requesters(self, max_requests: int = 5000) -> dict[str, int]:
        """'movie:123' / 'tv:456' -> number of distinct users who requested it."""
        users: dict[str, set[int]] = defaultdict(set)
        skip = 0
        try:
            while skip < max_requests:
                page = get_json(
                    self._c,
                    "Seerr",
                    "/request",
                    {"take": PAGE, "skip": skip, "sort": "added", "filter": "all"},
                )
                results = page.get("results", [])
                for r in results:
                    media = r.get("media") or {}
                    if media.get("tmdbId") and media.get("mediaType") in ("movie", "tv"):
                        users[f"{media['mediaType']}:{media['tmdbId']}"].add(
                            (r.get("requestedBy") or {}).get("id", 0)
                        )
                if len(results) < PAGE:
                    break
                skip += PAGE
        except SourceError as e:
            log.warning("%s; continuing without request bonus", e)
            return {}
        return {k: len(v) for k, v in users.items()}
