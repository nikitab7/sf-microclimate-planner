"""SF Microclimate Outfit Planner — Streamlit UI.

Run from the repo root:  uv run streamlit run ui/app.py
"""

import sys
from datetime import date, datetime, time
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # so `data` and `fixtures` import

from data.neighborhoods import NEIGHBORHOODS  # noqa: E402
from ui.backend import get_conditions, plan_outfit  # noqa: E402
from ui.layers import LAYERS, SHOES, icon, scale_html  # noqa: E402

NAMES = sorted(NEIGHBORHOODS)
AGREEMENT_COLOR = {"high": "green", "medium": "orange", "low": "red"}

st.set_page_config(page_title="SF Outfit Planner", page_icon="🌁", layout="wide")


# ---------- Input ----------

def default_stops() -> list[dict]:
    return [
        {"neighborhood": "Mission", "start": time(9), "end": time(17)},
        {"neighborhood": "Outer Sunset", "start": time(18), "end": time(22)},
    ]


if "stops" not in st.session_state:
    st.session_state.stops = default_stops()

demo = st.sidebar.toggle("Demo mode", help="Use the saved fog day (Mission 9–5, Outer Sunset 6–10pm) instead of live forecasts.")

st.title("🌁 SF Microclimate Outfit Planner")
st.caption("One outfit for a day that moves through San Francisco's microclimates, "
           "built from several forecasts plus what locals are seeing.")

st.subheader("Where will you be today?")
for i, stop in enumerate(st.session_state.stops):
    c1, c2, c3, c4 = st.columns([3, 2, 2, 1], vertical_alignment="bottom")
    stop["neighborhood"] = c1.selectbox("Neighborhood", NAMES, index=NAMES.index(stop["neighborhood"]), key=f"n{i}")
    stop["start"] = c2.time_input("From", stop["start"], step=1800, key=f"s{i}")
    stop["end"] = c3.time_input("Until", stop["end"], step=1800, key=f"e{i}")
    if c4.button("Remove", key=f"r{i}", disabled=len(st.session_state.stops) == 1):
        st.session_state.stops.pop(i)
        st.rerun()

b1, b2, _ = st.columns([1, 1, 4])
if b1.button("➕ Add stop"):
    last_end = st.session_state.stops[-1]["end"]
    st.session_state.stops.append({"neighborhood": "FiDi", "start": last_end, "end": time(min(last_end.hour + 2, 23))})
    st.rerun()
submitted = b2.button("Plan my outfit", type="primary")

errors = [f"Stop {i + 1}: 'Until' must be after 'From'."
          for i, s in enumerate(st.session_state.stops) if s["end"] <= s["start"]]
for e in errors:
    st.error(e)


# ---------- Output ----------

def iso(t: time) -> str:
    return datetime.combine(date.today(), t).isoformat(timespec="minutes")


def fmt_range(r: dict, unit: str) -> str:
    return f"{r['min']}{unit}" if r["min"] == r["max"] else f"{r['min']}–{r['max']}{unit}"


def fmt_time(t: time) -> str:
    return f"{t:%-I%p}".lower() if t.minute == 0 else f"{t:%-I:%M%p}".lower()


def local_report_line(r: dict) -> str:
    when = datetime.fromisoformat(r["time"]).strftime("%-I:%M%p").lower()
    if r["source"] == "weather_station":
        parts = [f"{r['temp_f']}°F" if r["temp_f"] is not None else "",
                 f"wind {r['wind_mph']} mph" if r["wind_mph"] is not None else ""]
        return f"📡 {' · '.join(x for x in parts if x)} *(station, {when})*"
    link = f" [↗]({r['url']})" if r.get("url") else ""
    return f"💬 “{r['text']}” *({r['name']}, {when})*{link}"


def conditions_row(stop: dict, cond: dict | None, layer: dict | None) -> None:
    c_icon, c_text = st.columns([1, 12], vertical_alignment="center")
    if layer and layer.get("layer") in LAYERS:
        c_icon.html(f'<div title="{LAYERS[layer["layer"]]}">{icon(layer["layer"], 40)}</div>')
    with c_text:
        _conditions_text(stop, cond, layer)


