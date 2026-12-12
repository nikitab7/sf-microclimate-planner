"""get_conditions(): the contract both sides use. Same shape as fixtures/conditions_sunset_fog.json.

    uv run python -m data.conditions "Outer Sunset" 18:00 22:00
"""

import json
import sys
from concurrent.futures import ThreadPoolExecutor, wait

from data import nws, open_meteo
from data.aggregate import aggregate, summarize_source
from data.neighborhoods import NEIGHBORHOODS
from data.timewin import parse_local

DEADLINE_S = 6

FETCHERS = {
    "open-meteo": lambda place, t0, t1: open_meteo.fetch(place["lat"], place["lon"], t0, t1),
    "nws": lambda place, t0, t1: nws.fetch(place["lat"], place["lon"], t0, t1, grid=place.get("nws_grid")),
}


def get_conditions(neighborhood: str, start: str, end: str) -> dict:
    """Forecasts (per source + aggregate) and local reports for one stop.

    start/end: '2026-12-14T18:00' or '18:00' (today), SF local time.
    Raises KeyError for an unknown neighborhood, LookupError if no forecast covers the window.
    A failing source is skipped and listed in `errors`.
    """
    place = NEIGHBORHOODS[neighborhood]
    t0, t1 = parse_local(start), parse_local(end)

    rows_by_source: dict[str, list[dict]] = {}
    errors = []
    # A hard deadline for the whole stop: httpx timeouts apply per step (connect, each read), so a stalled
    # source could otherwise hold the page for much longer. Late sources are skipped, not waited for.
    pool = ThreadPoolExecutor(len(FETCHERS))
    futures = {name: pool.submit(fn, place, t0, t1) for name, fn in FETCHERS.items()}
    wait(futures.values(), timeout=DEADLINE_S)
    pool.shutdown(wait=False, cancel_futures=True)
    for name, fut in futures.items():
        if not fut.done():
            errors.append(f"{name}: no answer within {DEADLINE_S}s, skipped")
            continue
        try:
            rows_by_source.update(fut.result())
        except Exception as e:  # one bad source never breaks the stop
            errors.append(f"{name}: {type(e).__name__}: {e}")

    per_source = [summarize_source(src, rows) for src, rows in rows_by_source.items()]
    if not per_source:
        raise LookupError(f"No forecast covers {neighborhood} {start}–{end}. " + "; ".join(errors))

    return {
        "neighborhood": neighborhood,
        "lat": place["lat"],
        "lon": place["lon"],
        "start": t0.isoformat(timespec="minutes"),
        "end": t1.isoformat(timespec="minutes"),
        "forecasts": {"sources": per_source, "aggregate": aggregate(per_source)},
        "local_reports": [],  # filled by weather stations / the monitor later
        "errors": errors,
    }


if __name__ == "__main__":
    name, start, end = (sys.argv[1:4] + [None] * 3)[:3] if len(sys.argv) > 1 else ("Outer Sunset", "18:00", "22:00")
    print(json.dumps(get_conditions(name, start, end), indent=2))
