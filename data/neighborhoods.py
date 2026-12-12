"""SF neighborhoods: approximate center (lat, lon), whether it is on the foggy west side, and its NWS grid cell.

nws_grid comes from api.weather.gov/points/{lat},{lon} (looked up once on 2026-12-12). That lookup takes 5-60 s,
so it is stored here instead of called at runtime. A new neighborhood without one falls back to the lookup.
"""

NEIGHBORHOODS: dict[str, dict] = {
    "Bernal Heights":   {"lat": 37.7389, "lon": -122.4152, "coastal": False, "nws_grid": "MTR/85,104"},
    "Castro":           {"lat": 37.7609, "lon": -122.4350, "coastal": False, "nws_grid": "MTR/84,105"},
    "Chinatown":        {"lat": 37.7941, "lon": -122.4078, "coastal": False, "nws_grid": "MTR/85,106"},
    "Dogpatch":         {"lat": 37.7605, "lon": -122.3893, "coastal": False, "nws_grid": "MTR/86,104"},
    "Embarcadero":      {"lat": 37.7993, "lon": -122.3977, "coastal": False, "nws_grid": "MTR/86,106"},
    "FiDi":             {"lat": 37.7946, "lon": -122.3999, "coastal": False, "nws_grid": "MTR/86,106"},
    "Golden Gate Park": {"lat": 37.7694, "lon": -122.4862, "coastal": True, "nws_grid": "MTR/82,105"},
    "Haight":           {"lat": 37.7692, "lon": -122.4481, "coastal": False, "nws_grid": "MTR/84,105"},
    "Hayes Valley":     {"lat": 37.7759, "lon": -122.4245, "coastal": False, "nws_grid": "MTR/85,105"},
    "Marina":           {"lat": 37.8037, "lon": -122.4368, "coastal": False, "nws_grid": "MTR/84,107"},
    "Mission":          {"lat": 37.7599, "lon": -122.4148, "coastal": False, "nws_grid": "MTR/85,104"},
    "Noe Valley":       {"lat": 37.7502, "lon": -122.4337, "coastal": False, "nws_grid": "MTR/84,104"},
    "North Beach":      {"lat": 37.8061, "lon": -122.4103, "coastal": False, "nws_grid": "MTR/85,106"},
    "Ocean Beach":      {"lat": 37.7594, "lon": -122.5107, "coastal": True, "nws_grid": "MTR/81,105"},
    "Outer Richmond":   {"lat": 37.7778, "lon": -122.4950, "coastal": True, "nws_grid": "MTR/82,106"},
    "Outer Sunset":     {"lat": 37.7549, "lon": -122.5048, "coastal": True, "nws_grid": "MTR/82,105"},
    "Pacific Heights":  {"lat": 37.7925, "lon": -122.4382, "coastal": False, "nws_grid": "MTR/84,106"},
    "Potrero Hill":     {"lat": 37.7605, "lon": -122.4009, "coastal": False, "nws_grid": "MTR/85,104"},
    "Presidio":         {"lat": 37.7989, "lon": -122.4662, "coastal": True, "nws_grid": "MTR/83,107"},
    "Richmond":         {"lat": 37.7802, "lon": -122.4697, "coastal": True, "nws_grid": "MTR/83,106"},
    "SoMa":             {"lat": 37.7785, "lon": -122.4056, "coastal": False, "nws_grid": "MTR/85,105"},
    "Sunset":           {"lat": 37.7539, "lon": -122.4800, "coastal": True, "nws_grid": "MTR/82,105"},
    "Twin Peaks":       {"lat": 37.7544, "lon": -122.4477, "coastal": False, "nws_grid": "MTR/84,104"},
}
