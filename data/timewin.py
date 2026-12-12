"""Time windows in San Francisco local time."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

SF = ZoneInfo("America/Los_Angeles")


def parse_local(value: str, day: date | None = None) -> datetime:
    """Accept '2026-12-14T18:00' or a bare '18:00' (today in SF). Returns a naive SF-local datetime."""
    if "T" in value:
        dt = datetime.fromisoformat(value)
        return dt.astimezone(SF).replace(tzinfo=None) if dt.tzinfo else dt
    day = day or datetime.now(SF).date()
    return datetime.combine(day, datetime.strptime(value, "%H:%M").time())


def in_window(t: datetime, start: datetime, end: datetime) -> bool:
    """Hourly rows that overlap [start, end): the hour starting at t covers t..t+1h."""
    return start.replace(minute=0) <= t < end
