"""Turn Plex, TMDb and the arrs into one `Week`."""

from __future__ import annotations

import logging
from datetime import date, datetime, timedelta
from typing import Any

from .config import Config, Library
from .models import LibraryStats, NextUp, Title, Week
from .sources.arr import ArrClient
from .sources.plex import PlexClient, Section, _date, guid_ids, parse_ratings
from .sources.tmdb import TmdbClient
from .weeks import WeekWindow

log = logging.getLogger("marquee.collect")


class Sources:
    """All clients, built once from the config."""

    def __init__(self, cfg: Config):
        self.plex = PlexClient(cfg.plex.url, cfg.plex.token, cfg.plex.timeout)
        self.tmdb = TmdbClient(cfg.tmdb.read_token, cfg.tmdb.language, cfg.tmdb.image_languages)
        self.arrs = {name: ArrClient(name, a.type, a.url, a.api_key) for name, a in cfg.arr.items()}
        self.seerr = None
        if cfg.seerr:
            from .sources.seerr import SeerrClient

            self.seerr = SeerrClient(cfg.seerr.url, cfg.seerr.api_key)

    def close(self) -> None:
        self.plex.close()
        self.tmdb.close()
        for a in self.arrs.values():
            a.close()
        if self.seerr:
            self.seerr.close()


def _enrich(t: Title, tmdb: TmdbClient) -> None:
    if not t.tmdb_id:
        return
    d = tmdb.details("movie" if t.kind == "movie" else "tv", t.tmdb_id)
    t.vote_average = d.get("vote_average")
    t.vote_count = d.get("vote_count")
    t.popularity = d.get("popularity")
    if t.released is None:
        t.released = _date(d.get("release_date") or d.get("first_air_date"))
    # Plex genres follow the agent language (often English); TMDb's follow `tmdb.language`.
    genres = [g["name"] for g in d.get("genres") or [] if g.get("name")]
    if genres:
        t.genres = genres
    if not t.summary and d.get("overview"):
        t.summary = d["overview"]


def _movie(lib: Library, md: dict[str, Any]) -> Title:
    tmdb_id, tvdb_id = guid_ids(md)
    return Title(
        library=lib.plex,
        label=lib.label,
        kind="movie",
        rating_key=str(md["ratingKey"]),
        title=md.get("title", ""),
        year=md.get("year"),
        summary=md.get("summary", "") or "",
        genres=[g["tag"] for g in md.get("Genre", [])],
        thumb=md.get("thumb"),
        art=md.get("art"),
        ratings=parse_ratings(md),
        tmdb_id=tmdb_id,
        tvdb_id=tvdb_id,
        released=_date(md.get("originallyAvailableAt")),
        duration_ms=md.get("duration"),
    )


def collect_library(
    src: Sources, cfg: Config, lib: Library, section: Section, w: WeekWindow, today: date
) -> tuple[list[Title], LibraryStats]:
    arr = src.arrs.get(lib.arr) if lib.arr else None
    titles: list[Title] = []
    if section.type == "movie":
        for md in src.plex.added_movies(section, w.start, w.end):
            full = src.plex.metadata(str(md["ratingKey"]))
            t = _movie(lib, full)
            if cfg.filters.hide_upgrades and arr and arr.kind == "radarr":
                t.is_upgrade = arr.imported_before(tmdb_id=t.tmdb_id, before=w.start)
            _enrich(t, src.tmdb)
            titles.append(t)
    else:
        for show_key, eps in src.plex.added_episodes_by_show(section, w.start, w.end).items():
            md = src.plex.metadata(show_key)
            tmdb_id, tvdb_id = guid_ids(md)
            is_new = int(md.get("addedAt", 0)) >= int(w.start.timestamp())
            if not is_new:
                # Existing show: only episodes that actually aired recently count, minus upgrades.
                max_age = timedelta(days=cfg.filters.episode_max_age_days)
                fresh = [
                    e for e in eps if (d := _date(e.get("originallyAvailableAt"))) and today - d <= max_age
                ]
                if fresh and cfg.filters.hide_upgrades and arr:
                    upgraded = arr.upgraded_episodes(tvdb_id, w.start, w.end)
                    fresh = [e for e in fresh if (e.get("parentIndex"), e.get("index")) not in upgraded]
                if not fresh:
                    continue
                eps = fresh
            latest = max(eps, key=lambda e: (e.get("parentIndex") or 0, e.get("index") or 0))
            aired = [d for e in eps if (d := _date(e.get("originallyAvailableAt")))]
            t = Title(
                library=lib.plex,
                label=lib.label,
                kind="show",
                rating_key=show_key,
                title=md.get("title", ""),
                year=md.get("year"),
                summary=md.get("summary", "") or "",
                genres=[g["tag"] for g in md.get("Genre", [])],
                thumb=md.get("thumb"),
                art=md.get("art"),
                ratings=parse_ratings(md),
                tmdb_id=tmdb_id,
                tvdb_id=tvdb_id,
                released=_date(md.get("originallyAvailableAt")),
                episode_count=md.get("leafCount"),
                is_new=is_new,
                new_episodes=len(eps),
                latest_episode=f"S{latest.get('parentIndex', 0):02d}E{latest.get('index', 0):02d}",
                latest_air=max(aired) if aired else None,
            )
            if is_new and cfg.filters.hide_upgrades and arr and arr.kind == "sonarr":
                t.is_upgrade = arr.imported_before(tvdb_id=tvdb_id, before=w.start)
            _enrich(t, src.tmdb)
            titles.append(t)
    added = sum(1 for t in titles if t.is_new and not t.is_upgrade)
    stats = LibraryStats(lib.plex, lib.label, src.plex.total(section), added)
    log.info("%s: %d new, %d with new episodes", lib.plex, added, sum(1 for t in titles if not t.is_new))
    return titles, stats


