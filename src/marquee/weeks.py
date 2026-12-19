"""ISO weeks in the configured time zone."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo


@dataclass(frozen=True)
class WeekWindow:
    year: int
    number: int
    start: datetime  # Monday 00:00 local, aware
    end: datetime  # next Monday 00:00 local, aware

    @property
    def key(self) -> str:
        return f"{self.year}-W{self.number:02d}"

    def next(self) -> WeekWindow:
        return window_for(self.end + timedelta(hours=12), self.start.tzinfo)  # type: ignore[arg-type]

    def previous(self) -> WeekWindow:
        return window_for(self.start - timedelta(hours=12), self.start.tzinfo)  # type: ignore[arg-type]


def window_for(moment: datetime, tz: ZoneInfo | str) -> WeekWindow:
    tzinfo = ZoneInfo(tz) if isinstance(tz, str) else tz
    local = moment.astimezone(tzinfo)
    monday = local.date() - timedelta(days=local.weekday())
    start = datetime(monday.year, monday.month, monday.day, tzinfo=tzinfo)
    end_day = monday + timedelta(days=7)
    end = datetime(end_day.year, end_day.month, end_day.day, tzinfo=tzinfo)
    iso = monday.isocalendar()
    return WeekWindow(iso.year, iso.week, start, end)


def parse_week_key(key: str, tz: ZoneInfo | str) -> WeekWindow:
    """'2026-W50' -> window."""
    try:
        year_s, week_s = key.upper().split("-W")
        monday = date.fromisocalendar(int(year_s), int(week_s), 1)
    except ValueError as e:
        raise ValueError(f"week must look like 2026-W50, got {key!r}") from e
    tzinfo = ZoneInfo(tz) if isinstance(tz, str) else tz
    return window_for(datetime(monday.year, monday.month, monday.day, 12, tzinfo=tzinfo), tzinfo)


def live_window(now: datetime, tz: ZoneInfo | str, rollover_hour: int) -> WeekWindow:
    """The week the live message belongs to. Until `rollover_hour` on Monday it is still last week."""
    tzinfo = ZoneInfo(tz) if isinstance(tz, str) else tz
    return window_for(now.astimezone(tzinfo) - timedelta(hours=rollover_hour), tzinfo)
