from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import pytest

from marquee.weeks import live_window, parse_week_key, window_for

TZ = ZoneInfo("Europe/Berlin")


def test_parse():
    w = parse_week_key("2026-W50", TZ)
    assert w.start == datetime(2026, 12, 7, tzinfo=TZ)
    assert w.end == datetime(2026, 12, 14, tzinfo=TZ)
    assert w.key == "2026-W50"


def test_year_boundary():
    w = parse_week_key("2026-W53", TZ)
    assert w.next().key == "2027-W01"
    assert w.previous().key == "2026-W52"


def test_rollover_monday_night():
    # Monday 14.12. 02:30 Berlin: still week 50 until 03:00
    early = datetime(2026, 12, 14, 1, 30, tzinfo=UTC)
    assert live_window(early, TZ, 3).key == "2026-W50"
    late = datetime(2026, 12, 14, 2, 30, tzinfo=UTC)  # 03:30 local
    assert live_window(late, TZ, 3).key == "2026-W51"


def test_dst_week_is_seven_local_days():
    w = window_for(datetime(2026, 3, 30, 12, tzinfo=UTC), TZ)
    assert (w.end - w.start).days == 7 and w.end.hour == 0


def test_bad_key():
    with pytest.raises(ValueError, match="2026-W50"):
        parse_week_key("50", TZ)
