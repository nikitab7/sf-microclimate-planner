# SF Microclimate Outfit Planner — PRD

## Problem
San Francisco weather can vary by 15–20°F and go from fog to sun within a few miles.
Weather apps report one "San Francisco" forecast, so people dress wrong for where they're actually going.

## User
Someone in SF planning their day, often moving between neighborhoods
(e.g. work in FiDi, dinner in the Outer Sunset).

## Core flow (MVP)
1. User enters where they'll be and roughly when: "Mission 9–5, Outer Sunset 6–10pm".
2. App gathers the weather for each stop and time window (temperature, feels-like, wind, fog/cloud cover, rain chance)
   from two kinds of source:
   - **Aggregated forecasts:** several forecast models for the same spot, combined into one range.
     Where they disagree (e.g. when the fog clears), that uncertainty is itself a reason to bring a layer.
   - **Reported by locals:** what people nearby are observing right now or today (weather stations, social posts).
3. Claude researches with Tavily and recommends **one layer and one pair of shoes for the whole day**
   (layer: sweater, light jacket or heavy jacket, T-shirt only on hot days; shoes: sneakers, waterproof boots, or sandals
   when hot and dry), each with a short reason.
   > "Bring a windbreaker: Ocean Beach will be 54°F with 20mph wind by 7pm."
   > "Forecasts say the fog clears by noon, but locals report it's still socked in at Ocean Beach: bring the fleece."

**The hook:** an outfit for a day that moves through several microclimates, built from several forecasts plus what
locals are seeing, not one forecast. The demo centers on this.

## Weather sources
| Kind | Source | Notes |
|---|---|---|
| Forecast | Open-Meteo, several models (e.g. GFS, ECMWF, HRRR via the `models=` parameter) | Free, no key, by lat/lon |
| Forecast | NWS gridpoint forecast (`api.weather.gov/points/{lat},{lon}`) | Free, no key, ~2.5 km grid |
| Reported by locals | Personal weather stations (e.g. Weather Underground PWS, Ambient Weather) | Denser than forecast grids; **check API access first** |
| Reported by locals | Social posts and local chatter via Tavily (r/sanfrancisco, Karl the Fog, local news) | Freshness of indexing to be tested |

- **Aggregation:** for each stop/time, show the range across forecasts (e.g. 54–61°F) and how much they agree.
- **Labelling:** the UI and Claude keep forecasts and local reports visibly separate ("forecast" vs "reported by locals"),
  and local reports never override official alerts.
- **Conflict rule:** recent local reports outweigh forecasts for *right now*; forecasts lead for later in the day.

## How we use Tavily
Weather APIs give numbers; Tavily adds local context the model can explain.
- **Forecast discussion:** NWS Bay Area forecast discussion (marine layer, when fog clears).
  > "Forecasters expect fog to burn off the eastern neighborhoods by 11am but stay along the coast."
- **Reported by locals:** recent posts and local news about current conditions in a neighborhood
  ("still foggy at Ocean Beach", "sunny in the Mission"), labelled as local reports, not forecasts.
- **Local happenings:** events, closures, Karl the Fog chatter ("Bay to Breakers today, it's breezy in GGP").
- **Hazard context:** news on smoke, heat or storms (see Stretch 1).
- **Monitor (local reports kept fresh):** a shared Tavily search per neighborhood (or per area, e.g. west/east side),
  rerun every ~30 min with `max_age_hours` matching, saving new results to a shared store. New URLs are new local reports,
  shown in-app as "new report 12 min ago". It watches *SF*, not users, so it needs **no accounts**: every visitor reads the
  same store. Refresh on page load when the store is older than 30 min; during the demo, a loop script
  (`uv run python monitor.py`) keeps it warm so judges never wait. An extract monitor on the NWS forecast discussion page
  flags when forecasters update fog timing. Watch Tavily usage: grouping neighborhoods keeps searches per day low.
- **List (optional, setup time):** build a de-duplicated table of local sources per neighborhood (subreddits, fog accounts,
  neighborhood news sites) to point the monitor searches at.
- **The agent decides what to search:** Claude gets `tavily_search` / `tavily_extract` as tools (already wired up in the starter) and chooses what to look up from the weather data, instead of us hard-coding searches.

## Output
One layer for the day, picked from four levels: **T-shirt, sweater, light jacket, heavy jacket**. It is the warmest
layer any stop needs, with a short reason tied to a specific stop and time. Each stop also shows the layer it alone would need.
Shoes are picked for the whole day from **sandals, sneakers, waterproof boots** (boots if rain is likely at any stop;
sandals only if every stop is hot and dry).
Shown visually as two rows of icons (layers, shoes) with the picks highlighted. No pants or accessories: in SF the
question is which layer to bring.

