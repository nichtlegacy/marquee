"""Localization: every word, date and number on the poster and in the message.

Locales are YAML files. The built-in ones live in `marquee/locales/`; a `locale_dir` from the
config can add new languages or override single keys of built-in ones. English is the reference:
any key a locale leaves out falls back to `en.yml`, so a partial translation still renders.
"""

from __future__ import annotations

from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

BUILTIN_DIR = Path(__file__).parent / "locales"
FALLBACK = "en"


class LocaleError(ValueError):
    pass


def _merge(base: dict[str, Any], over: dict[str, Any]) -> dict[str, Any]:
    out = dict(base)
    for k, v in over.items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def _read(path: Path) -> dict[str, Any]:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as e:
        raise LocaleError(f"locale file {path} is not valid YAML: {e}") from e
    if not isinstance(data, dict):
        raise LocaleError(f"locale file {path} must contain a mapping")
    return data


def _dirs(locale_dir: str | None) -> list[Path]:
    return [BUILTIN_DIR, *([Path(locale_dir)] if locale_dir else [])]


def available(locale_dir: str | None = None) -> list[str]:
    codes = {p.stem for d in _dirs(locale_dir) if d.is_dir() for p in d.glob("*.yml")}
    return sorted(codes)


def _raw(code: str, locale_dir: str | None) -> dict[str, Any]:
    data: dict[str, Any] = {}
    for d in _dirs(locale_dir):
        f = d / f"{code}.yml"
        if f.is_file():
            data = _merge(data, _read(f))
    return data


@lru_cache(maxsize=16)
def load(code: str, locale_dir: str | None = None) -> Locale:
    if code not in available(locale_dir):
        raise LocaleError(f"unknown locale {code!r}; available: {', '.join(available(locale_dir))}")
    data = _raw(code, locale_dir)
    if code != FALLBACK:
        data = _merge(_raw(FALLBACK, locale_dir), data)
    return Locale(code, data)


class Locale:
    def __init__(self, code: str, data: dict[str, Any]):
        self.code, self.data = code, data

    # --- lookup -------------------------------------------------------------------------
    def _get(self, path: str) -> Any:
        node: Any = self.data
        for part in path.split("."):
            if not isinstance(node, dict) or part not in node:
                raise KeyError(f"locale {self.code!r} has no key {path!r}")
            node = node[part]
        return node

    def t(self, key: str, **kw: Any) -> str:
        """`text.<key>`, formatted with `kw`."""
        value = self._get(f"text.{key}")
        return str(value).format(**kw) if kw else str(value)

    def plural(self, key: str, n: int) -> str:
        """`text.<key>.one` for n == 1, else `.other`."""
        forms = self._get(f"text.{key}")
        form = forms.get("one") if n == 1 and "one" in forms else forms["other"]
        return str(form).format(n=self.number(n))

    @property
    def name(self) -> str:
        return str(self.data.get("name", self.code))

    @property
    def tmdb_language(self) -> str:
        return str(self.data.get("tmdb_language", "en-US"))

    # --- numbers --------------------------------------------------------------------------
    def number(self, n: float, digits: int = 0) -> str:
        s = f"{n:,.{digits}f}"
        sep = self._get("number")
        return s.replace(",", "\0").replace(".", sep["decimal"]).replace("\0", sep["thousands"])

    def percent(self, n: int) -> str:
        return str(self._get("percent")).format(n=n)

    # --- dates ------------------------------------------------------------------------------
    def _fields(self, dt: datetime, prefix: str = "") -> dict[str, Any]:
        return {
            f"{prefix}weekday": self._get("weekdays")[dt.weekday()],
            f"{prefix}day": dt.day,
            f"{prefix}month": dt.month,
            f"{prefix}month_name": self._get("months")[dt.month - 1],
            f"{prefix}month_short": self._get("months_short")[dt.month - 1],
            f"{prefix}year": dt.year,
            f"{prefix}hour": dt.hour,
            f"{prefix}minute": dt.minute,
        }

    def date(self, fmt: str, dt: datetime) -> str:
        """Format `formats.<fmt>` with the fields of `dt` (already in local time)."""
        return str(self._get(f"formats.{fmt}")).format(**self._fields(dt))

    def span(self, first: datetime, last: datetime) -> str:
        """First and last day of a week: '7.–13. Dezember' / 'December 7–13'."""
        same = (first.year, first.month) == (last.year, last.month)
        fmt = self._get("formats.span_same_month" if same else "formats.span")
        return str(fmt).format(**self._fields(first, "start_"), **self._fields(last, "end_"))
