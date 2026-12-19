"""Command line: `marquee doctor | check | libraries | render | run | serve | healthcheck`."""

from __future__ import annotations

import argparse
import contextlib
import logging
import os
import signal
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx

from . import __version__
from .config import ConfigError, ConfigMissing, example_config, load_config
from .discord import WebhookError
from .sources.http import SourceError

log = logging.getLogger("marquee")


def _setup_logging(level: str) -> None:
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    # httpx logs every request URL at INFO; keep it quiet.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)


def _now(args: argparse.Namespace) -> datetime:
    if getattr(args, "now", None):
        return datetime.fromisoformat(args.now).astimezone(UTC)
    return datetime.now(UTC)


def cmd_doctor(args: argparse.Namespace) -> int:
    from .doctor import diagnose

    failed = 0
    invalid = False
    for check in diagnose(args.config, offline=args.offline):
        detail = f" — {check.detail}" if check.detail else ""
        print(f"{check.status}  {check.name}{detail}", flush=True)
        if check.status == "FAIL":
            failed += 1
            invalid |= check.name == "Config"
    print(f"{failed} failed. No messages sent.")
    return 2 if invalid else int(failed > 0)


def cmd_check(cfg, args) -> int:
    from .collect import Sources

    ok = True
    src = Sources(cfg)
    try:
        ident = src.plex.identity()
        print(f"✓ Plex {ident.get('friendlyName', '?')} (version {ident.get('version', '?')})")
        for lib in cfg.libraries:
            try:
                s = src.plex.resolve(lib.plex)
                print(
                    f"  ✓ library {s.title!r} ({s.type}, key {s.key}, {src.plex.total(s)} items) -> {lib.label!r}"
                )
            except SourceError as e:
                ok = False
                print(f"  ✗ {e}")
        try:
            src.tmdb.check()
            print("✓ TMDb")
        except SourceError as e:
            ok = False
            print(f"✗ {e}")
        for name, arr in src.arrs.items():
            try:
                print(f"✓ {arr.kind} {name!r} (version {arr.check()})")
            except SourceError as e:
                ok = False
                print(f"✗ {e}")
        if src.seerr:
            try:
                print(f"✓ Seerr (version {src.seerr.check()})")
            except SourceError as e:
                ok = False
                print(f"✗ {e}")
        if cfg.posters.source == "assets":
            exists = Path(cfg.posters.asset_dir or "").is_dir()
            ok &= exists
            print(f"{'✓' if exists else '✗'} poster assets at {cfg.posters.asset_dir}")
        if cfg.discord:
            from .discord import Webhook

            hook = Webhook(cfg.discord.webhook_url)
            try:
                info = hook.info()
                print(f"✓ Discord webhook {info['name']!r} (channel {info['channel_id']})")
            except (WebhookError, httpx.HTTPError, ValueError):
                ok = False
                print("✗ Discord webhook check failed. Run marquee doctor to check access.")
            finally:
                hook.close()
        else:
            print("· Discord: no webhook configured (render only)")
        state_dir = Path(cfg.state_dir)
        writable = state_dir.is_dir() and os.access(state_dir, os.W_OK)
        ok &= writable
        print(
            f"{'✓' if writable else '✗'} state directory {state_dir} {'is writable' if writable else 'is missing or not writable'}"
        )
    except SourceError as e:
        print(f"✗ {e}")
        ok = False
    finally:
        src.close()
    return 0 if ok else 1


def cmd_libraries(cfg, args) -> int:
    from .sources.plex import PlexClient

    plex = PlexClient(cfg.plex.url, cfg.plex.token, cfg.plex.timeout)
    try:
        for s in plex.sections():
            print(f"{s.key:>4}  {s.type:<7} {s.title}")
    finally:
        plex.close()
    return 0


