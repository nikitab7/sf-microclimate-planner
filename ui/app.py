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


def conditions_card(stop: dict, cond: dict | None) -> None:
    with st.container(border=True):
        st.markdown(f"### {stop['neighborhood']}")
        st.caption(f"{stop['start']:%-I:%M %p} – {stop['end']:%-I:%M %p}")
        if cond is None:
            st.warning("No conditions available for this stop.")
            return

        agg = cond["forecasts"]["aggregate"]
        st.markdown("**Forecast**")
        st.badge(f"{agg['agreement'].title()} agreement across {len(cond['forecasts']['sources'])} forecasts",
                 color=AGREEMENT_COLOR.get(agg["agreement"], "gray"))
        m1, m2 = st.columns(2)
        m1.metric("Temp", fmt_range(agg["temp_f"], "°F"))
        m2.metric("Feels like", fmt_range(agg["feels_like_f"], "°F"))
        m3, m4 = st.columns(2)
        m3.metric("Wind", fmt_range(agg["wind_mph"], " mph"))
        m4.metric("Rain", fmt_range(agg["rain_chance_pct"], "%"))
        st.write(("🌫️ Fog likely. " if agg["fog"] else "") + agg["summary"])

        with st.expander("Forecasts by source"):
            st.dataframe(cond["forecasts"]["sources"], hide_index=True, width="stretch")

        st.markdown("**Reported by locals**")
        reports = cond["local_reports"]
        if not reports:
            st.caption("No local reports yet.")
        for r in reports:
            when = datetime.fromisoformat(r["time"]).strftime("%-I:%M %p")
            if r["source"] == "weather_station":
                body = " · ".join(x for x in [
                    f"{r['temp_f']}°F" if r["temp_f"] is not None else "",
                    f"wind {r['wind_mph']} mph" if r["wind_mph"] is not None else "",
                ] if x)
                st.markdown(f"📡 {body} — *station {r['name']}, {when}*")
            else:
                link = f" ([link]({r['url']}))" if r.get("url") else ""
                st.markdown(f"💬 “{r['text']}” — *{r['name']}, {when}*{link}")


def outfit_section(outfit: dict) -> None:
    st.subheader("👕 Your outfit for the day")
    st.info(outfit["summary"])
    for it in outfit["items"]:
        with st.container(border=True):
            st.markdown(f"**{it['item']}**")
            st.write(it["reason"])
            st.caption(f"{it['stop']} · {it['time']}")

    st.markdown("**Sources**")
    labels = {"forecast": "Forecasts", "local_report": "Reported by locals"}
    cols = st.columns(len(labels))
    for col, (kind, label) in zip(cols, labels.items()):
        col.markdown(f"*{label}*")
        for s in outfit["sources"]:
            if s["kind"] == kind:
                col.markdown(f"- [{s['name']}]({s['url']})")


if submitted and not errors:
    stops = [{"neighborhood": s["neighborhood"], "start": iso(s["start"]), "end": iso(s["end"])}
             for s in st.session_state.stops]

    st.divider()
    st.subheader("Conditions at each stop")
    cols = st.columns(len(stops))
    for col, stop, raw in zip(cols, stops, st.session_state.stops):
        try:
            cond = get_conditions(stop["neighborhood"], stop["start"], stop["end"])
        except Exception:  # a failing stop shouldn't break the page
            cond = None
        with col:
            conditions_card(raw, cond)

    st.divider()
    with st.spinner("Checking forecasts and local reports…"):
        try:
            outfit = plan_outfit(stops)
        except Exception as e:
            outfit = None
            st.error(f"Couldn't plan an outfit: {e}")
    if outfit:
        outfit_section(outfit)

st.divider()
st.caption("Earthquake and emergency prep: [SF72.org](https://www.sf72.org/)")
