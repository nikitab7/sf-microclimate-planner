"""The map beside the stop picker: glowing pins for where you'll be, then weather and layer icons once planned."""

from __future__ import annotations

import base64
import math

import pydeck as pdk

from data.neighborhoods import NEIGHBORHOODS
from ui.layers import _SHAPES, LAYERS

SF_VIEW = pdk.ViewState(latitude=37.770, longitude=-122.450, zoom=11.4, pitch=0)

# Glow color: before planning one neutral color; after, warm (light layer) to cold (heavy layer).
PENDING = [129, 140, 248]  # indigo
LAYER_COLOR = {
    "tshirt": [251, 146, 60],       # orange
    "sweater": [250, 204, 21],      # yellow
    "light_jacket": [56, 189, 248],  # sky
    "heavy_jacket": [96, 165, 250],  # blue
}

# Simple weather icons, drawn on a dark disc so they read on the map.
_WEATHER = {
    "sun": '<circle cx="32" cy="32" r="10" fill="#fbbf24" stroke="#fbbf24"/>'
           '<path d="M32 10v7M32 47v7M10 32h7M47 32h7M16.5 16.5l5 5M42.5 42.5l5 5M16.5 47.5l5-5M42.5 21.5l5-5" stroke="#fbbf24"/>',
    "cloud": '<path d="M20 44h26a9 9 0 0 0 0-18 13 13 0 0 0-25-2 10 10 0 0 0-1 20z" fill="#e5e7eb" stroke="#e5e7eb"/>',
    "fog": '<path d="M20 36h26a8 8 0 0 0 0-16 12 12 0 0 0-23-2 9 9 0 0 0-3 18z" fill="#9ca3af" stroke="#9ca3af"/>'
           '<path d="M14 43h36M18 50h30" stroke="#d1d5db"/>',
    "wind": '<path d="M12 26h26a6 6 0 1 0-6-6M12 36h36a6 6 0 1 1-6 6M12 46h18" stroke="#a5f3fc" fill="none"/>',
    "rain": '<path d="M20 36h26a8 8 0 0 0 0-16 12 12 0 0 0-23-2 9 9 0 0 0-3 18z" fill="#cbd5e1" stroke="#cbd5e1"/>'
            '<path d="M24 42l-3 8M33 42l-3 8M42 42l-3 8" stroke="#60a5fa"/>',
}


def _data_uri(svg: str) -> str:
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()


def _badge(inner: str, bg: str = "rgba(17,24,39,0.85)") -> str:
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="64" height="64" '
            'stroke-width="3" stroke-linecap="round" stroke-linejoin="round">'
            f'<circle cx="32" cy="32" r="30" fill="{bg}" stroke="rgba(255,255,255,0.35)" stroke-width="1.5"/>'
            f'{inner}</svg>')


def _weather_icon(kind: str, anchor_x: int) -> dict:
    return {"url": _data_uri(_badge(_WEATHER[kind])), "width": 64, "height": 64,
            "anchorX": anchor_x, "anchorY": 32}


def _layer_icon(layer: str, anchor_x: int) -> dict:
    inner = (f'<g transform="translate(12 12) scale(0.625)" fill="rgba(37,99,235,0.2)" stroke="#2563eb" '
             f'stroke-width="3">{_SHAPES[layer]}</g>')
    return {"url": _data_uri(_badge(inner, bg="rgba(255,255,255,0.95)")), "width": 64, "height": 64,
            "anchorX": anchor_x, "anchorY": 32}


def weather_kind(cond: dict | None) -> str | None:
    """One icon for a stop's conditions: rain > fog > wind > cloud > sun."""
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


def _temp_label(cond: dict | None) -> str:
    if not cond:
        return ""
    t = cond["forecasts"]["aggregate"]["feels_like_f"]
    return f"feels {t['min']}°" if t["min"] == t["max"] else f"feels {t['min']}–{t['max']}°"


def fit_view(rows: list[dict]) -> pdk.ViewState:
    """Center on the stops, zoomed so all of them (and their labels and icons) fit."""
    if not rows:
        return SF_VIEW
    lons = [r["position"][0] for r in rows]
    lats = [r["position"][1] for r in rows]
    span = max(max(lons) - min(lons), (max(lats) - min(lats)) * 1.3, 0.03)
    zoom = math.log2(360 * 420 / (256 * span * 2.2))  # ~420px of map, with room around the pins
    return pdk.ViewState(latitude=(max(lats) + min(lats)) / 2, longitude=(max(lons) + min(lons)) / 2,
                         zoom=max(10.8, min(zoom, 13.0)), pitch=0)


