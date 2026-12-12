"""Hourly forecasts from several models via Open-Meteo (free, no key)."""

from datetime import datetime

import httpx

URL = "https://api.open-meteo.com/v1/forecast"
# Connecting occasionally stalls in the TLS handshake; a fresh connection usually works, so give up on
# connecting after 2 s and retry once.
CLIENT = httpx.Client(transport=httpx.HTTPTransport(retries=1), timeout=httpx.Timeout(5, connect=2))
# gfs_global, not gfs_seamless: in the US the seamless blend uses HRRR, which would count one model twice.
MODELS = {"gfs_global": "open-meteo/gfs", "ecmwf_ifs025": "open-meteo/ecmwf", "ncep_hrrr_conus": "open-meteo/hrrr"}
FIELDS = {
    "temperature_2m": "temp_f",
    "apparent_temperature": "feels_like_f",
    "wind_speed_10m": "wind_mph",
    "cloud_cover": "cloud_cover_pct",
    "cloud_cover_low": "cloud_low_pct",
    "precipitation_probability": "rain_chance_pct",
    "visibility": "visibility_m",
}


def fetch(lat: float, lon: float, start: datetime, end: datetime, timeout: float = 5) -> dict[str, list[dict]]:
    """{source: [hourly rows]} for the hours in [start, end). A model with no rows is left out."""
    params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": ",".join(FIELDS),
        "models": ",".join(MODELS),
        "temperature_unit": "fahrenheit",
        "wind_speed_unit": "mph",
        "timezone": "America/Los_Angeles",
        "start_date": start.date().isoformat(),
        "end_date": end.date().isoformat(),
    }
    hourly = CLIENT.get(URL, params=params, timeout=httpx.Timeout(timeout, connect=2)).raise_for_status().json()["hourly"]
    times = [datetime.fromisoformat(t) for t in hourly["time"]]

    out: dict[str, list[dict]] = {}
    for model, source in MODELS.items():
        rows = []
        for i, t in enumerate(times):
            if not (start.replace(minute=0) <= t < end):
                continue
            row = {"time": t, "text": None}
            for api_field, field in FIELDS.items():
                row[field] = (hourly.get(f"{api_field}_{model}") or [None] * len(times))[i]
            if row["temp_f"] is not None:
                rows.append(row)
        if rows:
            out[source] = rows
    return out