def _conditions_text(stop: dict, cond: dict | None, layer: dict | None) -> None:
    label = f"**{stop['neighborhood']}** · {fmt_time(stop['start'])}–{fmt_time(stop['end'])}"
    if cond is None:
        st.markdown(f"{label} · :gray[no conditions available]")
        return

    agg = cond["forecasts"]["aggregate"]
    facts = [fmt_range(agg["temp_f"], "°F") + f" (feels {fmt_range(agg['feels_like_f'], '°')})",
             f"wind {fmt_range(agg['wind_mph'], ' mph')}"]
    if agg["rain_chance_pct"]["max"] >= 20:
        facts.append(f"rain {fmt_range(agg['rain_chance_pct'], '%')}")
    if agg["fog"]:
        facts.append("🌫️ fog")
    if agg["agreement"] != "high":
        color = AGREEMENT_COLOR.get(agg["agreement"], "gray")
        facts.append(f":{color}-badge[forecasts disagree]" if agg["agreement"] == "low"
                     else f":{color}-badge[forecasts vary]")
    st.markdown(f"{label} · " + " · ".join(facts))
    if layer:
        st.caption(f"**{LAYERS.get(layer['layer'], layer['layer'])}** here: {layer['reason']}")

    reports = sorted(cond["local_reports"], key=lambda r: r["time"], reverse=True)
    if reports:
        latest = next((r for r in reports if r["source"] != "weather_station"), reports[0])
        st.caption("Locals: " + local_report_line(latest))
    with st.expander("Details"):
        st.markdown(agg["summary"])
        st.dataframe(cond["forecasts"]["sources"], hide_index=True, width="stretch")
        st.markdown("**Reported by locals**")
        for r in reports or []:
            st.markdown(local_report_line(r))
        if not reports:
            st.caption("No local reports yet.")


def outfit_section(outfit: dict) -> None:
    layer = LAYERS.get(outfit["layer"], outfit["layer"]).lower()
    shoes = SHOES.get(outfit["shoes"], outfit["shoes"]).lower()
    st.subheader(f"Bring a {layer} and wear {shoes}")
    c_layer, c_shoes = st.columns([4, 3], gap="large")
    with c_layer:
        st.html(scale_html(LAYERS, outfit["layer"], "lighter", "warmer"))
        st.markdown(outfit["reason"])
    with c_shoes:
        st.html(scale_html(SHOES, outfit["shoes"], "hot and dry", "wet"))
        st.markdown(outfit["shoes_reason"])
    with st.expander("Sources"):
        for kind, label in {"forecast": "Forecasts", "local_report": "Reported by locals", "web": "Web"}.items():
            links = ", ".join(f"[{s['name']}]({s['url']})" for s in outfit["sources"] if s["kind"] == kind)
            if links:
                st.markdown(f"**{label}:** {links}")


def stop_layers(outfit: dict | None, stops: list[dict]) -> list[dict | None]:
    """Match the outfit's per-stop layers to our stops, by position."""
    per_stop = (outfit or {}).get("stops", [])
    return [per_stop[i] if i < len(per_stop) and per_stop[i]["stop"] == s["neighborhood"] else None
            for i, s in enumerate(stops)]


if submitted and not errors:
    stops = [{"neighborhood": s["neighborhood"], "start": iso(s["start"]), "end": iso(s["end"])}
             for s in st.session_state.stops]

    st.divider()
    with st.spinner("Checking forecasts and local reports…"):
        conditions = []
        for stop in stops:
            try:
                conditions.append(get_conditions(stop["neighborhood"], stop["start"], stop["end"], demo=demo))
            except Exception:  # a failing stop shouldn't break the page
                conditions.append(None)
        try:
            outfit = plan_outfit(stops)
        except Exception as e:
            outfit = None
            st.error(f"Couldn't plan an outfit: {e}")
    if outfit:
        outfit_section(outfit)

    st.subheader("Conditions")
    for raw, cond, layer in zip(st.session_state.stops, conditions, stop_layers(outfit, stops)):
        conditions_row(raw, cond, layer)

st.divider()
st.caption("Earthquake and emergency prep: [SF72.org](https://www.sf72.org/)")
