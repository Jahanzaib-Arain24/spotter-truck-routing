# Deployment Guide — Spotter Weather-Aware Truck Routing

Follow these steps in order. You need three free accounts: **GitHub**,
**Render** (backend) and **Netlify** (frontend), plus your **Mapbox
token**. Total time: about 20–30 minutes.

> Order matters: GitHub first, then the Render backend (you need its URL
> for the frontend), then the Netlify frontend (you need its URL for the
> backend's CORS setting), then a final end-to-end test.

---

## Step 0 — Get your Mapbox token (2 minutes)

1. Go to https://account.mapbox.com/ and sign in (or create a free account).
2. Open **Access tokens** and copy your **Default public token**
   (it starts with `pk.`). You can also create a new token; the default
   one is fine.
3. Keep it somewhere private for Step 2. **Never** paste it into code,
   the frontend, or a Git commit — it only goes into Render's env vars.

---

## Step 1 — Create the GitHub repo and push the code

1. Go to https://github.com/new
   - Repository name: `spotter-truck-routing`
   - Visibility: **Public**
   - Do **NOT** tick "Add a README file" (this project already has one).
   - Click **Create repository**.
2. In a terminal, from the folder that contains this project:

```bash
cd spotter-truck-routing
git init
git add .
git commit -m "Spotter weather-aware truck routing: React + Django assessment app"
git branch -M main
git remote add origin https://github.com/<your-username>/spotter-truck-routing.git
git push -u origin main
```

3. Refresh the GitHub page: you should see `backend/`, `frontend/`,
   `README.md`, `render.yaml` and `netlify.toml`.

> The `.gitignore` already excludes `.env`, `venv/` and `node_modules/`,
> so no secrets or dependencies get pushed. Double-check on GitHub that
> no file named `.env` appears in the repo.

---

## Step 2 — Deploy the backend on Render

### Option A — Blueprint (fastest, uses `render.yaml`)

1. Go to https://dashboard.render.com/ → **New** → **Blueprint**.
2. Connect your GitHub account and pick the `spotter-truck-routing` repo.
3. Render reads `render.yaml` and proposes the service
   `spotter-truck-routing-api`. Click **Apply**.
4. When prompted for the env vars marked `sync: false`, fill in:
   - `MAPBOX_TOKEN` → your token from Step 0.
   - `CORS_ALLOWED_ORIGINS` → leave blank for now; you will set it in
     Step 4 (you don't know the Netlify URL yet).
5. Wait for the first deploy to finish (a few minutes).

### Option B — Manual Web Service (same result)

1. Render dashboard → **New** → **Web Service** → pick the repo.
2. Settings:
   - **Root Directory:** `backend`
   - **Runtime:** Python 3
   - **Build Command:** `pip install -r requirements.txt && python manage.py collectstatic --noinput`
   - **Start Command:** `gunicorn config.wsgi:application --bind 0.0.0.0:$PORT --workers 2 --timeout 180`
   - **Instance Type:** Free
3. Add these **Environment Variables**:

   | Key | Value |
   |---|---|
   | `PYTHON_VERSION` | `3.12.3` |
   | `DJANGO_SECRET_KEY` | click **Generate** (or any long random string) |
   | `DEBUG` | `False` |
   | `ALLOWED_HOSTS` | `.onrender.com` |
   | `MAPBOX_TOKEN` | your token from Step 0 |
   | `CORS_ALLOWED_ORIGINS` | leave empty for now (Step 4) |

4. Click **Create Web Service** and wait for the deploy to go **Live**.

### Check the backend

Open `https://<your-service>.onrender.com/api/health/` in the browser.
You should see:

```json
{"status": "ok"}
```

Write down the backend URL — you need it in Step 3, e.g.
`https://spotter-truck-routing-api.onrender.com`.

> The free instance sleeps after ~15 minutes without traffic. The first
> request after that takes 30–60 seconds. That is normal (see Step 5).

---

## Step 3 — Deploy the frontend on Netlify

1. Go to https://app.netlify.com/ → **Add new site** → **Import an
   existing project** → pick GitHub → pick `spotter-truck-routing`.
2. Netlify reads `netlify.toml`, so the build settings are already right:
   - **Base directory:** `frontend`
   - **Build command:** `npm run build`
   - **Publish directory:** `dist`
3. **Before deploying**, add the environment variable:
   - Site settings → **Environment variables** → **Add a variable**
   - Key: `VITE_API_BASE_URL`
   - Value: your Render backend URL from Step 2, **no trailing slash**,
     e.g. `https://spotter-truck-routing-api.onrender.com`
4. Click **Deploy site** and wait for it to go **Published**.
5. (Optional but nice) Site settings → **Change site name** to something
   clean like `spotter-truck-routing`. Write down the final site URL,
   e.g. `https://spotter-truck-routing.netlify.app`.

> `VITE_API_BASE_URL` is baked into the JavaScript at build time. If you
> change it later, you must trigger a redeploy (Deploys → **Trigger
> deploy**) for it to take effect.

---

## Step 4 — Allow the frontend to call the backend (CORS)

1. Render dashboard → your service → **Environment**.
2. Set `CORS_ALLOWED_ORIGINS` to your exact Netlify URL, no trailing
   slash, e.g. `https://spotter-truck-routing.netlify.app`
   (for local development too: `https://spotter-truck-routing.netlify.app,http://localhost:5173`).
3. Save. Render redeploys/restarts the service automatically.

---

## Step 5 — Wake the backend before sharing or recording

The Render free instance sleeps when idle. A cold start takes 30–60
seconds, which looks like a hang in a demo.

1. **A few minutes before** you share the link or start recording the
   Loom, open `https://<your-service>.onrender.com/api/health/` and wait
   for `{"status": "ok"}`.
2. Then open the Netlify site once and run one analysis, so the routing
   and weather caches are warm too.

---

## Step 6 — Test the live site end to end

On the **live Netlify URL** (not localhost):

1. The page loads, the map shows, no error banner.
2. Type `Chicago` in Origin → suggestions appear → pick one.
   Type `Denver` in Destination → pick one.
3. Load `42,000` lb, interval `25 mi`, departure tomorrow morning →
   **Find safest route**.
4. You should see up to 3 route cards, one with a green **Recommended**
   badge, and the routes + checkpoint markers on the map.
5. Click a checkpoint marker → popup shows mile, ETA, wind/rain/snow,
   risk level and the reason text.
6. The heatmap panel appears under the map. Drag the slider from 0 to
   48 hours — the heat should change smoothly with **no loading spinner**
   (it is fully client-side). Toggle the heatmap Off and On.
7. Shrink the browser to ~360 px wide (or use your phone): the map is on
   top, the form and results scroll below it, everything stays usable.
8. Finally, update `README.md`: paste the Netlify URL, the Render health
   URL and (after recording) the Loom link into the placeholders at the
   top, add a screenshot, commit and push.

### If something fails

| Symptom | Likely cause | Fix |
|---|---|---|
| First load spins for ~1 minute | Render free instance was asleep | Wait, then retry (Step 5). |
| "Could not reach the server" | `VITE_API_BASE_URL` wrong or backend down | Check the value in Netlify env vars, open `/api/health/`, redeploy the site. |
| Analysis works on localhost but not live | CORS not set | Step 4: exact Netlify origin in `CORS_ALLOWED_ORIGINS`, no trailing slash. |
| Place suggestions never appear | `MAPBOX_TOKEN` missing/invalid on Render | Check the token in Render env vars; the backend logs will say so. |
| Routes come from "OSRM" quality / fewer routes | Token missing → OSRM fallback is active | Same fix as above. |
| Build fails on Render | Read the deploy log's first error | Usually a missing env var or a typo in the build command. |
| Every checkpoint says weather unavailable, heatmap all unknown | Open-Meteo free-endpoint rate limit (limits are per IP, and the Render egress IP is shared with other tenants) | Open the Render service **Logs** and search for "Open-Meteo request failed with status 429" to confirm. The backend retries with backoff on its own, so it often recovers within the hour. If it keeps happening, subscribe to an Open-Meteo plan and set `OPEN_METEO_API_KEY` in the Render env vars; the backend then uses the dedicated customer endpoint. |
