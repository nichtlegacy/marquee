"""Radarr and Sonarr (API v3), read only: upgrade detection and the release calendar."""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from .http import SourceError, get_json, make_client

log = logging.getLogger("marquee.arr")

# history eventType ids
RADARR_IMPORTED = 3
SONARR_IMPORTED = 3


def _ts(s: str | None) -> datetime | None:
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None


class ArrClient:
    def __init__(self, name: str, kind: str, url: str, api_key: str):
        self.name, self.kind = name, kind
        self._c = make_client(f"{url}/api/v3", {"X-Api-Key": api_key, "Accept": "application/json"})

    def close(self) -> None:
        self._c.close()

    def _get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        return get_json(self._c, f"{self.kind} ({self.name})", path, params)

    def check(self) -> str:
        return self._get("/system/status").get("version", "?")

    # --- upgrades -------------------------------------------------------------------------
    def imported_before(
        self, *, tmdb_id: int | None = None, tvdb_id: int | None = None, before: datetime
    ) -> bool:
        """True if this title was already imported before `before`: a new Plex entry is then an upgrade
        or a re-import (nzbdav-style mounts give a new path, so Plex creates a fresh item)."""
        try:
            if self.kind == "radarr":
                if not tmdb_id:
                    return False
                movies = self._get("/movie", {"tmdbId": tmdb_id})
                if not movies:
                    return False
                history = self._get(
                    "/history/movie", {"movieId": movies[0]["id"], "eventType": RADARR_IMPORTED}
                )
            else:
                if not tvdb_id:
                    return False
                series = self._get("/series", {"tvdbId": tvdb_id})
                if not series:
                    return False
                history = self._get(
                    "/history/series", {"seriesId": series[0]["id"], "eventType": SONARR_IMPORTED}
                )
        except SourceError as e:
            log.warning("%s", e)
            return False
        return any((t := _ts(h.get("date"))) and t < before for h in history)

    def upgraded_episodes(self, tvdb_id: int | None, start: datetime, end: datetime) -> set[tuple[int, int]]:
        """(season, episode) pairs whose file was replaced as an upgrade inside the window."""
        if self.kind != "sonarr" or not tvdb_id:
            return set()
        try:
            series = self._get("/series", {"tvdbId": tvdb_id})
            if not series:
                return set()
            history = self._get(
                "/history/series", {"seriesId": series[0]["id"], "eventType": 5, "includeEpisode": "true"}
            )
        except SourceError as e:
            log.warning("%s", e)
            return set()
        out: set[tuple[int, int]] = set()
        for h in history:
            t = _ts(h.get("date"))
            ep = h.get("episode") or {}
            if (h.get("data") or {}).get("reason") == "Upgrade" and t and start <= t < end and ep:
                out.add((ep.get("seasonNumber", -1), ep.get("episodeNumber", -1)))
        return out

    # --- calendar -------------------------------------------------------------------------
    def calendar(self, start: datetime, end: datetime) -> list[dict[str, Any]]:
        params: dict[str, Any] = {
            "start": start.date().isoformat(),
            "end": end.date().isoformat(),
            "unmonitored": "false",
        }
        if self.kind == "sonarr":
            params["includeSeries"] = "true"
        try:
            return self._get("/calendar", params)
        except SourceError as e:
            log.warning("%s", e)
            return []
