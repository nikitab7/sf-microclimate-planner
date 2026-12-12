"""SF neighborhoods: name -> approximate center (lat, lon) and whether it is on the foggy west side."""

NEIGHBORHOODS: dict[str, dict] = {
    "Bernal Heights": {"lat": 37.7389, "lon": -122.4152, "coastal": False},
    "Castro":         {"lat": 37.7609, "lon": -122.4350, "coastal": False},
    "Dogpatch":       {"lat": 37.7605, "lon": -122.3893, "coastal": False},
    "FiDi":           {"lat": 37.7946, "lon": -122.3999, "coastal": False},
    "Haight":         {"lat": 37.7692, "lon": -122.4481, "coastal": False},
    "Marina":         {"lat": 37.8037, "lon": -122.4368, "coastal": False},
    "Mission":        {"lat": 37.7599, "lon": -122.4148, "coastal": False},
    "Noe Valley":     {"lat": 37.7502, "lon": -122.4337, "coastal": False},
    "North Beach":    {"lat": 37.8061, "lon": -122.4103, "coastal": False},
    "Outer Richmond": {"lat": 37.7778, "lon": -122.4950, "coastal": True},
    "Outer Sunset":   {"lat": 37.7549, "lon": -122.5048, "coastal": True},
    "Presidio":       {"lat": 37.7989, "lon": -122.4662, "coastal": True},
    "Richmond":       {"lat": 37.7802, "lon": -122.4697, "coastal": True},
    "SoMa":           {"lat": 37.7785, "lon": -122.4056, "coastal": False},
    "Sunset":         {"lat": 37.7539, "lon": -122.4800, "coastal": True},
}
