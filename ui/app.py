"""SF Microclimate Outfit Planner — Streamlit UI.

Run from the repo root:  uv run streamlit run ui/app.py
"""

import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, time
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # so `data` and `fixtures` import

from data.neighborhoods import NEIGHBORHOODS  # noqa: E402
from ui.backend import get_conditions, plan_outfit, take_snapshot, what_changed  # noqa: E402
from ui.layers import LAYERS, SHOES, icon, scale_html  # noqa: E402
from ui.map import stop_map  # noqa: E402

NAMES = sorted(NEIGHBORHOODS)
AGREEMENT_COLOR = {"high": "green", "medium": "gray", "low": "orange"}

st.set_page_config(page_title="SF Outfit Planner", page_icon="🌁", layout="wide")
# The map is a static picture: hide its zoom and full-screen buttons and the drag (grab) cursor.
st.html("<style>[data-testid='stDeckGlJsonChartZoomButton'],"
        "[data-testid='stDeckGlJsonChart'] [data-testid='stBaseButton-elementToolbar']"
        "{display:none !important}"
        "[data-testid='stDeckGlJsonChart'] .deck-root,[data-testid='stDeckGlJsonChart'] .deck-root *{cursor:default !important}"
        "[data-testid='stDeckGlJsonChart']{border:1px solid #E6E8EF;border-radius:12px;overflow:hidden}</style>")
# Serif for all text, labels and captions included (theme); sans-serif only inside the controls: inputs, dropdowns, buttons.
SANS = "Inter, -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif"
st.html(f"<style>input, button, [data-baseweb='select'] *, [data-baseweb='popover'] li,"
        f"[data-testid='stBaseButton-primary'] p, [data-testid='stBaseButton-secondary'] p {{font-family: {SANS} !important}}</style>")


# ---------- Input ----------

def default_stops() -> list[dict]:
    return [
        {"neighborhood": "Mission", "start": time(9), "end": time(17)},
        {"neighborhood": "Outer Sunset", "start": time(18), "end": time(22)},
    ]


if "stops" not in st.session_state:
    st.session_state.stops = default_stops()

c_title, c_demo = st.columns([5, 1], vertical_alignment="center")
c_title.title("SF Outfit Planner")
# Small switch in the corner; ?demo=1 in the URL turns it on (handy on stage).
demo = c_demo.toggle("Demo", value=st.query_params.get("demo") == "1",
                     help="Use the saved fog day (Mission 9–5, Outer Sunset 6–10pm) instead of live data.")
st.caption("One outfit for a day that moves through San Francisco's microclimates, "
           "built from several forecasts plus what locals are seeing.")

c_pick, c_map = st.columns([1, 1], gap="large")

with c_pick, st.container(key="picker"):  # compact stop picker: one row per stop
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
    if b1.button("Add stop", icon=":material/add:", width="stretch"):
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


SOURCE_NAMES = {"open-meteo/gfs": "GFS", "open-meteo/ecmwf": "ECMWF", "open-meteo/hrrr": "HRRR",
                "nws": "the National Weather Service"}


def forecast_story(sources: list[dict]) -> list[str]:
    """Two or three plain sentences about what the forecasts say and where they differ, instead of a table."""
    n = len(sources)
    temps = sorted((s["temp_f"], SOURCE_NAMES.get(s["source"], s["source"]))
                   for s in sources if s.get("temp_f") is not None)
    lines = []
    if temps:
        (lo, lo_src), (hi, hi_src) = temps[0], temps[-1]
        lines.append(f"All {n} forecasts agree it'll be about {lo}°F at its coldest." if hi - lo <= 2 else
                     f"Coldest point: {lo}°F ({lo_src}) to {hi}°F ({hi_src}), depending on the forecast.")
    fog = sum(s["fog"] for s in sources)
    lines.append("No forecast expects fog." if fog == 0 else f"All {n} forecasts expect fog." if fog == n
                 else f"{fog} of {n} forecasts expect fog, so it could go either way.")
    winds = [s["wind_mph"] for s in sources if s.get("wind_mph") is not None]
    if winds and max(winds) >= 15:
        lines.append(f"Windy: up to {max(winds)} mph.")
    rain = [s["rain_chance_pct"] for s in sources if s.get("rain_chance_pct") is not None]
    if rain and max(rain) >= 20:
        lines.append(f"Up to a {max(rain)}% chance of rain.")
    return lines


