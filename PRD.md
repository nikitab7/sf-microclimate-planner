# SF Microclimate Outfit Planner — PRD

## Problem
San Francisco weather can vary by 15–20°F and go from fog to sun within a few miles.
Weather apps report one "San Francisco" forecast, so people dress wrong for where they're actually going.

## User
Someone in SF planning their day, often moving between neighborhoods
(e.g. work in FiDi, dinner in the Outer Sunset).

## Core flow (MVP)
1. User enters where they'll be and roughly when: "Mission 9–5, Outer Sunset 6–10pm".
2. App fetches the weather for each stop and time window: temperature, feels-like, wind, fog/cloud cover, rain chance.
3. Claude researches with Tavily and recommends **one outfit for the whole day**, with a short reason per item.
   > "Bring a windbreaker: Ocean Beach will be 54°F with 20mph wind by 7pm."

**The hook:** an outfit for a day that moves through several microclimates, not one forecast. The demo centers on this.

## How we use Tavily
Weather APIs give numbers; Tavily adds local context the model can explain.
- **Forecast discussion:** NWS Bay Area forecast discussion (marine layer, when fog clears).
  > "Forecasters expect fog to burn off the eastern neighborhoods by 11am but stay along the coast."
- **Local happenings:** events, closures, Karl the Fog chatter ("Bay to Breakers today, it's breezy in GGP").
- **Hazard context:** news on smoke, heat or storms (see Stretch 1).
- **The agent decides what to search:** Claude gets `tavily_search` / `tavily_extract` as tools (already wired up in the starter) and chooses what to look up from the weather data, instead of us hard-coding searches.

## Output
A generic clothing list (not the user's own wardrobe), grouped by item, each with a one-line reason tied to a specific stop and time.

## Stack
- Python + uv (this starter)
- Weather: [Open-Meteo](https://open-meteo.com/) (free, no key, by lat/lon)
- Research: Tavily
- Reasoning: Claude (`quickstart/claude.py` loop as the base)
- UI: Streamlit

## Work split
- **Data side:** neighborhood → lat/lon table, Open-Meteo fetching per stop/time window, Streamlit UI.
- **Agent side:** Claude + Tavily loop that turns conditions into an outfit with reasons.
- **Contract (agree early):** `get_conditions(neighborhood, start, end) -> dict`, consumed by the agent.

## Stretch goals
1. **Hazard banner.** Weather hazards that change what to wear or carry: heat advisory, wildfire smoke/poor AQI (bring an N95),
   atmospheric river/flood watch, high wind, king tides.
   - Alerts come from **official sources only**, shown as written: NWS `api.weather.gov/alerts/active?point={lat},{lon}` (free, no key)
     and the Open-Meteo Air Quality API. Tavily adds context; Claude turns it into what to carry. Claude never makes up an alert.
   - In-app banner, not push notifications (no accounts or background jobs).
2. **Demo mode.** A saved hazard day (e.g. a smoke day) so the banner can be shown even if demo-day weather is fine.

## Out of scope
User accounts, wardrobe catalog, push notifications, mobile app, earthquake/general disaster prep
(at most a footer link to [SF72.org](https://www.sf72.org/)).

## Open questions
- **Input:** free text parsed by Claude, or neighborhood dropdown/map? (Text shows off the AI; dropdowns are safer on demo day.)
- **Microclimate accuracy:** Open-Meteo's grid is ~1–2 km and may not fully capture fog. Add our own adjustments
  (e.g. "west of 19th Ave → more fog and wind")?
- **Demo script:** what do we show judges in 60 seconds? Work backwards from that.
- Hackathon length and judging criteria → how much stretch scope is realistic.
