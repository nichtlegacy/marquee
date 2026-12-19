import os
from pathlib import Path

import httpx
import pytest
import respx
import yaml

from marquee import doctor
from marquee.cli import main

from .conftest import base_config

PLEX = "http://plex:32400/library/sections"
TMDB = "https://api.themoviedb.org/3/configuration"
HOOK = "https://discord.com/api/webhooks/123/private-test-value"
HOOK_API = "https://discord.com/api/v10/webhooks/123/private-test-value"
LIBRARIES = {
    "MediaContainer": {
        "Directory": [
            {"key": "1", "title": "Movies", "type": "movie"},
            {"key": "2", "title": "Shows", "type": "show"},
            {"key": "3", "title": "Anime", "type": "show"},
        ]
    }
}


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.setattr(doctor, "render_demo", lambda *_: b"\x89PNG\r\n\x1a\n")

    def config(**over):
        data = base_config(state_dir=str(tmp_path))
        data.update(over)
        path = tmp_path / "config.yml"
        path.write_text(yaml.safe_dump(data))
        return ["-c", str(path), "doctor"]

    return config


@respx.mock
def test_all_services_are_get_only_and_secrets_stay_at_their_service(setup, capsys, caplog):
    args = setup(
        discord={"webhook_url": HOOK},
        seerr={"url": "http://seerr", "api_key": "seerr-key"},
        arr={
            "radarr": {"type": "radarr", "url": "http://arr", "api_key": "rad-key"},
            "series": {"type": "sonarr", "url": "http://sonarr", "api_key": "series-key"},
        },
    )
    plex = respx.get(PLEX).respond(json=LIBRARIES)
    tmdb = respx.get(TMDB).respond(json={"images": {}})
    radarr = respx.get("http://arr/api/v3/system/status").respond(json={"version": "1"})
    sonarr = respx.get("http://sonarr/api/v3/system/status").respond(json={"version": "2"})
    seerr = respx.get("http://seerr/api/v1/request?take=1").respond(json={"results": []})
    hook = respx.get(HOOK_API).respond(json={"channel_id": "123"})
    assert main(args) == 0
    assert len(respx.calls) == 6 and all(c.request.method == "GET" for c in respx.calls)
    assert plex.calls[0].request.headers["X-Plex-Token"] == "t"
    assert tmdb.calls[0].request.headers["Authorization"] == "Bearer r"
    assert [r.calls[0].request.headers["X-Api-Key"] for r in (radarr, sonarr, seerr)] == [
        "rad-key",
        "series-key",
        "seerr-key",
    ]
    assert not {"authorization", "x-plex-token", "x-api-key"}.intersection(hook.calls[0].request.headers)
    out = capsys.readouterr()
    assert "PASS  Library 3" in out.out and "PASS  Discord" in out.out
    assert "private-test-value" not in out.out + out.err + caplog.text


@respx.mock
def test_failed_services_do_not_hide_other_results_or_echo_response(setup, capsys, caplog):
    respx.get(PLEX).respond(403, text="private-test-value")
    respx.get(TMDB).mock(side_effect=httpx.ConnectTimeout("private-test-value"))
    respx.get(HOOK_API).respond(404, text=HOOK)
    assert (
        main(setup(arr={}, libraries=[{"plex": "Movies", "label": "Movies"}], discord={"webhook_url": HOOK}))
        == 1
    )
    out = capsys.readouterr()
    assert "HTTP 403" in out.out and "SKIP  Libraries" in out.out
    assert "timed out" in out.out and "HTTP 404" in out.out
    assert "private-test-value" not in out.out + out.err + caplog.text


@respx.mock
def test_detects_unsupported_and_missing_libraries_with_individual_results(setup, capsys):
    respx.get(PLEX).respond(json=LIBRARIES)
    respx.get(TMDB).respond(json={"images": {}})
    respx.get("http://radarr:7878/api/v3/system/status").respond(json={"version": "1"})
    args = setup(
        libraries=[
            {"plex": "1", "label": "Movies"},
            {"plex": "Shows", "label": "Shows", "arr": "radarr"},
            {"plex": "Missing", "label": "Missing"},
        ]
    )
    assert main(args) == 1
    out = capsys.readouterr().out
    assert "PASS  Library 1" in out and "FAIL  Library 2" in out and "FAIL  Library 3" in out
    assert "SKIP  Discord" in out and "SKIP  Seerr" in out


