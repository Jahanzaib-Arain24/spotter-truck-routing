# Spotter — Weather-Aware Truck Routing

A React + Django web app that helps a truck driver choose the safest route
based on **weather, load weight and travel time**. Enter an origin, a
destination, a departure time and the load weight, and the app generates up
to 3 route options, samples the forecast weather at checkpoints along each
route at the moment the truck would actually get there, scores every
checkpoint with a fixed risk/load rule set, and recommends the safest route
on an interactive map — with a weather heatmap along the whole trip
corridor and a 0–48 hour forecast slider.

- **Live app:** https://spotter-truck-routing.netlify.app
- **API health check:** https://spotter-truck-routing-api-rzvb.onrender.com/api/health/
- **Walkthrough (Loom, 5–10 min):** <!-- TODO: paste the Loom link here after recording -->

## Screenshot

<!-- TODO after deployment: add a screenshot or GIF of the results view and the heatmap here, e.g. ![Results and heatmap](docs/screenshot.png) -->

## Features

Exactly the assignment list — nothing more, nothing less:

1. Generate **3 route options** using a routing API.
2. Sample weather every **10 / 25 / 50 miles** (user-selectable), using the
   truck's **estimated arrival time (ETA)** at each checkpoint.
3. Calculate weather risk with the risk table + load rules (below).
4. **Recommend the best route**, balancing weather risk and travel time.
5. Show all routes, checkpoints, risk levels, ETAs and route summaries
   **on a map**.
6. Show a **weather heatmap along the trip corridor** with a
   **0–48 hour forecast slider**.

## Architecture

```
Browser (React + Vite + Tailwind + Leaflet)
  │  POST /api/analyze/  ──► ranked routes, checkpoints, risk, explanation
  │  POST /api/heatmap/  ──► 49-hour corridor risk grid (one response)
  │  GET  /api/geocode/  ──► place search suggestions
  ▼
Django 5 + DRF (thin views in trucking/api, logic in trucking/services)
  ├── routing.py    Mapbox Directions (primary) / OSRM demo (fallback)
  ├── geocoding.py  Mapbox Geocoding, US only
  ├── sampling.py   checkpoints + ETA + owned miles (pure functions)
  ├── weather.py    Open-Meteo forecasts (batched, parallel, cached) + NWS fallback
  ├── risk.py       the risk engine (pure functions)
  ├── recommend.py  route metrics + ranking (pure functions)
  ├── heatmap.py    corridor points + per-hour risk grid
  └── analyze.py    orchestrates the pipeline, logs per-stage timings
```

The backend is stateless: no application data is stored in a database
(SQLite exists only because Django requires one configured). The heatmap
endpoint receives the simplified route geometries the frontend already got
from `/api/analyze/`, so no server-side analysis cache key is needed.

### Folder structure

```
spotter-truck-routing/
├── README.md                  # this file
├── DEPLOY.md                  # step-by-step deployment instructions
├── REVIEW.md                  # final self-review checklist (Phase 11)
├── LOOM.md                    # walkthrough script
├── render.yaml                # Render blueprint for the backend
├── netlify.toml               # Netlify build config for the frontend
├── SPOTTER_BUILD_GUIDE.md     # the requirements source of truth
├── backend/
│   ├── manage.py, requirements.txt, pytest.ini, .env.example
│   ├── config/                # settings.py, urls.py, wsgi.py
│   └── trucking/
│       ├── api/               # views.py, serializers.py, urls.py (thin)
│       ├── services/          # pure business logic (see diagram above)
│       ├── management/commands/check_routes.py   # manual route check
│       └── tests/             # pytest suite (120 tests)
└── frontend/
    ├── package.json, vite.config.js, .env.example
    └── src/
        ├── api/client.js      # fetch wrapper, base URL from env
        ├── components/        # SearchForm, PlaceAutocomplete, RouteList,
        │                      # RouteCard, MapView, CheckpointMarker,
        │                      # HeatmapLayer, TimeSlider, RiskBadge,
        │                      # Legend, ErrorBanner, Skeletons
        ├── hooks/             # useAnalyze.js, useHeatmap.js
        └── lib/               # riskColors.js, format.js
```

## How the risk engine works

Every checkpoint's weather is classified per condition with these fixed
thresholds (lower bounds inclusive — see A1 below):

| Condition | Low | Moderate | High | Severe | No Travel |
|---|---|---|---|---|---|
| Wind (mph) | <25 | 25–34 | 35–44 | 45–54 | ≥55 |
| Rain (in/hr) | <0.10 | 0.10–0.25 | 0.25–0.50 | 0.50–1.00 | >1.00 |
| Snow (in/hr) | <0.5 | 0.5–1.0 | 1.0–2.0 | 2.0–3.0 | >3.0 |

