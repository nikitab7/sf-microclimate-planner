"""A small, static SF map beside the stop picker: every neighborhood labeled, a soft glow where you'll be.

Hover a glow for the place and time (and, once planned, the weather and what to wear there).
"""

from __future__ import annotations

import pydeck as pdk

from data.neighborhoods import NEIGHBORHOODS
from ui.layers import LAYERS

# Fixed view of the whole city. The map can't be dragged or zoomed.
SF_VIEW = pdk.ViewState(latitude=37.7625, longitude=-122.4525, zoom=11.35, pitch=0)
STATIC = pdk.View(type="MapView", controller=False)

# Glow color: one neutral color before planning; after, warm (light layer) to cold (heavy layer).
PENDING = [168, 85, 247]  # purple
LAYER_COLOR = {
    "tshirt": [239, 68, 68],        # red
    "sweater": [249, 115, 22],      # orange
    "light_jacket": [13, 148, 136],  # teal
    "heavy_jacket": [37, 99, 235],   # blue
}
WEATHER_WORD = {"rain": "🌧️ rain likely", "fog": "🌫️ fog", "wind": "💨 windy", "cloud": "☁️ cloudy", "sun": "☀️ sunny"}
FONT = "'Inter, Helvetica Neue, Arial, sans-serif'"


def weather_kind(cond: dict | None) -> str | None:
    """One word for a stop's conditions: rain > fog > wind > cloud > sun."""
    if not cond:
        return None
    agg = cond["forecasts"]["aggregate"]
    if agg["rain_chance_pct"]["max"] >= 40:
        return "rain"
    if agg["fog"]:
        return "fog"
    if agg["wind_mph"]["max"] >= 15:
        return "wind"
    if agg["cloud_cover_pct"]["max"] >= 60:
        return "cloud"
    return "sun"


def _feels(cond: dict | None) -> str:
    if not cond:
        return ""
    t = cond["forecasts"]["aggregate"]["feels_like_f"]
    return f"feels {t['min']}°" if t["min"] == t["max"] else f"feels {t['min']}–{t['max']}°"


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
            "position": [place["lon"], place["lat"]], "color": LAYER_COLOR.get(layer, PENDING),
        })

    chosen = {g["name"] for g in glows}
    labels = [{"name": n, "position": [p["lon"], p["lat"]],
               "color": [30, 27, 75, 255] if n in chosen else [71, 85, 105, 210]}
              for n, p in NEIGHBORHOODS.items()]

    deck_layers = [
        # Soft glow: stacked circles, widest and faintest first. Only the widest is hoverable.
        *[pdk.Layer("ScatterplotLayer", glows, get_position="position", radius_units="'meters'",
                    get_radius=r, get_fill_color=f"[color[0], color[1], color[2], {a}]",
                    pickable=(r == 700), stroked=False)
          for r, a in ((700, 70), (450, 110), (250, 160), (110, 235))],
        # Every neighborhood's name, so the map reads at a glance. Yours are brighter.
        pdk.Layer("TextLayer", labels, get_position="position", get_text="name", get_size=12,
                  get_color="color", font_family=FONT, character_set="'auto'", font_weight=800,
                  outline_width=4, outline_color=[255, 255, 255], font_settings={"sdf": True}),
    ]

    tooltip = {"html": "<b>{name}</b><br/>{when}<br/>{details}<br/>{wear}",
               "style": {"backgroundColor": "#111827", "color": "white", "fontSize": "12px"}}
    return pdk.Deck(layers=deck_layers, views=[STATIC], initial_view_state=SF_VIEW,
                    map_style="https://basemaps.cartocdn.com/gl/voyager-nolabels-gl-style/style.json", map_provider="carto", tooltip=tooltip, height=height)
