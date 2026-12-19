from datetime import UTC, date, datetime, timedelta

import pytest

from marquee import app
from marquee.app import Rendered, _publish, fingerprint
from marquee.config import Config
from marquee.discord import Message, MessageGone, PostUncertain, WebhookError
from marquee.models import NextUp, Week
from marquee.rank import build_layout
from marquee.state import State, load_state, save_state
from marquee.weeks import parse_week_key

from .conftest import base_config, make_title

NOW = datetime(2026, 12, 10, 12, tzinfo=UTC)


class FakeHook:
    webhook_id = "1"

    def close(self):
        pass

    def __init__(self, gone: bool = False):
        self.calls: list[tuple[str, str | None]] = []
        self.gone = gone

    def post(self, components, png, filename, silent=True):
        self.calls.append(("post", None))
        return Message(id=str(len(self.calls)))

    def edit(self, message_id, components, png, filename):
        self.calls.append(("edit", message_id))
        if self.gone:
            raise MessageGone(message_id)
        return Message(id=message_id)


def rendered(cfg: Config, titles) -> Rendered:
    w = parse_week_key("2026-W50", "Europe/Berlin")
    week = Week(w.year, w.number, w.start, w.end, titles=titles)
    layout = build_layout(cfg, titles, date(2026, 12, 10), [])
    return Rendered(w, week, layout, fingerprint(cfg, week, layout), NOW, png=b"png", html="<html>")


@pytest.fixture
def discord_cfg(tmp_path) -> Config:
    return Config.model_validate(
        base_config(state_dir=str(tmp_path), discord={"webhook_url": "https://discord.com/api/webhooks/1/x"})
    )


def test_post_then_skip_then_edit(discord_cfg):
    cfg, state, hook = discord_cfg, State(), FakeHook()
    titles = [make_title(imdb=7.5)]
    r = rendered(cfg, titles)
    assert _publish(cfg, hook, state, r, NOW) == "posted"
    assert _publish(cfg, hook, state, r, NOW) == "unchanged"
    r2 = rendered(cfg, [*titles, make_title(imdb=8.0)])
    assert _publish(cfg, hook, state, r2, NOW) == "edited"
    assert hook.calls == [("post", None), ("edit", "1")]
    assert state.week("2026-W50").hash == r2.fingerprint


def test_empty_week_is_not_posted(discord_cfg):
    cfg, state, hook = discord_cfg, State(), FakeHook()
    assert _publish(cfg, hook, state, rendered(cfg, []), NOW) == "empty"
    assert hook.calls == []


def test_deleted_message_is_reposted(discord_cfg):
    cfg, state, hook = discord_cfg, State(), FakeHook(gone=True)
    state.week("2026-W50").message_id = "99"
    assert _publish(cfg, hook, state, rendered(cfg, [make_title()]), NOW) == "reposted"
    assert state.week("2026-W50").message_id == "2"


def test_fingerprint_ignores_order_of_identical_input(discord_cfg):
    cfg = discord_cfg
    titles = [make_title(imdb=7.5), make_title(imdb=7.0)]
    assert rendered(cfg, titles).fingerprint == rendered(cfg, titles).fingerprint


def test_unchanged_week_is_never_drawn(discord_cfg, monkeypatch: pytest.MonkeyPatch):
    """The expensive part (images + Chromium) only runs when a post or edit follows."""
    cfg, state, hook = discord_cfg, State(), FakeHook()
    drawn = []

    def fake_draw(cfg, src, r):
        drawn.append(r.window.key)
        r.png, r.html = b"png", "<html>"
        return r

    monkeypatch.setattr(app, "draw", fake_draw)
    titles = [make_title(imdb=7.5)]

    def planned():
        r = rendered(cfg, titles)
        r.png = r.html = None
        return r

    assert _publish(cfg, hook, state, planned(), NOW, src=object()) == "posted"
    assert _publish(cfg, hook, state, planned(), NOW, src=object()) == "unchanged"
    empty = rendered(cfg, [])
    empty.png = None
    assert _publish(cfg, hook, State(), empty, NOW, src=object()) == "empty"
    assert drawn == ["2026-W50"]


def test_message_settings_are_part_of_the_fingerprint(discord_cfg):
    w = parse_week_key("2026-W50", "Europe/Berlin")
    titles = [make_title(imdb=7.5)]
    week = Week(w.year, w.number, w.start, w.end, titles=titles)
    cfg = discord_cfg
    layout = build_layout(cfg, titles, date(2026, 12, 10), [])
    other = Config.model_validate(
        base_config(discord={"webhook_url": "https://discord.com/api/webhooks/1/x", "author_emoji": "🎬"})
    )
    assert fingerprint(cfg, week, layout) != fingerprint(other, week, layout)
    rotated = Config.model_validate(
        base_config(discord={"webhook_url": "https://discord.com/api/webhooks/2/y"})
    )
    assert fingerprint(cfg, week, layout) == fingerprint(rotated, week, layout)
    rotated.posters.source = "plex"
    assert fingerprint(cfg, week, layout) != fingerprint(rotated, week, layout)


