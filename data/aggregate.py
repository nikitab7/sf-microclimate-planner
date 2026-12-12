"""Turn hourly rows from several forecasts into one summary per source, a range across sources, and agreement."""

FOG_VISIBILITY_M = 1000
FOG_LOW_CLOUD_PCT = 80


def _vals(rows: list[dict], key: str) -> list[float]:
    return [r[key] for r in rows if r.get(key) is not None]


def _round(x: float | None) -> int | None:
    return None if x is None else int(round(x))


def is_foggy(row: dict) -> bool:
    vis, low, text = row.get("visibility_m"), row.get("cloud_low_pct"), row.get("text") or ""
    return ((vis is not None and vis < FOG_VISIBILITY_M)
            or (low is not None and low >= FOG_LOW_CLOUD_PCT)
            or "fog" in text.lower())


def summarize_source(source: str, rows: list[dict]) -> dict:
    """Worst case for clothing over the window: coldest, windiest, cloudiest, wettest; fog if any hour is foggy."""
    temps = _vals(rows, "temp_f")
    feels = _vals(rows, "feels_like_f")  # None for NWS: its hourly forecast has no feels-like
    pick = lambda vals, fn: _round(fn(vals)) if vals else None  # noqa: E731
    return {
        "source": source,
        "temp_f": pick(temps, min),
        "feels_like_f": pick(feels, min),
        "wind_mph": pick(_vals(rows, "wind_mph"), max),
        "cloud_cover_pct": pick(_vals(rows, "cloud_cover_pct"), max),
        "rain_chance_pct": pick(_vals(rows, "rain_chance_pct"), max),
        "fog": any(is_foggy(r) for r in rows),
    }


def _range(sources: list[dict], key: str) -> dict | None:
    vals = [s[key] for s in sources if s.get(key) is not None]
    return {"min": min(vals), "max": max(vals)} if vals else None


def agreement(sources: list[dict]) -> str:
    """high / medium / low: one point each for a temp spread over 3°F, over 6°F, and a split on fog."""
    temps = [s["temp_f"] for s in sources if s.get("temp_f") is not None]
    fogs = {s["fog"] for s in sources}
    spread = max(temps) - min(temps) if temps else 0
    points = (spread > 3) + (spread > 6) + (len(fogs) > 1)
    return ["high", "medium", "low", "low"][points]


def summary(agg: dict) -> str:
    feels = (agg.get("feels_like_f") or agg.get("temp_f") or {}).get("min")
    words = []
    if feels is not None:
        words.append("Cold" if feels < 50 else "Cool" if feels < 58 else "Mild" if feels < 68
                     else "Warm" if feels < 78 else "Hot")
    wind = (agg.get("wind_mph") or {}).get("max")
    if wind is not None and wind >= 15:
        words.append("windy")
    rain = (agg.get("rain_chance_pct") or {}).get("max")
    if rain is not None and rain >= 40:
        words.append("rain likely")
    if agg["fog"]:
        words.append("foggy")
    text = (words[0] + (", " + ", ".join(words[1:]) if words[1:] else "")) if words else "Conditions unclear"
    if agg["agreement"] == "high":
        return text + "; forecasts agree."
    if agg["fog_split"]:
        return text + "; forecasts disagree on fog."
    return text + "; forecasts vary."


def aggregate(per_source: list[dict]) -> dict:
    """Range across source summaries. Fog is the majority view; ties count as fog (safer to bring a layer)."""
    fog_votes = [s["fog"] for s in per_source]
    agg = {key: _range(per_source, key)
           for key in ("temp_f", "feels_like_f", "wind_mph", "cloud_cover_pct", "rain_chance_pct")}
    agg["fog"] = bool(fog_votes) and sum(fog_votes) * 2 >= len(fog_votes)
    agg["fog_split"] = len(set(fog_votes)) > 1
    agg["agreement"] = agreement(per_source)
    agg["summary"] = summary(agg)
    del agg["fog_split"]
    return agg