def cmd_render(cfg, args) -> int:
    from .app import render_week
    from .collect import Sources
    from .state import load_state
    from .weeks import live_window, parse_week_key

    now = _now(args)
    window = (
        parse_week_key(args.week, cfg.timezone)
        if args.week
        else live_window(now, cfg.timezone, cfg.schedule.rollover_hour)
    )
    at = min(now, window.end)
    src = Sources(cfg)
    try:
        r = render_week(cfg, src, window, at, load_state(cfg.state_dir).hero_history)
        out = Path(args.out)
        if args.message:
            import json

            from .app import _filename, _machine_id
            from .message import build_components

            if not cfg.discord:
                print("error: --message needs a discord block in the config", file=sys.stderr)
                return 2
            components = build_components(
                cfg,
                r.week,
                window,
                r.layout,
                filename=_filename(window),
                updated=at,
                final=now >= window.end,
                machine_id=_machine_id(src),
            )
            Path(args.message).write_text(
                json.dumps(components, indent=2, ensure_ascii=False), encoding="utf-8"
            )
    finally:
        src.close()
    assert r.png is not None and r.html is not None
    out.write_bytes(r.png)
    if args.html:
        out.with_suffix(".html").write_text(r.html, encoding="utf-8")
    print(f"{window.key}: {out} ({len(r.png) // 1024} KB)")
    return 0


def cmd_run(cfg, args) -> int:
    from .app import run_once

    for line in run_once(cfg, _now(args), dry_run=args.dry_run, out=Path(args.out) if args.out else None):
        print(line)
    return 0


def _mtime(path: Path) -> float | None:
    try:
        return path.stat().st_mtime
    except OSError:
        return None


def _state_dir_problem(cfg) -> str | None:
    d = Path(cfg.state_dir)
    with contextlib.suppress(OSError):
        d.mkdir(parents=True, exist_ok=True)
    if d.is_dir() and os.access(d, os.W_OK):
        return None
    return (
        f"state directory {d} is not writable for uid {os.getuid()}; "
        f"on the host run: chown -R {os.getuid()}:{os.getgid()} <the folder mounted at {d}>"
    )


def cmd_serve(args) -> int:
    """Run on schedule. A missing or broken config never exits the container (that would only
    restart-loop): the problem is logged and the file is watched until it is fixed. Edits to a
    working config are picked up before the next cycle."""
    from .app import run_once

    stop = False

    def _stop(*_: object) -> None:
        nonlocal stop
        stop = True

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)

    def sleep(seconds: float) -> None:
        end = time.monotonic() + seconds
        while not stop and time.monotonic() < end:
            time.sleep(1)

    path = Path(args.config)
    cfg, loaded_at, announced = None, None, False
    while not stop:
        seen = _mtime(path)
        if cfg is None or seen != loaded_at:
            try:
                new = load_config(path)
            except ConfigMissing:
                if not path.exists() and os.access(path.parent, os.W_OK):
                    path.write_text(example_config(), encoding="utf-8")
                    log.warning(
                        "no config found: wrote an example to %s. Edit it (libraries, then the tokens "
                        "in the environment); marquee starts as soon as the file is valid.",
                        path,
                    )
                elif not path.exists():
                    log.error(
                        "no config at %s and %s is not writable for uid %d, so no example could be "
                        "written. Fix the folder owner on the host (chown -R %d:%d <folder>) or put "
                        "config.yml there yourself.",
                        path,
                        path.parent,
                        os.getuid(),
                        os.getuid(),
                        os.getgid(),
                    )
                else:
                    log.error("config at %s is not readable for uid %d", path, os.getuid())
                new = None
            except ConfigError as e:
                log.error("config error: %s (waiting for %s to change)", e, path)
                new = None
            loaded_at = _mtime(path)
            if new is not None:
                if cfg is not None:
                    log.info("config reloaded")
                cfg = new
            elif cfg is None:
                # wait for the file to change; retry every 30 s anyway (owner fixed, file created)
                waited = 0
                while not stop and _mtime(path) == loaded_at and waited < 30:
                    sleep(5)
                    waited += 5
                continue
        problem = _state_dir_problem(cfg)
        if problem:
            log.error(problem)
            sleep(60)
            continue
        if not announced:
            log.info(
                "marquee %s: updating every %d min, week closes Mondays at %02d:00 %s",
                __version__,
                cfg.schedule.update_every_minutes,
                cfg.schedule.rollover_hour,
                cfg.timezone,
            )
            announced = True
        started = time.monotonic()
        try:
            for line in run_once(cfg, datetime.now(UTC)):
                log.info(line)
        except WebhookError as e:
            log.error("cycle failed: %s", e)
        except httpx.HTTPError as e:
            log.error("cycle failed (%s). Run marquee doctor to check service access.", type(e).__name__)
        except Exception:  # a failing cycle is logged and retried next time, never fatal
            log.exception("cycle failed")
        interval = cfg.schedule.update_every_minutes * 60
        while not stop and time.monotonic() - started < interval and _mtime(path) == loaded_at:
            time.sleep(1)
    log.info("stopped")
    return 0