def _conditions_text(stop: dict, cond: dict | None, layer: dict | None) -> None:
    label = f"**{stop['neighborhood']}** · {fmt_time(stop['start'])}–{fmt_time(stop['end'])}"
    if cond is None:
        st.markdown(f"{label} · :gray[no conditions available]")
        return

    agg = cond["forecasts"]["aggregate"]
    facts = [fmt_range(agg["temp_f"], "°F")
             + (f" (feels {fmt_range(agg['feels_like_f'], '°')})" if agg.get("feels_like_f") else "")]
    if agg.get("wind_mph"):
        facts.append(f"wind {fmt_range(agg['wind_mph'], ' mph')}")
    if (agg.get("rain_chance_pct") or {}).get("max", 0) >= 20:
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
        st.markdown("\n".join(f"- {line}" for line in forecast_story(cond["forecasts"]["sources"])))
        if reports:
            st.markdown("**Reported by locals**  \n" + "  \n".join(local_report_line(r) for r in reports))
        names = ", ".join(dict.fromkeys(SOURCE_NAMES.get(s["source"], s["source"])
                                        for s in cond["forecasts"]["sources"]))
        st.caption(f"Forecasts from {names}.")


def outfit_section(res: dict) -> None:
    outfit = res["outfit"]
    layer = LAYERS.get(outfit["layer"], outfit["layer"]).lower()
    shoes = SHOES.get(outfit["shoes"], outfit["shoes"]).lower()
    c_head, c_btn = st.columns([5, 1], vertical_alignment="center")
    c_head.subheader(f"Bring a {layer} and wear {shoes}")
    recheck_section(res, c_btn)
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


def recheck_section(res: dict, btn_col) -> None:
    """'What changed since you planned?': re-run the Tavily searches and keep only changes that affect the outfit.

    The button sits beside the outfit heading; its status line and any changes go right under the heading."""
    clicked = btn_col.button("Re-check", icon=":material/refresh:", type="primary", width="stretch",
                             disabled=res.get("snapshot") is None,
                             help="Search again for what locals are reporting and flag anything that changes your outfit.")
    if res.get("snapshot") is None:
        st.caption(f"Re-check isn't available: the first search for local reports failed ({res.get('snapshot_error')}).")
    elif res.get("recheck"):
        st.caption(f"Last checked {res['recheck']['checked_at'][-5:]} · {res['recheck']['new_results']} new results")
    else:
        st.caption(f"Local reports saved at {res['snapshot']['ran_at'][-5:]}. Re-check later to see what changed.")

    if clicked:
        with st.spinner("Searching for new local reports…"):
            try:
                result = what_changed(res["outfit"], res["snapshot"], res["stops"], demo=res["demo"])
            except Exception as e:
                st.error(f"Re-check failed: {e}")
                return
        res["recheck"] = result
        res["snapshot"] = result["snapshot"]  # the next re-check compares against this one
        st.rerun()

    rc = res.get("recheck")
    if rc and rc["changes"]:
        for ch in rc["changes"]:
            when = f", {ch['time']}" if ch.get("time") else ""
            link = f" [↗]({ch['url']})" if ch.get("url") else ""
            st.warning(f"**{ch['stop']}: {ch['headline']}**  \n{ch['outfit_change']}  \n"
                       f"*{ch['source']}{when}*{link}", icon="⚠️")
    elif rc:
        st.success("Nothing new changes your outfit.", icon="✅")



