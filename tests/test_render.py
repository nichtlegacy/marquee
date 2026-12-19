import shutil
from datetime import UTC, date, datetime

import pytest

from marquee.models import LibraryStats, NextUp, Week
from marquee.rank import build_layout
from marquee.render import build_context, render_html
from marquee.weeks import parse_week_key

from .conftest import make_title

PIXEL = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="


class StubFetcher:
    logo: str | None = None

    def hero(self, t):
        from marquee.images import HeroArt

        return HeroArt(backdrop=PIXEL, logo=self.logo)

    def posters(self, titles):
        return {t.rating_key: PIXEL for t in titles}

    def stills(self, items):
        return [PIXEL for _ in items]


def context(cfg):
    w = parse_week_key("2026-W50", "Europe/Berlin")
    titles = [make_title("Movies", imdb=7 + i / 10, title=f"Film <{i}>") for i in range(7)]
    titles += [make_title("Shows", imdb=7.2)]
    week = Week(
        w.year,
        w.number,
        w.start,
        w.end,
        titles=titles,
        stats=[LibraryStats("Movies", "Filme", 6306, 7), LibraryStats("Shows", "Serien", 659, 1)],
        next_up=[
            NextUp("show", 5, "Tulsa King", datetime(2026, 12, 18, 3, tzinfo=UTC), "S04E10", "season_finale")
        ],
    )
    layout = build_layout(cfg, titles, date(2026, 12, 10), [])
    return build_context(cfg, week, w, layout, StubFetcher(), datetime(2026, 12, 16, 22, 19, tzinfo=UTC))


def test_html_contains_the_week(cfg):
    html = render_html(context(cfg))
    assert "Woche 50" in html
    assert "6.306" in html and "+7" in html
    assert "7.–13. Dezember" in html and "Stand 16.12., 23:19" in html
    assert "Tulsa King" in html and "Staffelfinale" in html
    assert "Film &lt;" in html  # titles are escaped
    assert "http://" not in html and "https://" not in html  # everything inlined


@pytest.mark.skipif(
    not shutil.which("chromium") and not __import__("os").environ.get("MARQUEE_BROWSER_TESTS"),
    reason="set MARQUEE_BROWSER_TESTS=1 to render with Playwright",
)
def test_screenshot(cfg):
    from marquee.render import screenshot

    png = screenshot(render_html(context(cfg)))
    assert png[:8] == b"\x89PNG\r\n\x1a\n" and len(png) > 10_000