def stop_map(stops: list[dict], conditions: list[dict | None] | None = None,
             layers: list[dict | None] | None = None, height: int = 430) -> pdk.Deck:
    """stops: [{neighborhood, label}] in order. conditions / layers (per stop) are added once planned."""
    planned = conditions is not None
    rows = []
    for i, s in enumerate(stops):
        place = NEIGHBORHOODS.get(s["neighborhood"])
        if not place:
            continue
        cond = conditions[i] if planned and i < len(conditions) else None
        layer = (layers[i] or {}).get("layer") if layers and i < len(layers) and layers[i] else None
        color = LAYER_COLOR.get(layer, PENDING)
        kind = weather_kind(cond)
        rows.append({
            "name": s["neighborhood"], "when": s.get("label", ""), "n": str(i + 1),
            "position": [place["lon"], place["lat"]], "color": color,
            "temp": _temp_label(cond),
            "weather": kind or "",
            "wear": LAYERS.get(layer, "") if layer else "",
            "weather_icon": _weather_icon(kind, 74) if kind else None,  # sits left of the pin
            "layer_icon": _layer_icon(layer, -10) if layer else None,     # sits right of the pin
        })

    deck_layers = []
    if len(rows) >= 2:
        deck_layers.append(pdk.Layer(
            "PathLayer", [{"path": [r["position"] for r in rows]}], get_path="path",
            get_color=[255, 255, 255, 110], width_min_pixels=2, get_width=3, width_units="'pixels'",
        ))
    # The glow: two soft halos under a solid dot.
    for radius, alpha in ((1100, 40), (600, 80)):
        deck_layers.append(pdk.Layer(
            "ScatterplotLayer", rows, get_position="position", radius_units="'meters'", get_radius=radius,
            get_fill_color=f"[color[0], color[1], color[2], {alpha}]", pickable=False,
        ))
    deck_layers.append(pdk.Layer(
        "ScatterplotLayer", rows, get_position="position", radius_units="'pixels'", get_radius=11,
        get_fill_color="color", stroked=True, get_line_color=[255, 255, 255], line_width_min_pixels=2,
        pickable=True,
    ))
    deck_layers.append(pdk.Layer(
        "TextLayer", rows, get_position="position", get_text="n", get_size=13, get_color=[17, 24, 39],
        font_weight=700, font_family="'Inter, Helvetica Neue, Arial, sans-serif'", character_set="'auto'", get_text_anchor="'middle'", get_alignment_baseline="'center'",
    ))
    deck_layers.append(pdk.Layer(
        "TextLayer", rows, get_position="position", get_text="name", get_size=13,
        get_color=[255, 255, 255], font_weight=600, get_pixel_offset=[0, 24],
        outline_width=3, outline_color=[17, 24, 39], font_settings={"sdf": True}, font_family="'Inter, Helvetica Neue, Arial, sans-serif'", character_set="'auto'",
    ))
    if planned:
        deck_layers.append(pdk.Layer(
            "TextLayer", rows, get_position="position", get_text="temp", get_size=12,
            get_color=[226, 232, 240], get_pixel_offset=[0, 40],
            outline_width=3, outline_color=[17, 24, 39], font_settings={"sdf": True}, font_family="'Inter, Helvetica Neue, Arial, sans-serif'", character_set="'auto'",
        ))
        for key in ("weather_icon", "layer_icon"):
            with_icon = [r for r in rows if r[key]]
            if with_icon:
                deck_layers.append(pdk.Layer(
                    "IconLayer", with_icon, get_position="position", get_icon=key,
                    get_size=40, size_units="'pixels'", pickable=False,
                ))

    tooltip = {"html": "<b>{n}. {name}</b><br/>{when}<br/>{weather} {temp}<br/>{wear}",
               "style": {"backgroundColor": "#111827", "color": "white", "fontSize": "12px"}}
    return pdk.Deck(layers=deck_layers, initial_view_state=fit_view(rows), map_style="dark",
                    map_provider="carto", tooltip=tooltip, height=height)
