"""SF microclimate outfit planner: the Claude + Tavily agent (Person B).

Takes a day of stops, pulls conditions for each (fixture for now), lets Claude
decide what to search with Tavily (local reports, NWS forecast discussion, events),
and returns one outfit for the whole day.

Run:
    uv run agent/planner.py "Mission 9-5, Outer Sunset 6-10pm"
    uv run agent/planner.py "Mission 9-5, Outer Sunset 6-10pm" --now 16:45 --json

Contract (used by Person A's UI):
    plan_outfit(stops) -> {summary, items: [{item, reason, stop, time}], sources: [{kind, name, url}]}
    where stops = [{"neighborhood": "Outer Sunset", "start": "18:00", "end": "22:00"}, ...]
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from typing import Callable

from anthropic import Anthropic
from dotenv import find_dotenv, load_dotenv
from tavily import TavilyClient

try:  # imported as a package (e.g. from the UI)
    from agent.conditions import get_conditions
    from agent.parse_stops import parse_stops
except ImportError:  # run as a script
    from conditions import get_conditions
    from parse_stops import parse_stops

MODEL = "claude-sonnet-5-5"
MAX_TURNS = 8

SYSTEM = """You plan what to wear for a day in San Francisco that moves between neighborhoods with different microclimates.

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

Rules:
- Conflict rule: for the stop happening right now or within the next ~2 hours, recent local reports outweigh forecasts. For later in the day, forecasts lead.
- When forecasts disagree, treat that uncertainty as a reason to bring a layer, and say so.
- Keep forecasts and local reports visibly separate in reasons ("forecasts say..." vs "locals report...").
- Never invent weather alerts. Only mention an alert if an official source (NWS) says it.
- Recommend ONE generic outfit for the whole day (layers you can add or remove), not one outfit per stop.
- Every item gets a one-line reason tied to a specific stop and time with a concrete number when you have one.
  Example: "Bring a windbreaker: Ocean Beach will be 54°F with 20mph wind by 7pm."

When you have enough, reply with the final outfit as JSON."""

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
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "item": {"type": "string", "description": "Generic clothing item, e.g. 'Windbreaker with a hood'."},
                    "reason": {"type": "string", "description": "One line, tied to a stop and time, with a number if known."},
                    "stop": {"type": "string", "description": "Neighborhood this item is mainly for."},
                    "time": {"type": "string", "description": "Time window, e.g. '18:00-22:00'."},
                },
                "required": ["item", "reason", "stop", "time"],
                "additionalProperties": False,
            },
        },
        "summary": {"type": "string", "description": "One or two sentences for the whole day."},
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
    "required": ["items", "summary", "sources"],
    "additionalProperties": False,
}

Event = Callable[[str, dict], None]


def _run_tavily(tavily: TavilyClient, name: str, args: dict) -> dict:
    if name == "tavily_search":
        kwargs: dict = {"query": args["query"], "search_depth": "advanced", "max_results": 5}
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
    *,
    now: str | None = None,
    conditions_fn: Callable[[str, str, str], dict] = get_conditions,
    model: str = MODEL,
    on_event: Event | None = None,
) -> dict:
    """Plan one outfit for a day of stops. Returns {summary, items, sources} (see fixtures/outfit_sunset_fog.json)."""
    emit = on_event or (lambda kind, data: None)
    now = now or time.strftime("%H:%M")
    conditions = [conditions_fn(s["neighborhood"], s["start"], s["end"]) for s in stops]
    emit("conditions", {"conditions": conditions})

    client = Anthropic()
    tavily = TavilyClient()
    messages: list = [
        {
            "role": "user",
            "content": (
                f"Today is {time.strftime('%A %Y-%m-%d')}, current time {now} in San Francisco.\n\n"
                f"Stops:\n{json.dumps(stops, indent=2)}\n\n"
                f"Conditions per stop:\n{json.dumps(conditions, indent=2)}"
            ),
        }
    ]

    for turn in range(MAX_TURNS):
        last = turn == MAX_TURNS - 1  # last turn: no more searching, must answer
        response = client.messages.create(
            model=model,
            max_tokens=16000,
            system=SYSTEM,
            messages=messages,
            output_config={"format": {"type": "json_schema", "schema": OUTFIT_SCHEMA}},
            **({} if last else {"tools": TAVILY_TOOLS}),
        )
        if response.stop_reason == "refusal":
            raise RuntimeError("Claude declined this request.")
        messages.append({"role": "assistant", "content": response.content})
        tool_uses = [b for b in response.content if b.type == "tool_use"]

        if not tool_uses:  # final answer: JSON matching OUTFIT_SCHEMA
            text = next(b.text for b in response.content if b.type == "text")
            result = json.loads(text)
            emit("done", result)
            return result

        results = []
        for b in tool_uses:
            emit("tool", {"name": b.name, "input": b.input})
            try:
                out = _run_tavily(tavily, b.name, b.input)
            except Exception as exc:  # a failed search shouldn't kill the plan
                out = {"error": f"{type(exc).__name__}: {exc}"}
            results.append({"type": "tool_result", "tool_use_id": b.id, "content": json.dumps(out)})
        messages.append({"role": "user", "content": results})

    raise RuntimeError("Agent did not return an outfit.")


def _print_plan(plan: dict) -> None:
    from rich.console import Console
    from rich.markup import escape
    from rich.panel import Panel
    from rich.table import Table

    console = Console()
    table = Table(show_lines=False, expand=True)
    table.add_column("Item", style="bold")
    table.add_column("Why")
    table.add_column("Where / when", style="dim")
    for it in plan["items"]:
        table.add_row(it["item"], it["reason"], f"{it['stop']} {it['time']}")
    console.print(Panel(plan["summary"], title="Today's outfit", border_style="green"))
    console.print(table)
    for s in plan.get("sources", []):
        console.print(f"[dim]  {escape('[' + s['kind'] + ']')} {escape(s['name'])} {s.get('url', '')}[/dim]")


def main() -> None:
    parser = argparse.ArgumentParser(description="SF microclimate outfit planner (agent).")
    parser.add_argument("day", nargs="?", default="Mission 9-5, Outer Sunset 6-10pm")
    parser.add_argument("--now", help="Pretend current time, HH:MM (for demos).")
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
