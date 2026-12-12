"""Hourly forecast from the National Weather Service (free, no key, needs a User-Agent)."""

import re
from datetime import datetime
from functools import lru_cache

import httpx

from data.timewin import SF

HEADERS = {"User-Agent": "sf-outfit-planner (hackathon project)", "Accept": "application/geo+json"}


@lru_cache(maxsize=64)
def _hourly_url(lat: float, lon: float, timeout: float = 10) -> str:
    """The /points lookup never changes for a location, so it is cached."""
    r = httpx.get(f"https://api.weather.gov/points/{lat:.4f},{lon:.4f}", headers=HEADERS, timeout=timeout)
    return r.raise_for_status().json()["properties"]["forecastHourly"]


def _mph(wind: str | None) -> float | None:
    """'7 mph' -> 7, '10 to 15 mph' -> 15 (the top of the range)."""
    nums = [float(n) for n in re.findall(r"\d+(?:\.\d+)?", wind or "")]
    return max(nums) if nums else None


def fetch(lat: float, lon: float, start: datetime, end: datetime, timeout: float = 10) -> dict[str, list[dict]]:
    """{"nws": [hourly rows]} for the hours in [start, end); {} if NWS has none (e.g. the window is past)."""
    r = httpx.get(_hourly_url(lat, lon), headers=HEADERS, timeout=timeout)
    rows = []
    for p in r.raise_for_status().json()["properties"]["periods"]:
        t = datetime.fromisoformat(p["startTime"]).astimezone(SF).replace(tzinfo=None)
        if not (start.replace(minute=0) <= t < end):
            continue
        temp = p["temperature"]
        if p.get("temperatureUnit") == "C":
            temp = temp * 9 / 5 + 32
        rows.append({
            "time": t,
            "temp_f": temp,
            "feels_like_f": None,
            "wind_mph": _mph(p.get("windSpeed")),
            "cloud_cover_pct": None,
            "cloud_low_pct": None,
            "rain_chance_pct": (p.get("probabilityOfPrecipitation") or {}).get("value"),
            "visibility_m": None,
            "text": p.get("shortForecast"),
        })
    return {"nws": rows} if rows else {}
