from datetime import UTC, datetime

from marquee.state import State, load_state, save_state


def test_roundtrip_and_prune(tmp_path):
    s = State(live_week="2026-W50")
    for n in range(1, 20):
        s.week(f"2026-W{n:02d}").message_id = str(n)
    s.mark_success(datetime(2026, 12, 16, tzinfo=UTC))
    s.prune(keep=5)
    save_state(tmp_path, s)
    back = load_state(tmp_path)
    assert back.live_week == "2026-W50"
    assert sorted(back.weeks) == [f"2026-W{n}" for n in range(15, 20)]
    assert back.last_success == s.last_success
    assert not list(tmp_path.glob(".state.*"))  # no temp files left behind


def test_missing_file_gives_empty_state(tmp_path):
    assert load_state(tmp_path / "nope").weeks == {}
