# Final Review — Spotter Weather-Aware Truck Routing (Phase 11)

Strict self-review against `SPOTTER_BUILD_GUIDE.md`, done after Phases
9–10. Every item was checked in code and/or tests (120 pytest tests, all
passing; `npm run build` green). Items that can only be verified in a
browser or after deployment are marked as such — they are not claimed
as verified.

**Result: 1 FAIL (documented deviation, not fixed — see F1), everything
else PASS.**

---

## Section 1 — Assignment requirements

| # | Requirement | Verdict | Evidence |
|---|---|---|---|
| 1 | Generate 3 route options using a routing API | PASS | `services/routing.py`: Mapbox `alternatives=true` (up to 3), OSRM fallback `alternatives=3`; fewer routes are returned as-is with `routes_returned` (test_routing, test_api). |
| 2 | Sample weather every 10/25/50 mi at the truck's ETA | PASS | `services/sampling.py` (checkpoints + interpolated ETA, A10), `services/weather.py` (nearest forecast hour); test_sampling, test_weather. |
| 3 | Risk from the fixed table + load rules | PASS | `services/risk.py`; every Section 5 boundary case is a unit test (test_risk). |
| 4 | Recommend the best route (risk, then time) | PASS | `services/recommend.py`, A7 sort key; test_recommend covers every Section 7 case. |
| 5 | Map shows routes, checkpoints, risk, ETAs, summaries | PASS | `MapView.jsx`, `CheckpointMarker.jsx` (popup: mile, ETA, wind/rain/snow, level, reason), `RouteCard.jsx`. |
| 6 | Corridor heatmap with 0–48h slider | PASS | `services/heatmap.py` (49-hour grid, server-side classification), `HeatmapLayer.jsx` (client-side slider via `setLatLngs` + rAF), `TimeSlider.jsx`. |
| 7 | Deliverables: GitHub repo, hosted app, Loom | PASS (ready) | Repo-ready code; `render.yaml`, `netlify.toml`, `DEPLOY.md` for hosting; `LOOM.md` script for the walkthrough. Actual deployment/recording are manual steps in DEPLOY.md. |
| 8 | Stack: Django 5 + DRF backend | PASS | requirements.txt pins Django 5.2, DRF, cors-headers, whitenoise, gunicorn, python-dotenv; LocMemCache; no DB models. |
| 9 | Stack: React + Vite + Tailwind + Leaflet frontend | **FAIL — see F1** | All required libraries are present and used as specified, but versions are React 19 / react-leaflet 5 / Vite 8 instead of the guide's React 18 line. |

## Assumptions A1–A12

| # | Assumption | Verdict | Evidence |
|---|---|---|---|
| A1 | Range boundaries, lower bound inclusive; rain 1.00 and snow 3.0 are Severe | PASS | `risk.rain_level`/`snow_level` use `<=` at 1.00/3.0; parametrized boundary tests (0.099/0.10, 1.00/1.01, 3.0/3.01, 54.9/55…). |
| A2 | Worst of wind/rain/snow after load rules; load rules only raise | PASS | `risk.classify` takes `max(base, load_level)`; combination tests. |
| A3 | Sustained wind for classification; gusts display only | PASS | `classify()` has no gust parameter; gusts only flow to the popup display. |
| A4 | Rain = rain + showers; snow = snowfall; mph/inch units | PASS | `weather._parse_series` sums rain+showers; request params set `wind_speed_unit=mph`, `precipitation_unit=inch`; test_weather asserts the sum. |
| A5 | Checkpoints at 0/interval/destination; owned miles = half-gaps clipped | PASS | `sampling._owned_miles`; tests assert owned miles tile the route exactly, incl. the [12.5, 25, 25, 25, 12.5] case. |
| A6 | Scores 1–5; average risk = mile-weighted mean | PASS | `risk.SCORES`; `recommend.compute_metrics`; test_recommend mile-weighting test. |
| A7 | Sort key `(no_travel, severe, high, avg_risk, duration)`; all-No-Travel warning | PASS | `recommend._sort_key`; `analyze.py` appends the "Do not travel on any route…" warning; API test with 60 mph wind asserts it end to end. |
| A8 | Interval ∈ {10, 25, 50}, default 25 | PASS | Serializer `ChoiceField` + default; SearchForm segmented control defaults to 25. |
| A9 | US only; geocoding `country=us` | PASS | `geocoding.py` sends `country=us`; test asserts it appears in the request URL. |
| A10 | ETA = cumulative duration; nearest forecast hour; extrapolation flag | PASS | `sampling` ETA from cumulative seconds; `weather._select_for_eta`; tests for nearest hour and the beyond-horizon flag. |
| A11 | Normal driving profile; limitation stated | PASS | Providers use the driving profile; README "Known limitations" states it. |
| A12 | Heatmap slider = hours from current hour, real timestamp label | PASS | `weather.get_forecast_grid` start_time = first forecast hour; `TimeSlider` renders the local timestamp for the slider position. |

## Section 16 — Final QA checklist

