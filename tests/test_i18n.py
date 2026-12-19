from datetime import datetime, timedelta
from pathlib import Path

import pytest
import yaml

from marquee import i18n
from marquee.config import Config
from marquee.weeks import parse_week_key

from .conftest import base_config


def keys(d: dict, prefix: str = "") -> set[str]:
    out = set()
    for k, v in d.items():
        out |= keys(v, f"{prefix}{k}.") if isinstance(v, dict) else {f"{prefix}{k}"}
    return out


@pytest.mark.parametrize("code", i18n.available())
def test_builtin_locales_are_complete(code):
    """A built-in translation must define every key the reference (English) defines."""
    ref = keys(i18n._raw("en", None))
    own = keys(i18n._raw(code, None))
    assert ref - own == set(), f"{code}.yml is missing keys"
    assert own - ref == set(), f"{code}.yml has keys English does not know"
    loc = i18n.load(code)
    assert len(loc._get("weekdays")) == 7 and len(loc._get("months")) == 12


def span(code: str, week: str) -> str:
    w = parse_week_key(week, "Europe/Berlin")
    return i18n.load(code).span(w.start, w.end - timedelta(days=1))


def test_spans():
    assert span("de", "2026-W50") == "7.–13. Dezember"
    assert span("en", "2026-W50") == "December 7–13"
    assert span("de", "2026-W53") == "28. Dezember – 3. Januar"
    assert span("en", "2026-W53") == "December 28 – January 3"


def test_numbers_percent_plural_dates():
    de, en = i18n.load("de"), i18n.load("en")
    assert de.number(6306) == "6.306" and en.number(6306) == "6,306"
    assert de.number(7.6, 1) == "7,6" and en.number(7.6, 1) == "7.6"
    assert de.percent(87) == "87 %" and en.percent(87) == "87%"
    assert de.plural("episodes", 1) == "1 Folge" and de.plural("episodes", 8) == "8 Folgen"
    assert en.plural("episodes", 1) == "1 episode"
    dt = datetime(2026, 12, 18, 23, 5)
    assert de.date("card_date", dt) == "Fr 18.12." and en.date("card_date", dt) == "Fri Dec 18"
    assert de.date("as_of", dt) == "18.12., 23:05" and en.date("as_of", dt) == "Dec 18, 23:05"


def test_locale_dir_adds_language_and_falls_back(tmp_path: Path):
    (tmp_path / "fr.yml").write_text(
        yaml.safe_dump(
            {"name": "Français", "tmdb_language": "fr-FR", "text": {"next_week": "La semaine prochaine"}}
        ),
        encoding="utf-8",
    )
    (tmp_path / "de.yml").write_text(yaml.safe_dump({"text": {"movie": "Spielfilm"}}), encoding="utf-8")
    assert "fr" in i18n.available(str(tmp_path))
    fr = i18n.load("fr", str(tmp_path))
    assert fr.t("next_week") == "La semaine prochaine"
    assert fr.t("movie") == "Movie"  # missing key -> English
    de = i18n.load("de", str(tmp_path))
    assert de.t("movie") == "Spielfilm" and de.t("next_week") == "Nächste Woche"  # override one key only


def test_unknown_locale_lists_available():
    with pytest.raises(ValueError, match="available: de, en"):
        Config.model_validate(base_config(locale="xx"))


def test_language_settings_follow_locale():
    de = Config.model_validate(base_config(discord={"webhook_url": "https://discord.com/api/webhooks/1/x"}))
    assert de.tmdb.language == "de-DE" and de.tmdb.image_languages == ["de", "en"]
    assert de.discord and de.discord.headline == "Neu auf Plex"
    en = Config.model_validate(base_config(locale="en"))
    assert en.tmdb.language == "en-US" and en.tmdb.image_languages == ["en"]
    pinned = Config.model_validate(base_config(locale="en", tmdb={"read_token": "r", "language": "de-DE"}))
    assert pinned.tmdb.language == "de-DE" and pinned.tmdb.image_languages == ["de", "en"]
