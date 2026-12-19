"""HTML template -> PNG with headless Chromium (Playwright)."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape

from ..config import Config
from ..i18n import Locale
from ..images import ImageFetcher, logos
from ..models import NextUp, Title, Week
from ..rank import Layout
from ..weeks import WeekWindow

log = logging.getLogger("marquee.render")
_env = Environment(
    loader=FileSystemLoader(Path(__file__).parent / "templates"), autoescape=select_autoescape(["j2", "html"])
)


def _runtime(ms: int | None, loc: Locale) -> str | None:
    if not ms:
        return None
    h, m = divmod(round(ms / 60000), 60)
    return loc.t("runtime_hours", h=h, m=m) if h else loc.t("runtime_minutes", m=m)


def _hero_ratings(cfg: Config, title: Title, icons: dict[str, str]) -> list[dict[str, str]]:
    r, loc, out = title.ratings, cfg.lang, []
    for key in cfg.display.hero_ratings:
        if key == "rt_critic" and r.rt_critic is not None:
            out.append(
                {
                    "css": "rt",
                    "icon": icons["rt-fresh" if r.rt_critic_fresh else "rt-rotten"],
                    "value": loc.percent(r.rt_critic),
                }
            )
        elif key == "rt_audience" and r.rt_audience is not None:
            out.append(
                {
                    "css": "rt",
                    "icon": icons["rt-upright" if r.rt_audience_upright else "rt-spilled"],
                    "value": loc.percent(r.rt_audience),
                }
            )
        elif key == "imdb" and r.imdb is not None:
            out.append({"css": "imdb", "icon": icons["imdb"], "value": loc.number(r.imdb, 1)})
        elif key == "tmdb" and r.tmdb is not None:
            out.append({"css": "tmdb", "icon": icons["tmdb"], "value": loc.percent(r.tmdb)})
    return out


def _card_rating(cfg: Config, title: Title, icons: dict[str, str]) -> dict[str, str] | None:
    if not cfg.display.poster_ratings:
        return None
    r = title.ratings
    if title.kind == "movie" and r.rt_audience is not None:
        return {
            "css": "pc",
            "icon": icons["rt-upright" if r.rt_audience_upright else "rt-spilled"],
            "value": cfg.lang.percent(r.rt_audience),
        }
    if r.imdb is not None:
        return {"css": "im", "icon": icons["imdb"], "value": cfg.lang.number(r.imdb, 1)}
    return None


def _when(n: NextUp, cfg: Config) -> str:
    from zoneinfo import ZoneInfo

    return cfg.lang.date("card_date", n.when.astimezone(ZoneInfo(cfg.timezone)))


def next_week_rows(cfg: Config, library_rows: int) -> int:
    """Rows of "next week" cards. `auto` hands the space of missing library rows to next week:
    3 library rows -> 1 row of cards, 2 -> 2 rows, 1 -> 3 rows (4 or 5 library rows: 1)."""
    rows = cfg.display.next_week_rows
    if rows == "auto":
        return min(3, max(1, 4 - library_rows))
    return int(rows)


def preview_cards(cfg: Config, week: Week, layout: Layout) -> list[NextUp]:
    """Select by rank first, then show the selected cards in calendar order."""
    if not cfg.display.next_week:
        return []
    rows = next_week_rows(cfg, sum(bool(row) for _, row in layout.rows))
    return sorted(week.next_up[: cfg.display.next_week_cards * rows], key=lambda n: n.when)


def build_context(
    cfg: Config, week: Week, window: WeekWindow, layout: Layout, fetcher: ImageFetcher, now: datetime
) -> dict[str, Any]:
    loc = cfg.lang
    icons = logos()
    hero_ctx = None
    if layout.hero.title:
        h = layout.hero.title
        art = fetcher.hero(h)
        size = (
            _runtime(h.duration_ms, loc)
            if h.kind == "movie"
            else (loc.plural("episodes", h.episode_count) if h.episode_count else None)
        )
        meta = [x for x in [", ".join(h.genres[:2]), str(h.year or ""), size] if x]
        hero_ctx = {
            "title": h.title,
            "backdrop": art.backdrop,
            "soft": art.soft,
            "logo": art.logo,
            "ratings": _hero_ratings(cfg, h, icons),
            "meta": meta,
            "summary": h.summary,
        }
    shown = [c for _, row in layout.rows for c in row]
    posters = fetcher.posters(shown)
    stats_by_label = {s.label: s for s in week.stats}
    rows = []
    for label, row in layout.rows:
        s = stats_by_label.get(label)
        rows.append(
            {
                "label": label,
                "count": s.added if (s and cfg.display.row_counts) else 0,
                "cards": [
                    {
                        "title": c.title,
                        "poster": posters.get(c.rating_key),
                        "rating": _card_rating(cfg, c, icons),
                    }
                    for c in row
                ],
            }
        )
    rows = [r for r in rows if r["cards"]]
    per_next = cfg.display.next_week_cards
    next_up = []
    if picks := preview_cards(cfg, week, layout):
        stills = fetcher.stills(picks)
        for n, img in zip(picks, stills, strict=True):
            next_up.append(
                {
                    "title": n.title,
                    "image": img,
                    "event": loc.t(f"events.{n.event}") if n.event else None,
                    "when": _when(n, cfg),
                    "label": loc.t("movie") if n.kind == "movie" else n.label,
                }
            )
    stats = []
    if cfg.display.library_totals:
        stats = [{"label": s.label, "total": loc.number(s.total), "added": s.added} for s in week.stats]
    local_now = now.astimezone(window.start.tzinfo)
    last_day = window.end - timedelta(days=1)
    stamp = loc.t(
        "stamp",
        span=loc.span(window.start, last_day),
        as_of=loc.t("as_of", date=loc.date("as_of", local_now)),
    )
    return {
        "locale": loc.code,
        "accent": cfg.branding.accent,
        "brand": cfg.branding.name,
        "week_title": loc.t("new_in_week", week=window.number),
        "hero": hero_ctx,
        "nothing_yet": loc.t("nothing_yet"),
        "summary_lines": cfg.display.summary_lines,
        "stats": stats,
        "rows": rows,
        "per_row": cfg.display.posters_per_row,
        "next_title": loc.t("next_week"),
        "next_up": next_up,
        # one row: as many columns as cards (3 cards fill the width); more rows keep the grid
        "next_tall": len(next_up) > per_next,
        "next_cols": per_next if len(next_up) > per_next else max(len(next_up), 1),
        "stamp": stamp,
    }


def render_html(context: dict[str, Any]) -> str:
    return _env.get_template("poster.html.j2").render(**context)


def screenshot(html: str, out: Path | None = None) -> bytes:
    """Render with Chromium. Images are inlined, so the page needs no network at all."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=["--disable-dev-shm-usage"])
        try:
            page = browser.new_page(viewport={"width": 1600, "height": 1000}, device_scale_factor=1)
            page.route(
                "**/*",
                lambda route: (
                    route.abort()
                    if not route.request.url.startswith(("data:", "about:"))
                    else route.continue_()
                ),
            )
            page.set_content(html, wait_until="load")
            page.wait_for_selector("body[data-ready='1']", timeout=15000)
            png = page.locator("#poster").screenshot(type="png")
        finally:
            browser.close()
    if out:
        out.write_bytes(png)
    return png
