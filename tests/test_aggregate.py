import json
from datetime import date, datetime
from pathlib import Path

from data.aggregate import aggregate, is_foggy, summarize_source
from data.nws import _mph
from data.timewin import parse_local


def row(temp, feels=None, wind=5, cloud=10, low=0, rain=0, vis=20000, text=None):
    return {"temp_f": temp, "feels_like_f": feels, "wind_mph": wind, "cloud_cover_pct": cloud,
            "cloud_low_pct": low, "rain_chance_pct": rain, "visibility_m": vis, "text": text}


def test_source_summary_is_worst_case():
    s = summarize_source("m", [row(60, 58, wind=5, rain=0), row(54, 49, wind=18, rain=20)])
    assert s == {"source": "m", "temp_f": 54, "feels_like_f": 49, "wind_mph": 18,
                 "cloud_cover_pct": 10, "rain_chance_pct": 20, "fog": False}


def test_missing_fields_are_none():
    s = summarize_source("nws", [row(55, None, cloud=None, vis=None, low=None)])
    assert s["feels_like_f"] is None and s["cloud_cover_pct"] is None


def test_fog_signals():
    assert is_foggy(row(55, vis=500))
    assert is_foggy(row(55, low=90))
    assert is_foggy(row(55, vis=None, low=None, text="Patchy Fog"))
    assert not is_foggy(row(55, vis=None, low=None, text="Sunny"))


def src(temp, fog=False, **kw):
    return {"source": "x", "temp_f": temp, "feels_like_f": temp - 3, "wind_mph": kw.get("wind", 5),
            "cloud_cover_pct": 20, "rain_chance_pct": kw.get("rain", 0), "fog": fog}


def test_agreement_levels():
    assert aggregate([src(58), src(61)])["agreement"] == "high"
    assert aggregate([src(55), src(60)])["agreement"] == "medium"
    assert aggregate([src(50), src(60)])["agreement"] == "low"
    assert aggregate([src(55, fog=True), src(57)])["agreement"] == "medium"


def test_fog_majority_and_summary():
    agg = aggregate([src(52, fog=True, wind=20), src(54, fog=True), src(55)])
    assert agg["fog"] is True
    assert agg["temp_f"] == {"min": 52, "max": 55}
    assert agg["summary"] == "Cold, windy, foggy; forecasts disagree on fog."


def test_aggregate_matches_fixture_shape():
    fixture = json.loads(Path("fixtures/conditions_sunset_fog.json").read_text())["stops"][1]["forecasts"]
    agg = aggregate(fixture["sources"])
    assert set(agg) == set(fixture["aggregate"])
    assert set(summarize_source("x", [row(50)])) == set(fixture["sources"][0])


def test_parse_local_and_nws_wind():
    assert parse_local("2026-12-14T18:00") == datetime(2026, 12, 14, 18, 0)
    assert parse_local("09:30", day=date(2026, 12, 14)) == datetime(2026, 12, 14, 9, 30)
    assert _mph("10 to 15 mph") == 15 and _mph("7 mph") == 7 and _mph(None) is None
