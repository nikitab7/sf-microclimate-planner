"""The options the app recommends (a layer and shoes), with simple SVG icons."""

import base64

LAYERS = {
    "tshirt": "T-shirt",
    "sweater": "Sweater",
    "light_jacket": "Light jacket",
    "heavy_jacket": "Heavy jacket",
}

SHOES = {
    "sandals": "Sandals",
    "sneakers": "Sneakers",
    "waterproof_boots": "Waterproof boots",
}

_SHAPES = {
    "tshirt": """
      <path d="M22 8 L10 14 L4 26 L14 30 L16 26 L16 58 L48 58 L48 26 L50 30 L60 26 L54 14 L42 8 Q32 16 22 8 Z"/>""",
    "sweater": """
      <path d="M22 8 L12 12 Q6 16 6 24 L4 52 L12 52 L16 28 L16 58 L48 58 L48 28 L52 52 L60 52 L58 24 Q58 16 52 12 L42 8 Q32 14 22 8 Z"/>
      <path d="M16 53 L48 53 M4.5 47 L12.5 47 M51.5 47 L59.5 47 M24 9.5 Q32 15 40 9.5" fill="none"/>""",
    "light_jacket": """
      <path d="M22 8 L12 12 Q6 16 6 24 L4 52 L12 52 L16 28 L16 58 L48 58 L48 28 L52 52 L60 52 L58 24 Q58 16 52 12 L42 8 L32 14 Z"/>
      <path d="M32 14 L32 58 M22 8 L27 18 L32 14 L37 18 L42 8 M21 44 L27 44 M37 44 L43 44" fill="none"/>""",
    "heavy_jacket": """
      <path d="M20 12 L10 15 Q3 19 3 27 L2 55 L13 55 L14 32 L14 61 L50 61 L50 32 L51 55 L62 55 L61 27 Q61 19 54 15 L44 12 Q44 2 32 2 Q20 2 20 12 Z"/>
      <path d="M32 13 L32 61 M14 25 L50 25 M14 37 L50 37 M14 49 L50 49 M3 37 L13.5 37 M51 37 L61.5 37 M2.5 47 L13 47 M51 47 L61.5 47 M24 13 Q32 8 40 13" fill="none"/>""",
    "sandals": """
      <path d="M32 4 Q46 4 46 20 Q46 31 42 40 Q40 50 42 55 Q41 62 32 62 Q23 62 22 55 Q24 50 22 40 Q18 31 18 20 Q18 4 32 4 Z"/>
      <path d="M32 13 L21 30 M32 13 L43 30" fill="none" stroke-width="3"/>""",
    "sneakers": """
      <path d="M5 46 L7 30 Q8 25 14 27 L25 31 L33 21 Q36 18 40 21 L51 32 Q61 37 61 46 Z"/>
      <path d="M3 46 L62 46 L62 51 Q62 54 59 54 L6 54 Q3 54 3 51 Z"/>
      <path d="M29 28 L35 32 M33 24 L39 28 M8 41 L60 41" fill="none"/>""",
    "waterproof_boots": """
      <path d="M12 52 L12 8 L32 8 L33 32 Q35 37 43 38 L55 40 Q61 42 61 48 L61 52 Z"/>
      <path d="M10 52 L63 52 L63 57 Q63 59 61 59 L12 59 Q10 59 10 57 Z"/>
      <path d="M12 14 L32 14 M18 20 L28 20 M18 26 L28 26 M18 32 L29 32 M54 52 L54 59 M44 52 L44 59 M34 52 L34 59" fill="none"/>""",
}

ACCENT = "#4F46E5"  # matches primaryColor in .streamlit/config.toml
MUTED = "#A0A6B4"
ACCENT_SOFT = "rgba(79,70,229,0.12)"
ACCENT_BG = "rgba(79,70,229,0.05)"


def svg(key: str, size: int = 56, active: bool = True) -> str:
    stroke = ACCENT if active else MUTED
    fill = ACCENT_SOFT if active else "none"
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="{size}" height="{size}" '
            f'fill="{fill}" stroke="{stroke}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round">'
            f'{_SHAPES[key]}</svg>')


def icon(key: str, size: int = 56, active: bool = True) -> str:
    """An <img> tag. st.html strips inline <svg>, so the SVG is embedded as a data URI."""
    data = base64.b64encode(svg(key, size, active).encode()).decode()
    return f'<img src="data:image/svg+xml;base64,{data}" width="{size}" height="{size}" alt="{label(key)}">'


def label(key: str) -> str:
    return LAYERS.get(key) or SHOES.get(key) or key


def scale_html(options: dict[str, str], chosen: str, left: str, right: str) -> str:
    """All options in a row, with the chosen one highlighted and a hint at each end."""
    cells = []
    for key, name in options.items():
        on = key == chosen
        style = (f"border:1.5px solid {ACCENT};background:{ACCENT_BG};" if on
                 else "border:2px solid transparent;opacity:0.55;")
        weight = "700" if on else "400"
        cells.append(f'<div style="flex:1;text-align:center;padding:10px 4px;border-radius:12px;{style}">'
                     f'{icon(key, 64, on)}<div style="font-weight:{weight};margin-top:4px;font-size:0.9rem">'
                     f'{name}</div></div>')
    return ('<div style="display:flex;gap:8px">' + "".join(cells) + "</div>"
            f'<div style="display:flex;justify-content:space-between;font-size:0.75rem;color:{MUTED};'
            f'margin-top:2px"><span>{left}</span><span>{right} →</span></div>')