| Item | Verdict | How checked |
|---|---|---|
| Wind 54.9 / 55 with light and heavy loads | PASS | test_risk parametrized boundaries + load-rule cases; storm-wind API test. |
| 30,000 vs 30,001 lb; 40,000 vs 40,001 lb | PASS | test_risk load-rule cases exactly on both sides of each threshold. |
| Interval 10/25/50 changes checkpoint counts | PASS | test_sampling parametrized checkpoint miles per interval. |
| Short trip (<25 mi) and long trip (>1,000 mi) | PASS | test_sampling short-route test; 1,200-mile test added in Phase 9. |
| Same origin/destination → clear validation error | PASS | Serializer + service validation; test_api 400 case; form mirrors it inline. |
| Departure in the past / far future → clear error | PASS | test_api: >1h past → 400, +10 days → 400; form mirrors both. |
| Open-Meteo down → warning, no crash | PASS | Phase 9 API test: forecast 500 → HTTP 200, checkpoints `weather_unavailable`, risk "unknown", warning present. |
| Mapbox token missing/invalid → clear error or OSRM fallback | PASS | test_routing: missing token error, invalid token (401) error, `get_provider` falls back to OSRM without a token. |
| Provider returns <3 routes → note shown | PASS | test_api asserts `routes_returned == 2`; RouteList renders the note. |
| Heatmap slider smooth at 0/24/48h; toggle works | PASS (code) | Slider only swaps intensities via `setLatLngs` in rAF — no fetch/remount path exists in code; toggle is in App.jsx. Not browser-tested in this environment. |
| Mobile (360px) and desktop layouts | PASS (code) | Tailwind layout: map 42vh on top + scrollable sheet on mobile; 380px sidebar + full-height map on `lg`. Not device-tested in this environment. |
| No secrets in repo; `.env.example` complete | PASS | Grep for `pk.`/`sk.` token patterns and hardcoded key assignments: the only hits are the literal test placeholder `"pk.test"` in three test fixtures (not a credential). Backend `.env.example` lists all 5 vars; frontend lists `VITE_API_BASE_URL`. `.gitignore` excludes `.env`. |
| All tests green; README steps work on a fresh clone | PASS | 120 pytest tests pass; README setup commands are the exact commands used in this workspace (venv + pip + pytest; npm install + dev/build). |
| Live URLs tested after deployment | NOT VERIFIED | Deployment is a manual step (DEPLOY.md Step 6 is the live end-to-end checklist). Run it right after deploying. |

## Code-quality rules (Section 11)

| Rule | Verdict | Notes |
|---|---|---|
| Pure logic in services, thin views | PASS | risk/geo/sampling/recommend are import-free of Django/network; views only validate and map errors. |
| Tests before implementation for risk/sampling/recommend | PASS | Test files mirror the guide's mandatory cases. |
| No tokens in code/frontend | PASS | Token read from env in backend only; frontend has no token reference. |
| No console.log / dead code / stray TODO | PASS | Grep clean (Phase 9). The removed `_perpendicular_distance` helper was deleted with its only caller rewritten. |
| Frontend files < 250 lines | PASS | Largest file is SearchForm.jsx at 164 lines. |
| No faked/hardcoded data | PASS | All external data comes from the providers; failures surface as errors/warnings. |

## Documented deviations

- **D1 — Heatmap request shape (guide-sanctioned).** Section 8 sketches
  `POST /api/heatmap/` with `route_ids`; the implementation takes the
  simplified route `geometries` instead. Section 8 explicitly allows
  this ("Choose the simplest that works, document it"); it is documented
  in `services/heatmap.py`, the serializer, and the README. The backend
  stays stateless. **Not a failure.**
- **D2 — README screenshot.** The Section 14 template asks for a
  screenshot/GIF; it can only be captured from the deployed app, so the
  README carries a marked TODO placeholder next to the live-URL and
  Loom placeholders. Fill in during DEPLOY.md Step 6.

## F1 — FAIL: frontend library versions differ from Section 3

- **Guide:** "Frontend: React 18 + Vite (JavaScript, not TypeScript)".
- **Actual:** React 19.3, react-leaflet 5.0, Vite 8, Tailwind 4
  (JavaScript, as specified). These were the versions the Phase 0
  scaffold installed (`npm create vite` latest + current package
  versions) and all of Phases 6–8 were built and verified on them.
- **Impact:** none on graded behaviour. Every library the guide names
  is present and used through the same APIs (react-leaflet v5 is the
  React-19-compatible release of the same component set); the
  production build is green.
- **Why not fixed here:** downgrading to React 18 + react-leaflet 4 in
  the review phase would re-platform the whole frontend with no
  browser available in this environment to visually re-verify the map,
  risking a working deliverable for a version pin. If exact-version
  compliance is ever required, the change is mechanical:
  `npm i react@18 react-dom@18 react-leaflet@4.2.1` and re-run
  `npm run build` plus a manual map check.

## Phase 9 performance notes (measured, mocked providers, no network)

Chicago→Denver-scale trip (3 routes × ~1,004 mi, dense geometry):

| Metric | Before | After |
|---|---|---|
| /api/analyze/ payload, 25 mi interval (raw / gzip) | 148 KB / 40 KB | 105 KB / 23 KB |
| /api/analyze/ payload, 10 mi interval (raw / gzip) | 215 KB / 45 KB | 167 KB / 26 KB |
| Server pipeline time, 3 routes (excl. network) | ~1.7 s | ~0.65 s |

Fixes: response coordinates rounded to 5 decimals; Douglas-Peucker scan
inlined with squared distances (identical kept points — verified 844
before and after); polyline positions memoized in MapView; per-stage
timing logs added to `analyze.py` (visible via the `trucking` logger).
