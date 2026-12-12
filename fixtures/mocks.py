"""Mock versions of the two contracts, backed by the JSON fixtures in this folder.

Use them until the real ones exist, then swap the import:

    from fixtures.mocks import get_conditions, plan_outfit
"""

import json
import time
from pathlib import Path

FIXTURES = Path(__file__).parent
SCENARIO = "sunset_fog"


def _load(kind: str, scenario: str) -> dict:
    return json.loads((FIXTURES / f"{kind}_{scenario}.json").read_text())


def get_conditions(neighborhood: str, start: str, end: str, scenario: str = SCENARIO) -> dict:
    """Return the fixture stop for this neighborhood (start/end are ignored)."""
    for stop in _load("conditions", scenario)["stops"]:
        if stop["neighborhood"] == neighborhood:
            return stop
    raise KeyError(f"No mock conditions for {neighborhood!r} in scenario {scenario!r}")


def plan_outfit(stops: list[dict], scenario: str = SCENARIO, delay: float = 2.0) -> dict:
    """Return the fixture outfit. `delay` mimics the agent's latency so the UI can show a spinner."""
    time.sleep(delay)
    return _load("outfit", scenario)


if __name__ == "__main__":
    print(get_conditions("Outer Sunset", "2026-12-14T18:00", "2026-12-14T22:00")["forecasts"]["aggregate"])
    stops = [{"neighborhood": "Mission", "start": "09:00", "end": "17:00"}]
    print(len(plan_outfit(stops, delay=0)["items"]), "items")