EVENT_BONUS = {"series_premiere": 1.6, "season_premiere": 1.2, "season_finale": 1.2, "series_finale": 1.4}


def collect_next_week(src: Sources, cfg: Config, w: WeekWindow) -> list[NextUp]:
    """Premieres and finales from Sonarr, digital releases from Radarr, in the week after `w`."""
    import math

    nxt = w.next()
    names = {lib.arr for lib in cfg.libraries if lib.arr}
    candidates: dict[str, NextUp] = {}
    for name in names:
        arr = src.arrs[name]
        entries = arr.calendar(nxt.start, nxt.end)
        if arr.kind == "sonarr":
            by_series: dict[int, list[dict[str, Any]]] = {}
            for e in entries:
                by_series.setdefault(e["seriesId"], []).append(e)
            for eps in by_series.values():
                series = eps[0].get("series") or {}
                tmdb_id = series.get("tmdbId")
                if not tmdb_id:
                    continue
                eps.sort(key=lambda e: (e["seasonNumber"], e["episodeNumber"]))
                event = None
                for e in eps:
                    if e["episodeNumber"] == 1:
                        event = "series_premiere" if e["seasonNumber"] == 1 else "season_premiere"
                    elif e.get("finaleType") in ("season", "series"):
                        event = f"{e['finaleType']}_finale"
                first, last = eps[0], eps[-1]
                label = f"S{first['seasonNumber']:02d}E{first['episodeNumber']:02d}"
                if len(eps) > 1:
                    label += f"–E{last['episodeNumber']:02d}"
                when = datetime.fromisoformat(first["airDateUtc"].replace("Z", "+00:00"))
                candidates[f"tv:{tmdb_id}"] = NextUp(
                    "show", tmdb_id, series.get("title", ""), when, label, event
                )
        else:
            for m in entries:
                digital = m.get("digitalRelease")
                cinema = m.get("inCinemas") or ""
                if not digital or m.get("hasFile") or not m.get("tmdbId"):
                    continue
                when = datetime.fromisoformat(digital.replace("Z", "+00:00"))
                recent = cinema and (when - datetime.fromisoformat(cinema.replace("Z", "+00:00"))).days <= 365
                if nxt.start <= when < nxt.end and recent:
                    candidates[f"movie:{m['tmdbId']}"] = NextUp(
                        "movie", m["tmdbId"], m.get("title", ""), when, "Film"
                    )
    for c in candidates.values():
        d = src.tmdb.details("movie" if c.kind == "movie" else "tv", c.tmdb_id)
        c.title = d.get("title") or d.get("name") or c.title
        c.popularity = float(d.get("popularity") or 0)
        c.vote_average = float(d.get("vote_average") or 0)
        long_running = c.kind == "show" and c.label[1:3].isdigit() and int(c.label[1:3]) >= 10
        c.score = (
            math.log10(c.popularity + 10) * (0.6 + min(c.vote_average, 9) / 20)
            + EVENT_BONUS.get(c.event or "", 0)
            - (0.6 if long_running else 0)
        )
    return sorted(candidates.values(), key=lambda c: -c.score)


def collect_week(src: Sources, cfg: Config, w: WeekWindow, now: datetime) -> Week:
    week = Week(w.year, w.number, w.start, w.end)
    today = min(now, w.end).astimezone(w.start.tzinfo).date()
    for lib in cfg.libraries:
        section = src.plex.resolve(lib.plex)
        titles, stats = collect_library(src, cfg, lib, section, w, today)
        week.titles.extend(titles)
        week.stats.append(stats)
    if cfg.display.next_week:
        week.next_up = collect_next_week(src, cfg, w)
    if src.seerr and cfg.hero.seerr_bonus:
        req = src.seerr.requesters()
        for t in week.titles:
            if t.tmdb_id:
                t.requested_by = req.get(f"{'movie' if t.kind == 'movie' else 'tv'}:{t.tmdb_id}", 0)
    return week
