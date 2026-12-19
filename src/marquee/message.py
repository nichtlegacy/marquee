"""The Discord message around the image, as Components V2.

Layout (one container in the accent colour):

    **CINEMA CLUB**                                   [logo]
    ## Neu auf Plex
    -# Woche 51 · 14.–20. Dezember
    [ the weekly image ]
    [ <plex> In Plex öffnen ]  [ 🎬 Highlight title ]
    ────────────────
    -# <plex> Aktualisiert vor 5 Minuten

A plain channel webhook may send non-interactive components only, so every button is a link.
See https://discord.com/developers/docs/components/reference
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any
from urllib.parse import quote

from .config import CUSTOM_EMOJI, Config
from .models import Week
from .rank import Layout
from .weeks import WeekWindow

ACTION_ROW, BUTTON, SECTION, TEXT, THUMBNAIL, GALLERY, SEPARATOR, CONTAINER = 1, 2, 9, 10, 11, 12, 14, 17
LINK_STYLE = 5
BUTTON_LABEL_LIMIT = 80
ALT_LIMIT = 1024


def escape_markdown(text: str) -> str:
    """Titles like '*batteries not included' must not turn into Discord formatting."""
    out = []
    for ch in text:
        out.append("\\" + ch if ch in "\\*_~`|[]()#>-" else ch)
    return "".join(out)


def emoji_payload(emoji: str | None) -> dict[str, Any] | None:
    """`<:Plex:123>` -> {"id": "123", "name": "Plex"}; a unicode emoji -> {"name": "🎬"}."""
    if not emoji:
        return None
    m = CUSTOM_EMOJI.fullmatch(emoji)
    if m:
        return {"id": m.group(3), "name": m.group(2), "animated": bool(m.group(1))}
    return {"name": emoji}


def plex_server_url(base: str, machine_id: str) -> str:
    return f"{base}#!/media/{machine_id}/com.plexapp.plugins.library"


def plex_item_url(base: str, machine_id: str, rating_key: str) -> str:
    """The route Tautulli and Plex Web use; on app.plex.tv the mobile apps take it over."""
    return f"{base}#!/server/{machine_id}/details?key={quote(f'/library/metadata/{rating_key}', safe='')}"


def _with_emoji(emoji: str | None, text: str) -> str:
    return f"{emoji} {text}" if emoji else text


def image_alt(cfg: Config, window: WeekWindow, layout: Layout) -> str:
    """Alt text of the image: every title on it, for screen readers and Discord's image view."""
    names = ([layout.hero.title.title] if layout.hero.title else []) + [
        t.title for _, row in layout.rows for t in row
    ]
    text = cfg.lang.t("image_alt", week=window.number, titles=", ".join(dict.fromkeys(names)))
    return text if len(text) <= ALT_LIMIT else text[: ALT_LIMIT - 1].rstrip(", ") + "…"


def build_components(
    cfg: Config,
    week: Week,
    window: WeekWindow,
    layout: Layout,
    *,
    filename: str,
    updated: datetime,
    final: bool,
    machine_id: str | None,
) -> list[dict[str, Any]]:
    d = cfg.discord
    assert d is not None
    loc = cfg.lang
    base = d.plex_web_url
    links = bool(d.plex_button and machine_id)

    headline = (d.headline or loc.t("headline")).format(brand=cfg.branding.name, week=window.number)
    headline = escape_markdown(headline)
    if links:
        assert machine_id is not None
        headline = f"[{headline}]({plex_server_url(base, machine_id)})"
    span = loc.span(window.start, window.end - timedelta(days=1))
    header = "\n".join(
        [
            _with_emoji(d.author_emoji, f"**{escape_markdown(d.author or cfg.branding.name)}**"),
            f"## {headline}",
            f"-# {loc.t('week_line', week=window.number, span=span)}",
        ]
    )
    body: list[dict[str, Any]] = []
    if d.logo_url:
        body.append(
            {
                "type": SECTION,
                "components": [{"type": TEXT, "content": header}],
                "accessory": {"type": THUMBNAIL, "media": {"url": d.logo_url}},
            }
        )
    else:
        body.append({"type": TEXT, "content": header})

    body.append(
        {
            "type": GALLERY,
            "items": [
                {
                    "media": {"url": f"attachment://{filename}"},
                    "description": image_alt(cfg, window, layout),
                }
            ],
        }
    )
    if links:
        assert machine_id is not None
        buttons = [_link(loc.t("open_plex"), plex_server_url(base, machine_id), d.plex_emoji)]
        hero = layout.hero.title
        if hero and hero.rating_key:
            lib = next((lib for lib in cfg.libraries if lib.plex == hero.library), None)
            buttons.append(
                _link(
                    hero.title,
                    plex_item_url(base, machine_id, str(hero.rating_key)),
                    lib.emoji if lib else None,
                )
            )
        body.append({"type": ACTION_ROW, "components": buttons})

    ts = int(updated.timestamp())
    footer = loc.t("footer_final", time=f"<t:{ts}:f>") if final else loc.t("footer_live", time=f"<t:{ts}:R>")
    body.append({"type": SEPARATOR, "divider": True, "spacing": 1})
    body.append({"type": TEXT, "content": "-# " + _with_emoji(d.plex_emoji, footer)})

    return [{"type": CONTAINER, "accent_color": int(cfg.branding.accent[1:], 16), "components": body}]


def _link(label: str, url: str, emoji: str | None) -> dict[str, Any]:
    if len(label) > BUTTON_LABEL_LIMIT:
        label = label[: BUTTON_LABEL_LIMIT - 1].rstrip() + "…"
    button: dict[str, Any] = {"type": BUTTON, "style": LINK_STYLE, "label": label, "url": url}
    if e := emoji_payload(emoji):
        button["emoji"] = e
    return button
