"""SF microclimate outfit planner: the Claude + Tavily agent (Person B).

Takes a day of stops, gets conditions for each, lets Claude decide what to search with Tavily
(local reports, NWS forecast discussion, events), and picks one layer and one pair of shoes for the day.

Run:
    uv run agent/planner.py "Mission 9-5, Outer Sunset 6-10pm"
    uv run agent/planner.py "Mission 9-5, Outer Sunset 6-10pm" --now 16:45 --json

Contract (used by Person A's UI, see PRD.md and fixtures/outfit_sunset_fog.json):
    plan_outfit(stops, conditions=None) -> {
        layer: tshirt | sweater | light_jacket | heavy_jacket,   # warmest any stop needs
        reason, shoes: sandals | sneakers | waterproof_boots, shoes_reason,
        stops: [{stop, time, layer, reason}],                      # same order as the input
        sources: [{kind: forecast | local_report | web, name, url}],
    }
    stops = [{"neighborhood": "Outer Sunset", "start": "2026-12-14T18:00", "end": "2026-12-14T22:00"}, ...]
    conditions: pass the get_conditions() results the UI already has, to avoid fetching twice.
"""

from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from typing import Callable

from anthropic import Anthropic
from dotenv import find_dotenv, load_dotenv
from tavily import TavilyClient

try:  # imported as a package (e.g. from the UI)
    from agent.conditions import get_conditions
    from agent.parse_stops import parse_stops
    from agent.sf_time import hhmm, parse_now
except ImportError:  # run as a script
    from conditions import get_conditions
    from parse_stops import parse_stops
    from sf_time import hhmm, parse_now

MODEL = "claude-sonnet-5-5"
MAX_TURNS = 8
EFFORT = "medium"  # Sonnet 5.5 default is high; the final answer was ~12 s of a ~20 s run
LAYERS = ["tshirt", "sweater", "light_jacket", "heavy_jacket"]  # coldest-ready last
SHOES = ["sandals", "sneakers", "waterproof_boots"]

SYSTEM = """You decide what to wear for a day in San Francisco that moves between neighborhoods with different microclimates.

You get, for each stop, weather conditions with two clearly separate parts:
- "forecasts": several forecast models plus an aggregated range and how much they agree.
- "local_reports": what people and weather stations nearby are reporting.

The conditions data may be stale or incomplete, so always check the live web with the Tavily tools before answering:
1. For each stop, search for what locals are reporting today ("fog Ocean Beach today", "Mission weather today"). Use time_range "day".
2. Read the NWS Bay Area forecast discussion (marine layer, when fog clears) with tavily_extract:
   https://forecast.weather.gov/product.php?site=MTR&issuedby=MTR&product=AFD
Then decide yourself whether anything else is worth a search, e.g. events or closures at a stop that change what to wear
(a race, a game, an outdoor festival). Keep it focused: run independent searches in parallel, about 3-6 calls in total.
Anything you use from the web goes in sources as kind "web" (or "local_report" if it is a local observation), with its URL.

What to pick:
- For each stop, the layer that stop alone needs, from: tshirt, sweater, light_jacket, heavy_jacket.
  tshirt only on genuinely hot days. Judge by feels-like temperature, wind and fog, not just air temperature.
- The day's layer is the warmest layer any stop needs (they carry it through the warmer stops).
- Shoes for the whole day, from: sandals, sneakers, waterproof_boots. waterproof_boots if rain is likely at any stop;
  sandals only if every stop is hot and dry; otherwise sneakers.

Rules:
- Conflict rule: for a stop happening right now or within the next ~2 hours, recent local reports outweigh forecasts.
  For later in the day, forecasts lead.
- When forecasts disagree, treat that uncertainty as a reason to go one layer warmer, and say so.
- Keep forecasts and local reports visibly separate in reasons ("forecasts say..." vs "locals report...").
- Never invent weather alerts. Only mention an alert if an official source (NWS) says it.
- Every reason is ONE short sentence (under 25 words) tied to a specific stop and time, with a concrete number when you have one.
  Example: "Outer Sunset feels like 45-50°F tonight with 14-21 mph wind, and locals say the fog is already rolling in."
- "stops" lists every input stop, in the same order, with "stop" set to the neighborhood name and "time" as "HH:MM-HH:MM".

When you have enough, reply with the final answer as JSON."""

