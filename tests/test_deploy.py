"""Config, compose file and Unraid template must agree on the environment."""

import os
import re
import signal
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
import yaml

from marquee.cli import main
from marquee.config import ConfigError, env_value, example_config

ROOT = Path(__file__).parent.parent
REF = re.compile(r"\$\{([A-Z0-9_]+)(:-[^}]*)?\}")


def _strings(node) -> list[str]:
    if isinstance(node, dict):
        return [s for v in node.values() for s in _strings(v)]
    if isinstance(node, list):
        return [s for v in node for s in _strings(v)]
    return [node] if isinstance(node, str) else []


def example_refs() -> tuple[set[str], set[str]]:
    """Variables referenced by values (not comments) of config.example.yml."""
    text = "\n".join(_strings(yaml.safe_load((ROOT / "config.example.yml").read_text(encoding="utf-8"))))
    required = {m.group(1) for m in REF.finditer(text) if m.group(2) is None}
    optional = {m.group(1) for m in REF.finditer(text) if m.group(2) is not None}
    return required, optional


def test_env_file_variants(tmp_path, monkeypatch):
    secret = tmp_path / "token"
    secret.write_text("abc123\n", encoding="utf-8")
    monkeypatch.delenv("X_TOKEN", raising=False)
    monkeypatch.setenv("X_TOKEN_FILE", str(secret))
    assert env_value("X_TOKEN") == "abc123"  # trailing newline stripped
    monkeypatch.setenv("X_TOKEN", "also")
    with pytest.raises(ConfigError, match="either X_TOKEN or X_TOKEN_FILE"):
        env_value("X_TOKEN")
    monkeypatch.delenv("X_TOKEN")
    monkeypatch.setenv("X_TOKEN_FILE", str(tmp_path / "missing"))
    with pytest.raises(ConfigError, match="cannot read"):
        env_value("X_TOKEN")


def test_init_writes_the_example(tmp_path, capsys):
    target = tmp_path / "config" / "config.yml"
    assert main(["-c", str(target), "init"]) == 0
    assert target.read_text(encoding="utf-8") == example_config()
    assert main(["-c", str(target), "init"]) == 1  # never overwrites silently


def test_packaged_example_is_the_repo_example():
    assert example_config() == (ROOT / "config.example.yml").read_text(encoding="utf-8")


def test_compose_provides_every_required_variable():
    compose = yaml.safe_load((ROOT / "compose.yaml").read_text(encoding="utf-8"))
    svc = compose["services"]["marquee"]
    env = svc["environment"]
    assert "env_file" not in svc
    required, _ = example_refs()
    for name in required:
        assert name in env or f"{name}_FILE" in env, name
    for name, value in env.items():
        if name.endswith("_FILE"):
            secret = value.rsplit("/", 1)[1]
            assert secret in svc["secrets"] and secret in compose["secrets"]
    assert svc["read_only"] is True and svc["cap_drop"] == ["ALL"]


def test_unraid_template_matches_config():
    root = ET.parse(ROOT / "unraid" / "marquee.xml").getroot()
    configs = root.findall("Config")
    variables = {c.get("Target"): c for c in configs if c.get("Type") == "Variable"}
    paths = {c.get("Target") for c in configs if c.get("Type") == "Path"}
    required, optional = example_refs()
    for name in required:
        assert name in variables and variables[name].get("Required") == "true", name
    for name in optional:
        assert name in variables, name
    for name, c in variables.items():
        if any(w in name for w in ("TOKEN", "API_KEY", "WEBHOOK")):
            assert c.get("Mask") == "true", f"{name} must be masked"
    assert {"/config", "/data"} <= paths
    extra = root.findtext("ExtraParams") or ""
    for flag in ("--read-only", "--tmpfs /tmp", "--cap-drop=ALL", "--user 99:100"):
        assert flag in extra


def test_serve_without_config_writes_example_and_waits(tmp_path):
    cfg = tmp_path / "config.yml"
    env = {**os.environ, "PYTHONUNBUFFERED": "1"}
    proc = subprocess.Popen(
        [sys.executable, "-m", "marquee.cli", "-c", str(cfg), "serve"],
        stderr=subprocess.PIPE,
        text=True,
        env=env,
    )
    try:
        deadline = time.monotonic() + 20
        while not cfg.exists() and time.monotonic() < deadline:
            time.sleep(0.2)
        assert cfg.exists()
        time.sleep(1)
        assert proc.poll() is None  # still running: no restart loop
    finally:
        proc.send_signal(signal.SIGTERM)
        _, err = proc.communicate(timeout=20)
    assert proc.returncode == 0
    assert "wrote an example" in err
