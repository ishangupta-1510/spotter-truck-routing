# Weather-Aware Truck Routing

Enter an origin, a destination, a departure time and a load weight. The app builds three
route options, samples the forecast along each one at the hour the truck is expected to
be there, scores every checkpoint against the wind / rain / snow and load rules, and
recommends a route. Everything is drawn on a map, with a corridor weather heatmap you can
scrub from now to +48 hours.

**Live demo:** https://spotter-truck-routing-ppp0.onrender.com (free instance; the first request after idle can take ~50 s to wake up)

- **Backend:** Django 5 + Django REST Framework (Python 3.12), no database
- **Frontend:** React 19 + TypeScript + Vite, Leaflet via react-leaflet, OpenStreetMap tiles
- **Data:** OSRM (routing), Photon (geocoding), Open-Meteo (forecasts). All free and keyless,
  so the app runs anywhere without accounts or secrets.

## Running it locally

Requirements: Python 3.12, Node 20+.

```bash
# 1. API on http://127.0.0.1:8000
cd backend
python -m venv .venv
.venv/Scripts/activate            # Windows (Git Bash); on macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
python manage.py runserver

# 2. Web app on http://localhost:5173 (in a second terminal; /api is proxied to Django)
cd frontend
npm install
npm run dev
```

Tests and checks:

```bash
cd backend && python -m pytest        # 122 tests, all upstream HTTP mocked
cd frontend && npm run typecheck && npm run build
```

Single-process mode (what the Docker image does): run `npm run build` in `frontend/`, then
start Django; it serves the built app from `frontend/dist` at `/` and the API at `/api/`.

## Using it

1. Type an origin and destination. Suggestions appear as you type (debounced); pick one, or
   leave free text and the server geocodes it.
2. Set departure (your local time), load in lb (0-80,000), the weather interval
   (10 / 25 / 50 miles) and whether to model hours-of-service rest stops.
3. **Plan routes.** The sidebar shows the recommendation and why, then one card per route:
   distance, driving time, trip time including rests, arrival, and miles at each risk level as
   a stacked bar. Click a card to select and zoom to that route.
4. On the map the selected route is solid with its checkpoints coloured by risk; the others are
   dashed. Click a checkpoint for mile, ETA, wind / gust / rain / snow, level, and which rule
   set the level. "Checkpoints for all routes" shows every route's dots.
5. The heatmap loads right after the routes. The slider (0-48 h, with a play button and a
   "Depart" marker) changes the hour instantly; hover a cell to read its values.

## API

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/geocode?q=` | Place suggestions `{results: [{label, lat, lon}]}` |
| POST | `/api/plan` | Routes, checkpoints, risk summary, ranking and recommendation |
| GET | `/api/heatmap?south=&west=&north=&east=&load_lb=` | Risk grid for 49 hours |
| GET | `/api/health` | Liveness |

`POST /api/plan` body:

```json
{
  "origin": "Chicago, IL",
  "destination": {"label": "Denver, Colorado", "lat": 39.739, "lon": -104.985},
  "departure": "2026-12-16T14:00:00Z",
  "load_lb": 35000,
  "interval_mi": 25,
  "apply_hos": true
}
```

Errors are always `{"error": "...", "fields"?: {...}}`: 400 for invalid input, 422 when a
place cannot be found or no drivable route exists, 502 when an upstream service is down.

## Architecture

```
backend/
  config/            settings (env-driven), urls, wsgi
  trips/
    risk.py          thresholds and load rules as data; assess() -> level + reasons (pure)
    sampling.py      checkpoints every N miles, segment lengths, ETA per checkpoint (pure)
    hos.py           driving time -> clock time under hours-of-service rules (pure)
    recommend.py     per-route summary, ranking key, explanation (pure)
    geo.py           haversine, interpolation, via-point offsets, overlap, simplification
    routing.py       OSRM client, truck speed model, 3-distinct-routes strategy
    weather.py       Open-Meteo client: batching, grid snapping, caching, hour lookup
    geocoding.py     Photon client
    heatmap.py       corridor grid and 49-hour risk cube
    planner.py       orchestration: routes -> checkpoints -> forecasts -> risk -> ranking
    serializers.py   request validation
    views.py, urls.py
    http.py          shared HTTP session, retries, User-Agent, rate limiter
    tests/           pytest suite
