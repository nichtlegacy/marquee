from pathlib import Path

import pytest
import yaml

from marquee.config import ConfigError, load_config

from .conftest import base_config


def write(tmp_path: Path, data: dict) -> Path:
    p = tmp_path / "config.yml"
    p.write_text(yaml.safe_dump(data, allow_unicode=True))
    return p


def test_env_expansion_and_defaults(tmp_path, monkeypatch):
    monkeypatch.setenv("PLEX_TOKEN", "secret")
    data = base_config(plex={"url": "${PLEX_URL:-http://plex:32400}", "token": "${PLEX_TOKEN}"})
    cfg = load_config(write(tmp_path, data))
    assert cfg.plex.token == "secret"
    assert cfg.plex.url == "http://plex:32400"
    assert "secret" not in repr(cfg.plex)  # secrets stay out of logs


def test_missing_env_is_named(tmp_path, monkeypatch):
    monkeypatch.delenv("NOPE_TOKEN", raising=False)
    data = base_config(plex={"url": "http://p", "token": "${NOPE_TOKEN}"})
    with pytest.raises(ConfigError, match="NOPE_TOKEN"):
        load_config(write(tmp_path, data))


def test_empty_optional_blocks_are_dropped(tmp_path):
    data = base_config(
        seerr={"url": "${SEERR_URL:-}", "api_key": ""},
        discord={"webhook_url": "${DISCORD_WEBHOOK_URL:-}"},
        arr={"radarr": {"type": "radarr", "url": "", "api_key": ""}},
    )
    cfg = load_config(write(tmp_path, data))
    assert cfg.seerr is None and cfg.discord is None
    assert cfg.arr == {}
    assert cfg.libraries[0].arr is None


def test_unknown_key_is_rejected(tmp_path):
    data = base_config(display={"posters_per_rows": 5})
    with pytest.raises(ConfigError, match="posters_per_rows"):
        load_config(write(tmp_path, data))


def test_library_must_reference_known_arr(tmp_path):
    data = base_config()
    data["libraries"][1]["arr"] = "sonarr"
    with pytest.raises(ConfigError, match=r"libraries\.1\.arr"):
        load_config(write(tmp_path, data))


def test_webhook_url_is_validated_and_normalised(tmp_path):
    good = "https://discord.com/api/webhooks/123/abc-DEF_1?wait=true"
    cfg = load_config(write(tmp_path, base_config(discord={"webhook_url": good})))
    assert cfg.discord and cfg.discord.webhook_url == "https://discord.com/api/webhooks/123/abc-DEF_1"
    with pytest.raises(ConfigError, match="webhook"):
        load_config(write(tmp_path, base_config(discord={"webhook_url": "https://example.com/hook"})))


def test_assets_need_dir(tmp_path):
    with pytest.raises(ConfigError, match="asset_dir"):
        load_config(write(tmp_path, base_config(posters={"source": "assets"})))


def test_example_config_parses(monkeypatch):
    for name in ("PLEX_URL", "PLEX_TOKEN", "TMDB_READ_TOKEN"):
        monkeypatch.setenv(name, "http://plex" if name == "PLEX_URL" else "x")
    cfg = load_config(Path(__file__).parent.parent / "config.example.yml")
    assert [lib.label for lib in cfg.libraries] == ["Filme", "Serien"]


def test_errors_name_fields_but_hide_expanded_inputs(tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_TOKEN", "private-test-value")
    data = base_config(
        plex={"url": "http://plex", "tokn": "${FAKE_TOKEN}"}, discord={"webhook_url": "${FAKE_TOKEN}"}
    )
    with pytest.raises(ConfigError) as error:
        load_config(write(tmp_path, data))
    message = str(error.value)
    assert "plex.token" in message and "plex.tokn" in message and "discord.webhook_url" in message
    assert "private-test-value" not in message and "input_value" not in message


def test_yaml_errors_hide_source_lines(tmp_path):
    path = tmp_path / "config.yml"
    path.write_text("private-test-value: [broken}:\n")
    with pytest.raises(ConfigError, match="line 1") as error:
        load_config(path)
    assert "private-test-value" not in str(error.value)


@pytest.mark.parametrize(
    "data", [[], "string", {"arr": {}, "libraries": 5}, {"arr": {}, "libraries": [{"arr": []}]}]
)
def test_bad_structure_is_a_config_error(tmp_path, data):
    with pytest.raises(ConfigError):
        load_config(write(tmp_path, data))


@pytest.mark.parametrize("url", ["http://plex:bad", "https://plex:65536", "http://my server"])
def test_invalid_service_address_is_rejected_before_connection(tmp_path, url):
    data = base_config(plex={"url": url, "token": "example"})
    with pytest.raises(ConfigError, match="plex.url"):
        load_config(write(tmp_path, data))
