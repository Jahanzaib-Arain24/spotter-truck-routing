# Loom Walkthrough Script — Spotter Weather-Aware Truck Routing

**Length:** 5–10 minutes (this script is ~10 minutes at a calm pace).
**How to use it:** read it once out loud before recording, then keep it
next to you while you record. Lines in *italics in [brackets]* are things
to DO on screen, not to say. Weather changes every day, so where the
script says **[say the number on your screen]**, read the real number
from your demo — everything else you can say word for word.

## Before you press record

1. Wake the backend: open `https://<your-render-service>.onrender.com/api/health/`
   and wait for `{"status": "ok"}` (free instances sleep; this can take
   a minute). Then open the live site and run the demo trip once, so
   everything is fast on camera.
2. Open these tabs in order: **(1)** the live app, **(2)** the code
   editor with `backend/trucking/services/risk.py` and its test file,
   **(3)** `sampling.py`, `weather.py`, `recommend.py` ready to switch to.
3. Set the demo trip in the app: Origin **Chicago, IL**, Destination
   **Denver, CO**, load **42,000 lb**, checkpoints every **25 miles**,
   departure **tomorrow morning**. Do not submit yet — you will submit
   on camera in Part 1.
4. Browser zoom at 100%, close anything private, silence notifications.

---

## Part 1 — The problem and the demo (0:00–1:30)

*[Show the live app, empty state visible.]*

> "Hi, I'm Muhammad Jahanzaib, and this is my full-stack assessment
> project: a weather-aware truck routing app, built with React and
> Django.
>
> The problem it solves is simple. A truck driver planning a long trip
> today can see three things separately: the route, the weather, and
> their load. But nobody combines them. A route that is fine for an
> empty truck can be dangerous for a heavy load in high wind. So this
> app takes the origin, the destination, the departure time and the
> load weight, and it recommends the safest route — not just the
> fastest one.
>
> Let me show you a real trip. Chicago to Denver, about a thousand
> miles, with a forty-two thousand pound load, leaving tomorrow
> morning. I will ask for weather checkpoints every twenty-five miles."

*[Click "Find safest route". Wait for the results.]*

> "The app is now fetching up to three route options, and for every
> checkpoint on every route it is checking the forecast weather for
> the exact time the truck would arrive there. That part is important:
> it is not today's weather everywhere — it is the weather at each
> place, at the truck's estimated arrival time."

## Part 2 — The three routes and the recommendation (1:30–3:00)

*[Results are on screen. Point at the route cards, then at the map.]*

> "Here are the routes the provider returned. **[If you see the note
> that the provider returned 2 routes, say: 'For this trip the provider
> returned two routes — the app shows however many it gets, with this
> note.']** Each card shows the distance, the driving time, the arrival
> time, and the miles by risk level: how many miles are Severe, how
> many are High.
>
> This route is marked Recommended. The ranking is safety first, always
> in this order: fewest No Travel miles, then fewest Severe miles, then
> fewest High miles, then the lowest average risk, and only then the
> shortest travel time.
>
> So here, the recommended route has **[say the number]** severe miles,
> compared to **[say the number]** on the other route, and it is only
> **[say the number]** minutes longer than the fastest route. The card
> also shows that difference directly, here, against the fastest route.
> The explanation at the top says the same thing in one sentence.
>
> On the map, the recommended route is drawn thicker. If I click
> another card, that route is highlighted and the others dim, so I can
> compare them visually."

*[Click a different route card, then click back to the recommended one.]*

## Part 3 — Checkpoints: weather at the arrival time (3:00–4:00)

*[Click one checkpoint marker, ideally a yellow/orange/red one.]*

> "These markers are the checkpoints, one every twenty-five miles for
> this search. The colour is the risk level, and each marker also has a
> letter — L, M, H, S, N — so the risk is never shown by colour alone.
>
> If I click one, I can see exactly what the driver would face: the
> mile, the estimated arrival time at that point, the wind, the gusts,
> the rain and the snow. And most importantly, this reason line. The
> backend explains every classification in plain English — for example,
> 'Wind 50 miles per hour with a 35,000 pound load means No Travel,
> because the rule says 45 to 54 miles per hour with a load over
> 30,000 pounds is No Travel.' Nothing is a black box: every colour on
> this map can be explained."

*[Close the popup. If any checkpoint is grey, point at it and say:]*

> "A grey marker means the weather for that checkpoint could not be
> loaded. The app marks it Unknown and warns me — it never silently
> treats missing weather as safe weather."

## Part 4 — The heatmap and the time slider (4:00–5:00)

*[Scroll to the heatmap panel under the map. Make sure it is On.]*

> "This is the weather heatmap along the whole trip corridor. The
> backend builds sample points along the routes and slightly to both
> sides, classifies the risk for every point for the next forty-nine
> hours, and sends all of it in one response.
>
> Now I can drag this slider from zero to forty-eight hours…"