@respx.mock
def test_refuses_redirects_and_html(setup, capsys):
    respx.get(PLEX).respond(302, headers={"Location": "https://example.org/"})
    respx.get(TMDB).respond(200, text="<html>")
    respx.get("http://radarr:7878/api/v3/system/status").respond(429)
    assert main(setup()) == 1
    out = capsys.readouterr().out
    assert "redirect" in out and "unexpected response" in out and "HTTP 429" in out


@respx.mock
def test_offline_preserves_state_and_removes_probe(setup, tmp_path, capsys):
    state = tmp_path / "state.json"
    state.write_text('{"weeks": {}}')
    args = setup(posters={"source": "assets", "asset_dir": str(tmp_path)})
    before = set(tmp_path.iterdir())
    assert main([*args, "--offline"]) == 0
    assert not respx.calls and set(tmp_path.iterdir()) == before
    assert state.read_text() == '{"weeks": {}}'
    assert "SKIP  Services" in capsys.readouterr().out


def test_local_failures_are_independent(setup, monkeypatch, tmp_path, capsys):
    def broken(*args):
        raise RuntimeError("private-test-value")

    monkeypatch.setattr(doctor, "render_demo", broken)
    args = setup(
        state_dir=str(tmp_path / "missing"),
        timezone="No/SuchZone",
        posters={"source": "assets", "asset_dir": str(tmp_path / "missing")},
    )
    assert main([*args, "--offline"]) == 1
    out = capsys.readouterr().out
    assert all(f"FAIL  {name}" in out for name in ("Timezone", "State", "Poster assets", "Chromium"))
    assert "private-test-value" not in out


def test_corrupt_state_kept_for_recovery(setup, tmp_path, capsys):
    state = tmp_path / "state.json"
    state.write_text("private-test-value")
    assert main([*setup(), "--offline"]) == 1
    out = capsys.readouterr().out
    assert "state.json" in out and "private-test-value" not in out
    assert state.read_text() == "private-test-value"


@respx.mock
def test_invalid_config_still_checks_browser_without_network(setup, capsys):
    assert main(setup(plex={"tokn": "private-test-value"})) == 2
    out = capsys.readouterr().out
    assert "FAIL  Config" in out and "PASS  Chromium" in out and "private-test-value" not in out
    assert not respx.calls


@pytest.mark.skipif(not os.environ.get("MARQUEE_BROWSER_TESTS"), reason="requires Chromium")
def test_real_doctor_browser(tmp_path: Path):
    cfg = tmp_path / "config.yml"
    cfg.write_text(yaml.safe_dump(base_config(state_dir=str(tmp_path))))
    assert main(["-c", str(cfg), "doctor", "--offline"]) == 0


def test_permission_denied_has_remediation(setup, monkeypatch, capsys):
    def denied(**kwargs):
        raise PermissionError("private-test-value")

    monkeypatch.setattr(doctor, "NamedTemporaryFile", denied)
    assert main([*setup(), "--offline"]) == 1
    out = capsys.readouterr().out
    assert "writable by UID" in out and "private-test-value" not in out


def test_unconfirmed_post_for_current_destination_requires_recovery(setup, tmp_path, capsys):
    from datetime import UTC, datetime

    from marquee.state import State, save_state
    from marquee.weeks import live_window

    current = live_window(datetime.now(UTC), "Europe/Berlin", 3).key
    state = State()
    state.week(current).post_uncertain = True
    state.week(current).webhook_id = "123"
    save_state(tmp_path, state)
    args = setup(discord={"webhook_url": HOOK})
    assert main([*args, "--offline"]) == 1
    assert "unconfirmed Discord post" in capsys.readouterr().out
    state.week(current).webhook_id = "456"
    save_state(tmp_path, state)
    assert main([*args, "--offline"]) == 0


@respx.mock
def test_missing_config_still_runs_demo(tmp_path, setup, capsys):
    assert main(["-c", str(tmp_path / "missing.yml"), "doctor"]) == 2
    out = capsys.readouterr().out
    assert "not found" in out and "PASS  Chromium" in out
    assert not respx.calls
