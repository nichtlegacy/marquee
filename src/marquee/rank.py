"""Which titles make it onto the poster, and in which order.

Quality is the IMDb rating when Plex has one, otherwise a vote-weighted TMDb average, so a
9.6 from eight votes does not beat an 8.2 from thousands. The row score multiplies quality
(squared, it matters most) with freshness and a damped popularity. The large spot on the left
compares each title to the median of its own library first, so libraries whose ratings run
high (anime on IMDb) do not win every week.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date

from .config import Config
from .models import Title

BAYES_M = 30
BAYES_C = 6.5


def quality(t: Title) -> float:
    if t.ratings.imdb is not None:
        return t.ratings.imdb
    n, v = t.vote_count or 0, t.vote_average or 0.0
    return (n * v + BAYES_M * BAYES_C) / (n + BAYES_M)


def freshness(t: Title, today: date, *, by_release_only: bool = False) -> float:
    if not by_release_only and t.kind == "show" and t.latest_air and (today - t.latest_air).days <= 30:
        return 1.0  # currently airing
    if not t.released:
        return 0.7
    age = (today - t.released).days
    return 1.0 if age <= 183 else 0.85 if age <= 730 else 0.7


def row_score(t: Title, today: date) -> float:
    return t.quality**2 / 10 * freshness(t, today) * math.log10((t.popularity or 0) + 10)


def min_votes(cfg: Config, t: Title) -> int:
    return cfg.filters.min_votes_movie if t.kind == "movie" else cfg.filters.min_votes_show


def eligible(cfg: Config, t: Title) -> bool:
    return (
        not t.is_upgrade
        and bool(t.thumb or t.tmdb_id)
        and t.quality >= cfg.filters.min_rating
        and (t.vote_count or 0) >= min_votes(cfg, t)
    )


def score_all(titles: Sequence[Title], today: date) -> None:
    for t in titles:
        t.quality = round(quality(t), 2)
        t.score = round(row_score(t, today), 3)


def pick_row(cfg: Config, titles: Sequence[Title], exclude: set[str], n: int) -> list[Title]:
    """Best new titles of one library; if fewer than `n` pass the filters, fill step by step
    with looser rules (never upgrades), then with shows that only got new episodes."""
    pool = [t for t in titles if t.rating_key not in exclude and not t.is_upgrade and (t.thumb or t.tmdb_id)]
    new = sorted([t for t in pool if t.is_new], key=lambda t: -t.score)
    row = [t for t in new if eligible(cfg, t)][:n]
    if not cfg.filters.fill_rows:
        return row
    steps: list[Callable[[Title], bool]] = [
        lambda t: t.quality >= cfg.filters.min_rating and (t.vote_count or 0) >= 10,
        lambda t: t.quality >= cfg.filters.min_rating,
        lambda t: t.quality >= cfg.filters.min_rating - 0.5,
    ]
    for step in steps:
        if len(row) >= n:
            break
        row += [t for t in new if t not in row and step(t)][: n - len(row)]
    if len(row) < n and cfg.filters.fill_with_new_episodes:
        returning = sorted(
            [t for t in pool if not t.is_new and t.quality >= cfg.filters.min_rating], key=lambda t: -t.score
        )
        row += returning[: n - len(row)]
    if len(row) < n:
        row += [t for t in new if t not in row][: n - len(row)]
    return row


@dataclass
class HeroPick:
    title: Title | None
    library: str | None
    blocked: str | None
    candidates: dict[str, tuple[str, float]]  # library -> (title, score)


def pick_hero(cfg: Config, titles: Sequence[Title], today: date, history: list[str]) -> HeroPick:
    hero_libs = [lib.plex for lib in cfg.libraries if lib.hero]
    medians: dict[str, float] = {}
    for lib in hero_libs:
        qs = [t.quality for t in titles if t.library == lib and not t.is_upgrade and t.is_new]
        medians[lib] = statistics.median(qs) if qs else cfg.filters.min_rating

    def hero_score(t: Title) -> float:
        q_norm = t.quality - medians[t.library] + 7.0
        bonus = 1.0
        if cfg.hero.seerr_bonus and t.requested_by:
            bonus += 0.25 + (0.15 if t.requested_by >= 2 else 0)
        return (
            q_norm**2
            / 10
            * freshness(t, today, by_release_only=True)
            * math.log10((t.popularity or 0) + 10)
            * bonus
        )

    best: dict[str, Title] = {}
    for lib in hero_libs:
        pool = [t for t in titles if t.library == lib and t.is_new and eligible(cfg, t) and t.tmdb_id]
        if pool:
            best[lib] = max(pool, key=hero_score)
    limit = cfg.hero.max_same_library_in_row
    blocked = None
    if limit > 0 and len(history) >= limit and len(set(history[-limit:])) == 1:
        blocked = history[-1]
    choices = [t for lib, t in best.items() if lib != blocked] or list(best.values())
    chosen = max(choices, key=hero_score) if choices else None
    return HeroPick(
        chosen,
        chosen.library if chosen else None,
        blocked,
        {lib: (t.title, round(hero_score(t), 2)) for lib, t in best.items()},
    )


@dataclass
class Layout:
    hero: HeroPick
    rows: list[tuple[str, list[Title]]]  # (label, titles)


def build_layout(cfg: Config, titles: Sequence[Title], today: date, history: list[str]) -> Layout:
    score_all(titles, today)
    hero = pick_hero(cfg, titles, today, history)
    exclude = {hero.title.rating_key} if hero.title else set()
    rows = []
    for lib in cfg.libraries:
        lib_titles = [t for t in titles if t.library == lib.plex]
        rows.append((lib.label, pick_row(cfg, lib_titles, exclude, cfg.display.posters_per_row)))
    return Layout(hero, rows)
