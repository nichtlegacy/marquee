"""A fictional week rendered without any server: `marquee demo`.

Used to preview locales and layout options, and as the smoke test of the Docker image in CI
(it proves Chromium, fonts and the template work, with no network and no secrets).
All titles are made up; images are original SVG landscapes.
"""

from __future__ import annotations

import base64
import hashlib
import textwrap
from datetime import UTC, date, timedelta
from html import escape
from pathlib import Path
from typing import Any

from .config import Config
from .images import HeroArt
from .models import LibraryStats, NextUp, Ratings, Title, Week
from .rank import build_layout
from .render import build_context, render_html, screenshot
from .weeks import parse_week_key

DEMO_WEEK = "2026-W50"

MOVIES = [
    ("The Lighthouse Keeper's Daughter", 7.9, ["Drama", "Mystery"], 2026, 7_440_000),
    ("Paper Moons", 7.4, ["Comedy"], 2026, 6_120_000),
    ("Northbound", 7.1, ["Thriller"], 2025, 6_900_000),
    ("A Quiet Orbit", 7.6, ["Science Fiction"], 2026, 8_100_000),
    ("Saltwater", 6.8, ["Drama"], 2024, 5_700_000),
    ("Copper & Rye", 6.6, ["Crime"], 2026, 6_300_000),
    ("Hollow Bells", 6.4, ["Horror"], 2026, 5_520_000),
]
SHOWS = [
    ("Fernwood Station", 8.1, ["Drama"], 2026, 8),
    ("Night Shift at the Museum of Small Things", 7.7, ["Comedy"], 2026, 10),
    ("The Cartographers", 7.3, ["Adventure"], 2025, 16),
    ("Lowtide", 7.0, ["Crime"], 2026, 6),
    ("Signal Fire", 6.9, ["Science Fiction"], 2026, 8),
    ("Harbor Lights", 6.7, ["Drama"], 2024, 20),
    ("Bright Hollow", 6.5, ["Mystery"], 2026, 8),
]
# shows already in the library that only got new episodes: episodes this week
RETURNING = {"Harbor Lights": 2, "The Cartographers": 2, "Blade of Nine Winds": 1}
ANIME = [
    ("Sky Lantern Academy", 8.0, 12),
    ("Iron Petal", 7.6, 24),
    ("The Last Courier", 7.4, 13),
    ("Moonlit Bakery", 7.2, 12),
    ("Blade of Nine Winds", 7.0, 25),
    ("Starfall Diaries", 6.9, 12),
]


def _hue(seed: str) -> int:
    return int(hashlib.sha1(seed.encode()).hexdigest()[:4], 16) % 360


def _svg_uri(svg: str) -> str:
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()


def _landscape(title: str) -> str:
    """Fictional travel prints for the demo. All coordinates use a 600 × 400 canvas."""
    seed = _hue(title)
    sky, light, ridge, ink = [
        ("#28465e", "#ffa85d", "#8a4646", "#211e32"),
        ("#0d4052", "#99e0cd", "#287078", "#0f2534"),
        ("#4e315d", "#ffa099", "#95567c", "#201833"),
        ("#73332e", "#ffc165", "#c55b33", "#351f29"),
        ("#152055", "#b6bbff", "#50539c", "#141738"),
    ][0 if title == "Fernwood Station" else seed % 5]
    sun = 215 + seed % 185
    peaks = " ".join(f"{x},{120 + (x * seed // 13) % 95}" for x in range(0, 620, 30))
    trees = "".join(
        f'<use href="#pine" transform="translate({x} 330) scale({(abs(x - 300) + x * seed % 96) / 155:.2f})"/>'
        for x in range(0, 620, 13)
    )
    if title == "Fernwood Station" or "Northbound" in title:
        scene = """      <path d="M0 232H600V322H0Z" fill="url(#bridge)"/>
      <rect x="208" y="217" width="173" height="17" rx="5"/>
      <path d="M216 224H374" stroke="#ffce78" stroke-width="6" stroke-dasharray="9 5"/>
      <path d="M0 207L254 310L373 302L600 188V400H0Z"/>
"""
    elif "Lighthouse" in title:
        scene = """
          <path d="M262 264L281 119H319L338 264ZM270 109L300 79L330 109Z"/>
          <path d="M283 114H317" stroke="#fff4b5" stroke-width="9"/>
          <path d="M164 308L237 250L329 232L413 280L439 321Z"/>"""
    elif seed % 3 == 0:
        scene = "".join(
            f'<rect x="{x}" y="{125 + (x * seed) % 115}" width="28" height="210"/>'
            f'<path d="M{x + 7} 232v65" stroke="#ffc46e" stroke-width="4" stroke-dasharray="4 9"/>'
            for x in range(108, 502, 29)
        )
    elif seed % 3 == 1:
        scene = """
          <circle cx="301" cy="155" r="63"/>
          <ellipse cx="301" cy="155" rx="120" ry="17" transform="rotate(-30 301 155)"
              fill="none" stroke="#ffe2aa" stroke-width="6"/>"""
    else:
        scene = '<path d="M162 290L290 104L326 164L356 137L472 305Z"/>'
    return f"""
    <defs>
      <linearGradient id="sky" x2="0" y2="1">
        <stop stop-color="{sky}"/><stop offset=".54" stop-color="{light}"/>
      </linearGradient>
      <path id="pine" d="M0 -100L-10 -66H-6L-16 -40H-9L-22 -8H-3V0H3V-8H22L9 -40H16L6 -66H10Z"/>
      <pattern id="bridge" width="46" height="90" patternUnits="userSpaceOnUse" y="234">
        <path d="M0 0H46V90H41V29A18 18 0 0 0 5 29V90H0Z"/>
      </pattern>
    </defs>
    <rect width="600" height="400" fill="url(#sky)"/>
    <circle cx="{sun}" cy="138" r="{50 + seed % 35}" fill="#fff3bd"/>
    <path d="M0 240L{peaks}V400H0Z" fill="{ridge}" opacity=".72"/>
    <path d="M0 120L135 196L171 188L325 249L503 157L528 162L600 123V400H0Z" fill="{ridge}"/>
    <path d="M0 174L212 237L301 301L500 221L600 154V400H0Z" fill="{ink}" opacity=".55"/>
    <g fill="{ink}">
      {scene}
      <path d="M0 232L251 278L349 275L600 218V400H0Z"/>
      {trees}
    </g>"""


