"""Where the agent gets weather from.

Live forecasts from data/conditions.py (Person A).

Contract: get_conditions(neighborhood, start, end) -> dict with neighborhood, lat, lon, start, end,
forecasts {sources, aggregate}, local_reports [...]. See fixtures/conditions_sunset_fog.json.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:  # so `fixtures` imports when run as a script
    sys.path.insert(0, str(ROOT))

from data.conditions import get_conditions as _source  # noqa: E402


def get_conditions(neighborhood: str, start: str, end: str) -> dict:
    """Conditions for one stop; a stop with no data comes back empty instead of crashing the plan."""
    try:
        return _source(neighborhood, start, end)
    except LookupError:  # unknown neighborhood (KeyError) or no forecast for the window
        return {
            "neighborhood": neighborhood,
            "start": start,
            "end": end,
            "forecasts": {"sources": [], "aggregate": {}},
            "local_reports": [],
            "missing": f"No conditions data for {neighborhood!r}; rely on web search.",
        }
