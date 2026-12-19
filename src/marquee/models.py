"""Plain data shapes passed between collecting, ranking and rendering."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Literal

Kind = Literal["movie", "show"]


@dataclass
class Ratings:
    imdb: float | None = None  # 0-10
    tmdb: int | None = None  # percent
    rt_critic: int | None = None  # percent
    rt_critic_fresh: bool | None = None
    rt_audience: int | None = None  # percent
    rt_audience_upright: bool | None = None


@dataclass
class Title:
    """A movie or a show that has something new in the window."""

    library: str  # Plex library title
    label: str  # display label of the library
    kind: Kind
    rating_key: str
    title: str
    year: int | None
    summary: str
    genres: list[str]
    thumb: str | None
    ratings: Ratings
    tmdb_id: int | None = None
    art: str | None = None  # Plex background image path
    tvdb_id: int | None = None
    released: date | None = None  # movie release / first air date
    duration_ms: int | None = None
    episode_count: int | None = None  # episodes in the library (shows)
    # what happened in the window
    is_new: bool = True  # new in the library (False: show that only got new episodes)
    new_episodes: int = 0
    latest_episode: str | None = None  # "S02E07"
    latest_air: date | None = None
    is_upgrade: bool = False
    # TMDb enrichment
    vote_average: float | None = None
    vote_count: int | None = None
    popularity: float | None = None
    # ranking
    quality: float = 0.0
    score: float = 0.0
    requested_by: int = 0  # distinct Seerr users


@dataclass
class NextUp:
    kind: Kind
    tmdb_id: int
    title: str
    when: datetime
    label: str  # "S04E10", "S02E07–E08" or "Film"
    event: str | None = None  # "season_finale", "series_premiere", ...
    popularity: float = 0.0
    vote_average: float = 0.0
    score: float = 0.0


@dataclass
class LibraryStats:
    library: str
    label: str
    total: int
    added: int


@dataclass
class Week:
    year: int
    number: int
    start: datetime
    end: datetime
    titles: list[Title] = field(default_factory=list)
    stats: list[LibraryStats] = field(default_factory=list)
    next_up: list[NextUp] = field(default_factory=list)

    @property
    def key(self) -> str:
        return f"{self.year}-W{self.number:02d}"
