"""Turn free text like "Mission 9-5, Outer Sunset 6-10pm" into stops.

    parse_stops(text) -> [{"neighborhood": "Mission", "start": "09:00", "end": "17:00"}, ...]

Neighborhood names should match the shared list Person A uses for lat/lon.
"""

from __future__ import annotations

import json

from anthropic import Anthropic

MODEL = "claude-sonnet-5-5"

# Keep in sync with Person A's neighborhood -> lat/lon table.
NEIGHBORHOODS = [
    "Financial District", "SoMa", "Mission", "Castro", "Noe Valley", "Haight-Ashbury",
    "Hayes Valley", "Marina", "Pacific Heights", "North Beach", "Chinatown", "Richmond",
    "Outer Richmond", "Sunset", "Outer Sunset", "Presidio", "Golden Gate Park", "Dogpatch",
    "Bernal Heights", "Potrero Hill", "Ocean Beach", "Embarcadero", "Twin Peaks",
]

SCHEMA = {
        "type": "object",
        "properties": {
            "stops": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "neighborhood": {"type": "string", "enum": NEIGHBORHOODS},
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
            "Extract the San Francisco stops from the user's plan. Map each place to the closest "
            "neighborhood in the allowed list (e.g. FiDi -> Financial District, Ocean Beach stays Ocean Beach). "
            "Convert times to 24h HH:MM; '9-5' means 09:00-17:00, '6-10pm' means 18:00-22:00. "
            "If no time is given, guess a sensible window."
        ),
        messages=[{"role": "user", "content": text}],
        output_config={"format": {"type": "json_schema", "schema": SCHEMA}},
    )
    text = next(b.text for b in response.content if b.type == "text")
    return json.loads(text)["stops"]