TAVILY_TOOLS = [
    {
        "name": "tavily_search",
        "description": "Search the live web: local news, social posts, NWS pages, events. Supports recency and domain filters.",
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Focused search query."},
                "time_range": {"type": "string", "enum": ["day", "week", "month", "year"]},
                "include_domains": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["query"],
        },
    },
    {
        "name": "tavily_extract",
        "description": "Read the full content of specific URLs (e.g. the NWS forecast discussion).",
        "input_schema": {
            "type": "object",
            "properties": {"urls": {"type": "array", "items": {"type": "string"}}},
            "required": ["urls"],
        },
    },
]

# Final answer format (structured output; this model doesn't allow forced tool calls).
OUTFIT_SCHEMA = {
    "type": "object",
    "properties": {
        "layer": {"type": "string", "enum": LAYERS},
        "reason": {"type": "string", "description": "Why this layer, tied to the stop and time that needs it."},
        "shoes": {"type": "string", "enum": SHOES},
        "shoes_reason": {"type": "string"},
        "stops": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "stop": {"type": "string", "description": "Neighborhood name, as given."},
                    "time": {"type": "string", "description": "HH:MM-HH:MM"},
                    "layer": {"type": "string", "enum": LAYERS},
                    "reason": {"type": "string"},
                },
                "required": ["stop", "time", "layer", "reason"],
                "additionalProperties": False,
            },
        },
        "sources": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "kind": {"type": "string", "enum": ["forecast", "local_report", "web"]},
                    "name": {"type": "string"},
                    "url": {"type": "string", "description": "Empty string if none."},
                },
                "required": ["kind", "name", "url"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["layer", "reason", "shoes", "shoes_reason", "stops", "sources"],
    "additionalProperties": False,
}

Event = Callable[[str, dict], None]


def final_text(response) -> str:
    """The text of a finished response, or a clear error instead of StopIteration."""
    if response.stop_reason == "refusal":
        raise RuntimeError("Claude declined this request.")
    if response.stop_reason == "max_tokens":
        raise RuntimeError("Claude's answer was cut off (max_tokens).")
    text = "".join(b.text for b in response.content if b.type == "text").strip()
    if not text:
        raise RuntimeError(f"Claude returned no answer (stop_reason={response.stop_reason}).")
    return text


def _run_tavily(tavily: TavilyClient, name: str, args: dict) -> dict:
    if name == "tavily_search":
        kwargs: dict = {"query": args["query"], "search_depth": "basic", "max_results": 5}  # basic: faster, 1 credit
        for key in ("time_range", "include_domains"):
            if args.get(key):
                kwargs[key] = args[key]
        res = tavily.search(**kwargs)
        return {
            "results": [
                {k: r.get(k) for k in ("title", "url", "content", "published_date") if r.get(k)}
                for r in res.get("results", [])
            ]
        }
    if name == "tavily_extract":
        res = tavily.extract(urls=args["urls"])
        return {
            "results": [
                {"url": r.get("url"), "content": (r.get("raw_content") or "")[:6000]}
                for r in res.get("results", [])
            ]
        }
    return {"error": f"Unknown tool: {name}"}