*[Drag the slider slowly from 0 to 24 to 48 and back.]*

> "…and notice: there is no loading, no flicker. The slider is one
> hundred percent client-side — moving it only swaps the intensities on
> the map. The label always shows the real date and time for the hour I
> am looking at, and this legend explains the colours. I can also turn
> the heatmap off and on here, without losing my routes."

## Part 5 — Code tour: the risk engine and its tests (5:00–7:00)

*[Switch to the editor, risk.py open.]*

> "Now a quick look at the code. The most important file is
> risk.py, in the backend services. It is a pure function module — no
> Django, no network — so it is very easy to test.
>
> The rules are exactly the assessment table. Wind under 25 is Low, up
> to 35 Moderate, up to 45 High, up to 55 Severe, and 55 or more is No
> Travel. Rain and snow have their own bands, and the boundary
> decisions are documented: for example, rain at exactly 1.00 inches
> per hour is Severe — No Travel starts strictly above it.
>
> The checkpoint's level is the worst of wind, rain and snow, and then
> the load rules are applied on top. Load rules can only raise the
> level, never lower it. Fifty miles per hour of wind is Severe for a
> light load, but with more than thirty thousand pounds it becomes No
> Travel."

*[Switch to test_risk.py.]*

> "And these rules are tested first, before anything else. The test
> file checks every boundary: 54.9 versus 55 miles per hour, 30,000
> versus 30,001 pounds, 40,000 versus 40,001 pounds, rain at exactly
> 1.00, snow at exactly 3.0. The whole backend has **[say: one hundred
> and twenty]** tests, and they all pass — and no test ever calls a
> real API; every external call is mocked."

## Part 6 — Code tour: sampling, weather, recommendation (7:00–9:00)

*[Switch to sampling.py.]*

> "Sampling is how the checkpoints are made. The routing provider —
> Mapbox, with OSRM as a fallback — returns the route geometry with
> the distance and duration of every segment. From that, sampling.py
> places checkpoints at mile zero, every interval, and the destination,
> interpolates the position, and computes the ETA: departure time plus
> the driving seconds up to that mile. Each checkpoint also 'owns' the
> road halfway to its neighbours, which is how we count severe miles
> and high miles fairly."

*[Switch to weather.py.]*

> "The weather service then takes all checkpoints from all routes,
> removes duplicates, and asks Open-Meteo in batches of fifty
> locations, in parallel, with caching — routes are cached for ten
> minutes, forecasts for thirty. For every checkpoint it picks the
> forecast hour nearest the ETA. If the ETA is beyond the forecast,
> it uses the last hour and flags it."

*[Switch to recommend.py.]*

> "Finally, recommend.py turns the checkpoints into route metrics —
> the mile-weighted sums — and ranks the routes with the sort key I
> showed in the demo: No Travel miles, Severe miles, High miles,
> average risk, then duration. It also writes the plain-English
> explanation you saw on the recommended card. The API itself is thin:
> the views only validate the request — things like load between zero
> and eighty thousand pounds, departure not in the past and inside the
> seven-day forecast — and every error comes back in the same JSON
> shape."

## Part 7 — Deployment, trade-offs, limitations (9:00–10:00)

*[Switch back to the live app for the closing shot.]*

> "The app is deployed with the Django backend on Render, running
> under gunicorn, and the React frontend on Netlify. The Mapbox token
> lives only in the backend's environment variables — it is never in
> the code and never reaches the frontend.
>
> A few honest trade-offs and limitations. The routing uses a normal
> driving profile, not a truck-specific one, so it does not know about
> height or weight restrictions. Sometimes the provider returns only
> two routes instead of three, and the app handles that openly. And
> the forecast is a model grid of roughly ten kilometres, so local
> conditions can differ.
>
> If I continued this project, I would add truck-specific routing, a
> generated third route through a via-point when the provider returns
> only two, and a feature that suggests a better departure time when
> every route is dangerous.
>
> The code, the tests and the full documentation are in the GitHub
> repository, including a README that documents every assumption I
> made. Thank you for watching."

---

## If something goes wrong while recording

- **The app is slow to respond the first time:** the Render free
  instance was asleep. Stop, open `/api/health/`, wait for
  `{"status": "ok"}`, run the trip once off-camera, then restart the
  recording.
- **The provider returns only 1–2 routes:** that is normal behaviour —
  use the line in Part 2 and continue; do not re-record just for this.
- **All routes show No Travel (bad weather day):** the app will show
  the red "Do not travel on any route at this time" banner. That is
  actually a great demo — mention it in Part 2: "And if every route is
  dangerous, the app says so clearly, like today." Then continue.
- **You lose your place:** pause, breathe, re-read the first line of
  the part. Loom lets you trim the start and end afterwards.