frontend/src/
  api/               typed client and response types
  components/        TripForm, PlaceInput, RouteCard, RiskBar, MapView, RouteLayers,
                     HeatmapLayer, HeatmapControl, CheckpointPopup, Legend
  lib/               risk colours, formatting, heatmap frame rendering
```

The domain logic (risk, sampling, HOS, ranking) is pure functions with no I/O, so it is
unit-tested directly. Provider modules are thin clients that return plain dataclasses.
`planner.py` is the only place that composes them.

### Flow of one plan request

1. **Routes.** OSRM `route` with `alternatives=3`, `overview=full`, per-segment
   `annotations=distance,duration` and the leg road summary.
2. **Checkpoints.** For each route, points at mile 0, N, 2N, ... and the destination,
   interpolated along the full-resolution geometry. Each checkpoint's driving time comes from
   the route's own per-segment durations, so a checkpoint behind a slow city stretch gets a
   later ETA than a constant-speed estimate would give. Driving time then goes through the
   HOS clock to get the wall-clock ETA.
3. **Weather.** All checkpoints of all three routes are snapped to a 0.1 degree grid,
   de-duplicated and fetched in one batched Open-Meteo request (comma-separated
   coordinates, chunks of 200). Each checkpoint reads the forecast hour that contains its ETA.
4. **Risk.** `risk.assess()` per checkpoint, then miles per level per route.
5. **Ranking** and a one-paragraph explanation of the result.

## Rules, assumptions and decisions

### Risk thresholds

Implemented exactly as given, as data in `risk.py`. Measurements are continuous, so each band
includes its lower edge and the next band starts where it ends:

| Factor | Low | Moderate | High | Severe | No Travel |
| --- | --- | --- | --- | --- | --- |
| Wind (mph) | < 25 | 25 to < 35 | 35 to < 45 | 45 to < 55 | >= 55 |
| Rain (in/hr) | < 0.10 | 0.10 to < 0.25 | 0.25 to < 0.50 | 0.50 to 1.00 | > 1.00 |
| Snow (in/hr) | < 0.5 | 0.5 to < 1.0 | 1.0 to < 2.0 | 2.0 to 3.0 | > 3.0 |

So 34.9 mph is Moderate and 35.0 is High. The brief writes No Travel as ">= 55" for wind but
"> 1.00" and "> 3.0" for rain and snow, so exactly 1.00 in/hr rain and 3.0 in/hr snow stay
Severe. Load rules: wind in [45, 55) with load > 30,000 lb is No Travel; wind in [35, 45)
with load > 40,000 lb is Severe; >= 55 mph is No Travel for any load. A load rule can only
raise a level. The checkpoint level is the worst of wind, rain and snow after load rules.
Every boundary on both sides is covered in `tests/test_risk.py`.

### Which wind value

The rules run on **max(sustained wind, gust)**, i.e. Open-Meteo `wind_gusts_10m` in practice
(the hourly maximum gust is never below the sustained wind). Gusts are what push a
high-sided trailer over, and high-wind warnings for high-profile vehicles are usually issued
on gust speed. It is the conservative reading: on a breezy day the app will show Moderate where a
sustained-wind reading would show Low. The popup shows both numbers.

### Weather data and time alignment

- Open-Meteo `hourly=wind_speed_10m,wind_gusts_10m,rain,snowfall` with `wind_speed_unit=mph`,
  `precipitation_unit=inch`, `timezone=GMT`.
- `rain` and `snowfall` are totals for the **preceding hour**, so they are rates in in/hr.
  `snowfall` is snow depth (not water equivalent); with `precipitation_unit=inch` Open-Meteo
  converts it to inches, so it is compared to the snow thresholds directly.
- Because each value describes the hour ending at its timestamp, a checkpoint with ETA 13:20
  reads the 14:00 value (the 13:00-14:00 window that contains the ETA). The heatmap uses the
  same rule.
- Points are snapped to a 0.1 degree grid (about 7 miles; close to the forecast models'
  resolution). Overlapping routes and the heatmap then share forecasts, which keeps a plan to
  one or two requests and inside the free tier's per-location budget.
- Forecasts are cached in memory for 20 minutes per grid point, routes for 30 minutes and
  geocoding for a day. Transient failures and Open-Meteo's "overloaded" reply are retried twice.

### Beyond the forecast range

Open-Meteo forecasts 16 days, counted from today's UTC midnight. Departure must be inside that
window (and not in the past). Checkpoints whose ETA falls after it get no level: they show as
grey "No forecast", their miles are reported as `unknown_miles`, they are left out of the
average, and the response carries a warning. The ranking compares only forecast miles.

### Counting miles per level

Each checkpoint stands for the stretch of route from halfway back to the previous checkpoint
to halfway on to the next one (the first and last get half a stretch). These lengths add up
exactly to the route length, so the stacked bar always sums to the trip distance, and the
result does not depend on the route's last stretch being shorter than the interval.

### Ranking

From the brief, applied strictly in this order:

1. Fewest No Travel miles, with any No Travel at all ranking below every route without it
2. Fewest Severe miles
3. Fewest High miles
4. Lowest average risk: mile-weighted mean of the level index (Low 0, Moderate 1, High 2,
   Severe 3, No Travel 4)
5. Shortest trip time (including rest stops)

Miles are compared to 0.1 mi and the average to 0.01 so floating-point noise cannot decide.
The explanation names the criterion that separated the winner from the runner-up, how it
beat the fastest route if that is a different one, and what the choice costs in time.
Because the order is strict, a small risk difference wins over a large time difference; the
"Trade-off" line makes that visible instead of hiding it.

### Three distinct routes

OSRM's public server often returns one or two alternatives. To always offer three:

1. Keep OSRM's alternatives that are distinct from each other.
2. If fewer than three, route through a via point at the trip's midpoint pushed sideways by
   12%, 25% and then 40% of the straight-line distance, left and right alternately.
3. A candidate is accepted if at most 85% of it retraces an existing route (both lines are
   densified to ~1 mile and compared on a ~1.4 mile grid) and it is no more than 1.6x the
   fastest route's length.
4. If that still leaves fewer than three, near-duplicates (up to 97% shared) are allowed.
   If a trip really has fewer distinct options, the response says so in `warnings`.

The demo server is limited to one request per second, so calls are spaced by a process-wide
rate limiter; a cold plan takes a few seconds, a repeated one is instant from cache.

### Truck travel time

OSRM's public server only has a car profile. Each segment is converted to a truck speed of
`min(0.90 x car speed, 65 mph)`: trucks run slower than cars on grades, ramps and in towns,
and most fleets govern trucks at 62-68 mph. On Chicago to Denver this gives 19.7 h of driving
for 1,004 miles (about 51 mph average). Constants live at the top of `routing.py`.

### Hours of service

On by default; untick "HOS rest stops" for continuous driving. A simplified FMCSA
property-carrying schedule for one driver who starts fully rested: a 30-minute break after
8 hours of driving and a 10-hour reset after 11 hours, so each cycle is 8 h drive, 0.5 h
break, 3 h drive, 10 h off. The 14-hour window never binds with this pattern; the 60/70-hour
weekly limit is ignored. Breaks only happen when more driving is needed, so arriving at the
11-hour mark adds no reset. Without this, ETAs on long trips would be up to a day early, and
the weather would be read at the wrong hour.

### Other choices

- **Departure time** is entered in the browser's local time and sent as UTC; ETAs are shown in
  the viewer's local time.
- **Geocoding** is biased toward the US (Photon location bias on the centre of the
  contiguous US) but does not exclude other countries; Paris to Berlin works.
- **Load** is limited to 0-80,000 lb (the federal gross weight limit).
- **Geometry** is simplified (Douglas-Peucker, ~30 m) before it is sent to the browser; the
  backend samples on the full-resolution line.

## Heatmap

`/api/heatmap` takes the bounding box of all three routes, pads it by 12%, and lays a grid of
up to ~300 cells over it (shaped to the corridor's aspect ratio). Rows are spaced evenly in
Web Mercator rather than latitude, so the grid can be drawn as a single image overlay with
every cell exactly where it belongs. One batched Open-Meteo call returns 49 hourly values per
cell; each is scored with the same `risk.assess()` and the trip's load, so a cell shows the
level this truck would get there at that hour.

In the browser all 49 frames are rendered once into tiny PNGs (one pixel per cell, upscaled
with `image-rendering: pixelated`). Moving the slider only swaps the overlay's image URL: no
refetch and no React re-render of map layers. Measured in headless Chrome, a slider step to
painted frame takes one animation frame (~33 ms over two rAFs, p95 the same). Calm cells are
drawn faint so risky areas stand out.

## Performance notes

- Map uses Leaflet's canvas renderer (`preferCanvas`): hundreds of checkpoints stay cheap.
- Route and checkpoint layers are memoised; one popup is rendered for the clicked checkpoint
  rather than one per marker.
- The plan response is gzip-compressed and geometry is simplified (~700-900 points per route
  for a 1,000-mile trip instead of ~9,000).
- The heatmap is requested after the routes are drawn, so routes never wait for it.

## Deploying

The repo deploys as **one Docker service** (API + built frontend):

- `Dockerfile`: builds the React app, then runs Django under gunicorn with one worker and
  8 threads (one process keeps the in-memory cache and the OSRM rate limiter shared).
- `render.yaml`: a Render Blueprint for that image (free plan, health check on
  `/api/health`, generated `DJANGO_SECRET_KEY`). New Blueprint -> pick the repo -> deploy.
- Any Docker host works the same way (Fly.io, Railway, Cloud Run): set the env vars below and
  expose `$PORT`.

Split deploy (static frontend on Vercel/Netlify, API elsewhere): build the frontend with
`VITE_API_BASE=https://your-api.example.com`, and set `CORS_ALLOWED_ORIGINS` on the API to the
frontend's origin.

| Variable | Default | Notes |
| --- | --- | --- |
| `DJANGO_DEBUG` | `1` | Set `0` in production |
| `DJANGO_SECRET_KEY` | dev key | Required when debug is off |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1` | Comma-separated |
| `CORS_ALLOWED_ORIGINS` | empty | Only for split deploys |
| `OSRM_BASE_URL`, `PHOTON_BASE_URL`, `OPEN_METEO_BASE_URL` | public endpoints | Point at self-hosted instances for production traffic |
| `HTTP_USER_AGENT` | app name | Sent to the OSM-based services as their policies ask |

For real traffic, the public OSRM and Photon demo servers should be swapped for self-hosted
or commercial instances (OSRM with a truck profile would also replace the speed factor), and
the in-memory cache for Redis.

## Limitations

- Car-profile routing: no truck restrictions (low bridges, hazmat, weight-restricted roads).
- Weather is read at one point per checkpoint; a storm between two 50-mile checkpoints can be
  missed. The 10-mile interval reduces this.
- Unknown miles (past the forecast range) are excluded from ranking rather than penalised.
- The HOS model assumes a fresh driver and does not place rests at real truck stops.
