"""One cycle: close last week if it is over, then render and post/update this week."""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

from .collect import Sources, collect_week
from .config import Config
from .discord import MessageGone, PostUncertain, Webhook, WebhookError
from .images import ImageFetcher
from .message import build_components
from .models import Title, Week
from .rank import Layout, build_layout
from .render import build_context, preview_cards, render_html, screenshot
from .sources.http import SourceError
from .state import State, load_state, save_state
from .weeks import WeekWindow, live_window, parse_week_key

log = logging.getLogger("marquee")


@dataclass
class Rendered:
    """A planned week. The image is drawn lazily (`draw`): most cycles find nothing changed and
    never need Chromium or a single image download."""

    window: WeekWindow
    week: Week
    layout: Layout
    fingerprint: str
    now: datetime
    final: bool = False
    png: bytes | None = None
    html: str | None = None


def fingerprint(cfg: Config, week: Week, layout: Layout) -> str:
    """Compare render inputs before downloading artwork. Exclude timestamps and secrets."""

    def card(t: Title) -> list:
        return [t.rating_key, t.kind, t.title, t.tmdb_id, t.thumb, asdict(t.ratings)]

    h = layout.hero.title
    d = cfg.discord
    data = {
        "v": 4,
        "hero": [card(h), h.art, h.genres[:2], h.year, h.duration_ms, h.episode_count, h.summary]
        if h
        else None,
        "rows": [[label, [card(t) for t in row]] for label, row in layout.rows if row],
        "stats": [[s.label, s.total, s.added] for s in week.stats],
        "next": [
            [n.kind, n.tmdb_id, n.title, n.when.isoformat(), n.label, n.event]
            for n in preview_cards(cfg, week, layout)
        ],
        "discord": d.model_dump(exclude={"webhook_url", "username", "avatar_url", "silent"}) if d else None,
        "library_emoji": [lib.emoji for lib in cfg.libraries],
        "branding": cfg.branding.model_dump(),
        "display": cfg.display.model_dump(),
        "posters": cfg.posters.model_dump(),
        "image_languages": cfg.tmdb.image_languages,
        "locale": cfg.locale,
        "timezone": cfg.timezone,
    }
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()[:16]


def plan_week(
    cfg: Config, src: Sources, window: WeekWindow, now: datetime, history: list[str], final: bool = False
) -> Rendered:
    """Collect, rank and fingerprint. No images, no browser."""
    week = collect_week(src, cfg, window, now)
    today = min(now, window.end).astimezone(window.start.tzinfo).date()
    layout = build_layout(cfg, week.titles, today, history)
    h = layout.hero
    log.info(
        "week %s: %d titles, hero %s (candidates %s%s)",
        window.key,
        len(week.titles),
        h.title.title if h.title else "-",
        h.candidates,
        f", blocked {h.blocked}" if h.blocked else "",
    )
    return Rendered(window, week, layout, fingerprint(cfg, week, layout), now, final)


def _machine_id(src: Sources | None) -> str | None:
    """Plex server id for the links; without it the message simply has no buttons."""
    plex = getattr(src, "plex", None)
    if plex is None:
        return None
    try:
        return plex.identity().get("machineIdentifier") or None
    except SourceError as e:
        log.warning("Plex identity unavailable, posting without links: %s", e)
        return None


def draw(cfg: Config, src: Sources, r: Rendered) -> Rendered:
    """Download the artwork and render the PNG, once."""
    if r.png is None:
        fetcher = ImageFetcher(cfg, src.plex, src.tmdb)
        ctx = build_context(cfg, r.week, r.window, r.layout, fetcher, r.now)
        r.html = render_html(ctx)
        r.png = screenshot(r.html)
    return r


def render_week(cfg: Config, src: Sources, window: WeekWindow, now: datetime, history: list[str]) -> Rendered:
    return draw(cfg, src, plan_week(cfg, src, window, now, history))


def _filename(window: WeekWindow) -> str:
    return f"marquee-{window.key.lower()}.png"


