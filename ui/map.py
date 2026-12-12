"""A small, static SF map beside the stop picker: every neighborhood labeled, a soft glow where you'll be.

Hover a glow for the place and time (and, once planned, the weather and what to wear there).
"""

from __future__ import annotations

import pydeck as pdk

from data.neighborhoods import NEIGHBORHOODS
from ui.layers import LAYERS

# Fixed view of the whole city. The map can't be dragged or zoomed.
SF_VIEW = pdk.ViewState(latitude=37.7610, longitude=-122.4560, zoom=11.3, pitch=0)  # fills the half-page map (no sidebar)
STATIC = pdk.View(type="MapView", controller=False)

GLOW = [79, 70, 229]  # indigo #4F46E5, the app's one accent color (icons, buttons)
LABEL_CHOSEN = [31, 41, 55, 255]  # #1F2937, the app's text color
LABEL_OTHER = [100, 116, 139, 200]  # slate gray
# Nudge labels that sit on top of each other at this zoom (pixels: right, down).
LABEL_OFFSET = {"FiDi": [16, 9], "Chinatown": [-22, -7], "Potrero Hill": [8, 13], "Dogpatch": [22, -6]}
WEATHER_WORD = {"rain": "rain likely", "fog": "fog", "wind": "windy", "cloud": "cloudy", "sun": "sunny"}  # no emoji: the map tooltip font shows some as boxes
FONT = "'Charter, Georgia, serif'"


def weather_kind(cond: dict | None) -> str | None:
    """One word for a stop's conditions: rain > fog > wind > cloud > sun."""
    if not cond:
        return None
    agg = cond["forecasts"]["aggregate"]
    top = lambda key: (agg.get(key) or {}).get("max") or 0  # live fields can be empty
    if top("rain_chance_pct") >= 40:
        return "rain"
    if agg.get("fog"):
        return "fog"
    if top("wind_mph") >= 15:
        return "wind"
    if top("cloud_cover_pct") >= 60:
        return "cloud"
    return "sun"


def _feels(cond: dict | None) -> str:
    if not cond:
        return ""
    agg = cond["forecasts"]["aggregate"]
    t = agg.get("feels_like_f") or agg.get("temp_f")
    if not t:
        return ""
    word = "feels" if agg.get("feels_like_f") else "about"
    return f"{word} {t['min']}°" if t["min"] == t["max"] else f"{word} {t['min']}–{t['max']}°"


def stop_map(stops: list[dict], conditions: list[dict | None] | None = None,
             layers: list[dict | None] | None = None, height: int = 460) -> pdk.Deck:
    """stops: [{neighborhood, label}] in order. conditions / layers (per stop) add color and hover details."""
    glows = []
    for i, s in enumerate(stops):
        place = NEIGHBORHOODS.get(s["neighborhood"])
        if not place:
            continue
        cond = conditions[i] if conditions and i < len(conditions) else None
        layer = (layers[i] or {}).get("layer") if layers and i < len(layers) and layers[i] else None
        details = " · ".join(x for x in (WEATHER_WORD.get(weather_kind(cond) or "", ""), _feels(cond)) if x)
        glows.append({
            "name": s["neighborhood"], "when": s.get("label", ""),
            "details": details, "wear": f"Wear: {LAYERS[layer]}" if layer in LAYERS else "",
            "position": [place["lon"], place["lat"]], "color": GLOW,
        })

    chosen = {g["name"] for g in glows}
    labels = [{"name": n, "position": [p["lon"], p["lat"]],
               "color": LABEL_CHOSEN if n in chosen else LABEL_OTHER, "offset": LABEL_OFFSET.get(n, [0, 0])}
              for n, p in NEIGHBORHOODS.items()]

    deck_layers = [
        # Soft glow: stacked circles, widest and faintest first. Only the widest is hoverable.
        *[pdk.Layer("ScatterplotLayer", glows, get_position="position", radius_units="'meters'",
                    get_radius=r, get_fill_color=f"[color[0], color[1], color[2], {a}]",
                    pickable=(r == 700), stroked=False)
          for r, a in ((700, 70), (450, 110), (250, 160), (110, 235))],
        # Every neighborhood's name, so the map reads at a glance. Yours are brighter.
        pdk.Layer("TextLayer", labels, get_position="position", get_text="name", get_size=12,
                  get_color="color", get_pixel_offset="offset", font_family=FONT, character_set="'auto'", font_weight=700,
                  outline_width=4, outline_color=[255, 255, 255], font_settings={"sdf": True}),
    ]

    tooltip = {"html": "<b>{name}</b><br/>{when}<br/>{details}<br/>{wear}",
               "style": {"backgroundColor": "#1F2937", "color": "white", "fontSize": "12px", "borderRadius": "8px"}}
    return pdk.Deck(layers=deck_layers, views=[STATIC], initial_view_state=SF_VIEW,
                    map_style="https://basemaps.cartocdn.com/gl/voyager-nolabels-gl-style/style.json", map_provider="carto", tooltip=tooltip, height=height)
