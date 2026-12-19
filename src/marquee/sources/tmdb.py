"""TMDb v3 with a v4 read access token: votes, popularity, posters, textless backdrops, logos."""

from __future__ import annotations

from functools import lru_cache
from typing import Any, Literal

from .http import SourceError, get_bytes, get_json, make_client

SERVICE = "TMDb"
IMAGE_BASE = "https://image.tmdb.org/t/p"
Media = Literal["movie", "tv"]


class TmdbClient:
    def __init__(self, read_token: str, language: str = "de-DE", image_languages: list[str] | None = None):
        self._c = make_client(
            "https://api.themoviedb.org/3",
            {"Authorization": f"Bearer {read_token}", "Accept": "application/json"},
        )
        self._img = make_client(IMAGE_BASE, {})
        self.language = language
        self.image_languages = image_languages or ["de", "en"]
        self.details = lru_cache(maxsize=2048)(self._details)  # type: ignore[method-assign]
        self.images = lru_cache(maxsize=512)(self._images)  # type: ignore[method-assign]

    def close(self) -> None:
        self._c.close()
        self._img.close()

    def check(self) -> None:
        get_json(self._c, SERVICE, "/configuration")

    def _details(self, media: Media, tmdb_id: int) -> dict[str, Any]:
        try:
            return get_json(self._c, SERVICE, f"/{media}/{tmdb_id}", {"language": self.language})
        except SourceError:
            return {}

    def _images(self, media: Media, tmdb_id: int) -> dict[str, Any]:
        langs = ",".join([*self.image_languages, "null"])
        try:
            return get_json(self._c, SERVICE, f"/{media}/{tmdb_id}/images", {"include_image_language": langs})
        except SourceError:
            return {}

    def _ranked(self, entries: list[dict[str, Any]], prefer: list[str | None]) -> list[dict[str, Any]]:
        order = {lang: i for i, lang in enumerate(prefer)}
        return sorted(
            entries, key=lambda e: (order.get(e.get("iso_639_1"), 99), -(e.get("vote_average") or 0))
        )

    def poster_path(self, media: Media, tmdb_id: int) -> str | None:
        posters = self.images(media, tmdb_id).get("posters", [])
        ranked = self._ranked(posters, [*self.image_languages, None])
        return ranked[0]["file_path"] if ranked else None

    def backdrop_path(self, media: Media, tmdb_id: int) -> str | None:
        """Textless first: a backdrop with a burnt-in title clashes with the logo on top."""
        backdrops = self.images(media, tmdb_id).get("backdrops", [])
        ranked = self._ranked(backdrops, [None, *self.image_languages])
        if ranked:
            return ranked[0]["file_path"]
        # Only backdrops in other languages exist: TMDb's own pick is better than nothing.
        return self.details(media, tmdb_id).get("backdrop_path")

    def logo_path(self, media: Media, tmdb_id: int) -> str | None:
        logos = [lg for lg in self.images(media, tmdb_id).get("logos", []) if lg.get("iso_639_1")]
        ranked = self._ranked(logos, list(self.image_languages))
        ranked = [lg for lg in ranked if lg.get("iso_639_1") in self.image_languages]
        return ranked[0]["file_path"] if ranked else None

    def image(self, file_path: str, size: str) -> bytes | None:
        return get_bytes(self._img, SERVICE, f"/{size}{file_path}")
