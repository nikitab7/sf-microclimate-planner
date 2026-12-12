"""The one place the UI gets its data from.

- Live: real forecasts (data.conditions, cached 15 min), the Claude + Tavily agent, and the Tavily re-check monitor.
- Demo mode: the saved fog day from fixtures/, for the stage or when the APIs are down.
  The re-check replays the saved "later" search results, so it shows a change even on a boring weather day.
"""

import json
import os

import streamlit as st
from dotenv import find_dotenv, load_dotenv

from agent import monitor
from agent.planner import plan_outfit as _agent_plan
from data.conditions import get_conditions as _live_conditions
from fixtures import mocks

load_dotenv(find_dotenv())  # ANTHROPIC_API_KEY, TAVILY_API_KEY


@st.cache_data(ttl=900, show_spinner=False)
def _cached_conditions(neighborhood: str, start: str, end: str) -> dict:
    return _live_conditions(neighborhood, start, end)


def get_conditions(neighborhood: str, start: str, end: str, demo: bool = False) -> dict:
    if demo:
        return mocks.get_conditions(neighborhood, start, end)
    return _cached_conditions(neighborhood, start, end)


def _for_agent(stop: dict, cond: dict | None) -> dict:
    """The agent needs one entry per stop; a stop we couldn't fetch says so, and the agent searches the web instead."""
    if cond is not None:
        return cond
    return {"neighborhood": stop["neighborhood"], "start": stop["start"], "end": stop["end"],
            "forecasts": {"sources": [], "aggregate": {}}, "local_reports": [],
            "missing": f"No forecast data for {stop['neighborhood']}; rely on web search."}


def missing_keys() -> list[str]:
    """API keys live mode needs that aren't set (in .env or the environment)."""
    return [k for k in ("ANTHROPIC_API_KEY", "TAVILY_API_KEY") if not os.environ.get(k)]


def plan_outfit(stops: list[dict], conditions: list[dict | None], demo: bool = False, on_event=None) -> dict:
    if demo:
        return mocks.plan_outfit(stops, delay=1.0)
    if missing := missing_keys():
        raise RuntimeError(f"{' and '.join(missing)} not set. Add {'them' if len(missing) > 1 else 'it'} to .env "
                           "(see README) and restart, or turn on Demo (top right) to try the saved fog day.")
    return _agent_plan(stops, [_for_agent(s, c) for s, c in zip(stops, conditions)], on_event=on_event)


def take_snapshot(stops: list[dict], demo: bool = False) -> dict:
    if demo:
        return json.loads(monitor.DEMO_SNAPSHOT.read_text())
    return monitor.take_snapshot(stops)


def what_changed(plan: dict, snapshot: dict, stops: list[dict], demo: bool = False) -> dict:
    if demo:
        return monitor.what_changed(plan, snapshot, stops, search_fn=monitor.demo_search_fn())
    return monitor.what_changed(plan, snapshot, stops)