def _publish(
    cfg: Config,
    hook: Webhook,
    state: State,
    r: Rendered,
    now: datetime,
    force: bool = False,
    src: Sources | None = None,
) -> str:
    ws = state.week(r.window.key)
    if ws.webhook_id and ws.webhook_id != hook.webhook_id:
        if r.final:
            return "skipped (webhook changed)"
        ws.message_id = None
        ws.post_uncertain = False
    if ws.post_uncertain:
        raise PostUncertain(f"{r.window.key}: check Discord before posting again (see docs/discord.md)")
    if ws.message_id and ws.hash == r.fingerprint and not force:
        return "unchanged"
    if not ws.message_id and not r.layout.hero.title and not any(row for _, row in r.layout.rows):
        return "empty"  # nothing to show yet: do not post an empty week
    if r.png is None:
        assert src is not None, "an undrawn week needs the sources to draw it"
        draw(cfg, src, r)
    assert r.png is not None
    silent = bool(cfg.discord and cfg.discord.silent)
    name = _filename(r.window)
    components = build_components(
        cfg,
        r.week,
        r.window,
        r.layout,
        filename=name,
        updated=now,
        final=r.final,
        machine_id=_machine_id(src),
    )
    if ws.message_id:
        try:
            hook.edit(ws.message_id, components, r.png, name)
            action = "edited"
        except MessageGone:
            if r.final:
                return "skipped (message deleted)"
            ws.message_id = None
            action = "reposted"
    else:
        action = "posted"
    ws.webhook_id = hook.webhook_id
    if not ws.message_id:
        # A crash while waiting for Discord must not cause another POST on restart.
        ws.post_uncertain = True
        ws.hash = None
        save_state(cfg.state_dir, state)
        try:
            ws.message_id = hook.post(components, r.png, name, silent).id
        except PostUncertain as e:
            raise PostUncertain(
                f"{e}. Check Discord for {r.window.key} before retrying (see docs/discord.md)"
            ) from None
        except WebhookError:
            ws.post_uncertain = False
            save_state(cfg.state_dir, state)
            raise
        ws.post_uncertain = False
    ws.hash = r.fingerprint
    ws.hero_library = r.layout.hero.library
    ws.updated = now.isoformat(timespec="seconds")
    if action in ("posted", "reposted"):
        save_state(cfg.state_dir, state)
    return action


def run_once(cfg: Config, now: datetime, *, dry_run: bool = False, out: Path | None = None) -> list[str]:
    """Returns human-readable lines describing what happened."""
    state = load_state(cfg.state_dir)
    live = live_window(now, cfg.timezone, cfg.schedule.rollover_hour)
    report: list[str] = []
    src = Sources(cfg)
    hook = None
    if cfg.discord and not dry_run:
        hook = Webhook(cfg.discord.webhook_url, cfg.discord.username, cfg.discord.avatar_url)
    try:
        # Retry an unfinished archive during the following week only. The last published
        # hero still counts towards rotation if Discord cannot update the archive.
        rollover = state.live_week is not None and state.live_week < live.key
        old_key = state.live_week if state.live_week and rollover else live.previous().key
        old = state.weeks.get(old_key)
        if old and not old.final and hook and old.message_id:
            history = state.hero_history
            if not rollover and old.hero_library:
                history = history[:-1]
            try:
                window = parse_week_key(old_key, cfg.timezone)
                r = plan_week(cfg, src, window, window.end, history, final=True)
                action = _publish(cfg, hook, state, r, now, force=True, src=src)
            except Exception as e:
                # The archive is best effort. Never let a failing source or render block this week.
                log.warning(
                    "could not close %s (%s), continuing with %s", old_key, type(e).__name__, live.key
                )
            else:
                report.append(f"{old_key}: final image {action}")
                old.final = True
        if rollover and old and old.hero_library:
            state.hero_history.append(old.hero_library)
        if not dry_run:
            state.live_week = live.key
        # Current week
        r = plan_week(cfg, src, live, now, state.hero_history)
        if out:
            draw(cfg, src, r)
            assert r.png is not None and r.html is not None
            out.write_bytes(r.png)
            out.with_suffix(".html").write_text(r.html, encoding="utf-8")
            report.append(f"{live.key}: image written to {out}")
        if hook:
            action = _publish(cfg, hook, state, r, now, src=src)
            report.append(f"{live.key}: {action}")
        elif not out:
            report.append(f"{live.key}: planned, nothing to post (no Discord webhook configured)")
        if not dry_run:
            state.mark_success(now)
            state.prune()
            save_state(cfg.state_dir, state)
    finally:
        src.close()
        if hook:
            hook.close()
    return report
