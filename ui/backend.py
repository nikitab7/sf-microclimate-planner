"""The one place the UI gets its data from.

- Live: real forecasts from data.conditions (cached 15 min). The outfit is still the mock until the agent (PR #3) lands.
- Demo mode: the saved fog day from fixtures/, for the stage or when the APIs are down.
"""

import streamlit as st

from data.conditions import get_conditions as _live_conditions
from fixtures import mocks

plan_outfit = mocks.plan_outfit  # swap for agent.planner.plan_outfit at integration


@st.cache_data(ttl=900, show_spinner=False)
def _cached_conditions(neighborhood: str, start: str, end: str) -> dict:
    return _live_conditions(neighborhood, start, end)


def get_conditions(neighborhood: str, start: str, end: str, demo: bool = False) -> dict:
    if demo:
        return mocks.get_conditions(neighborhood, start, end)
    return _cached_conditions(neighborhood, start, end)
