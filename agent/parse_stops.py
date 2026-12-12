"""Turn free text like "Mission 9-5, Outer Sunset 6-10pm" into stops.

    parse_stops(text) -> [{"neighborhood": "Mission", "start": "2026-12-14T09:00", "end": "2026-12-14T17:00"}, ...]

Times are full ISO timestamps on today's date in SF, the same format the UI sends.
Neighborhood names come from data/neighborhoods.py, the one shared list.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, time
from pathlib import Path

from anthropic import Anthropic

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:  # so `data` imports when run as a script
    sys.path.insert(0, str(ROOT))

from data.neighborhoods import NEIGHBORHOODS  # noqa: E402

try:
    from agent.sf_time import sf_today
except ImportError:
    from sf_time import sf_today

MODEL = "claude-sonnet-5-5"
NAMES = sorted(NEIGHBORHOODS)

SCHEMA = {
    "type": "object",
    "properties": {
        "stops": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "neighborhood": {"type": "string", "enum": NAMES},
                    "start": {"type": "string", "description": "24h HH:MM"},
                    "end": {"type": "string", "description": "24h HH:MM"},
                },
                "required": ["neighborhood", "start", "end"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["stops"],
    "additionalProperties": False,
}


def parse_stops(text: str, model: str = MODEL) -> list[dict]:
    response = Anthropic().messages.create(
        model=model,
        max_tokens=1024,
        system=(
            "Extract the San Francisco stops from the user's plan, in order. Map each place to the closest "
            "neighborhood in the allowed list (e.g. Financial District -> FiDi, the Great Highway -> Ocean Beach, "
            "Haight-Ashbury -> Haight). Convert times to 24h HH:MM; '9-5' means 09:00-17:00, "
            "'6-10pm' means 18:00-22:00. If no time is given, guess a sensible window."
        ),
        messages=[{"role": "user", "content": text}],
        output_config={"format": {"type": "json_schema", "schema": SCHEMA}},
    )
    if response.stop_reason != "end_turn":
        raise RuntimeError(f"Could not parse stops (stop_reason={response.stop_reason}).")
    raw = json.loads("".join(b.text for b in response.content if b.type == "text"))["stops"]

    today = sf_today()

    def iso(hhmm: str) -> str:
        return datetime.combine(today, time.fromisoformat(hhmm)).isoformat(timespec="minutes")

    return [{"neighborhood": s["neighborhood"], "start": iso(s["start"]), "end": iso(s["end"])} for s in raw]