**Load rules** (applied on top, they can only raise a level, never lower it):

- Wind ≥55 mph → **No Travel** for any load
- Wind 45–54 mph AND load >30,000 lb → **No Travel**
- Wind 35–44 mph AND load >40,000 lb → **Severe**

The checkpoint's final level is the **worst** of its wind, rain and snow
levels after the load rules. Every classification comes with a
human-readable reason (e.g. *"Wind 50 mph with 35,000 lb load → No Travel
(45–54 mph and load >30,000 lb)"*), which the UI shows in checkpoint
popups.

### Decisions & assumptions (A1–A12)

| # | Topic | Decision |
|---|---|---|
| A1 | Range boundaries | Lower bound inclusive. Wind: Moderate [25,35), High [35,45), Severe [45,55), No Travel ≥55. Rain: Moderate [0.10,0.25), High [0.25,0.50), Severe [0.50,1.00] (1.00 is Severe), No Travel >1.00. Snow: Moderate [0.5,1.0), High [1.0,2.0), Severe [2.0,3.0] (3.0 is Severe), No Travel >3.0. |
| A2 | Combining conditions | Checkpoint risk = **worst** level among wind, rain, snow, AFTER applying load rules. Load rules can only raise a level, never lower it. |
| A3 | Wind measure | Sustained `wind_speed_10m` (mph) is used for classification. `wind_gusts_10m` is returned for display only; gusts are NOT used in classification. |
| A4 | Rain measure | `rain + showers` (in/hr). Snow = `snowfall` (inches of snow per hour). Open-Meteo is called with `precipitation_unit=inch`, `wind_speed_unit=mph`. |
| A5 | Segment ownership | Checkpoints are at mile 0, every `interval` miles, and the destination. Each checkpoint "owns" the stretch from half the gap before it to half the gap after it (clipped to [0, total]). Severe/High/No Travel miles are the sum of owned miles per level. |
| A6 | Numeric risk score | Low=1, Moderate=2, High=3, Severe=4, No Travel=5. Average risk = mile-weighted mean of checkpoint scores. |
| A7 | No Travel in ranking | A route containing any No Travel miles ranks below every route with none. Sort key (ascending): `(no_travel_miles, severe_miles, high_miles, avg_risk, duration_minutes)`. If ALL routes contain No Travel, they are still ranked, and the UI shows a clear "Do not travel on any route at this time" warning. |
| A8 | Interval | User selects 10, 25 or 50 miles (default 25). |
| A9 | Region | US trips only (mph / in/hr / lb). Geocoding restricted to `country=us`. |
| A10 | ETA | Cumulative duration along the route at the checkpoint's mile. Weather is taken from the forecast hour nearest to the ETA (UTC). If the ETA is beyond the forecast horizon, the last available hour is used and `forecast_extrapolated=true` is flagged. |
| A11 | Routing profile | The provider's normal driving profile is used (not truck-specific). This is a known limitation, see below. |
| A12 | Heatmap time base | Slider = hours from the current hour (0–48), labelled with the real local timestamp. |

## How recommendation ranking works

Each route gets mile-weighted metrics (A5, A6): `no_travel_miles`,
`severe_miles`, `high_miles`, `moderate_miles`, `avg_risk`, plus duration
and distance. Routes are ranked by the A7 sort key, ascending:

```
(no_travel_miles, severe_miles, high_miles, avg_risk, duration_minutes)
```

Safety always beats speed: a route only wins on travel time when every
safety key ahead of it ties. The sort is stable, so exact ties keep the
provider's original order.

**Example.** Route A "via I-80 W": 0 No Travel mi, **12 severe mi**, 30 high
mi, avg risk 1.62, 905 min. Route B "via I-76 W": 0 No Travel mi,
**0 severe mi**, 41 high mi, avg risk 1.55, 913 min. Sort keys are
A = (0, 12, 30, 1.62, 905) and B = (0, 0, 41, 1.55, 913). B ranks first:
its 0 severe miles beat A's 12, even though B has more high miles and is
8 minutes slower. The UI explanation says exactly that, and each route
card shows its delta against the fastest route.

## How ETA-based weather sampling works

1. The routing provider returns each route's geometry plus per-segment
   distance/duration annotations, normalized into cumulative miles and
   cumulative seconds arrays aligned to the polyline vertices (if a
   provider omits annotations, duration is distributed proportionally to
   distance).
2. Checkpoints are placed at mile 0, every `interval` miles, and the
   destination. Position and cumulative seconds are linearly interpolated
   along the polyline, so **ETA = departure + cumulative seconds at that
   mile** (A10).
3. All checkpoints of all routes are de-duplicated and sent to Open-Meteo
   in batched, parallel requests; for each checkpoint the forecast hour
   **nearest its ETA** is picked.
4. Each checkpoint is classified by the risk engine, and its level is
   charged to the stretch of road it owns (A5) for the route metrics.
5. If a checkpoint's forecast cannot be loaded, it is marked
   `weather_unavailable`, its risk is reported as **unknown** (never
   silently Low), it is excluded from the metrics, and the response
   carries a warning.

## APIs used, and why

| API | Used for | Why |
|---|---|---|
| **Mapbox Directions API v5** | Routes (primary) | Reliable alternatives (up to 3 routes), full geometry, and per-segment distance/duration annotations, which make the ETA sampling accurate. Token stays in the backend env var `MAPBOX_TOKEN` only. |
| **OSRM demo server** | Routes (fallback) | Same provider interface; used automatically when no Mapbox token is configured. Free, no key — but best-effort only, no uptime guarantee. |
| **Mapbox Geocoding API** | Place search | Autocomplete suggestions restricted to the US (A9), same token as Directions. |
| **Open-Meteo Forecast API** | Weather (primary) | Free, no API key, hourly wind/rain/snow directly in mph and inches per hour, and many coordinates per request — ideal for checkpoint batching and the 49-hour heatmap grid. |
| **US National Weather Service (api.weather.gov)** | Weather (fallback) | Free, no API key, no daily quota, US coverage. Serves any point Open-Meteo cannot, so a rate-limited primary never leaves the app without weather. |
| **OpenStreetMap tiles** | Basemap | Free Leaflet basemap with attribution. |

**Why a weather fallback?** The Open-Meteo free tier counts its daily
limit per IP address, and a hosted backend shares its egress IP with
many other tenants — in production the quota was observed exhausted by
other people's traffic (HTTP 429, "Daily API request limit exceeded")
while this app had made only a few hundred calls. Any checkpoint or
heatmap point Open-Meteo cannot serve is therefore fetched from the
National Weather Service instead (grid data converted to the same
mph / inches-per-hour series; an hour with snowfall counts as snow,
otherwise precipitation counts as rain). Open-Meteo stays the primary
source on every fresh request, so the app returns to it automatically
when its daily quota resets. Points outside US coverage that both
providers miss are still reported as `weather_unavailable`, never as
calm weather.

**Why not OpenRouteService for routes?** Its public API only allows
alternative routes for trips under ~100 km, which is useless for
long-haul trucking trips of 1,000+ miles.

## Performance decisions

- **Weather batching + parallelism:** checkpoints from all routes are
  de-duplicated and fetched in chunks of ≤50 locations, in parallel
  (ThreadPoolExecutor, 5 workers), with one retry per chunk.
- **Caching:** routes are cached for 10 minutes per (origin, destination);
  forecast series are cached for 30 minutes per rounded (lat, lng) —
  repeat analyses and overlapping routes are mostly cache hits.
- **Server-side heatmap grid:** the corridor's 49 hourly risk values per
  point are classified once on the server with the same risk engine and
  the user's load, and shipped in a single response.
- **100% client-side slider:** moving the 0–48h slider only swaps the
  intensity array via `setLatLngs()` inside `requestAnimationFrame` —
  no refetch, no remount. The heatmap also loads lazily, after the
  routes render, with its own loading state.
- **Geometry simplification:** full-resolution geometry stays server-side
  for sampling; responses carry a Douglas-Peucker simplification capped
  at ~1,500 points per route, with coordinates rounded to 5 decimals
  (~1 m). On a measured 3-route Chicago→Denver-size payload this cut the
  raw JSON by ~30% and the gzipped size by ~45%.
- **Fast simplification:** the Douglas-Peucker scan compares squared
  distances inline (identical kept points), which cut server-side
  analysis of three 1,000-mile routes from ~1.7 s to ~0.65 s (excluding
  provider network time).
- **Per-stage timing logs:** every analysis logs one INFO line
  (`routing / sampling / weather / classify+rank / total` in ms, plus
  route and checkpoint counts) so slow stages are visible in server logs.
- **Frontend rendering:** polyline positions are memoized per route,
  checkpoint markers are `React.memo`-ized and capped at 120 rendered
  markers, and in-flight requests are aborted when superseded.

## Local setup

### Backend

```bash
cd backend
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env            # then edit .env (see env vars below)
python manage.py runserver      # http://localhost:8000
curl http://localhost:8000/api/health/    # {"status": "ok"}
pytest                          # run the test suite
```

Backend env vars (in `backend/.env`, see `.env.example`):

| Variable | Meaning |
|---|---|
| `MAPBOX_TOKEN` | Mapbox access token (backend only). Leave empty to use the OSRM fallback for routing; note place search needs a token. |
| `DJANGO_SECRET_KEY` | Django secret key. Use a long random value in production. |
| `DEBUG` | `True` locally, `False` in production. |
| `ALLOWED_HOSTS` | Comma-separated allowed Host values. |
| `CORS_ALLOWED_ORIGINS` | Comma-separated frontend origins allowed to call the API. Env-driven; never hardcoded. |

### Frontend

```bash
cd frontend
npm install
cp .env.example .env            # VITE_API_BASE_URL=http://localhost:8000
npm run dev                     # http://localhost:5173
npm run build                   # production build into dist/
```

Frontend env vars (in `frontend/.env`, see `.env.example`):

| Variable | Meaning |
|---|---|
| `VITE_API_BASE_URL` | Base URL of the Django backend, no trailing slash. Baked into the build, so set it before `npm run build` / before deploying. |

## Testing summary

120 pytest tests, all external HTTP mocked with `responses` (no real API
calls in tests). Run with `pytest` in `backend/`.

| File | Covers |
|---|---|
| `test_risk.py` | Every Section 5 boundary case: wind/rain/snow thresholds (incl. 54.9 vs 55 mph, rain 1.00 = Severe), all load rules (30,000 vs 30,001 lb, 40,000 vs 40,001 lb), combinations, scores, reason strings. |
| `test_sampling.py` | Checkpoint miles for intervals 10/25/50, destination inclusion without duplicates, owned miles tiling the route (A5), ETA interpolation (A10), short routes, a 1,200-mile route. |
| `test_geo.py` | Haversine, cumulative miles, interpolation, Douglas-Peucker simplification and the 1,500-point cap. |
| `test_routing.py` | Mapbox/OSRM normalization, annotation fallback, fewer than 3 routes, NoRoute, timeout, invalid token, missing token, 10-minute caching, provider selection. |
| `test_geocoding.py` | US-only results, max 5, missing/invalid token errors. |
| `test_weather.py` | Nearest-hour selection by ETA, extrapolation flag, rain = rain + showers (A4), batching at 50, de-duplication, cache hits, failure → `weather_unavailable`. |
| `test_recommend.py` | Mile-weighted metrics, the A7 sort key (severe beats high, avg-risk and duration tie-breaks, No Travel last), stability of ties, explanation text. |
| `test_heatmap.py` | Corridor point cap (~150), lateral offsets, 49 values per point, intensity mapping, load effect, API validation. |
| `test_api.py` | Full `/api/analyze/` response shape with mocked providers; 400s for same origin/destination, load out of range, invalid interval, past and far-future departures; 502 on routing failure; weather-down → 200 with unknown risk + warning; all-routes-No-Travel → do-not-travel warning; geocode endpoint. |
| `test_health.py` | `GET /api/health/` returns `{"status": "ok"}`. |

## Known limitations

- **Driving profile, not truck-specific (A11):** routes come from the
  provider's normal car profile — no height/weight restrictions, no
  truck-legal or hazmat routing.
- **The provider may return fewer than 3 routes** for some trips; the app
  shows however many came back, with a note.
- **Forecast resolution:** Open-Meteo hourly values are model-grid values
  (roughly ~10 km resolution), not point measurements; conditions can
  differ locally, especially wind in mountain passes.
- **Forecast horizon:** departures must be within the 7-day forecast
  horizon (and not more than ~1 hour in the past).
- **Free-tier limits:** the OSRM demo server is best-effort; the Render
  free instance sleeps when idle (wake it via `/api/health/` before
  sharing the link); Mapbox free tier has monthly request quotas.
- **US trips only** (A9), imperial units only.
- **Place search needs a Mapbox token:** without `MAPBOX_TOKEN`, routing
  falls back to OSRM but the origin/destination autocomplete cannot run.

**Future improvements:** truck-specific routing (height/weight/hazmat
restrictions), generating a third route candidate via an offset via-point
when the provider returns only two, suggesting a better departure time
when all routes are dangerous, and severe-weather alerts along the chosen
route.

## AI-assisted development note

This project was built with AI assistance (Claude), phase by phase from
`SPOTTER_BUILD_GUIDE.md` — the single source of truth for requirements,
thresholds and assumptions. The core logic (risk engine, sampling,
recommendation) was written test-first, and the full test suite passes.
All code was reviewed and is understood by the author, who can explain
every module; see `LOOM.md` for the walkthrough script and `REVIEW.md`
for the final requirement-by-requirement self-review.
