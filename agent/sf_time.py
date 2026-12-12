"""San Francisco time, whatever time zone the machine running the demo is in."""

from __future__ import annotations

from datetime import date, datetime, time
from zoneinfo import ZoneInfo

SF = ZoneInfo("America/Los_Angeles")


def sf_now() -> datetime:
    return datetime.now(SF)


def sf_today() -> date:
    return sf_now().date()


def parse_now(value: str | None) -> datetime:
    """`None` -> now in SF. 'HH:MM' -> that time today in SF. A full ISO timestamp is read as SF time."""
    if not value:
        return sf_now()
    if "T" in value:
        dt = datetime.fromisoformat(value)
        return dt if dt.tzinfo else dt.replace(tzinfo=SF)
    return datetime.combine(sf_today(), time.fromisoformat(value), tzinfo=SF)


def hhmm(iso: str) -> str:
    """'2026-12-14T18:00' -> '18:00' (also accepts a bare '18:00')."""
    return iso.split("T")[-1][:5]
