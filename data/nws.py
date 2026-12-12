"""Hourly forecast from the National Weather Service (free, no key, needs a User-Agent)."""

import re
from datetime import datetime
from functools import lru_cache

import httpx

from data.timewin import SF

HEADERS = {"User-Agent": "sf-outfit-planner (hackathon project)", "Accept": "application/geo+json"}
TIMEOUT = 4  # NWS is optional (we have three other models): skip it rather than make the user wait
# Retry once if connecting stalls (see open_meteo.py).
CLIENT = httpx.Client(transport=httpx.HTTPTransport(retries=1), headers=HEADERS)


@lru_cache(maxsize=64)
def _points_grid(lat: float, lon: float) -> str:
    """Slow (5-60 s) and only needed for a neighborhood without a stored nws_grid."""
    r = httpx.get(f"https://api.weather.gov/points/{lat:.4f},{lon:.4f}", headers=HEADERS, timeout=30)
    p = r.raise_for_status().json()["properties"]
    return f"{p['gridId']}/{p['gridX']},{p['gridY']}"


def _mph(wind: str | None) -> float | None:
    """'7 mph' -> 7, '10 to 15 mph' -> 15 (the top of the range)."""
    nums = [float(n) for n in re.findall(r"\d+(?:\.\d+)?", wind or "")]
    return max(nums) if nums else None


def fetch(lat: float, lon: float, start: datetime, end: datetime, grid: str | None = None,
          timeout: float = TIMEOUT) -> dict[str, list[dict]]:
    """{"nws": [hourly rows]} for the hours in [start, end); {} if NWS has none (e.g. the window is past).

    grid: the NWS grid cell, e.g. "MTR/85,104" (stored in data/neighborhoods.py).
    """
    grid = grid or _points_grid(lat, lon)
    r = CLIENT.get(f"https://api.weather.gov/gridpoints/{grid}/forecast/hourly", timeout=httpx.Timeout(timeout, connect=2))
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
