# Implementation plan: data + UI (Person A)

Builds `get_conditions()`, the local-reports monitor and the Streamlit UI from the [PRD](PRD.md). The agent side (`plan_outfit()`) is
Person B's; until it lands, the UI uses `fixtures/mocks.py`.

## Layout
```
data/
  neighborhoods.py   # name -> (lat, lon, coastal?)
  open_meteo.py      # several models, one request per stop
  nws.py             # NWS hourly forecast via /points
  stations.py        # weather-station reports (spike first, may be dropped)
  aggregate.py       # per-source window summary + range + agreement
  conditions.py      # get_conditions(): the contract
ui/
  app.py             # Streamlit
tests/
  test_aggregate.py
```
Add dependencies: `uv add streamlit httpx pytest`.

## Checked against the live APIs (2026-12-12)
- **Open-Meteo:** `models=gfs_seamless,ecmwf_ifs025,ncep_hrrr_conus` works in one request; each hourly field comes back
  suffixed with the model, e.g. `temperature_2m_ncep_hrrr_conus`. Use `temperature_unit=fahrenheit`,
  `wind_speed_unit=mph`, `timezone=America/Los_Angeles`.
  Useful fields: `temperature_2m`, `apparent_temperature`, `wind_speed_10m`, `cloud_cover`, `cloud_cover_low`,
  `precipitation_probability`, `visibility`. **ECMWF returns no `visibility`** (all null), so handle missing values.
- **NWS:** `api.weather.gov/points/{lat},{lon}` → `forecastHourly` URL (e.g. `gridpoints/MTR/82,105/forecast/hourly`).
  Needs a `User-Agent` header. Hourly periods give `temperature`, `windSpeed` as a **string** ("7 mph"),
  `shortForecast` (look for "Fog"), `probabilityOfPrecipitation.value`. No cloud cover or feels-like there; they are in
  the `forecastGridData` URL (`skyCover`, `apparentTemperature`) if needed. Cache the `/points` lookup per neighborhood.

## Steps

### 1. UI on mocks (first, so there is always something to demo)
- Input: stops as rows of neighborhood dropdown + start/end time (dropdowns are the safe default; free text is B's).
- On submit: call `get_conditions` for each stop, then `plan_outfit` (with a spinner).
- A card per stop: forecast range, an agreement badge, and **"Reported by locals"** in a visibly separate block.
- Outfit list: item, reason, stop/time; sources at the bottom, split into forecast vs local report.
- Imports in one place, so switching from mocks to the real functions is one line:
  `from fixtures.mocks import get_conditions, plan_outfit`.

### 2. Neighborhoods
~15 neighborhoods with lat/lon (Mission, FiDi, SoMa, Marina, Richmond, Outer Richmond, Sunset, Outer Sunset,
Haight, Noe Valley, Castro, Presidio, Dogpatch, Bernal Heights, North Beach). Names must match the fixtures exactly.
A `coastal` flag (west of ~19th Ave) is useful for the "more fog and wind" adjustment if we need it.

### 3. Forecast fetchers
- `open_meteo.fetch(lat, lon, date) -> {source: hourly rows}` for the three models.
- `nws.fetch(lat, lon) -> {"nws": hourly rows}`, mapping the fields into the same row shape.
- Each returns `{}` for a source that fails, so one bad source never breaks the page.

### 4. Aggregation (`aggregate.py`, unit-tested)
- **Per source, for the time window, take the worst case for clothing:** min temp, min feels-like, max wind, max cloud
  cover, max rain chance; `fog` = visibility < 1 km, or low cloud ≥ 80%, or "Fog" in the NWS text.
  (The mocks show one number per source; confirm with B that it means this worst case.)
- **Range** across sources for each field.
- **Agreement:** high if temp spread ≤ 3°F and sources agree on fog; medium if ≤ 6°F; otherwise low.
- **Summary:** a one-line template ("Cold and windy; forecasts disagree on fog."), no LLM needed.

### 5. `get_conditions()`
Wire 2–4 together into the fixture shape and check it against `fixtures/conditions_sunset_fog.json` (same keys and types).
Cache results in Streamlit with `st.cache_data(ttl=900)`.

### 6. Weather stations (time-boxed spike, ~1 hour on day 1)
Find a network we can read without owning a station (Weather Underground's API is for station owners; check
options like Synoptic/MesoWest or CWOP). If nothing works in the time box, return `local_reports: []` from our side
and rely on B's Tavily reports.

### 6b. Tavily monitor for local reports
- `data/monitor.py`: one Tavily search per neighborhood (or per area), `max_age_hours` set to the refresh interval,
  `time_range="day"`. Save results to `data/store/local_reports.json` (or SQLite) with the time first seen.
  A URL not in the previous snapshot is a new report.
- Refresh on page load when the store is older than 30 min; `uv run python -m data.monitor --loop` keeps it warm for the demo.
- Shared by all visitors, so no accounts. Count searches per day before picking the interval.
- `get_conditions()` reads the store for each stop's neighborhood into `local_reports` (source `social`).
- Optional: an extract monitor on the NWS forecast discussion page (hash changes = forecasters updated).

### 7. Switch to the real functions
Swap the import, run the demo day end to end with B's agent, and fix whatever differs from the fixtures.

### 8. Stretch
- **Hazard banner:** NWS `alerts/active?point={lat},{lon}` + Open-Meteo Air Quality API, shown as written.
- **Demo mode:** a UI toggle that uses `fixtures/mocks.py` with a saved hazard-day scenario (the `scenario` argument
  already supports this; add e.g. `conditions_smoke_day.json`).

## To agree with Person B
1. **Who produces social-post local reports?** Proposal: A's monitor (step 6b) does, in `get_conditions().local_reports`,
   as the fixture already shows. B's agent searches at question time for context the monitor misses.
   **The `plan_outfit` contract changed:** it now returns `layer`, `reason`, `shoes`, `shoes_reason`, per-stop
   `stops` and `sources` (see the PRD and `fixtures/outfit_sunset_fog.json`).
2. **Per-source numbers = worst case over the window** (step 4).
3. **Date:** stops are for today only, or should the input include a date?
