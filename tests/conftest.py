from __future__ import annotations

from datetime import date
from typing import Any

import pytest

from marquee.config import Config
from marquee.models import Ratings, Title


def base_config(**over: Any) -> dict[str, Any]:
    cfg: dict[str, Any] = {
        "state_dir": "/tmp/marquee-test",
        "plex": {"url": "http://plex:32400/", "token": "t"},
        "tmdb": {"read_token": "r"},
        "arr": {"radarr": {"type": "radarr", "url": "http://radarr:7878", "api_key": "k"}},
        "libraries": [
            {"plex": "Movies", "label": "Filme", "arr": "radarr"},
            {"plex": "Shows", "label": "Serien"},
            {"plex": "Anime", "label": "Anime", "hero": False},
        ],
    }
    cfg.update(over)
    return cfg


@pytest.fixture
def cfg() -> Config:
    return Config.model_validate(base_config())


_n = 0


def make_title(library: str = "Movies", **kw: Any) -> Title:
    global _n
    _n += 1
    label = {"Movies": "Filme", "Shows": "Serien", "Anime": "Anime"}.get(library, library)
    imdb = kw.pop("imdb", 7.0)
    defaults: dict[str, Any] = {
        "library": library,
        "label": label,
        "kind": "movie" if library == "Movies" else "show",
        "rating_key": str(_n),
        "title": f"Title {_n}",
        "year": 2026,
        "summary": "",
        "genres": ["Drama"],
        "thumb": "/thumb",
        "ratings": Ratings(imdb=imdb),
        "tmdb_id": 1000 + _n,
        "released": date(2026, 11, 1),
        "vote_count": 500,
        "vote_average": 7.0,
        "popularity": 50.0,
    }
    defaults.update(kw)
    return Title(**defaults)
