"""Small JSON state in the data directory: which message belongs to which week, the last
content hash (to skip edits that would change nothing), and which library had the large spot.

Writes go to a temp file first and are renamed into place, so a restart mid-write leaves the
old file or the new one, never half of one.
"""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path


@dataclass
class WeekState:
    message_id: str | None = None
    hash: str | None = None
    hero_library: str | None = None
    final: bool = False
    updated: str | None = None
    webhook_id: str | None = None
    post_uncertain: bool = False


@dataclass
class State:
    live_week: str | None = None
    weeks: dict[str, WeekState] = field(default_factory=dict)
    hero_history: list[str] = field(default_factory=list)  # one library per closed week, oldest first
    last_success: str | None = None

    def week(self, key: str) -> WeekState:
        return self.weeks.setdefault(key, WeekState())

    def mark_success(self, now: datetime) -> None:
        self.last_success = now.isoformat(timespec="seconds")

    def prune(self, keep: int = 12) -> None:
        for key in sorted(self.weeks)[:-keep]:
            del self.weeks[key]
        self.hero_history = self.hero_history[-12:]


def load_state(directory: str | Path) -> State:
    path = Path(directory) / "state.json"
    if not path.is_file():
        return State()
    raw = json.loads(path.read_text(encoding="utf-8"))
    weeks = {k: WeekState(**v) for k, v in raw.get("weeks", {}).items()}
    return State(raw.get("live_week"), weeks, raw.get("hero_history", []), raw.get("last_success"))


def save_state(directory: str | Path, state: State) -> None:
    d = Path(directory)
    d.mkdir(parents=True, exist_ok=True)
    data = json.dumps(asdict(state), indent=2, ensure_ascii=False)
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".state.", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, d / "state.json")
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