def cmd_init(args) -> int:
    path = Path(args.config)
    if path.exists() and not args.force:
        print(f"{path} exists; use --force to overwrite", file=sys.stderr)
        return 1
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(example_config(), encoding="utf-8")
    print(f"wrote {path}")
    return 0


def cmd_healthcheck(cfg, args) -> int:
    from .state import load_state

    state = load_state(cfg.state_dir)
    if not state.last_success:
        return 0 if args.allow_fresh else 1
    age = datetime.now(UTC) - datetime.fromisoformat(state.last_success)
    limit = timedelta(minutes=cfg.schedule.update_every_minutes * 3)
    return 0 if age <= limit else 1


def cmd_demo(args: argparse.Namespace) -> int:
    from .demo import demo_config, render_demo

    try:
        cfg = demo_config(
            args.locale, args.locale_dir, [k.strip() for k in args.libraries.split(",") if k.strip()]
        )
    except ValueError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    png = render_demo(cfg, Path(args.out), with_logo=args.logo, html=args.html)
    print(f"{args.out} ({len(png) // 1024} KB, locale {cfg.locale})")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="marquee", description="Weekly 'new on Plex' poster for Discord.")
    p.add_argument("-c", "--config", default=os.environ.get("MARQUEE_CONFIG", "/config/config.yml"))
    p.add_argument("--log-level", default=os.environ.get("LOG_LEVEL", "INFO"))
    p.add_argument("--version", action="version", version=f"marquee {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)
    doctor = sub.add_parser("doctor", help="diagnose setup, render a demo and probe services without posting")
    doctor.add_argument("--offline", action="store_true", help="skip all service requests")
    sub.add_parser("check", help="test config and every connection, post nothing")
    sub.add_parser("libraries", help="list Plex libraries")
    r = sub.add_parser("render", help="render one week to a PNG, post nothing")
    r.add_argument("--week", help="ISO week like 2026-W50 (default: the current week)")
    r.add_argument("--out", default="marquee.png")
    r.add_argument("--html", action="store_true", help="also write the HTML next to the PNG")
    r.add_argument("--message", metavar="FILE", help="also write the Discord message components as JSON")
    r.add_argument("--now", help=argparse.SUPPRESS)
    rn = sub.add_parser("run", help="one cycle: close last week if due, then post or update this week")
    rn.add_argument("--dry-run", action="store_true", help="render but do not post and do not write state")
    rn.add_argument("--out", help="also write the image to this file")
    rn.add_argument("--now", help=argparse.SUPPRESS)
    sub.add_parser("serve", help="run forever on the configured schedule (the container default)")
    ini = sub.add_parser("init", help="write the annotated example config to --config")
    ini.add_argument("--force", action="store_true")
    dm = sub.add_parser("demo", help="render a made-up week, no config or network needed")
    dm.add_argument("--locale", default="en")
    dm.add_argument("--locale-dir", help="directory with extra <code>.yml locale files")
    dm.add_argument("--out", default="marquee-demo.png")
    dm.add_argument("--logo", action="store_true", help="give the large spot a title logo")
    dm.add_argument(
        "--libraries",
        default="movies,shows,anime",
        help="comma-separated rows from: movies, shows, anime, kids (default: movies,shows,anime)",
    )
    dm.add_argument("--html", action="store_true", help="also write the HTML next to the PNG")
    hc = sub.add_parser("healthcheck", help="exit 0 if the last successful cycle is recent")
    hc.add_argument("--allow-fresh", action="store_true", help="healthy before the first cycle finished")
    args = p.parse_args(argv)
    _setup_logging(args.log_level)
    if args.cmd == "doctor":
        return cmd_doctor(args)
    if args.cmd == "demo":
        return cmd_demo(args)
    if args.cmd == "init":
        return cmd_init(args)
    if args.cmd == "serve":
        return cmd_serve(args)
    try:
        cfg = load_config(args.config)
    except ConfigError as e:
        print(f"config error: {e}", file=sys.stderr)
        return 2
    handlers = {
        "check": cmd_check,
        "libraries": cmd_libraries,
        "render": cmd_render,
        "run": cmd_run,
        "healthcheck": cmd_healthcheck,
    }
    try:
        return handlers[args.cmd](cfg, args)
    except httpx.HTTPError as e:
        print(f"error: {type(e).__name__}. Run marquee doctor to check service access.", file=sys.stderr)
        return 1
    except (SourceError, WebhookError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
