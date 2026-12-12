"""'What changed since you planned?' — the Tavily monitor for the outfit planner (Person B).

No accounts, no push, no background jobs: the UI keeps the snapshot (e.g. in st.session_state)
and calls what_changed() when the user clicks "Re-check" (or on a timer while the page is open).

Pattern (from .agents/skills/tavily-monitor):
  - One search monitor per stop, with a fixed query (no dates in it) so every run is comparable.
  - max_age_hours = 0: re-checks are on demand and can be minutes apart, so never take a cached copy.
  - Change rule: a result URL that was not in the snapshot is a candidate. A URL that disappeared is not.
  - Claude then reads only the new results and keeps the ones that change what to wear.

Contract (used by Person A's UI):
    snapshot = take_snapshot(stops)                       # right after plan_outfit()
    result = what_changed(plan, snapshot, stops)          # on "Re-check"
    result -> {"changes": [{stop, headline, outfit_change, source, url, time}],
               "checked_at", "new_results", "snapshot": <new snapshot, store it for next time>}

Run:
    uv run agent/monitor.py "Mission 9-5, Outer Sunset 6-10pm"            # live: baseline, then re-check
    uv run agent/monitor.py "Mission 9-5, Outer Sunset 6-10pm" --demo     # saved before/after fog day
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Callable

from anthropic import Anthropic
from dotenv import find_dotenv, load_dotenv
from tavily import TavilyClient

ROOT = Path(__file__).resolve().parent.parent
try:  # imported as a package (e.g. from the UI)
    from agent.planner import final_text
    from agent.sf_time import sf_now
except ImportError:  # run as a script
    from planner import final_text
    from sf_time import sf_now

MODEL = "claude-sonnet-5-5"
MAX_AGE_HOURS = 0  # on-demand re-checks (< 1 hour apart): always fresh
DEMO_SNAPSHOT = ROOT / "fixtures" / "monitor_before_sunset_fog.json"
DEMO_LATER = ROOT / "fixtures" / "monitor_after_sunset_fog.json"

# Fixed per-stop query. Same wording every run, or the diff means nothing.
QUERY = "{neighborhood} San Francisco fog wind weather conditions"

SearchFn = Callable[[str], list[dict]]


def tavily_search(query: str) -> list[dict]:
    res = TavilyClient().search(
        query=query,
        search_depth="basic",  # 1 credit (advanced is 2); re-checks run once per stop each time
        max_results=8,
        time_range="day",
        max_age_hours=MAX_AGE_HOURS,
    )
    return [
        {
            "url": r["url"],
            "title": r.get("title", ""),
            "snippet": (r.get("content") or "")[:500],
            "published_date": r.get("published_date"),
        }
        for r in res.get("results", [])
    ]


def take_snapshot(stops: list[dict], search_fn: SearchFn = tavily_search) -> dict:
    """Baseline: what the web says about each stop right now."""
    out = []
    for s in stops:
        q = QUERY.format(neighborhood=s["neighborhood"])
        out.append({"neighborhood": s["neighborhood"], "query": q, "items": search_fn(q)})
    return {"ran_at": sf_now().strftime("%Y-%m-%dT%H:%M"), "kind": "search",
            "max_age_hours": MAX_AGE_HOURS, "stops": out}


CHANGES_SCHEMA = {
    "type": "object",
    "properties": {
        "changes": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "stop": {"type": "string"},
                    "headline": {"type": "string", "description": "Short, e.g. 'Fog arrived early at Ocean Beach'."},
                    "outfit_change": {"type": "string", "description": "What to do, e.g. 'Grab the fleece before you leave the Mission.'"},
                    "source": {"type": "string", "description": "Who reported it, e.g. 'r/sanfrancisco' or 'NWS'."},
                    "url": {"type": "string"},
                    "time": {"type": "string", "description": "When it was reported, if known, else empty."},
                },
                "required": ["stop", "headline", "outfit_change", "source", "url", "time"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["changes"],
    "additionalProperties": False,
}

JUDGE_SYSTEM = """You check whether new web results about San Francisco neighborhoods change what someone should wear today.

