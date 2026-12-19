from datetime import UTC, date, datetime

import pytest

from marquee.config import Config
from marquee.message import build_components, emoji_payload, escape_markdown, plex_item_url
from marquee.models import LibraryStats, Week
from marquee.rank import build_layout
from marquee.weeks import parse_week_key

from .conftest import base_config, make_title

NOW = datetime(2026, 12, 10, 12, tzinfo=UTC)
PLEX = "<:Plex:1548734875421642832>"


def config(**discord) -> Config:
    libs = base_config()["libraries"]
    libs[0]["emoji"] = "🎬"
    return Config.model_validate(
        base_config(
            libraries=libs,
            branding={"name": "CINEMA CLUB"},
            discord={"webhook_url": "https://discord.com/api/webhooks/1/x", **discord},
        )
    )


def build(cfg: Config, *, final: bool = False, machine_id: str | None = "abc", stats=None):
    w = parse_week_key("2026-W51", "Europe/Berlin")
    titles = [make_title(imdb=8.0, title="Big One", rating_key="77"), make_title(imdb=7.0)]
    stats = stats or [LibraryStats("Movies", "Filme", 100, 7), LibraryStats("Shows", "Serien", 50, 0)]
    week = Week(w.year, w.number, w.start, w.end, titles=titles, stats=stats)
    layout = build_layout(cfg, titles, date(2026, 12, 16), [])
    [container] = build_components(
        cfg, week, w, layout, filename="w.png", updated=NOW, final=final, machine_id=machine_id
    )
    return container


def of_type(container, t):
    return [c for c in container["components"] if c["type"] == t]


def test_full_message():
    c = build(config(logo_url="https://example.com/logo.png", plex_emoji=PLEX))
    assert c["type"] == 17 and c["accent_color"] == 0xE5A00D
    [section] = of_type(c, 9)
    assert section["accessory"]["media"]["url"] == "https://example.com/logo.png"
    header = section["components"][0]["content"].splitlines()
    assert header[0] == "**CINEMA CLUB**"
    assert header[1].startswith("## [Neu auf Plex](https://app.plex.tv/desktop#!/media/abc/")
    assert header[2] == "-# Woche 51 · 14.–20. Dezember"
    [gallery] = of_type(c, 12)
    item = gallery["items"][0]
    assert item["media"]["url"] == "attachment://w.png"
    assert item["description"].startswith("Neu in Woche 51: Big One")
    texts = [t["content"] for t in of_type(c, 10)]
    assert not any("**+" in t for t in texts)  # no counts line, the image has them
    [row] = of_type(c, 1)
    plex, hero = row["components"]
    assert plex["label"] == "In Plex öffnen" and plex["style"] == 5
    assert plex["emoji"] == {"id": "1548734875421642832", "name": "Plex", "animated": False}
    assert hero["label"] == "Big One" and hero["emoji"] == {"name": "🎬"}
    assert hero["url"] == plex_item_url("https://app.plex.tv/desktop", "abc", "77")
    assert texts[-1] == f"-# {PLEX} Aktualisiert <t:{int(NOW.timestamp())}:R>"
    assert of_type(c, 14)  # divider above the footer


def test_final_week_footer_and_no_logo():
    c = build(config(), final=True)
    assert not of_type(c, 9)  # no logo: plain text header
    assert of_type(c, 10)[0]["content"].startswith("**CINEMA CLUB**")
    assert of_type(c, 10)[-1]["content"] == f"-# Woche abgeschlossen · <t:{int(NOW.timestamp())}:f>"


def test_without_plex_id_there_are_no_links():
    c = build(config(), machine_id=None)
    assert not of_type(c, 1)
    assert "](" not in of_type(c, 10)[0]["content"]
    assert not of_type(build(config(plex_button=False)), 1)


def test_item_url_is_the_plex_web_route():
    assert plex_item_url("https://app.plex.tv/desktop", "m1", "42") == (
        "https://app.plex.tv/desktop#!/server/m1/details?key=%2Flibrary%2Fmetadata%2F42"
    )


def test_emoji_parsing_and_validation():
    assert emoji_payload("<a:dance:123456789012345678>") == {
        "id": "123456789012345678",
        "name": "dance",
        "animated": True,
    }
    assert emoji_payload("📺") == {"name": "📺"}
    assert emoji_payload(None) is None
    assert config(plex_emoji="").discord.plex_emoji is None  # empty env var = none
    with pytest.raises(ValueError, match="custom emoji"):
        config(plex_emoji="<:Plex>")
    with pytest.raises(ValueError, match="single unicode emoji"):
        config(plex_emoji="Plex")


def test_markdown_in_names_stays_literal():
    assert escape_markdown("*batteries not included") == "\\*batteries not included"
    c = build(config(author="__Vault__"))
    assert of_type(c, 10)[0]["content"].startswith("**\\_\\_Vault\\_\\_**")