def test_upgrades_alone_do_not_start_a_week(discord_cfg):
    cfg, hook = discord_cfg, FakeHook()
    r = rendered(cfg, [make_title(is_upgrade=True)])
    assert _publish(cfg, hook, State(), r, NOW) == "empty"
    assert hook.calls == []


def test_preview_tracks_all_visible_cards_and_their_dates(cfg):
    r = rendered(cfg, [make_title()])
    r.week.next_up = [NextUp("movie", i, f"Movie {i}", NOW, "Film") for i in range(13)]
    # No library rows: 3 x 4 preview cards fit. Card 13 is outside the visible range.
    initial = fingerprint(cfg, r.week, r.layout)
    r.week.next_up[-1].title = "Invisible"
    assert fingerprint(cfg, r.week, r.layout) == initial
    r.week.next_up[11].when += timedelta(days=1)
    assert fingerprint(cfg, r.week, r.layout) != initial
    cfg.display.next_week = False
    hidden = fingerprint(cfg, r.week, r.layout)
    r.week.next_up.clear()
    assert fingerprint(cfg, r.week, r.layout) == hidden


def test_new_webhook_does_not_inherit_message_id_or_archive(discord_cfg):
    cfg, state, hook = discord_cfg, State(), FakeHook()
    r = rendered(cfg, [make_title()])
    _publish(cfg, hook, state, r, NOW)
    hook.webhook_id = "2"
    r.final = True
    assert _publish(cfg, hook, state, r, NOW).startswith("skipped")
    r.final = False
    assert _publish(cfg, hook, state, r, NOW) == "posted"
    assert hook.calls == [("post", None), ("post", None)]
    assert state.week(r.window.key).webhook_id == "2"


def test_uncertain_post_blocks_duplicates_after_restart(discord_cfg, tmp_path, monkeypatch):
    cfg, hook = discord_cfg, FakeHook()
    r = rendered(cfg, [make_title()])

    def interrupted(*args):
        raise PostUncertain("response lost")

    monkeypatch.setattr(hook, "post", interrupted)
    with pytest.raises(PostUncertain, match="response lost"):
        _publish(cfg, hook, State(), r, NOW)
    state = load_state(tmp_path)
    with pytest.raises(PostUncertain, match="check Discord"):
        _publish(cfg, FakeHook(), state, r, NOW)
    # After the operator supplies the confirmed id, edit rather than creating a duplicate.
    ws = state.week(r.window.key)
    ws.post_uncertain, ws.message_id = False, "99"
    assert _publish(cfg, FakeHook(), state, r, NOW) == "edited"


def test_failed_archive_does_not_block_new_week_and_is_retried(discord_cfg, tmp_path, monkeypatch):
    cfg, hook = discord_cfg, FakeHook()
    state = State(live_week="2026-W49")
    old = state.week(state.live_week)
    old.message_id, old.hero_library = "88", "Movies"
    save_state(tmp_path, state)
    monkeypatch.setattr(app, "Webhook", lambda *args: hook)
    monkeypatch.setattr(app, "Sources", lambda cfg: hook)
    titles = [make_title()]

    def plan(cfg, src, window, *args, final=False):
        r = rendered(cfg, titles)
        r.window, r.final = window, final
        return r

    monkeypatch.setattr(app, "plan_week", plan)
    edit = hook.edit

    def fail(*args):
        raise WebhookError("forbidden")

    monkeypatch.setattr(hook, "edit", fail)
    assert "2026-W50: posted" in app.run_once(cfg, NOW)
    assert not load_state(tmp_path).week("2026-W49").final
    monkeypatch.setattr(hook, "edit", edit)
    assert "2026-W50: unchanged" in app.run_once(cfg, NOW)
    assert hook.calls == [("post", None), ("edit", "88")]
    back = load_state(tmp_path)
    assert back.week("2026-W49").final
    assert back.hero_history == ["Movies"]


def test_rejected_post_can_retry_but_interrupted_post_stays_pending(discord_cfg, monkeypatch):
    cfg, hook = discord_cfg, FakeHook()
    r = rendered(cfg, [make_title()])

    def rejected(*args):
        raise WebhookError("HTTP 403")

    def crashed(*args):
        raise KeyboardInterrupt

    monkeypatch.setattr(hook, "post", rejected)
    with pytest.raises(WebhookError, match="403"):
        _publish(cfg, hook, State(), r, NOW)
    state = load_state(cfg.state_dir)
    assert not state.week(r.window.key).post_uncertain
    monkeypatch.setattr(hook, "post", crashed)
    with pytest.raises(KeyboardInterrupt):
        _publish(cfg, hook, state, r, NOW)
    assert load_state(cfg.state_dir).week(r.window.key).post_uncertain
