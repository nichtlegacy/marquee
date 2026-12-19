from datetime import date

from marquee.config import Config
from marquee.models import Ratings
from marquee.rank import build_layout, pick_hero, pick_row, quality, score_all

from .conftest import base_config, make_title

TODAY = date(2026, 12, 10)


def test_quality_prefers_imdb_then_bayes():
    assert quality(make_title(imdb=8.1)) == 8.1
    few = make_title(ratings=Ratings(), vote_average=9.6, vote_count=8)
    many = make_title(ratings=Ratings(), vote_average=8.2, vote_count=3000)
    assert quality(many) > quality(few)


def test_upgrades_and_weak_titles_are_left_out(cfg):
    good = [make_title(imdb=7.5) for _ in range(6)]
    upgrade = make_title(imdb=9.0, is_upgrade=True)
    weak = make_title(imdb=4.0)
    titles = [*good, upgrade, weak]
    score_all(titles, TODAY)
    row = pick_row(cfg, titles, set(), 6)
    assert upgrade not in row and weak not in row
    assert row == good


def test_rows_fill_with_looser_rules_then_episodes(cfg):
    strict = make_title("Shows", imdb=7.5)
    few_votes = make_title("Shows", imdb=7.0, vote_count=3)
    returning = make_title("Shows", imdb=8.0, is_new=False, new_episodes=2)
    titles = [strict, few_votes, returning]
    score_all(titles, TODAY)
    assert pick_row(cfg, titles, set(), 6) == [strict, few_votes, returning]


def test_no_fill_when_disabled():
    cfg = Config.model_validate(base_config(filters={"fill_rows": False}))
    a, b = make_title(imdb=7.5), make_title(imdb=7.0, vote_count=3)
    score_all([a, b], TODAY)
    assert pick_row(cfg, [a, b], set(), 6) == [a]


def test_hero_never_from_non_hero_library(cfg):
    anime = make_title("Anime", imdb=9.5, popularity=900)
    movie = make_title("Movies", imdb=7.0)
    titles = [anime, movie]
    score_all(titles, TODAY)
    assert pick_hero(cfg, titles, TODAY, []).title is movie


def test_hero_rotation_blocks_third_week(cfg):
    movie = make_title("Movies", imdb=9.0, popularity=500)
    show = make_title("Shows", imdb=7.0)
    titles = [movie, show]
    score_all(titles, TODAY)
    assert pick_hero(cfg, titles, TODAY, ["Shows", "Movies"]).title is movie
    pick = pick_hero(cfg, titles, TODAY, ["Movies", "Movies"])
    assert pick.title is show and pick.blocked == "Movies"


def test_seerr_bonus_can_tip_the_hero(cfg):
    a = make_title("Movies", imdb=7.6)
    b = make_title("Movies", imdb=7.5, requested_by=2)
    score_all([a, b], TODAY)
    assert pick_hero(cfg, [a, b], TODAY, []).title is b


def test_layout_excludes_hero_from_rows(cfg):
    titles = [make_title("Movies", imdb=7 + i / 10) for i in range(8)]
    layout = build_layout(cfg, titles, TODAY, [])
    hero = layout.hero.title
    assert hero is not None
    movie_row = dict(layout.rows)["Filme"]
    assert hero not in movie_row and len(movie_row) == 6


def test_last_resort_fill_keeps_rows_full_but_never_upgrades(cfg):
    weak = make_title(imdb=4.0)
    upgrade = make_title(imdb=9.0, is_upgrade=True)
    score_all([weak, upgrade], TODAY)
    assert pick_row(cfg, [weak, upgrade], set(), 6) == [weak]