def poster_svg(title: str) -> str:
    lines = textwrap.wrap(title, width=14)
    text = "".join(
        f'<text x="150" y="{402 - (len(lines) - i - 1) * 32}" text-anchor="middle">{escape(line)}</text>'
        for i, line in enumerate(lines)
    )
    return _svg_uri(
        '<svg xmlns="http://www.w3.org/2000/svg" width="300" height="450" viewBox="0 0 300 450">'
        f'<g transform="translate(-210 0) scale(1.2)">{_landscape(title)}</g>'
        f'<g font-family="sans-serif" font-weight="800" font-size="29" fill="#fff">{text}</g></svg>'
    )


def backdrop_svg(title: str, w: int = 1280, hgt: int = 720) -> str:
    return _svg_uri(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{hgt}" '
        f'viewBox="0 0 600 400" preserveAspectRatio="xMidYMid slice">{_landscape(title)}</svg>'
    )


class DemoFetcher:
    def __init__(self, with_logo: bool = False):
        self.with_logo = with_logo

    def hero(self, t: Title) -> HeroArt:
        logo = None
        if self.with_logo:
            logo = _svg_uri(
                '<svg xmlns="http://www.w3.org/2000/svg" width="500" height="150" viewBox="0 0 500 150">'
                '<text x="0" y="110" font-family="Georgia, serif" font-size="92" font-style="italic" '
                f'fill="#fff">{escape(t.title.split()[0])}</text></svg>'
            )
        return HeroArt(backdrop=backdrop_svg(t.title), logo=logo)

    def posters(self, titles: list[Title]) -> dict[str, str | None]:
        return {t.rating_key: poster_svg(t.title) for t in titles}

    def stills(self, items: list[NextUp]) -> list[str | None]:
        return [backdrop_svg(n.title, 780, 440) for n in items]


KIDS = [
    ("Pip and the Paper Boats", 7.8, 26),
    ("Captain Crumb", 7.4, 52),
    ("The Treehouse Detectives", 7.3, 20),
    ("Moss & Pebble", 7.1, 40),
    ("Robo Ranch", 6.9, 26),
    ("Little Lighthouse", 6.8, 13),
]

# key -> (Plex name, label de, label en, total in library, may take the large spot)
DEMO_LIBRARIES: dict[str, tuple[str, str, str, int, bool]] = {
    "movies": ("Movies", "Filme", "Movies", 1428, True),
    "shows": ("Shows", "Serien", "Shows", 386, True),
    "anime": ("Anime", "Anime", "Anime", 105, False),
    "kids": ("Kids", "Kinderserien", "Kids", 214, False),
}