def plan_outfit(
    stops: list[dict],
    conditions: list[dict] | None = None,
    *,
    now: str | None = None,
    conditions_fn: Callable[[str, str, str], dict] = get_conditions,
    model: str = MODEL,
    on_event: Event | None = None,
) -> dict:
    """Pick one layer and one pair of shoes for a day of stops (shape: fixtures/outfit_sunset_fog.json)."""
    emit = on_event or (lambda kind, data: None)
    when = parse_now(now)
    if conditions is None:
        conditions = [conditions_fn(s["neighborhood"], s["start"], s["end"]) for s in stops]
    emit("conditions", {"conditions": conditions})

    client = Anthropic()
    tavily = TavilyClient()
    messages: list = [
        {
            "role": "user",
            "content": (
                f"Now in San Francisco: {when:%A %Y-%m-%d %H:%M}.\n\n"
                f"Stops (in order):\n"
                + "\n".join(f"- {s['neighborhood']} {hhmm(s['start'])}-{hhmm(s['end'])}" for s in stops)
                + f"\n\nConditions per stop:\n{json.dumps(conditions, indent=2)}"
            ),
        }
    ]

    for turn in range(MAX_TURNS):
        last = turn == MAX_TURNS - 1
        response = client.messages.create(
            model=model,
            max_tokens=16000,
            system=SYSTEM,
            messages=messages,
            tools=TAVILY_TOOLS,  # keep tools on every turn: the history contains tool calls
            # Last turn: no more searching, answer now. ("none" is allowed; forcing a tool is not.)
            **({"tool_choice": {"type": "none"}} if last else {}),
            # medium effort: less thinking before the final answer (the slowest step). Compared on one run only:
            # high picked heavy_jacket, medium light_jacket for feels-like 43-47°F. Check more days before the demo.
            output_config={"effort": EFFORT, "format": {"type": "json_schema", "schema": OUTFIT_SCHEMA}},
        )
        tool_uses = [b for b in response.content if b.type == "tool_use"]

        if not tool_uses:  # final answer: JSON matching OUTFIT_SCHEMA
            result = json.loads(final_text(response))
            emit("done", result)
            return result

        messages.append({"role": "assistant", "content": response.content})
        for b in tool_uses:  # emit here, on the caller's thread (the UI writes these to the page)
            emit("tool", {"name": b.name, "input": b.input})

        def run(b) -> dict:
            try:
                out = _run_tavily(tavily, b.name, b.input)
            except Exception as exc:  # a failed search shouldn't kill the plan
                out = {"error": f"{type(exc).__name__}: {exc}"}
            return {"type": "tool_result", "tool_use_id": b.id, "content": json.dumps(out)}

        # Claude asks for independent searches in one turn: run them at the same time, keep their order.
        with ThreadPoolExecutor(max_workers=len(tool_uses)) as pool:
            results = list(pool.map(run, tool_uses))
        messages.append({"role": "user", "content": results})

    raise RuntimeError("Agent did not return an outfit.")


def _print_plan(plan: dict) -> None:
    from rich.console import Console
    from rich.markup import escape
    from rich.panel import Panel
    from rich.table import Table

    def label(key: str) -> str:
        return key.replace("_", " ").replace("tshirt", "T-shirt").capitalize()

    console = Console()
    console.print(Panel(
        f"[bold]{label(plan['layer'])}[/bold]: {escape(plan['reason'])}\n\n"
        f"[bold]{label(plan['shoes'])}[/bold]: {escape(plan['shoes_reason'])}",
        title="Today's outfit", border_style="green",
    ))
    table = Table(expand=True)
    table.add_column("Stop", style="bold")
    table.add_column("Time", style="dim")
    table.add_column("Layer")
    table.add_column("Why")
    for s in plan["stops"]:
        table.add_row(s["stop"], s["time"], label(s["layer"]), escape(s["reason"]))
    console.print(table)
    for s in plan.get("sources", []):
        console.print(f"[dim]  {escape('[' + s['kind'] + ']')} {escape(s['name'])} {s.get('url', '')}[/dim]")


def main() -> None:
    parser = argparse.ArgumentParser(description="SF microclimate outfit planner (agent).")
    parser.add_argument("day", nargs="?", default="Mission 9-5, Outer Sunset 6-10pm")
    parser.add_argument("--now", help="Pretend current SF time, HH:MM or ISO (for demos).")
    parser.add_argument("--json", action="store_true", help="Print the raw plan JSON.")
    args = parser.parse_args()

    load_dotenv(find_dotenv())
    stops = parse_stops(args.day)
    print(f"Stops: {json.dumps(stops)}", file=sys.stderr)

    def log(kind: str, data: dict) -> None:
        if kind == "tool":
            print(f"→ {data['name']} {json.dumps(data['input'])}", file=sys.stderr)

    plan = plan_outfit(stops, now=args.now, on_event=log)
    if args.json:
        print(json.dumps(plan, indent=2))
    else:
        _print_plan(plan)


if __name__ == "__main__":
    main()
