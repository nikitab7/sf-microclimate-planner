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
from ui.map import stop_map  # noqa: E402

NAMES = sorted(NEIGHBORHOODS)
AGREEMENT_COLOR = {"high": "green", "medium": "orange", "low": "red"}

st.set_page_config(page_title="SF Outfit Planner", page_icon="🌁", layout="wide")
# The map is a static picture: hide its zoom and full-screen buttons and the drag (grab) cursor.
st.html("<style>[data-testid='stDeckGlJsonChartZoomButton'],"
        "[data-testid='stDeckGlJsonChart'] [data-testid='stBaseButton-elementToolbar']"
        "{display:none !important}"
        "[data-testid='stDeckGlJsonChart'] .deck-root,[data-testid='stDeckGlJsonChart'] .deck-root *{cursor:default !important}"
        "[data-testid='stDeckGlJsonChart'] canvas:first-of-type{filter:saturate(2.2) brightness(1.03)}"
        "[data-testid='stDeckGlJsonChart']{border:3px solid #1e1b4b;border-radius:18px;overflow:hidden}</style>")


# ---------- Input ----------

def default_stops() -> list[dict]:
    return [
        {"neighborhood": "Mission", "start": time(9), "end": time(17)},
        {"neighborhood": "Outer Sunset", "start": time(18), "end": time(22)},
    ]


if "stops" not in st.session_state:
    st.session_state.stops = default_stops()

st.title("🌁 SF Microclimate Outfit Planner")
st.caption("One outfit for a day that moves through San Francisco's microclimates, "
           "built from several forecasts plus what locals are seeing.")

c_pick, c_map = st.columns([1, 1], gap="large")

with c_pick:  # compact stop picker: one row per stop
    st.markdown("##### Where will you be today?")
    h0, h1, h2, h3, _ = st.columns([0.35, 3, 1.7, 1.7, 0.6])
    h1.caption("Place")
    h2.caption("From")
    h3.caption("Until")
    for i, stop in enumerate(st.session_state.stops):
        c0, c1, c2, c3, c4 = st.columns([0.35, 3, 1.7, 1.7, 0.6], vertical_alignment="center", gap="small")
        c0.markdown(f"**{i + 1}**")
        stop["neighborhood"] = c1.selectbox("Neighborhood", NAMES, index=NAMES.index(stop["neighborhood"]),
                                            key=f"n{i}", label_visibility="collapsed")
        stop["start"] = c2.time_input("From", stop["start"], step=1800, key=f"s{i}", label_visibility="collapsed")
        stop["end"] = c3.time_input("Until", stop["end"], step=1800, key=f"e{i}", label_visibility="collapsed")
        if c4.button("", icon=":material/close:", key=f"r{i}", help="Remove stop",
                     disabled=len(st.session_state.stops) == 1):
            st.session_state.stops.pop(i)
            st.rerun()

    b1, b2 = st.columns(2)
    if b1.button("➕ Add stop", width="stretch"):
        last_end = st.session_state.stops[-1]["end"]
        st.session_state.stops.append({"neighborhood": "FiDi", "start": last_end,
                                       "end": time(min(last_end.hour + 2, 23))})
        st.rerun()
    submitted = b2.button("Plan my outfit", type="primary", width="stretch")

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


stops = [{"neighborhood": s["neighborhood"], "start": iso(s["start"]), "end": iso(s["end"])}
         for s in st.session_state.stops]
signature = [(s["neighborhood"], s["start"], s["end"]) for s in stops]

if submitted and not errors:
    with c_pick, st.spinner("Checking forecasts and local reports…"):
        conditions = []
        for stop in stops:
            try:
                conditions.append(get_conditions(stop["neighborhood"], stop["start"], stop["end"]))
            except Exception:  # a failing stop shouldn't break the page
                conditions.append(None)
        try:
            outfit = plan_outfit(stops)
            error = None
        except Exception as e:
            outfit, error = None, str(e)
    st.session_state.result = {"signature": signature, "conditions": conditions, "outfit": outfit, "error": error}

# Results stay on screen (and on the map) until a stop changes.
result = st.session_state.get("result")
if result and result["signature"] != signature:
    result = None

with c_map:
    pins = [{"neighborhood": raw["neighborhood"], "label": f"{fmt_time(raw['start'])}–{fmt_time(raw['end'])}"}
            for raw in st.session_state.stops]
    if result:
        st.pydeck_chart(stop_map(pins, result["conditions"], stop_layers(result["outfit"], stops)), height=460)
        st.caption("Hover a glow for details. Red/orange = light layer, teal/blue = bundle up.")
    else:
        st.pydeck_chart(stop_map(pins), height=460)
        st.caption("Hover a glow for details. Plan your outfit to add the weather.")

if result:
    st.divider()
    if result["error"]:
        st.error(f"Couldn't plan an outfit: {result['error']}")
    if result["outfit"]:
        outfit_section(result["outfit"])

    st.subheader("Conditions")
    for raw, cond, layer in zip(st.session_state.stops, result["conditions"], stop_layers(result["outfit"], stops)):
        conditions_row(raw, cond, layer)

st.divider()
st.caption("Earthquake and emergency prep: [SF72.org](https://www.sf72.org/)")