def demo_config(
    locale: str = "en", locale_dir: str | None = None, libraries: list[str] | None = None, **over: Any
) -> Config:
    keys = libraries or ["movies", "shows", "anime"]
    unknown = [k for k in keys if k not in DEMO_LIBRARIES]
    if unknown:
        raise ValueError(f"unknown demo libraries {unknown}; choose from {', '.join(DEMO_LIBRARIES)}")
    data: dict[str, Any] = {
        "locale": locale,
        "locale_dir": locale_dir,
        "plex": {"url": "http://demo", "token": "demo"},
        "tmdb": {"read_token": "demo"},
        "branding": {"name": "MARQUEE"},
        "libraries": [
            {
                "plex": DEMO_LIBRARIES[k][0],
                "label": DEMO_LIBRARIES[k][1] if locale == "de" else DEMO_LIBRARIES[k][2],
                "hero": DEMO_LIBRARIES[k][4],
            }
            for k in keys
        ],
    }
    data.update(over)
    return Config.model_validate(data)


def demo_week(cfg: Config) -> tuple[Week, Any]:
    window = parse_week_key(DEMO_WEEK, cfg.timezone)
    labels = {lib.plex: lib.label for lib in cfg.libraries}
    titles: list[Title] = []
    n = 0

    def add(library: str, kind: str, name: str, imdb: float, genres: list[str], year: int, **kw: Any) -> None:
        nonlocal n
        n += 1
        if library not in labels:
            return
        if name in RETURNING:
            kw.update(is_new=False, new_episodes=RETURNING[name], latest_air=window.start.date())
        titles.append(
            Title(
                library=library,
                label=labels[library],
                kind=kind,  # type: ignore[arg-type]
                rating_key=str(n),
                title=name,
                year=year,
                summary=(
                    "Jeden Abend hält ein Zug am stillgelegten Bahnhof. Als Ada einsteigt, "
                    "erkennt sie im letzten Wagen ihren seit Jahren verschwundenen Bruder."
                    if cfg.locale == "de"
                    else "A train stops at the abandoned station every night. When Ada finally "
                    "boards, she finds her missing brother in the last carriage."
                )
                if name == "Fernwood Station"
                else "A fictional title from the marquee demo.",
                genres=genres,
                thumb=None,
                ratings=Ratings(
                    imdb=imdb,
                    tmdb=round(imdb * 10) + 2,
                    rt_critic=88,
                    rt_critic_fresh=True,
                    rt_audience=81,
                    rt_audience_upright=True,
                ),
                tmdb_id=n,
                released=date(year, 11, 20),
                vote_count=900,
                vote_average=imdb,
                popularity=40.0 + n,
                **kw,
            )
        )

    for name, imdb, genres, year, ms in MOVIES:
        add("Movies", "movie", name, imdb, genres, year, duration_ms=ms)
    for name, imdb, genres, year, eps in SHOWS:
        add("Shows", "show", name, imdb, genres, year, episode_count=eps)
    for name, imdb, eps in ANIME:
        add("Anime", "show", name, imdb, ["Animation"], 2026, episode_count=eps)
    for name, imdb, eps in KIDS:
        add("Kids", "show", name, imdb, ["Kids"], 2026, episode_count=eps)

    start = window.end.astimezone(UTC)
    # ranked best first, like collect_next_week returns them
    next_up = [
        NextUp(
            "show", 901, "Fernwood Station", start + timedelta(days=2, hours=20), "S01E09", "season_finale"
        ),
        NextUp(
            "show", 902, "The Cartographers", start + timedelta(days=3, hours=21), "S02E01", "season_premiere"
        ),
        NextUp("movie", 903, "Glass Harbor", start + timedelta(days=4), "Film"),
        NextUp("show", 904, "Iron Petal", start + timedelta(days=5, hours=16), "S01E25", "series_finale"),
        NextUp(
            "show", 905, "Quiet Lanterns", start + timedelta(days=1, hours=19), "S01E01", "series_premiere"
        ),
        NextUp("show", 906, "Lowtide", start + timedelta(days=2, hours=21), "S01E07–E08"),
        NextUp("movie", 907, "The Ninth Summer", start + timedelta(days=4, hours=2), "Film"),
        NextUp("show", 908, "Harbor Lights", start + timedelta(days=6, hours=20), "S03E10", "season_finale"),
    ]
    stats = [
        LibraryStats(plex, labels[plex], total, sum(1 for t in titles if t.library == plex))
        for plex, _, _, total, _ in DEMO_LIBRARIES.values()
        if plex in labels
    ]
    week = Week(window.year, window.number, window.start, window.end, titles, stats, next_up)
    return week, window


def render_demo(cfg: Config, out: Path, *, with_logo: bool = False, html: bool = False) -> bytes:
    week, window = demo_week(cfg)
    layout = build_layout(cfg, week.titles, (window.end - timedelta(days=1)).date(), [])
    ctx = build_context(cfg, week, window, layout, DemoFetcher(with_logo), window.end - timedelta(hours=4))  # type: ignore[arg-type]
    page = render_html(ctx)
    png = screenshot(page)
    out.write_bytes(png)
    if html:
        out.with_suffix(".html").write_text(page, encoding="utf-8")
    return png