stops = [{"neighborhood": s["neighborhood"], "start": iso(s["start"]), "end": iso(s["end"])}
         for s in st.session_state.stops]

# Results stay on screen (and on the map) until a stop changes.
res = st.session_state.get("result")
if res and res["stops"] != stops:
    res = None

with c_map:
    pins = [{"neighborhood": raw["neighborhood"], "label": f"{fmt_time(raw['start'])}–{fmt_time(raw['end'])}"}
            for raw in st.session_state.stops]
    if res:
        st.pydeck_chart(stop_map(pins, res["conditions"], stop_layers(res["outfit"], stops)), height=460)
        st.caption("Hover a glow for details.")
    else:
        st.pydeck_chart(stop_map(pins), height=460)
        st.caption("Hover a glow for details. Plan your outfit to add the weather.")

if submitted and not errors:
    res = {"stops": stops, "raw": [dict(s) for s in st.session_state.stops], "demo": demo,
           "outfit": None, "snapshot": None, "recheck": None, "error": None}

    # Progress goes right under the Plan button (top of the page), open, so the live searches are visible.
    with c_pick:
        status = st.status("Planning your outfit…", expanded=True)
    st.divider()
    with status:
        st.write("Fetching forecasts…")
    res["conditions"] = []
    for stop in stops:
        try:
            res["conditions"].append(get_conditions(stop["neighborhood"], stop["start"], stop["end"], demo=demo))
        except Exception:  # a failing stop shouldn't break the page
            res["conditions"].append(None)

    # Forecasts take well under a second; the agent takes ~10-20 s. Show the conditions now, the outfit when ready.
    st.subheader("Conditions")
    for raw, cond in zip(res["raw"], res["conditions"]):
        conditions_row(raw, cond, None)

    def on_event(kind: str, data: dict) -> None:
        if kind == "tool":
            arg = data["input"].get("query") or ", ".join(data["input"].get("urls", []))
            status.write(f"🔎 {arg}")

    status.update(label="Picking your outfit: Claude is checking what locals are saying…")
    # The Re-check baseline doesn't depend on the plan, so its searches run alongside the agent.
    with ThreadPoolExecutor(1) as pool:
        snapshot_job = pool.submit(take_snapshot, stops, demo)
        try:
            res["outfit"] = plan_outfit(stops, res["conditions"], demo=demo, on_event=on_event)
        except Exception as e:
            res["error"] = f"Couldn't plan an outfit: {e}"
        try:
            res["snapshot"] = snapshot_job.result()
        except Exception as e:  # planning worked; only Re-check is unavailable
            res["snapshot_error"] = f"{type(e).__name__}: {e}"
    st.session_state.result = res
    st.rerun()  # draw the finished page from session state (outfit on top)

if res and res["outfit"] and not submitted:
    # The full outfit is below the map; show the answer up top too, where the progress box just was.
    o = res["outfit"]
    with c_pick:
        st.html(f"<div style='display:flex;align-items:center;gap:14px;margin-top:8px;padding:12px 16px;"
                f"border:1px solid #E6E8EF;border-radius:12px;background:rgba(79,70,229,0.05)'>"
                f"{icon(o['layer'], 44)}{icon(o['shoes'], 44)}"
                f"<div><div style='font-weight:600'>Bring a {LAYERS.get(o['layer'], o['layer']).lower()} "
                f"and wear {SHOES.get(o['shoes'], o['shoes']).lower()}</div>"
                f"<div style='color:#6B7280;font-size:0.9rem'>Why, and each stop, below ↓</div></div></div>")

if res:
    st.divider()
    if res["error"]:
        st.error(res["error"])
    if res["outfit"]:
        outfit_section(res)

    st.subheader("Conditions")
    for raw, cond, layer in zip(res["raw"], res["conditions"], stop_layers(res["outfit"], res["stops"])):
        conditions_row(raw, cond, layer)

st.divider()
st.caption("Earthquake and emergency prep: [SF72.org](https://www.sf72.org/)")