You get the outfit they already planned (one layer for the day: tshirt < sweater < light_jacket < heavy_jacket,
the layer each stop needs, and shoes: sandals, sneakers or waterproof_boots) and ONLY the web results that are new
since they planned. Keep a change only if it would change a layer or the shoes, or when they need to put the layer on
(fog arriving or clearing early, wind picking up, rain, heat, smoke). Ignore results that just repeat what the plan already assumed,
are not about today, or are not about that neighborhood. It is fine, and common, to return no changes.
Say whether each change comes from a local report or a forecast. Never invent an official alert."""


def what_changed(
    plan: dict,
    snapshot: dict,
    stops: list[dict] | None = None,
    *,
    search_fn: SearchFn = tavily_search,
    model: str = MODEL,
) -> dict:
    """Re-run each stop's search, diff against the snapshot, and let Claude keep what matters."""
    new_snapshot = take_snapshot(stops or [{"neighborhood": s["neighborhood"]} for s in snapshot["stops"]], search_fn)

    seen = {s["neighborhood"]: {i["url"] for i in s["items"]} for s in snapshot["stops"]}
    new_items = [
        {"stop": s["neighborhood"], **i}
        for s in new_snapshot["stops"]
        for i in s["items"]
        if i["url"] not in seen.get(s["neighborhood"], set())
    ]

    changes: list[dict] = []
    if new_items:  # change rule: only new URLs are candidates; skip the model call if there are none
        response = Anthropic().messages.create(
            model=model,
            max_tokens=4096,
            system=JUDGE_SYSTEM,
            messages=[{"role": "user", "content": (
                f"Now in San Francisco: {sf_now():%Y-%m-%d %H:%M}. Planned at: {snapshot['ran_at']}.\n\n"
                f"Planned outfit:\n{json.dumps({k: plan[k] for k in ('layer', 'reason', 'shoes', 'shoes_reason', 'stops') if k in plan}, indent=2)}\n\n"
                f"New web results since then:\n{json.dumps(new_items, indent=2)}"
            )}],
            output_config={"format": {"type": "json_schema", "schema": CHANGES_SCHEMA}},
        )
        changes = json.loads(final_text(response))["changes"]

    return {
        "changes": changes,
        "checked_at": new_snapshot["ran_at"],
        "new_results": len(new_items),
        "snapshot": new_snapshot,
    }


def demo_search_fn() -> SearchFn:
    """Replays the saved 'later' results, so the demo shows a change even on a boring weather day."""
    later = {s["query"]: s["items"] for s in json.loads(DEMO_LATER.read_text())["stops"]}
    return lambda query: later.get(query, [])


def save_monitor(name: str, snapshot: dict) -> Path:
    """Write monitors/{name}/monitor.md + snapshot.json, as the tavily-monitor skill describes."""
    folder = ROOT / "monitors" / name
    folder.mkdir(parents=True, exist_ok=True)
    queries = "\n".join(f"  - {s['query']}" for s in snapshot["stops"])
    (folder / "monitor.md").write_text(
        f"# {name}\n\n- Cadence: on demand (Re-check button, or every 10-15 min while the page is open)\n"
        f"- Kind: search\n- Query (one per stop):\n{queries}\n- max_age_hours: {MAX_AGE_HOURS}\n"
        "- Alert when: a result URL that was not in the snapshot, and Claude judges it changes the outfit\n"
        "- Snapshot: snapshot.json\n\n## Run again\n\n`what_changed(plan, snapshot)` in agent/monitor.py, "
        "then replace snapshot.json with the returned snapshot.\n"
    )
    (folder / "snapshot.json").write_text(json.dumps(snapshot, indent=2))
    return folder


def main() -> None:
    parser = argparse.ArgumentParser(description="What changed since you planned?")
    parser.add_argument("day", nargs="?", default="Mission 9-5, Outer Sunset 6-10pm")
    parser.add_argument("--demo", action="store_true", help="Use the saved before/after fog day (no live search).")
    args = parser.parse_args()
    load_dotenv(find_dotenv())

    from planner import plan_outfit
    from parse_stops import parse_stops

    if args.demo:
        stops = [{"neighborhood": "Mission", "start": "2026-12-14T09:00", "end": "2026-12-14T17:00"},
                 {"neighborhood": "Outer Sunset", "start": "2026-12-14T18:00", "end": "2026-12-14T22:00"}]
        plan = json.loads((ROOT / "fixtures" / "outfit_sunset_fog.json").read_text())
        snapshot = json.loads(DEMO_SNAPSHOT.read_text())
        result = what_changed(plan, snapshot, stops, search_fn=demo_search_fn())
    else:
        stops = parse_stops(args.day)
        print("Planning...", file=sys.stderr)
        plan = plan_outfit(stops)
        snapshot = take_snapshot(stops)
        folder = save_monitor("Outfit day " + sf_now().strftime("%Y %m %d"), snapshot)
        print(f"Baseline saved to {folder.relative_to(ROOT)} "
              f"({sum(len(s['items']) for s in snapshot['stops'])} results). Re-checking...", file=sys.stderr)
        result = what_changed(plan, snapshot, stops)
        save_monitor("Outfit day " + sf_now().strftime("%Y %m %d"), result["snapshot"])

    print(f"Checked at {result['checked_at']}: {result['new_results']} new results, "
          f"{len(result['changes'])} change(s) that matter.")
    for c in result["changes"]:
        print(f"\n⚠️  {c['stop']}: {c['headline']}\n    → {c['outfit_change']}\n    ({c['source']}"
              f"{', ' + c['time'] if c['time'] else ''}) {c['url']}")
    if not result["changes"]:
        print("✅ Nothing that changes your outfit.")


if __name__ == "__main__":
    main()
