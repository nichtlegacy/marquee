"""Configuration: one YAML file for behaviour, environment variables for secrets.

Any string value in the YAML may reference an environment variable as ``${NAME}`` or
``${NAME:-default}``. Secrets (tokens, API keys, the webhook URL) are expected to come in
that way so the YAML file itself can be shared or committed.

For every ``${NAME}`` marquee also accepts ``NAME_FILE`` pointing at a file that holds the value
(Docker/Compose secrets under ``/run/secrets``). Setting both is an error.
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlsplit

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from .i18n import Locale, LocaleError, available
from .i18n import load as load_locale

_ENV_REF = re.compile(r"\$\{([A-Z0-9_]+)(?::-([^}]*))?\}")


class ConfigError(ValueError):
    """Raised for a configuration that cannot work. The message is meant for the operator."""


class ConfigMissing(ConfigError):
    pass


def example_config() -> str:
    """The annotated example config, shipped inside the package (repo root in a checkout)."""
    for candidate in (
        Path(__file__).parent / "config.example.yml",
        Path(__file__).resolve().parents[2] / "config.example.yml",
    ):
        if candidate.is_file():
            return candidate.read_text(encoding="utf-8")
    raise ConfigError("config.example.yml is missing from this installation")


def env_value(name: str) -> str | None:
    """`NAME` from the environment, or the content of the file named by `NAME_FILE`."""
    file_var = f"{name}_FILE"
    if name in os.environ and file_var in os.environ:
        raise ConfigError(f"set either {name} or {file_var}, not both")
    if file_var in os.environ:
        path = Path(os.environ[file_var])
        try:
            return path.read_text(encoding="utf-8").strip()
        except (OSError, ValueError):
            raise ConfigError(
                f"{file_var}: cannot read secret file as UTF-8. Check the path and permissions."
            ) from None
    return os.environ.get(name)


def _expand(value: Any, missing: list[str]) -> Any:
    if isinstance(value, str):

        def repl(m: re.Match[str]) -> str:
            name, default = m.group(1), m.group(2)
            found = env_value(name)
            if found is not None:
                return found
            if default is not None:
                return default
            missing.append(name)
            return ""

        return _ENV_REF.sub(repl, value)
    if isinstance(value, dict):
        return {k: _expand(v, missing) for k, v in value.items()}
    if isinstance(value, list):
        return [_expand(v, missing) for v in value]
    return value


CUSTOM_EMOJI = re.compile(r"<(a?):(\w{2,32}):(\d{15,25})>")


def check_emoji(v: str | None) -> str | None:
    """A unicode emoji or a Discord custom emoji `<:name:id>`; empty means none."""
    if v is None or not v.strip():
        return None
    v = v.strip()
    if v.startswith("<") and not CUSTOM_EMOJI.fullmatch(v):
        raise ValueError("custom emoji must look like <:name:id> (type \\:name: in Discord to get it)")
    if not v.startswith("<") and (len(v) > 8 or any(c.isalnum() for c in v)):
        raise ValueError("emoji must be a single unicode emoji or <:name:id>")
    return v


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


def _service_url(v: str) -> str:
    try:
        parts = urlsplit(v)
        if (
            parts.scheme in ("http", "https")
            and parts.hostname
            and parts.port != 0
            and not any(c.isspace() for c in parts.netloc)
            and not (parts.query or parts.fragment)
        ):
            return v.rstrip("/")
    except ValueError:
        pass
    raise ValueError("use an http(s) base URL with a host and no query or fragment")


class PlexConfig(_Model):
    url: str
    token: str = Field(repr=False, min_length=1)
    timeout: float = Field(default=30.0, gt=0, allow_inf_nan=False)

    @field_validator("url")
    @classmethod
    def _strip(cls, v: str) -> str:
        return _service_url(v)


class TmdbConfig(_Model):
    read_token: str = Field(repr=False, min_length=1)
    language: str | None = Field(default=None, description="Default: the locale's tmdb_language, e.g. de-DE")
    image_languages: list[str] | None = Field(default=None, description="Default: [locale language, en]")


class ArrInstance(_Model):
    type: Literal["radarr", "sonarr"]
    url: str
    api_key: str = Field(repr=False, min_length=1)

    @field_validator("url")
    @classmethod
    def _strip(cls, v: str) -> str:
        return _service_url(v)


class SeerrConfig(_Model):
    url: str
    api_key: str = Field(repr=False, min_length=1)

    @field_validator("url")
    @classmethod
    def _strip(cls, v: str) -> str:
        return _service_url(v)


class Library(_Model):
    plex: str = Field(description="Plex library title (or section key)")
    label: str = Field(description="Heading shown on the poster, e.g. 'Filme'")
    arr: str | None = Field(
        default=None, description="Name of an entry under `arr:` for upgrade detection and the calendar"
    )
    hero: bool = Field(
        default=True, description="May a title from this library take the large spot on the left?"
    )
    emoji: str | None = Field(
        default=None, description="Shown before the count in the Discord message, unicode or <:name:id>"
    )

    @field_validator("emoji")
    @classmethod
    def _emoji(cls, v: str | None) -> str | None:
        return check_emoji(v)


class Filters(_Model):
    min_rating: float = 6.0
    min_votes_movie: int = 50
    min_votes_show: int = 10
    hide_upgrades: bool = True
    fill_rows: bool = True
    fill_with_new_episodes: bool = True
    episode_max_age_days: int = 14


class HeroRules(_Model):
    max_same_library_in_row: int = 2
    seerr_bonus: bool = True


class Posters(_Model):
    source: Literal["assets", "tmdb", "plex"] = "tmdb"
    asset_dir: str | None = None
    asset_patterns: list[str] = Field(
        default_factory=lambda: [
            "{asset_dir}/.central/{kind_plural}/tmdbid-{tmdb}/poster.jpg",
            "{asset_dir}/{library}/{title} ({year})/poster.jpg",
        ]
    )


class Display(_Model):
    posters_per_row: int = Field(default=6, ge=3, le=8)
    poster_ratings: bool = False
    row_counts: bool = False
    library_totals: bool = True
    next_week: bool = True
    next_week_cards: int = Field(default=4, ge=2, le=6, description="Cards per row")
    next_week_rows: Literal["auto"] | int = Field(
        default="auto", description="auto: 3 library rows -> 1, 2 -> 2, 1 -> 3"
    )
    hero_ratings: list[Literal["rt_critic", "rt_audience", "imdb", "tmdb"]] = Field(
        default_factory=lambda: ["rt_critic", "rt_audience", "imdb", "tmdb"]
    )
    summary_lines: int = Field(default=3, ge=1, le=6)

    @field_validator("next_week_rows")
    @classmethod
    def _rows(cls, v: str | int) -> str | int:
        if v != "auto" and not 1 <= int(v) <= 3:
            raise ValueError("next_week_rows must be auto, 1, 2 or 3")
        return v


class Branding(_Model):
    name: str = "PLEX"
    accent: str = "#e5a00d"

    @field_validator("accent")
    @classmethod
    def _hex(cls, v: str) -> str:
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", v):
            raise ValueError("accent must be a hex colour like #e5a00d")
        return v


class DiscordConfig(_Model):
    webhook_url: str = Field(repr=False)
    username: str | None = None
    avatar_url: str | None = None
    author: str | None = Field(default=None, description="Line above the headline. Default: branding.name")
    author_emoji: str | None = None
    logo_url: str | None = Field(default=None, description="Square image top right of the message")
    headline: str | None = Field(default=None, description="Default: the locale's headline")
    plex_button: bool = True
    plex_web_url: str = Field(default="https://app.plex.tv/desktop", description="Base of the Plex links")
    plex_emoji: str | None = Field(default=None, description="On the Plex buttons and in the footer")
    silent: bool = True

    @field_validator("author_emoji", "plex_emoji")
    @classmethod
    def _emoji(cls, v: str | None) -> str | None:
        return check_emoji(v)

    @field_validator("username", "avatar_url", "author", "logo_url")
    @classmethod
    def _empty_is_unset(cls, v: str | None) -> str | None:
        return v.strip() or None if v is not None else None

    @field_validator("logo_url", "avatar_url", "plex_web_url")
    @classmethod
    def _http(cls, v: str | None) -> str | None:
        if v is not None and not re.match(r"https?://", v):
            raise ValueError("must be an http(s) URL")
        return v.rstrip("/") if v else v

    @field_validator("webhook_url")
    @classmethod
    def _webhook(cls, v: str) -> str:
        v = v.split("?", 1)[0].rstrip("/")
        if not re.fullmatch(
            r"https://(?:(?:ptb|canary)\.)?discord(?:app)?\.com/api(?:/v\d+)?/webhooks/\d+/[\w-]+", v
        ):
            raise ValueError("webhook_url does not look like a Discord webhook URL")
        return v


class Schedule(_Model):
    update_every_minutes: int = Field(default=60, ge=5)
    rollover_hour: int = Field(
        default=3, ge=0, le=23, description="Local hour on Monday when the old week is closed"
    )


class Config(_Model):
    locale: str = "de"
    locale_dir: str | None = Field(default=None, description="Extra locale files (<code>.yml), see docs")
    timezone: str = "Europe/Berlin"
    state_dir: str = Field(default="/data", min_length=1)
    branding: Branding = Field(default_factory=Branding)
    plex: PlexConfig
    tmdb: TmdbConfig
    arr: dict[str, ArrInstance] = Field(default_factory=dict)
    seerr: SeerrConfig | None = None
    libraries: list[Library]
    filters: Filters = Field(default_factory=Filters)
    hero: HeroRules = Field(default_factory=HeroRules)
    posters: Posters = Field(default_factory=Posters)
    display: Display = Field(default_factory=Display)
    discord: DiscordConfig | None = None
    schedule: Schedule = Field(default_factory=Schedule)

    @model_validator(mode="after")
    def _check(self) -> Config:
        if not 1 <= len(self.libraries) <= 5:
            raise ValueError(f"1 to 5 libraries are supported, got {len(self.libraries)}")
        for i, lib in enumerate(self.libraries):
            if lib.arr and lib.arr not in self.arr:
                raise ValueError(f"libraries.{i}.arr must reference an instance defined under `arr:`")
        if self.posters.source == "assets" and not self.posters.asset_dir:
            raise ValueError("posters.source is 'assets' but posters.asset_dir is not set")
        if not any(lib.hero for lib in self.libraries):
            raise ValueError("no library has `hero: true`; the large spot needs at least one")
        # Everything language-dependent follows the locale unless set explicitly.
        loc = self.lang
        if self.tmdb.language is None:
            self.tmdb.language = loc.tmdb_language
        if self.tmdb.image_languages is None:
            self.tmdb.image_languages = list(dict.fromkeys([self.tmdb.language.split("-")[0], "en"]))
        if self.discord and self.discord.headline is None:
            self.discord.headline = loc.t("headline")
        return self

    @property
    def lang(self) -> Locale:
        try:
            return load_locale(self.locale, self.locale_dir)
        except (LocaleError, OSError, UnicodeError):
            raise ValueError(
                f"check locale and locale_dir. Built-ins available: {', '.join(available())}"
            ) from None


def load_config(path: str | Path) -> Config:
    p = Path(path)
    if not p.is_file():
        raise ConfigMissing(f"config file not found: {p}")
    try:
        raw = yaml.safe_load(p.read_text(encoding="utf-8"))
    except yaml.YAMLError as e:
        mark = getattr(e, "problem_mark", None)
        where = f" at line {mark.line + 1}, column {mark.column + 1}" if mark else ""
        raise ConfigError(f"config file is not valid YAML{where}") from None
    except UnicodeError:
        raise ConfigError("config file must be UTF-8") from None
    except (RecursionError, ValueError):
        raise ConfigError("check YAML nesting and scalar values") from None
    except OSError:
        raise ConfigMissing("cannot read config file. Check file permissions.") from None
    if not isinstance(raw, dict):
        raise ConfigError("config file must contain a YAML mapping")
    missing: list[str] = []
    try:
        expanded = _expand(raw, missing)
    except RecursionError:
        raise ConfigError("configuration is nested too deeply or contains recursive aliases") from None
    if missing:
        names = ", ".join(sorted(set(missing)))
        raise ConfigError(f"environment variables referenced in the config are not set: {names}")
    # Optional blocks whose required values came out empty are treated as "not configured".
    if isinstance(expanded.get("seerr"), dict) and not expanded["seerr"].get("url"):
        expanded["seerr"] = None
    if isinstance(expanded.get("discord"), dict) and not expanded["discord"].get("webhook_url"):
        expanded["discord"] = None
    if isinstance(expanded.get("arr"), dict):
        dropped = {k for k, v in expanded["arr"].items() if isinstance(v, dict) and not v.get("url")}
        expanded["arr"] = {k: v for k, v in expanded["arr"].items() if k not in dropped}
        if isinstance(expanded.get("libraries"), list):
            for lib in expanded["libraries"]:
                if isinstance(lib, dict) and isinstance(lib.get("arr"), str) and lib["arr"] in dropped:
                    lib["arr"] = None
    try:
        return Config.model_validate(expanded)
    except ValidationError as e:
        # A missing field can otherwise print its entire parent, including resolved secrets.
        errors = e.errors(include_input=False, include_context=False, include_url=False)
        details = [f"{'.'.join(map(str, err['loc'])) or 'config'}: {err['msg']}" for err in errors]
        raise ConfigError("; ".join(details)) from None