## Stack
- Python + uv (this starter)
- Weather: [Open-Meteo](https://open-meteo.com/) (multiple models) + NWS forecasts, plus local reports (see Weather sources)
- Research: Tavily
- Reasoning: Claude (`quickstart/claude.py` loop as the base)
- UI: Streamlit

## Work split
Two people work in parallel against shared fixtures, so neither waits on the other.

### Step 0: together (~30 min)
1. **Agree on two contracts:**
   - `get_conditions(neighborhood, start, end) -> dict`: returns `forecasts` (per source, plus the aggregated range and
     agreement) and `local_reports` (each with source, time and text/values), kept as separate keys. Built by A, used by B.
   - `plan_outfit(stops) -> dict`: returns `layer` (one of `tshirt`, `sweater`, `light_jacket`, `heavy_jacket`), `reason`,
     `shoes` (one of `sandals`, `sneakers`, `waterproof_boots`), `shoes_reason`,
     `stops` (a list of `{stop, time, layer, reason}`, in the same order as the input) and `sources`. Built by B, used by A's UI.
2. **Write one hand-made fixture for each**, e.g. `fixtures/conditions_sunset_fog.json` and `fixtures/outfit_sunset_fog.json`,
   using the demo day (Mission 9–5, Outer Sunset 6–10pm, fog).
3. **Agree on neighborhood names**, so both sides use the same strings (e.g. `"Outer Sunset"`).

### Person A: data + UI (`data/`, `ui/`)
- Neighborhood → lat/lon table.
- Open-Meteo (several models) + NWS forecasts per stop/time window.
- Aggregation: range across forecasts and how much they agree.
- Weather-station reports (check API access on day 1; drop if unavailable).
- Tavily monitor for local reports (refresh on page load + demo loop script), feeding `get_conditions().local_reports`.
- Streamlit UI: input, a card per stop with "forecast" vs "reported by locals", and the outfit list. Built against
  `fixtures/outfit_*.json` until the agent is ready.
- Stretch: hazard banner (NWS alerts, air quality) and demo mode.

### Person B: agent + Tavily (`agent/`)
- Claude loop based on `quickstart/claude.py`, fed from `fixtures/conditions_*.json`.
- Tavily searches for context at question time (NWS forecast discussion, local events, anything the monitor missed);
  Claude decides what to search.
- Prompt: the conflict rule (local reports win for now, forecasts for later), labelling, and a stop-specific reason per item.
- Parsing free-text input into stops (if we choose text over dropdowns).
- Test how fresh Tavily's results are: does it find posts from the last few hours?
- Stretch: turning hazard alerts into what to carry.

### Integration
- **Midpoint:** swap fixtures for the real functions (a one-line change on each side) and run the fog day end to end.
- **End:** demo script and recording a saved demo day together.
- Each person owns their own folders; only `fixtures/` and the contracts are shared, and they change together.

## Stretch goals
1. **Hazard banner.** Weather hazards that change what to wear or carry: heat advisory, wildfire smoke/poor AQI (bring an N95),
   atmospheric river/flood watch, high wind, king tides.
   - Alerts come from **official sources only**, shown as written: NWS `api.weather.gov/alerts/active?point={lat},{lon}` (free, no key)
     and the Open-Meteo Air Quality API. Tavily adds context; Claude turns it into what to carry. Claude never makes up an alert.
   - In-app banner, not push notifications (no accounts). Refreshed with the monitor, not a separate job.
2. **Demo mode.** A saved hazard day (e.g. a smoke day) so the banner can be shown even if demo-day weather is fine.

## Out of scope
User accounts, wardrobe catalog, push notifications, mobile app, earthquake/general disaster prep
(at most a footer link to [SF72.org](https://www.sf72.org/)).

## Open questions
- **Input:** free text parsed by Claude, or neighborhood dropdown/map? (Text shows off the AI; dropdowns are safer on demo day.)
- **Microclimate accuracy:** partly addressed by aggregating forecasts and local reports. Still needed: our own
  adjustments (e.g. "west of 19th Ave → more fog and wind") if stations are unavailable?
- **Weather station access:** which PWS network can we read without owning a station? Decide on day 1; fall back to Tavily-only local reports.
- **Clothing feedback loop:** let users report "too cold / just right / too warm" per neighborhood (anonymous, seeded for the demo)? Not yet decided.
- **Demo script:** what do we show judges in 60 seconds? Work backwards from that.
- Hackathon length and judging criteria → how much stretch scope is realistic.
