# SF Microclimate Outfit Planner

San Francisco can be 65°F and sunny in the Mission while Ocean Beach is 50°F in fog. Tell the app where you'll be today and when, and it tells you **one layer to bring and which shoes to wear** for the whole day.

It combines three forecast models and the National Weather Service with **what locals are reporting right now**. Claude finds those reports with Tavily. Later in the day, **Re-check** searches again and flags only the news that changes your outfit, such as fog rolling in early.

![Pick your stops; the map shows where you'll be and, once planned, the weather and what to wear there](docs/planner.jpg)

![The outfit: one layer and one pair of shoes for the whole day, with the reason and a Re-check button](docs/outfit.jpg)

## Run it in 2 minutes (no API keys needed)

You need [uv](https://docs.astral.sh/uv/getting-started/installation/) (it installs the right Python for you).

```bash
git clone https://github.com/nikitab7/sf-microclimate-planner
cd sf-microclimate-planner
uv sync
uv run streamlit run ui/app.py --server.headless true
```

Then open **http://localhost:8501/?demo=1** and click **Plan my outfit**.

`?demo=1` turns on **Demo** (the switch in the top right). It replays a saved foggy day (Mission 9am–5pm, then Outer Sunset 6–10pm), so it works without keys and gives the same result every time.

## Run it live (needs two keys)

1. Get the keys:
   - **Claude:** [console.anthropic.com](https://console.anthropic.com/) → `ANTHROPIC_API_KEY`
   - **Tavily:** [app.tavily.com](https://app.tavily.com/) (free tier is enough) → `TAVILY_API_KEY`
2. Put them in `.env`:
   ```bash
   cp .env.example .env    # then paste both keys into .env
   ```
3. Start the app as above, open **http://localhost:8501** (Demo off), pick your stops and click **Plan my outfit**.

A live plan takes about 10–20 seconds. The forecasts appear within a second, and the box under the button lists each web search Claude makes. Forecasts need no key, so they still show if a key is missing; the outfit then says which key to add.

## What happens when you click Plan

1. **Forecasts** (`data/`): for each stop and time window, we fetch the GFS, ECMWF and HRRR models from [Open-Meteo](https://open-meteo.com/) and the hourly [NWS](https://www.weather.gov/documentation/services-web-api) forecast, all free and keyless. We combine them into the worst case per stop (coldest feels-like, strongest wind, highest rain chance), detect fog, and rate how much the sources agree.
2. **Agent** (`agent/planner.py`): Claude (`claude-sonnet-5-5`) gets the forecasts and uses **Tavily search** to find fresh local reports (Reddit, Karl the Fog, local news) and **Tavily extract** to read promising pages. It returns one layer (T-shirt → heavy jacket), shoes (sandals → waterproof boots), a reason for each stop, and its sources.
3. **Re-check** (`agent/monitor.py`): when you plan, the app saves what Tavily found. **Re-check** searches again, keeps only results that are new, and asks Claude whether any of them change your outfit. In Demo mode it replays saved "later" results but still makes **one Claude call**, so it needs `ANTHROPIC_API_KEY`.

## Project layout

| Path | What's inside |
|---|---|
| `ui/app.py` | The Streamlit app (start here) |
| `ui/backend.py` | The one place the UI gets data from: live sources, or the saved fog day in Demo mode |
| `ui/map.py`, `ui/layers.py` | The stop map, and the clothing icons |
| `data/` | Forecast fetching (Open-Meteo, NWS), the 23 neighborhoods, and the combining logic |
| `agent/` | The Claude + Tavily planner and the Re-check monitor |
| `fixtures/` | The saved fog day used by Demo mode |
| `PRD.md` | Product spec: the problem, sources, and data contracts |

## Other things to try

```bash
uv run pytest                                                # unit tests for the forecast combining
PYTHONPATH=. uv run python -m data.conditions "Outer Sunset" 18:00 22:00   # live forecast JSON for one stop
```

## Troubleshooting

- **Streamlit asks for an email:** keep `--server.headless true` in the start command (or just press Enter).
- **Port 8501 is in use:** add `--server.port 8502` and open that port instead.
- **The map is blank for a few seconds:** the street map loads from CARTO on first open; the stops and labels are drawn on top once it arrives.
- **"…API_KEY not set":** add the key to `.env` and restart Streamlit, or use Demo mode.

Built at Tavily Build Day on the [Tavily agent starter](https://github.com/lakshyaag-tavily/tavily-hackathon-starter) (its examples are still in `quickstart/` and `langchain-deepagents/`). MIT license.
