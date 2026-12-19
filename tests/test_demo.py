import os
from datetime import timedelta

import pytest

from marquee.demo import DemoFetcher, demo_config, demo_week, render_demo
from marquee.images import HeroArt
from marquee.rank import build_layout
from marquee.render import build_context, render_html

browser = pytest.mark.skipif(
    not os.environ.get("MARQUEE_BROWSER_TESTS"), reason="set MARQUEE_BROWSER_TESTS=1"
)


def html_for(locale: str, fetcher=None) -> str:
    cfg = demo_config(locale)
    week, window = demo_week(cfg)
    layout = build_layout(cfg, week.titles, (window.end - timedelta(days=1)).date(), [])
    ctx = build_context(cfg, week, window, layout, fetcher or DemoFetcher(), window.end)
    return render_html(ctx)


def test_demo_rows_are_full():
    cfg = demo_config("de")
    week, window = demo_week(cfg)
    layout = build_layout(cfg, week.titles, (window.end - timedelta(days=1)).date(), [])
    assert all(len(row) == 6 for _, row in layout.rows)


@pytest.mark.parametrize(
    ("locale", "words"),
    [
        ("de", ["Neu in Woche 50", "Nächste Woche", "Staffelfinale", "7.–13. Dezember", "1.428", "88 %"]),
        ("en", ["New in week 50", "Next week", "Season finale", "December 7–13", "1,428", "88%"]),
    ],
)
def test_demo_is_localized(locale, words):
    html = html_for(locale)
    for w in words:
        assert w in html, w
    assert f'<html lang="{locale}">' in html


def test_default_rating_logos():
    from marquee.images import logos

    icons = logos()
    ratings = html_for("en").split('id="ratings">', 1)[1].split("</div>", 1)[0]
    for name in ("rt-fresh", "rt-upright", "imdb", "tmdb"):
        assert icons[name] in ratings


def test_hero_without_logo_uses_text_title():
    html = html_for("de")
    assert '<h1 id="title">Fernwood Station</h1>' in html and 'class="logo"' not in html


def test_hero_with_logo_has_no_text_title():
    html = html_for("de", DemoFetcher(with_logo=True))
    assert 'class="logo"' in html and '<h1 id="title">' not in html


def test_hero_without_backdrop_uses_blurred_poster():
    class NoBackdrop(DemoFetcher):
        def hero(self, t):
            return HeroArt(backdrop="data:image/png;base64,AAAA", soft=True)

    assert 'class="art soft"' in html_for("de", NoBackdrop())


@browser
@pytest.mark.parametrize("locale", ["de", "en"])
def test_render_demo(tmp_path, locale):
    out = tmp_path / f"demo-{locale}.png"
    png = render_demo(demo_config(locale), out)
    assert out.read_bytes() == png and png[:4] == b"\x89PNG" and len(png) > 50_000


@pytest.mark.parametrize(
    ("libraries", "next_rows", "cards"),
    [
        (["movies", "shows", "anime"], 1, 4),
        (["movies", "shows"], 2, 8),
        (["movies", "shows", "kids"], 1, 4),
        (["movies", "shows", "anime", "kids"], 1, 4),
        (["movies"], 3, 8),  # three rows wanted, the demo has eight candidates
    ],
)
def test_next_week_takes_the_space_of_missing_rows(libraries, next_rows, cards):
    from marquee.render import next_week_rows

    cfg = demo_config("de", libraries=libraries)
    assert next_week_rows(cfg, len(libraries)) == next_rows
    week, window = demo_week(cfg)
    layout = build_layout(cfg, week.titles, (window.end - timedelta(days=1)).date(), [])
    ctx = build_context(cfg, week, window, layout, DemoFetcher(), window.end)
    assert len(ctx["rows"]) == len(libraries)
    assert len(ctx["next_up"]) == cards
    assert ctx["next_tall"] is (cards > 4)
    assert [s["label"] for s in ctx["stats"]] == [lib.label for lib in cfg.libraries]


def test_fixed_next_week_rows_and_limits():
    from marquee.render import next_week_rows

    cfg = demo_config("de", libraries=["movies", "shows"], display={"next_week_rows": 1})
    assert next_week_rows(cfg, 2) == 1
    with pytest.raises(ValueError, match="next_week_rows"):
        demo_config("de", display={"next_week_rows": 4})
    with pytest.raises(ValueError, match="1 to 5 libraries"):
        demo_config("de", libraries=["movies", "shows", "anime", "kids", "movies", "shows"])
    with pytest.raises(ValueError, match="unknown demo libraries"):
        demo_config("de", libraries=["music"])
