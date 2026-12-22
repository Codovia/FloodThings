# FloodPulse-v2 — Phase 0 Discovery Report

- **Date:** 2026-12-20
- **Repository:** `/home/pioneer/Projects/FloodPulse-v2`
- **Branch / HEAD:** `floodpulse-v2` at `24e2186` (*"Regional rainfall thresholds (IMD 1995–2024 climatology) and terrain shape in the risk index"*)
- **Research Archive Tag:** `archive/research-2026-10-16` (present locally)
- **Live URL Audited:** `https://floodpulse-smvitm.duckdns.org` (DNS resolved; live HTTPS timed out and Chrome DevTools was unavailable — see §8 and §9 for exact distinction between live evidence and code-verified evidence)
- **Uncommitted workspace items preserved untouched:** `AGENTS.md`, `update.md` (Phase 0 entry appended only), `.agents/`, `.claude/`, `.vscode/`, `docs/research/regional_hazard_stage0.md` (0 bytes), `report_evidence/`.

---

## 1. Stack Inventory

### Languages, Runtimes & Frameworks
- **Backend:** Python `3.12.14` (`backend/.venv/bin/python`; Docker `python:3.12-slim-bookworm`, `Dockerfile:12`), FastAPI `0.135.1`, Uvicorn `0.41.0` (`--workers 1`), SQLAlchemy `2.0.54`, GeoAlchemy2 `0.20.0`, Alembic `1.20.0`, `psycopg[binary]` `3.3.6`, `httpx` `0.28.1`, `certifi` `2026.10.18`, `numpy` `2.5.3`, `scikit-learn` `1.8.0`, `Pillow` `12.3.0` (`backend/requirements.txt:1-15`).
  - Spatial/dev extras (`backend/requirements-dev.txt:1-3`, `scripts/requirements-spatial.txt:1-5`): `pytest==9.0.2`, `affine==3.0.1`, `rasterio==1.5.2`, `shapely==2.1.2`, `pyproj==3.8.0`.
  - Earth Engine extra (`scripts/requirements-earthengine.txt:1-2`): `earthengine-api==1.7.46`.
  - No Poetry/uv/pip-tools lockfile; exact `==` pins live in `requirements*.txt`.
- **Frontend:** JavaScript (ESM, `"type": "module"`), Node `v22.22.1` / npm `9.2.0` (Docker `node:22-bookworm-slim`, `Dockerfile:5`), React `19.2.0`, React DOM `19.2.0`, Leaflet `1.9.4` (`frontend/package.json:13-17`).
  - Build & test tooling (`frontend/package.json:18-25`): Vite `7.3.6`, Vitest `5.0.3`, `jsdom` `26.1.0`, `@testing-library/react` `16.3.3`, `@testing-library/user-event` `14.6.7`, `@playwright/test` `1.63.0`, lockfile `frontend/package-lock.json`.
  - Production bundle size (`npm run build` at HEAD): `dist/index.html` 0.86 kB, `dist/assets/index-Bl7DuQFF.css` 144.00 kB (29.95 kB gzip), `dist/assets/index-D1BbtwfG.js` 815.42 kB (272.43 kB gzip) — ~302 kB gzipped initial load (no code-splitting yet; relevant to WS8 `< 150 KB` goal).
- **Database & Migrations:** PostgreSQL 16 + PostGIS 3.4 (`postgis/postgis:16-3.4`, `deploy/docker-compose.yml:14`), managed by Alembic (`backend/alembic/env.py`, 7 migrations `0001_location_directory.py` through `0007_telegram_district_alerts.py`, **22 tables** total).
  - Least-privilege DB roles (`deploy/db-init/20-floodpulse-roles.sh:7-10`, `backend/app/mvp_database.py:8-62`):
    - `floodpulse_admin` (owner; maintenance/migrations only, stripped from runtime app and Vite)
    - `floodpulse_location_reader` (`SELECT`-only on location directory tables)
    - `floodpulse_shelter_app` (runtime DML on app tables; explicitly verified to have **no** `UPDATE`/`DELETE` on the 5 append-only audit/delivery tables: `shelter_audit`, `citizen_report_audit`, `telegram_subscription_audit`, `telegram_district_audit`, `telegram_district_deliveries`).
  - Minor Alembic drift: `backend/alembic/env.py:4-14` omits `DISTRICT_ALERT_TABLES` from `target_metadata` (migration `0007` imports it directly, so `alembic upgrade head` works, but `alembic revision --autogenerate` would miss those 5 tables).
- **Background Scheduler / Jobs:** **None.** `backend/app/main.py:35` explicitly notes *"Bounded upstream requests, with no retries, persistence or background jobs."* Zero `asyncio.create_task`, `BackgroundTasks`, APScheduler, Celery, or worker threads exist in `backend/app/` or `deploy/`. The `"Fresh · retrieved …"` timestamps come from on-demand in-memory TTL caches plus client-side `setTimeout` polling (`useWeatherSession.js`, `useRisk.js`, `useShelterDirectory.js`). The only cron in the repo is an optional manual host crontab comment for DB backups (`deploy/backup.sh:3`).
- **Hosting Target & Deployment Method:** Single Linux VM (Ubuntu 24.04 LTS) running Docker Compose (`db` + `app` + `caddy:2.8.4` with automatic Let's Encrypt HTTPS on fixed Docker IP `172.28.0.10`, `deploy/docker-compose.yml`, `deploy/Caddyfile`). Deployed manually via `cd deploy && ./backup.sh && git pull --ff-only && ./setup.sh` (`docs/RELEASE_PROCEDURE.md:94-103`). Hosting guides exist for AWS Lightsail (`docs/AWS_HOSTING.md`) and Azure (`docs/AZURE_HOSTING.md`); current DNS points to AWS EC2 (`ap-southeast-2`, see §9). Local dev uses `./floodpulse.sh` (`127.0.0.1:14180` UI / `127.0.0.1:18050` API).

### Key File Locations
- **Backend routing & app wiring:** `backend/app/main.py` (FastAPI app, lifespan, middleware, core routes), `backend/app/static_site.py` (SPA static serving & security headers — **no SSR**).
- **Frontend routing & shell:** `frontend/src/App.jsx`, `frontend/src/AppNavigation.jsx`, `frontend/src/main.jsx` (`ErrorBoundary`), `frontend/index.html`.
- **Data fetching:**
  - Backend: `backend/app/weather.py`, `location_weather.py`, `risk.py`, `river_forecast.py`, `river_flood_model.py`, `rainfall_outlook.py`, `official.py`, `home_sources.py`, `home_geocoding.py`, `location_address.py`, `admin_place.py`, `routing.py`, `telegram_delivery.py`, `telegram_subscriptions.py`, `district_alerts.py`.
  - Frontend: `frontend/src/useWeatherSession.js`, `useRisk.js`, `useHomeGeolocation.js`, `useShelterDirectory.js`, `AddressLine.jsx`, `mapBasemap.js`, `adminMapProvider.js`.
- **Risk index & local climatology:** `backend/app/risk.py`, `backend/app/regional_thresholds.py`, `data/reference/karnataka_rain_climatology_v1/climatology.json`, `backend/app/historical.py`, `backend/app/drainage.py` (standalone Udupi research viewer, not wired into `risk.py`).
- **Admin authentication, CSRF, rate limits & audit:** `backend/app/shelter_security.py` (Scrypt `N=2^17`, `__Host-floodpulse_session` cookie with `HttpOnly; Secure; SameSite=Strict`, `SHA-256('csrf:' + token)` CSRF, `Origin` + `Sec-Fetch-Site` checks), `backend/app/shelters.py` (30-min idle / 8-hour absolute session expiry, DB-backed login rate limits 5/account & 20/IP per 15 min, `shelter_audit`), `backend/app/rate_limit.py` (in-memory sliding-window public 300/60s & expensive 30/60s), `backend/app/reports.py` (`citizen_report_audit`, DB-backed 5/IP & 60/global per 15 min), `backend/app/notifications.py` (DB-backed 20 sends/15 min, durable one-attempt send claim).

---

## 2. Route Map

### 2.1 Frontend Routes (`frontend/src/App.jsx:19-29`, `frontend/src/AppNavigation.jsx:3-18`)
*Note: There is **no server-side rendering**. In production (`backend/app/static_site.py:26-35`), every non-`/api/*` path serves the static `frontend/dist/index.html` (`<div id="root"></div>`) with `Cache-Control: no-cache` and `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: same-origin`.*

| Route | React Component | Nav Visibility | Auth | Primary API Calls |
|---|---|---|---|---|
| `/` | `HomeEmergencyDashboard` (`App.jsx:67`) | Top + Bottom | Public | `/api/environment`, `/api/weather`, `/api/risk`, `/api/risk/area`, `/api/official/warnings`, `/api/official/districts`, `/api/location/provider`, `/api/location/reverse`, `/api/location/address`, `/api/locations/{districts,localities,search}` |
| `/weather` | Client redirect (`replaceState`) to `/` (`AppNavigation.jsx:13-17`) | Hidden | Public | Same as `/` |
| `/flood-map` | `FloodIntelligenceMap` (`App.jsx:68,75`) | Top + Bottom | Public | `/api/environment`, `/api/flood-map/{districts,historical,features/:id}`, `/api/risk/grid`, `/api/official/districts`, `/api/river-forecast`, `/api/shelters` (optional layer), `/api/location/address` |
| `/shelters` | `WeatherLocationSelector` + `PublicShelters` + `ShelterNavigation` (`App.jsx:68-74`) | Top + Bottom | Public | `/api/environment`, `/api/shelters`, `/api/route`, `/api/navigation/embed`, `/api/location/address`, `/api/locations/*` |
| `/report` | `CitizenReport` (`App.jsx:81`) | Top + Bottom | Public (same-origin + `X-FloodPulse-Report: 1`) | `/api/environment`, `POST /api/reports`, `POST /api/reports/:id/withdraw` (+ client BigDataCloud reverse geocode) |
| `/alerts` | `AlertSubscription` (`App.jsx:77`) | Top | Public | `/api/environment`, `/api/alerts/subscription` |
| `/how-it-works` | `HowItWorks` (`App.jsx:78`) | Linked from Home & Model Perf | Public | `/api/environment` |
| `/model-performance` | `ModelPerformance` (`App.jsx:79`) | Top | Public | `/api/environment`, `/api/models/performance` |
| `/privacy` | `PrivacyTerms` (`App.jsx:80`) | Linked from Footer | Public | `/api/environment` |
| `/admin` | `AdminShelters` (+ `AdminLogin`, `AdminEntranceMap`, `AdminNotifications`, `AdminReports`) (`App.jsx:82`) | Top | Admin cookie session (+ CSRF on writes) | `/api/admin/{session,login,logout,shelters*,place,map-config,notifications*,risk/suggestions,official/suggestions,reports*}`, `/api/locations/districts` |
| Unknown path | 404 fallback nav (`App.jsx:66,83`) | — | Public | `/api/environment` |

### 2.2 Backend API Routes (46 endpoints + 1 SPA catch-all)

| Group | Endpoints | Handler File | Auth & Protection |
|---|---|---|---|
| Health & Meta | `GET /api/environment`, `GET /api/health`, `GET /api/health/ready`, `POST /api/client-errors` | `main.py`, `client_errors.py` | Public (`client-errors` requires same-origin) |
| Weather & Models | `GET /api/weather`, `GET /api/ai/rainfall-outlook`, `GET /api/river-forecast`, `GET /api/models/performance` | `main.py`, `river_forecast.py`, `model_performance.py` | Public (`rainfall-outlook` in `expensive` 30/60s tier) |
| Risk | `GET /api/risk`, `GET /api/risk/area`, `GET /api/risk/grid`, `GET /api/admin/risk/suggestions` | `risk.py:638-660` | Public (`/area` in `expensive` tier); `/admin/risk/suggestions` requires admin session |
| Official Warnings | `GET /api/official/districts`, `GET /api/official/warnings`, `GET /api/admin/official/suggestions` | `official.py:415-436` | Public; `/admin/official/suggestions` requires admin session |
| Locations & Geocoding | `GET /api/locations/{districts,localities,localities/:id,search}`, `GET /api/location/provider`, `POST /api/location/reverse`, `POST /api/location/address` | `locations.py`, `home_geocoding.py`, `location_address.py` | Public (`/address` in `expensive` tier + 1.1 s Nominatim pacing) |
| Flood Map & GIS | `GET /api/flood-map/{districts,historical,hazards,drainage,features/:id}`, `GET /api/historical-floods{,/:id}`, `GET /api/drainage-research{,/layers/:layer.png}` | `flood_map.py`, `historical.py`, `drainage.py` | Public (local SHA-256 verified files) |
| Shelters & Routing | `GET /api/shelters`, `GET /api/route/status`, `GET /api/navigation/embed`, `POST /api/route` | `shelters.py`, `routing.py` | Public (`POST /api/route` in `expensive` tier + 1500/day quota) |
| Citizen Reports | `GET /api/reports/options`, `POST /api/reports`, `POST /api/reports/:id/withdraw` | `reports.py:264-306` | Same-origin + `X-FloodPulse-Report: 1` (submit) or 64-hex `withdrawal_secret` (withdraw); DB rate limit 5/IP, 60/global per 15 min |
| Telegram Public | `GET /api/alerts/subscription`, `POST /api/telegram/webhook` | `telegram_subscriptions.py:103-119` | Public (`subscription`); `X-Telegram-Bot-Api-Secret-Token` (`hmac.compare_digest`) for webhook |
| Admin Shelters & Place | `POST /api/admin/login`, `GET /api/admin/session`, `POST /api/admin/logout`, `GET/POST /api/admin/shelters`, `PUT /api/admin/shelters/:id`, `GET /api/admin/shelters/:id/audit`, `GET /api/admin/place`, `GET /api/admin/map-config` | `shelters.py`, `admin_place.py` | Login: same-origin + `X-FloodPulse-Login: 1` + DB rate limit. Others: admin session cookie (+ `X-CSRF-Token` & same-origin on mutations) |
| Admin Reports & Alerts | `GET /api/admin/reports{,/evidence,/:id/audit,/:id/photo}`, `POST /api/admin/reports/{retention/purge,:id/review}`, `GET /api/admin/notifications{,/options}`, `POST /api/admin/notifications{,/:id/send}` | `reports.py`, `notifications.py` | Admin session cookie (+ `X-CSRF-Token` & same-origin on mutations); DB rate limit 20 sends/15 min |

*(Unwired by current UI but active on backend: `/api/ai/rainfall-outlook`, `/api/reports/options`, `/api/historical-floods*`, `/api/drainage-research*`, `/api/flood-map/{hazards,drainage}`, `/api/route/status`, `/api/locations/localities/:id`.)*

---

## 3. External Data-Flow Map

Shared transport: `backend/app/main.py:38,44` creates two `httpx.AsyncClient` instances with `timeout=httpx.Timeout(10.0)` and `follow_redirects=False`. The official client pins `backend/app/certs/emsign-root-ca-g1.pem` (SHA-256 `40f6af03...`) because `certifi 2026.10.18` dropped eMudhra `emSign Root CA - G1` used by IMD/SACHET (`official.py:29-42`). **No backend client uses `ETag`/`If-None-Match` conditional caching.**

| External Source & Endpoint | Call Site (`file:line`) | Frequency / Trigger | Cache & TTL | Timeout / Retries / Breaker | Failure Behavior | UI Text on Failure |
|---|---|---|---|---|---|---|
| **Open-Meteo Forecast** `api.open-meteo.com/v1/forecast` (Weather) | `weather.py:9,224` (`location_weather.py:19`) | On-demand via `/api/weather`; Home polls every 60m (`useWeatherSession.js:8`) | Backend: **none**. Client: 6h ref cache (current hidden >90m) | 10s backend / 15s client; 0 backend retries; client max 3 retries (30m, 60m) | HTTP 503 `WeatherUnavailable`; propagates `Retry-After` | `"Current weather unavailable"` (`HomeEmergencyDashboard.jsx:31`), `"No weather data available"` (`WeatherStrip.jsx:47`) |
| **Open-Meteo Forecast** (Risk rain) | `risk.py:34,356-369` | On-demand via `/api/risk*`; UI polls every 30m (`useRisk.js:46-64`) | In-memory: grid 3h (`600s` partial / `60s` fail), area & point 30m (`600s`/`60s`) | 10s/call; 2 retries (`2s, 5s`) on transient errors; grid semaphore=2 | Outside KA → 422; rain missing → `level='unavailable'`, HTTP 503 | `"Risk unavailable: {error}. No substitute level is shown."` (`RiskPanel.jsx:47`) |
| **Open-Meteo Forecast** (AI river & rainfall models) | `river_flood_model.py:17,62`; `rainfall_outlook.py:14,51` | On `/api/river-forecast` miss (60m UI poll) or `/api/ai/rainfall-outlook` | River: 1h (`60s` fail); Rainfall: none | 10s; 0 retries | River AI degrades per-river only (`ai_model.status='unavailable'`); Rainfall → 503 | `"AI: unavailable — {ai.message}"` (`FloodIntelligenceMap.jsx:62`) |
| **Open-Meteo Flood / GloFAS v4** `flood-api.open-meteo.com/v1/flood` | `river_forecast.py:25,92` (50-member ensemble); `risk.py:35,546,559` (history + 4d forecast) | On-demand; `/flood-map` polls 60m; `/api/risk` polls 30m | Ensemble: 1h in-memory (`60s` fail). Risk 2015–2024 maxima: **disk + memory permanent** (`/cache/glofas_*.json`). 4d forecast: 30m | 10s; **0 retries** (not wrapped in `retrying`) | Ensemble → HTTP 503; Risk point → degrades `river` factor only (`partial=True`) | `"River forecast unavailable ({err}). This does not mean rivers are normal; check CWC and KSNDMC."` (`FloodIntelligenceMap.jsx:248`); `RiskPanel.jsx:29` |
| **Open-Meteo Elevation (GLO-90)** `api.open-meteo.com/v1/elevation` | `risk.py:36,405-419` (3×3 `±0.01°` stencil, max 100/batch) | On-demand inside `/api/risk` & `/api/risk/area` | **Permanent in-memory** dict (`elevation_cache`) | 10s; 2 retries (`2s, 5s`) | Degrades `terrain` factor only (`partial=True`) | `"Terrain elevation unavailable."` + `"Some inputs are unavailable, so this level may be too low."` (`RiskPanel.jsx:29-31`) |
| **IMD GeoServer WFS** `reactjs.imd.gov.in/geoserver/wfs` (`district_warnings_india` & `NowcastWarningDistrict`) | `official.py:44-48,346` (emSign pinned CA) | On-demand via `/api/official/*`, `/api/admin/place`, `/api/reports`; UI polls 10m | In-memory: warnings 30m, nowcast 10m, fail 60s | 10s httpx / 20s stream cap (4 MiB); 0 retries | `/warnings` → 200 with `imd.status='unavailable'`; `/districts` → 503; drops bulletins >2d (`stale`) & nowcasts >3h (`expired`) | `"Official warnings could not be checked: {err}. This does not mean there is no warning."` (`OfficialWarnings.jsx:14,38`) |
| **NDMA SACHET** `sachet.ndma.gov.in/cap_public_website/rss/rss_karnataka.xml` + CAP XML links (≤15) | `official.py:51,358,364` (emSign pinned CA, DTD-blocked XML) | On-demand inside `/api/official/warnings` (10m UI poll) | RSS: 10m in-memory (`60s` fail). CAP XML: permanent in-memory dict (`cap_cache`). **No ETag/304; no polygon fetch** | 10s httpx / 20s stream cap (1 MiB RSS / 512 KiB CAP); 0 retries | RSS fail → 200 with `sachet.status='unavailable'`; single CAP fail → `status='partial'` | `{sachet.message}` or `"{n} recent message(s) could not be read; check the SACHET portal."` (`OfficialWarnings.jsx:55,61`) |
| **BigDataCloud (client-side)** `api.bigdatacloud.net/data/reverse-geocode-client` | `useHomeGeolocation.js:18,53,87`, `GpsCamera.jsx:14`, `CitizenReport.jsx:47` | Browser-direct on Home mount (IP fallback when GPS fails/denied/coarse, or GPS naming) & `/report` | None (50m/10s throttle in `GpsCamera`) | 10s AbortController on Home; none in `GpsCamera`; 0 retries | Falls back to `"Network estimate unavailable; select your town."` or unnamed GPS | `useHomeGeolocation.js:52,56,80,99` |
| **OSM Nominatim** `nominatim.openstreetmap.org/reverse` | `admin_place.py:26,86`, `location_address.py:111-149` | On-demand (`POST /api/location/address` on GPS/map point; `GET /api/admin/place` on admin map click) | Shared LRU 512 entries, 24h TTL (`admin_place.py:30`); client 50-entry Map (`AddressLine.jsx:13`) | 10s; 0 retries; strict 1.1s lock pacing; public queue cap 3 (`busy`) | Public: 200 (`disabled`/`outside`/`not_found`) or 503 (`unavailable`/`busy`); Admin: 200 with manual-entry notice | `"Address lookup is unavailable right now."` (`AddressLine.jsx:8`); `"Place lookup failed..."` (`AdminShelters.jsx:130`) |
| **MapTiler** `api.maptiler.com/{geocoding,maps}` (opt-in) | `home_geocoding.py:85,95`; `adminMapProvider.js:12,32`; `ShelterMap.jsx:35` | Disabled by default; backend reverse geocode or admin satellite/hybrid/building search | Backend: 64-entry LRU, 60s TTL, hourly budget + ≥60s cooldown breaker | 10s; 0 retries | Backend → 200 `disabled`/`unavailable`; Admin tiles → removes layer + `BASEMAP_NOTICE` | `"The place name is unavailable..."` (`useHomeGeolocation.js:99`); `BASEMAP_NOTICE` (`ShelterMap.jsx:72`) |
| **OpenRouteService** `api.heigit.org/openrouteservice/v2/directions/{profile}/geojson` | `routing.py:27,103,141` (`avoid_polygons` around 72h approved reports) | On-demand `POST /api/route` when user opens Shelter Navigation | Backend: none; client caches per shelter/origin/mode | 15s; 0 retries; 1500/day UTC quota + 30/60s IP limit | Unconfigured → 503 `not_configured`; quota/429 → 503; error → 502 | `"{safe.message} You can use the Google route instead."` (`ShelterNavigation.jsx:48`) |
| **Google Maps Embed & Dir links** (browser-side) | `ShelterNavigation.jsx:11-19,90`; `shelters.py:200` | On-demand on Shelter Navigation | Embed key fetched once per page load | — | Falls back to external Google Maps link | `"The in-app Google route preview is not set up..."` (`ShelterNavigation.jsx:91`) |
| **Telegram Bot API** `api.telegram.org/bot{token}/sendMessage` | `telegram_delivery.py:86-93`; inbound `POST /api/telegram/webhook` | Outbound ONLY on explicit admin approval (`notifications.py:315`); 0.04s pacing, max 1000 recipients | Active district list cached 600s | 10s socket; **0 retries** (durable `sending` claim prevents duplicates); 20 sends/15m DB limit | Returns `accepted`/`rejected`/`delivery_unknown`; HTTP 403 deletes blocked subscriber | `"Delivery is uncertain. Inspect Telegram before composing another notice..."` (`AdminNotifications.jsx:5-11`) |
| **OSM Standard Raster Tiles** `tile.openstreetmap.org/{z}/{x}/{y}.png` | `frontend/src/mapBasemap.js:2,15` (all 5 Leaflet maps) | Browser-direct on map view (`referrerPolicy: 'origin'`) | Browser HTTP cache only | **0 retries**; first `tileerror` immediately removes tile layer (`mapBasemap.js:17-23`) | Displays `BASEMAP_NOTICE`; vector overlays stay active | `"Background tiles are unavailable. Geographic overlays and coordinate selection remain usable; a missing background does not establish flood absence."` (`mapBasemap.js:4`) |

---

## 4. Risk Index — Verbatim Extraction

Source files: `backend/app/risk.py` (662 lines) and `backend/app/regional_thresholds.py` (148 lines), backed by `data/reference/karnataka_rain_climatology_v1/climatology.json` (669 land nodes from 30-year 1995–2024 IMD Pune `0.25°` daily gridded rainfall; bilinear land-renormalised lookup, `regional_thresholds.py:72-95`).

### 4.1 Band Boundaries, Flooring & Modes

| Rule | Verbatim Definition | `file:line` |
|---|---|---|
| Band boundaries (`LEVELS`) | `>= 6` → `'severe'`, `>= 4` → `'high'`, `>= 2` → `'moderate'`, `>= 0` → `'low'` | `risk.py:52, 69-70` |
| Score flooring | `score = max(0, sum(f['points'] for f in factors))` (floors negative steep-terrain points at 0) | `risk.py:164` |
| Missing rain rule | If `rain24.status != 'available'` → `level='unavailable', score=None, partial=True` (HTTP 503 on `/api/risk`) | `risk.py:161-163, 644` |
| Partial rule | `partial = any(f['status'] == 'unavailable' for f in factors)`. Note: `history` outside Udupi uses `status='no_data'` (not `'unavailable'`), so non-Udupi points do **not** trigger `partial=True` for missing history. | `risk.py:145-146, 166` |
| Statewide Grid (`/api/risk/grid`) | 256 cells at `0.25°` (`~28 km`) inside Karnataka; `point_detail=False` → Flood = `rain24 + rain5d` (**max 6**). | `risk.py:37, 169-176, 371-402` |
| Area Screen (`/api/risk/area`) | `7×7` cells at `0.05°` (`~33 km`), `point_detail=True, include_river=False`, `report_radius_km=2.5` → Flood = `rain24 + rain5d + terrain + history` (**max 9**); Drainage = `min(rain24,2) + intensity + reports + terrain` (**max 8**). | `risk.py:44-46, 169-176, 425-470` |
| Point Detail (`/api/risk`) | `point_detail=True, include_river=True`, `report_radius_km=1` → Flood = `rain24 + rain5d + river + terrain + history` (**max 12**); Drainage = `min(rain24,2) + intensity + reports + terrain` (**max 8**). | `risk.py:169-176, 565-610` |
| Climatology regimes (`rain_regime`) | `>= 3000 mm/yr`: `'very wet (Western Ghats / coast)'`; `>= 1500`: `'wet (Malnad / coast)'`; `>= 800`: `'moderate'`; `< 800`: `'dry interior'`. | `regional_thresholds.py:17-24` |

### 4.2 Verbatim Factor Table

| Factor ID & Label | Used In | Thresholds & Formula (Verbatim) | Points (Range) | Exact `file:line` |
|---|---|---|---|---|
| `rain24` — Forecast rain, next 24 h (mm) | Flood (all); Drainage (capped at `min(pts, 2)`) | **Local IMD 1995–2024 Gumbel climatology** (active when `climatology.json` loads):<br>• `t1 = max(15.6, 0.25 * rl2_1d)` → **1 pt**<br>• `t2 = max(35.0, 0.5 * rl2_1d, t1)` → **2 pts**<br>• `t3 = max(50.0, rl2_1d, t2)` → **3 pts**<br>• `t4 = max(64.5, rl5_1d, t3)` → **4 pts**<br>• `< t1` → **0 pts**<br>**Fallback (`local is None`, statewide IMD)**: `>= 204.5` (4, extremely heavy), `>= 115.6` (3, very heavy), `>= 64.5` (2, heavy), `>= 15.6` (1, moderate), `>= 0` (0, light or none). | Flood: `0–4`<br>Drainage: `0–2` | `risk.py:53, 73-74, 82-112, 171`; `regional_thresholds.py:98-104` |
| `rain5d` — Rain in the past 5 days (mm) | Flood (all) | **Local climatology**: `p1 = max(50.0, 0.5 * rl2_5d)` → **1 pt**; `p2 = max(100.0, rl2_5d, p1)` → **2 pts**; `< p1` → **0 pts**.<br>**Fallback (`local is None`)**: `>= 150` → **2 pts**; `>= 50` → **1 pt**; `< 50` → **0 pts**. | `0–2` | `risk.py:96-105`; `regional_thresholds.py:107-111` |
| `intensity` — Peak hourly rain, next 24 h (mm/h) | Drainage (Area & Point) | **Uniform statewide (not regionally adjusted)**: `>= 20` → **2 pts**; `>= 10` → **1 pt**; `< 10` → **0 pts**. | `0–2` | `risk.py:106-112, 171` |
| `river` — River flow, next 4 days (m³/s) | Flood (Point only) | GloFAS v4 snapped to `0.05°`; Gumbel MoM on 2015–2024 annual maxima (`>= 8` complete years with `>= 300` days): `alpha = sd*sqrt(6)/pi`, `mu = mean - 0.5772156649*alpha`, `rl(T) = mu - alpha*ln(-ln(1 - 1/T))`.<br>• `rl2 < 1` → **0 pts** ("No significant modelled river")<br>• `peak >= rl5` → **3 pts**; `peak >= rl2` → **2 pts**; `< rl2` → **0 pts**. | `0–3` | `risk.py:49, 115-125, 179-185, 535-563` |
| `terrain` — Ground shape and height (m) | Flood & Drainage (Point & Area) | 3×3 Copernicus GLO-90 stencil at `±0.01°` (~1.1 km). Horn slope `slope_deg`, Topographic Position Index `tpi_m = e - mean(8 neighbours)`:<br>• `coastal_lowland = (e < 10.0 or (e < 30.0 and min(z) < 10.0)) and slope_deg < 2.0` → **+1**<br>• `hollow = tpi_m <= -5.0 and slope_deg < 3.0` → **+1**<br>• `steep = slope_deg >= 5.0` → **−1** ONLY if neither `coastal_lowland` nor `hollow` (`not coastal_lowland and not hollow`); otherwise `int(coastal_lowland) + int(hollow)`. | `−1` to `+2` (`max_points=2`) | `risk.py:128-141, 173-175, 405-432`; `regional_thresholds.py:114-148` |
| `history` — Mapped historical flood within 1 km | Flood (Point & Area) | GFD V1 Udupi polygons (`event_2728` Sep 2005, 33 px; `event_3551` Sep–Oct 2009, 23 px). Outside Udupi → `status='no_data'` (**0 pts**). Inside Udupi → Haversine `<= 1000 m` to polygon ring-vertex average → **1 pt** (`'yes'`), else **0 pts** (`'no'`). | `0–1` | `risk.py:144-149, 174, 276-295` |
| `reports` — Approved flooding/drainage reports (72 h) | Drainage (Point `1 km`; Area `2.5 km`) | PostGIS `ST_DWithin` on `citizen_reports` (`state='APPROVED'`, `demonstration=:demo`, `event_type IN ('flooding','waterlogging','drainage_blockage')`, `reviewed_at > now() - 72h`):<br>• `count >= 3` → **2 pts**; `count >= 1` → **1 pt**; `0` → **0 pts**. DB error → `status='unavailable'` (**0 pts**, `partial=True`). | `0–2` | `risk.py:46, 152-157, 175, 298-315` |

*Note on `backend/app/drainage.py`: Serves a static `3 km × 3 km` Udupi research viewer (`data/processed/udupi_drainage_gis_v1`: GLO-30 DEM, offline Horn slope, ESA WorldCover 10 m, and OSM Overpass drain query with **0 mapped features**). It performs zero dynamic computation and is **not** connected to `risk.py`.*

---

## 5. Model Artifacts & Reproducibility

Both models are stored as portable **JSON** artifacts (no `.pkl`/`.joblib` files).

| Property | `rainfall_logistic_v1` | `river_flood_v1` |
|---|---|---|
| **Artifact files** | `backend/models/rainfall_logistic_v1/model.json` (1,496 B, SHA-256 `f3fa9b53...`) + `metadata.json` (6,891 B) | `backend/models/river_flood_v1/model.json` (12,588 B; single file; lacks `trained_at`, `sklearn_version`, `model_sha256`) |
| **Serving code** | `backend/app/rainfall_outlook.py` + `rainfall_features.py` (`GET /api/ai/rainfall-outlook`; not wired into Home UI) | `backend/app/river_flood_model.py` + `river_flood_features.py` (embedded in `GET /api/river-forecast` on `/flood-map`) |
| **Model & features** | `StandardScaler + LogisticRegression(C=1, class_weight='balanced', random_state=7)`; 8 weather/season features; Kundapur & Mangaluru only | Per-river `StandardScaler + LogisticRegression(C=1.0, class_weight='balanced', random_state=7)` + train-only F1 threshold + 2023–2025 `live_rain_scale`; 8 upstream catchment rain/season features; 6 rivers (**5 served**, `ghataprabha_gokak` gated off as `not_used`) |
| **Splits & holdout metrics** | Train 2023–2024 (5,842 rows, 113 pos), 4d embargo (38 rows), Test 2025 (2,888 rows, 96 pos): **TP=88, FP=519, FN=8, TN=2273 → P=0.145, R=0.917, F1=0.250** (always-below baseline: 0/0/0) | Train 1997–2015 (6,910 d/river), Test 2016–2021 (2,192 d/river):<br>• Krishna (Kudachi): 34 pos · AI `0.706/0.706/0.706` vs Rule `0.618/0.618/0.618` (**AI**)<br>• Ghataprabha (Gokak): 40 pos · AI `0.600/0.450/0.514` vs Rule `0.656/0.525/0.583` (**Rain rule**)<br>• Kabini (Nanjangud): 28 pos · AI `0.765/0.464/0.578` vs Rule `0.636/0.250/0.359` (**AI**)<br>• Netravati (Bantwal): 41 pos · AI `0.690/0.488/0.571` vs Rule `0.400/0.439/0.419` (**AI**)<br>• Tungabhadra (Hampi): 40 pos · AI `0.500/0.775/0.608` vs Rule `0.500/0.400/0.444` (**AI**)<br>• Kali (Dandeli): 29 pos · AI `0.762/0.552/0.640` vs Rule `0.471/0.552/0.508` (**AI**)<br>All 6 match prompt §2.4 to two decimal places. |
| **Training code in HEAD?** | **Yes (tracked):** `scripts/train_rainfall_outlook.py`, `scripts/validate_saved_rainfall.py` | **Yes (tracked):** `scripts/train_river_flood_model.py`, `scripts/build_karnataka_river_points.py` |
| **Training data reproducible from git?** | **External/gitignored.** Present locally only via symlinks `data/raw` & `data/working` → `/home/pioneer/Projects/FloodPrediction/data/*` (SHA-256 checksummed in `metadata.json`). Fresh clone must re-fetch ERA5. | **External/gitignored and absent locally** (`data/tmp/river_flood_model_v1/` not on disk). Retraining requires live OSM Overpass + Open-Meteo ERA5 / Historical Forecast / GloFAS fetches. |
| **Pinned ML stack?** | Yes: `numpy==2.5.3`, `scikit-learn==1.8.0` (`backend/requirements.txt:13-14`, matches `metadata.json:68`). | Yes (`backend/requirements.txt:13-14`), though `river_flood_v1/model.json` does not record the training library versions. |

*(The Phase 12 research/NO-GO scripts were removed into tag `archive/research-2026-10-16`, while the active model training scripts remain in HEAD.)*

---

## 6. Secrets Audit

*(Variable names and file locations only — zero secret values read or printed.)*

### 6.1 Files on Disk & Git History
- **Untracked local file (gitignored via `.gitignore:2`):** `./.env` (exists on disk; never tracked in Git; not opened). No `.env` exists under `deploy/`, `backend/`, or `frontend/`.
- **Tracked templates:** `deploy/env.example`, `backend/.env.example`.
- **Tracked public CA certificate (not a secret):** `backend/app/certs/emsign-root-ca-g1.pem` (public root CA).
- **Tracked files scan:** **CLEAN** — zero hardcoded production credentials, tokens, API keys, or default passwords. Only placeholder templates, key-shape regexes (`admin_place.py:146`, `ShelterNavigation.jsx:7`, `adminMapProvider.js:8`), and explicitly labelled synthetic test fixtures (`'AIza' + 'T'*35`). Admin provisioning rejects default/weak passwords (`provision_shelter_admin.py:13-15`, 16–128 chars required).
- **Git history scan (`git log --all`):** **CLEAN** — zero matches for Telegram bot tokens (`[0-9]{8,10}:[A-Za-z0-9_-]{35}`), AWS IAM access-key prefixes, provider secret-key prefixes (`sk-`), GitHub PATs (`ghp_`), or committed `.env` files across all commits.
- **Production frontend bundle (`frontend/dist/`):** **CLEAN** — zero embedded API keys, bot tokens, or passwords found in `dist/assets/index-*.js`.

### 6.2 Secret / Credential Environment Variables Inventory

| Variable Name | Classification | Declared / Consumed Locations |
|---|---|---|
| `DATABASE_URL` | Secret (DB URL w/ reader password) | `backend/.env.example:4`, `location_database.py:59`, `deploy/docker-compose.yml:55` (stripped from Vite) |
| `LOCATION_DIRECTORY_ADMIN_URL` | Secret (DB owner URL) | `backend/.env.example:6`, `alembic/env.py:16`, `deploy/setup.sh:45` (stripped from runtime app & Vite) |
| `SHELTER_DATABASE_URL` | Secret (DB URL w/ app password) | `backend/.env.example:9`, `shelters.py:80`, `deploy/docker-compose.yml:56` (stripped from Vite) |
| `MAINTENANCE_PASSWORD`, `READER_PASSWORD`, `APP_PASSWORD` | Secrets (deploy-generated DB role passwords) | `deploy/setup.sh:21-25`, `deploy/docker-compose.yml:20-22`, `deploy/db-init/20-floodpulse-roles.sh:5-6` |
| `TELEGRAM_BOT_TOKEN` | Secret (bot credential) | `deploy/env.example:14`, `backend/.env.example:19`, `telegram_delivery.py:32`, `deploy/telegram_webhook.py:17` |
| `TELEGRAM_WEBHOOK_SECRET` | Secret (webhook header token) | `deploy/env.example:17`, `telegram_subscriptions.py:42`, `deploy/telegram_webhook.py:17` |
| `TELEGRAM_DESTINATIONS` | Sensitive (private chat IDs JSON) | `deploy/env.example:16`, `backend/.env.example:20`, `telegram_delivery.py:33` |
| `OPENROUTESERVICE_API_KEY` | Secret (server routing key) | `deploy/env.example:12`, `routing.py:116,143` |
| `MAPTILER_GEOCODING_KEY` | Secret (optional server geocoding key) | `backend/app/home_geocoding.py:56` (not listed in `env.example`) |
| `GOOGLE_MAPS_EMBED_API_KEY` | Public-restricted browser key | `deploy/env.example:9`, `routing.py:127` (served via `/api/navigation/embed`) |
| `MAPTILER_PUBLIC_KEY` / `VITE_MAPTILER_PUBLIC_KEY` | Public-restricted browser key | `deploy/env.example:11`, `admin_place.py:154` (admin-auth gated), `adminMapProvider.js:4` |

*(Non-secret config vars also present: `FLOODPULSE_DOMAIN`, `FLOODPULSE_ORIGIN`, `SHELTER_PUBLIC_ORIGIN`, `SHELTER_COOKIE_SECURE`, `SHELTER_DIRECTORY_MODE`, `LOCATION_DIRECTORY_BACKEND`, `TELEGRAM_BOT_USERNAME`, `FLOODPULSE_ADDRESS_LOOKUP`, `VITE_MAP_BASEMAP`, rate-limit/cache-dir vars.)*

---

## 7. Test Inventory, Verified Runs & CI Status

- **CI Status:** **None configured.** No `.github/workflows/`, `.gitlab-ci.yml`, `Jenkinsfile`, or `.circleci/` exists.

| Suite | Files | Count (Static / Executed) | Observed Result (2026-12-20) |
|---|---|---|---|
| `backend/tests/` + `tests/` (pytest offline unit/API/launcher) | 37 + 6 = 43 files | **799 executed** (1 deselected: `test_real_training_reproduction_chronological_split_and_actual_metrics`) | **799 passed**, 1 deselected, 1 Starlette/httpx warning (177.30s) |
| `backend/integration_tests/` (disposable PostGIS) | 9 files | 62 test functions | Not executed in Phase 0 (opt-in PostGIS suite; requires `LOCATION_DIRECTORY_ADMIN_URL`) |
| `frontend/src/*.test.jsx` (Vitest + Testing Library + jsdom) | 37 files | **330 executed** | **37 files / 330 passed** (84.94s). *Note: stderr logs React DOM-nesting warning in `PublicShelters` (`<Popup>` `<div>/<h3>/<p>` nested inside `<p className="shelter-limits">` during `Shelters.test.jsx`).* |
| `frontend/tests/*.spec.*` (Playwright) & `scripts/verify_mvp_e2e.py` | 24 spec files | 83 test cases | Not executed in Phase 0 (per `update.md` 2026-12-07, `risk-features.spec.js` passed 3/3; pre-existing `mvp-e2e.spec.js` and `reports.spec.js` have stale UI selectors) |
| Frontend production build (`cd frontend && npm run build`) | Vite 7.3.6 | 88 modules | **Clean build** (6.86s; Vite >500 kB chunk advisory on `index-*.js`) |

---

## 8. Reproduction of Defects D1–D5

**Live-site access note:**
- Live browser inspection of `https://floodpulse-smvitm.duckdns.org` via the `browser` subagent was **BLOCKED** because Chrome remote debugging was not active (`/home/pioneer/.config/google-chrome/DevToolsActivePort` ENOENT).
- Direct `curl -sI --max-time 15 https://floodpulse-smvitm.duckdns.org/` also **timed out** (exit code 28) after DNS resolved `16.176.0.72` (`ec2-16-176-0-72.ap-southeast-2.compute.amazonaws.com`).
- Accordingly, **live production runtime behavior is UNVERIFIED from this machine**; every verdict below is **code-verified at HEAD `24e2186`** and explicitly distinguishes code truth from live observation.

| Defect | Verdict (Code-Verified at HEAD) | Exact Mechanism & Evidence (`file:line`) |
|---|---|---|
| **D1 — First-run IP geolocation catastrophe** | **CONFIRMED (Critical)** | On Home mount (`App.jsx:52`, `useHomeGeolocation.js:107`), GPS is requested automatically. On denial, timeout (10 s), unavailable, or coarse (>10 km) fix, `networkFallback()` (`useHomeGeolocation.js:46-57`) calls `https://api.bigdatacloud.net/data/reverse-geocode-client?localityLanguage=en` (IP geolocation). Validation at `useHomeGeolocation.js:22` checks ONLY `abs(lat)<=90, abs(lon)<=180` — **zero Karnataka bbox/polygon or country check** (`classifyCoverage` is called only for `kind==='gps'`). The foreign IP coordinate flows directly into `/api/weather` (`location_weather.py:21-33` has no Karnataka check → renders foreign temperature/weather), while `/api/official/warnings` (`official.py:390-391`) and `/api/risk` (`risk.py:567`) return HTTP `422 "Point is outside Karnataka"`, rendering `"Official warnings could not be checked: Point is outside Karnataka"` (`OfficialWarnings.jsx:38,54`), `"Risk unavailable: Point is outside Karnataka"` (`RiskPanel.jsx:47`), and `"Your location is only a network estimate"` (`RiskAreaDashboard.jsx:34`). |
| **D2 — Shared layout block mounted on wrong routes** | **CONFIRMED (DOM / SSR / Scraper) · NUANCED (Visual CSS)** | `App.jsx:68-76` mounts `<div className="wireframe-workspace">` containing `WeatherLocationSelector` (`"Location & map"`) and `PublicShelters` (`"Open shelters near you"`) on **`/shelters`, `/flood-map`, `/how-it-works`, `/model-performance`, and `/privacy`** (excluded only on `/`, `/report`, `/alerts`, `/admin`). On `/privacy`, `/model-performance`, `/how-it-works`, and `/flood-map`, the subtrees are marked `hidden={!selectorPage}` / `hidden={!sheltersPage}` (`App.jsx:69,72`) and hidden via CSS (`styles.css:363,670`, `OneScreen.css:413`), and `active={false}` prevents API fetches. However, the full DOM markup (including `PublicShelters` and `OfficialHelp`) is still rendered in the DOM before the route's main component (explaining why DOM/text/a11y/HTML inspections see it above `/privacy` and `/model-performance` content). |
| **D3 — Map basemap unavailable** | **CONFIRMED (Fragile Code Design); Live Production UNVERIFIED** | `frontend/src/mapBasemap.js:2,6-25` uses a single OSM tile host (`tile.openstreetmap.org`) with `referrerPolicy: 'origin'` and **zero-tolerance first-error teardown**: on the very first `tileerror` from any single tile (transient blip, OSMF IP/network/proxy block, or `VITE_MAP_BASEMAP !== 'osm'`), `mapBasemap.js:17-23` permanently removes the entire tile layer with **no retry and no fallback**, rendering `BASEMAP_NOTICE` (`"Background tiles are unavailable..."`) on all 5 map instances. On `/flood-map`, district GeoJSON polygons still render; on Home/Shelters/Report, if OSM fails, there is no Karnataka outline fallback. Live production tile status could not be checked because HTTPS timed out. |
| **D4 — Disclaimer saturation** | **CONFIRMED (DOM + Per-Page Volume); NUANCED (Footer)** | The global footer (`App.jsx:85`) renders **1 visible** disclaimer per page, but puts **2 sibling spans in the DOM** (`.footer-long` and `.footer-short`, both containing `"experimental, not an official warning"`), which text extractors read as duplicated. Across routes, disclaimers also repeat heavily in page chrome: `/` has 4 visible + 4 popup instances; `/flood-map` has 10 total; `/privacy` has 6; `/shelters` and `/alerts` have 4–5 each. Separately, a **contract violation** exists in `frontend/index.html:7` (`<meta name="description">` says `"verified shelters with safe routes"`). |
| **D5 — Shelters dead-end empty state** | **PARTLY CONFIRMED / NUANCED** | `PublicShelters.jsx:210` renders `"No currently verified open shelters are available in this directory."` Contrary to a pure dead end, it **does** immediately promote `<OfficialHelp prominent />` (`PublicShelters.jsx:214`, `OfficialHelp.jsx:7-16`), which shows **`112`** and **`080-1070`** (Karnataka SEOC) plus a Limitations popup. However, it offers **no** nearest police station, fire station, PHC/CHC, or district control room fallback from OSM (WS1's target enhancement), and on mobile phones `<OfficialHelp>` sits behind a separate `"Help"` tab (`PublicShelters.jsx:216`). |

---

## 9. Hosting & Egress Constraints (Static Public IP Finding)

- **DNS lookup (`dig +short floodpulse-smvitm.duckdns.org`):** `16.176.0.72`
- **Reverse DNS (`dig -x 16.176.0.72 +short`):** `ec2-16-176-0-72.ap-southeast-2.compute.amazonaws.com.` (AWS EC2 in **Sydney, `ap-southeast-2`** — note this differs from `docs/AWS_HOSTING.md:22`, which describes AWS Lightsail in Mumbai `ap-south-1`, and `docs/AZURE_HOSTING.md`, which describes Azure Central India).
- **HTTPS reachability (`curl -sI --max-time 15 https://floodpulse-smvitm.duckdns.org/`):** **Timed out** (exit 28) — instance may be stopped, firewalled, or unreachable from this network.
- **Static Public IP Status:** **UNVERIFIED — needs operator confirmation.**
  - Using DuckDNS does *not* by itself rule out a static IP (`docs/AWS_HOSTING.md:31,34-41` explicitly instructs attaching a Lightsail Static IP and pointing DuckDNS at it).
  - However, reverse DNS `ec2-16-176-0-72.ap-southeast-2.compute.amazonaws.com` does not distinguish an AWS Elastic IP (static) from an ephemeral EC2 public IP (which changes on stop/start).
  - **What would verify it:** Operator check in the AWS Console (EC2 → Network & Security → Elastic IPs, or Lightsail → Networking → Static IPs) confirming whether `16.176.0.72` is an allocated Static/Elastic IP (and whether the server is still running or moving regions, e.g., to `ap-south-1`).
- **IMD API Implication (§6.2):**
  - `api.imd.gov.in` requires an `X-API-KEY` bound to a **static public IP** (plus JWT via `POST /api/oauth/token.php`, 1-hour expiry). Do not register an ephemeral IP.
  - **Important finding:** FloodPulse **already** ingests structured IMD 5-day district warnings AND 3-hour district nowcasts via `https://reactjs.imd.gov.in/geoserver/wfs` (`backend/app/official.py:44-48`) without IP whitelisting (not HTML scraping). The official `api.imd.gov.in` REST API is still valuable for SLA/stability once a static IP is confirmed, while GeoServer WFS serves as a verified, working fallback.

---

## 10. Audit-vs-Repo Reconciliation (§2 & G1–G10 vs HEAD `24e2186`)

| Prompt Claim | Status at HEAD `24e2186` | Verified Evidence |
|---|---|---|
| **§2.1 SSR route shells** | **REFUTED** | Pure client-side React SPA (`static_site.py:26-35` serves static `index.html` with empty `<div id="root">`). |
| **§2.1 Admin cookie (30m idle / 8h expiry), rate-limited login, audit log** | **CONFIRMED** | `shelters.py:117,125-127`, `shelter_security.py:81-99`, 5 append-only audit tables. |
| **§2.1 Telegram bot (`/start floodpulse <district>`, `/mydistricts`, `/stop`), admin-gated** | **CONFIRMED** | `telegram_subscriptions.py`, `district_alerts.py`, `notifications.py:315`. |
| **§2.1 Background jobs implied by timestamps** | **REFUTED** | Zero background jobs (`main.py:35`); on-demand TTL caches + frontend polling. |
| **§2.2 Routes exist (`/`, `/how-it-works`, `/model-performance`, `/flood-map`, `/alerts`, `/report`, `/shelters`, `/privacy`, `/admin`)** | **CONFIRMED** | `App.jsx:19-29` (plus `/weather` redirect to `/`). |
| **§2.3 Data sources (Open-Meteo, IMD, SACHET, GFD, IFI+ERA5, Citizen reports)** | **CONFIRMED + MORE** | HEAD also includes **IMD Pune 1995–2024 `0.25°` gridded rainfall climatology** (`karnataka_rain_climatology_v1`), **Copernicus GLO-30 + ESA WorldCover** (`udupi_drainage_gis_v1`), OSM Nominatim, BigDataCloud, ORS, optional MapTiler, and archived Sentinel-1/CHIRPS research references. |
| **§2.4 River model (6 rivers, 5 AI + 1 Rain rule) & Rainfall model (14% P, 92% R, 0.25 F1)** | **CONFIRMED** | Exact match to `backend/models/river_flood_v1/model.json` and `rainfall_logistic_v1/metadata.json`. |
| **§2.4 Risk index uses uniform IMD thresholds & raw elevation** | **REFUTED (STALE)** | HEAD `24e2186` replaced uniform thresholds with local IMD 1995–2024 Gumbel `rl2_1d`/`rl5_1d`/`rl2_5d` thresholds and replaced flat `<10 m` elevation with 3×3 GLO-90 Horn slope + TPI (`regional_thresholds.py`). |
| **§2.7 Licensing: FABDEM CC BY-NC-SA 4.0 & GFD CC BY-NC 4.0** | **PARTLY TRUE** | **GFD (`CC BY-NC 4.0`) IS in use** at runtime (`udupi_flood_spatial_v1`, `risk.py:59`). **FABDEM is NOT in the repo** (`udupi_drainage_gis_v1` already uses Copernicus GLO-30 `2024_1`, which allows commercial use with attribution). |
| **G1 — Drainage risk lacks drainage features** | **CONFIRMED** | `risk.py` drainage uses `rain24`, `intensity`, `reports`, and 1.1 km GLO-90 `terrain` only. `udupi_drainage_gis_v1` is a 3×3 km static viewer (0 OSM drains) unwired from `risk.py`. |
| **G2 — No terrain or climate zoning** | **PARTLY ADDRESSED IN HEAD** | Local 1995–2024 IMD `0.25°` Gumbel thresholds + 4 rain-regime labels already drive `rain24` and `rain5d` (`regional_thresholds.py`). **Still missing:** data-derived taluk-level 4-zone clustering (Coastal/Malnad/North Interior/South Maidan), zone-percentile hourly `intensity` thresholds (still uniform 10/20 mm/h), zone map layer, and forecast-to-gauge bias correction. |
| **G3 — Elevation is absolute, not relative** | **PARTLY ADDRESSED IN HEAD** | Upgraded from flat `<10 m` to 3×3 `±0.01°` (~1.1 km) Horn slope + TPI (`regional_thresholds.py:114-148`). **Still missing:** 30 m bare-earth DEM, HAND (Height Above Nearest Drainage), and street-level urban relief. |
| **G4 — No inundation output** | **CONFIRMED** | Point/grid risk index only; no modelled water depth, inundation extent tiles, or road-cut output. |
| **G5 — Label pipeline doesn't scale; Sentinel-1 unused** | **CONFIRMED (with prior research)** | Citizen reports remain small-volume moderated inputs. Sentinel-1 pilot manifests exist in `data/reference/` (`belagavi_2019_sentinel1_calibration_v1`, `karnataka_sentinel1_pilot_v2`), and `scripts/requirements-earthengine.txt` is pinned, but no statewide multi-event label factory or segmentation model is built. |
| **G6 — GloFAS bias / no CWC or KSNDMC gauges** | **CONFIRMED** | No KSNDMC or CWC/India-WRIS gauge ingestion exists. |
| **G7 — 6 river points only** | **CONFIRMED** | `data/reference/karnataka_river_points_v1/points.json` has 6 accepted points (5 AI-served + 1 rain-rule). |
| **G8 — Reservoir releases absent** | **CONFIRMED** | No KWRIS, KBJNL, or NWDP reservoir data ingested. |
| **G9 — No probabilistic/uncertainty output** | **PARTLY TRUE** | `/api/river-forecast` **does** already fetch the 50-member GloFAS ensemble and computes ensemble share above 2-yr/5-yr levels (`river_forecast.py`), but the Risk Index (`risk.py`) and Home UI surface only categorical bands (`Low`/`Moderate`/`High`/`Severe`) with no uncertainty spread. |
| **G10 — Monolingual English** | **CONFIRMED** | Zero i18n (`frontend/index.html:2` `lang="en"`); no Kannada UI strings. |

---

## 11. Conflicts with `AGENTS.md` & Existing Controls to Reconcile

These concrete conflicts must be resolved explicitly during the respective workstreams (never silently bypassed):

1. **Map tile fallback chain (WS1) vs `docs/MAP_TILE_POLICY.md`:**
   - `docs/MAP_TILE_POLICY.md:33-52`, `frontend/src/mapBasemap.test.jsx`, and `frontend/tests/ui-repair.spec.js` explicitly prohibit automatic tile-provider switching and retries (noting CARTO API-key requirements and OSM France's ban on authenticated/admin pages).
   - **Reconciliation needed in WS1:** Choose a ToS-compliant secondary raster/static provider (or self-hosted low-zoom Karnataka raster + inline Karnataka district SVG outline from already-bundled `karnatakaHomeBoundary.json` / `flood-map/districts`), update `docs/MAP_TILE_POLICY.md`, disclose any new host in `PrivacyTerms.jsx:15`, and update the two tile-policy tests.
2. **District chooser triggering weather/risk (WS1) vs `backend/app/locations.py:31`:**
   - All 31 NIC districts currently enforce `representative_point is None` (`locations.py:31`, tested in `LocationDirectorySelector.test.jsx`, `HomeEmergencyDashboard.test.jsx`, `fullscreen.spec.js`) so selecting a district **never invents a coordinate**.
   - **Reconciliation needed in WS1:** Either (a) district choice scopes IMD warnings, Flood Map, Shelters, Alerts, and prompts picking a verified locality/map tap for point weather/risk, OR (b) explicitly add reviewed, provenance-tracked OSM district-HQ settlement nodes (ODbL 1.0) in a new `karnataka_location_directory_v3` with updated contracts and tests — never fabricated centroids.
3. **Kannada default (WS8) vs official "as issued" warnings & viewport/test contracts:**
   - `backend/app/official.py:55` and `docs/decisions/2026-10-13_MVP_PRIORITIES.md:19` forbid altering official IMD/SACHET alert text; auto-translating alert bodies violates this (translate UI chrome only, or clearly tag any summary translation as unofficial).
   - Keep canonical NIC district IDs and `/start floodpulse <district>` command tokens unchanged; verify `1366×768` single-screen desktop fit (`home-viewport.spec.js`) under wider Kannada typography.
4. **Pre-existing contract bug in `frontend/index.html:7`:**
   - Meta description currently says `"verified shelters with safe routes"`, which directly violates `AGENTS.md:17` and `PrivacyTerms.jsx:29` (*"Routes are not verified flood-safe"*). Fix in WS1.
5. **Pre-existing DOM-nesting warning in `PublicShelters.jsx:214`:**
   - `<Popup>` (renders `<div>`/`<h3>`/`<p>`) is nested inside `<p className="shelter-limits">`, emitting React hydration warnings in `Shelters.test.jsx`. Fix in WS1.
6. **`PrivacyTerms.jsx` synchronization:**
   - `PrivacyTerms.jsx:6-7` requires mirroring actual code behavior; it currently omits optional MapTiler (`admin_place.py`, `home_geocoding.py`) and IMD/NDMA in the Privacy tab. Update alongside WS1/WS6 changes.
7. **WS2/WS3 scoping given HEAD `24e2186`:**
   - WS3 should build on (and document continuity with) the existing `data/reference/karnataka_rain_climatology_v1` IMD 1995–2024 dataset rather than discarding it, deciding explicitly whether to replace Gumbel return-level local thresholds with 4-zone empirical percentiles (P90/P95/P99) or combine taluk-clustered zones with the gridded climatology.

---

## 12. Open Human Decisions & Actions Required

1. **Phase 0 Gate Acknowledgement:** Confirm the discovery findings and approve starting WS1 and WS2 (including the WS1 reconciliations for tile policy and district-vs-locality selection, and WS3's relationship to HEAD's existing IMD 1995–2024 `regional_thresholds.py`).
2. **Static Public IP & Production Server Confirmation:** Verify in AWS whether `16.176.0.72` (`ap-southeast-2`) is a static Elastic IP or ephemeral, and whether production is currently running (HTTPS timed out during Phase 0) or moving to `ap-south-1` / Azure. This gates IMD official REST API registration (`docs/outreach/IMD_API_REGISTRATION_NOTE.md`).
3. **Institutional Outreach (Long Lead Time):**
   - Review, complete placeholders (faculty guide, principal, student names, letterhead), and send `docs/outreach/KSNDMC_DATA_REQUEST_DRAFT.md` to `dmc.kar@nic.in`.
   - Register at `https://api.imd.gov.in/public` once a static public IP is confirmed (`docs/outreach/IMD_API_REGISTRATION_NOTE.md`).
   - Optionally register for India-WRIS / CWC observed gauge access for the 6 validated river points (§6.5).
4. **Commercial vs Non-Commercial Licensing Decision (`LICENSING.md`):**
   - Current runtime uses GFD V1 (`CC BY-NC 4.0`, non-commercial). Confirm whether FloodPulse is strictly non-commercial (student/public-good) or must preserve commercial eligibility — which determines DEM choice in WS2/WS4 (Copernicus GLO-30 / CartoDEM vs FABDEM `CC BY-NC-SA 4.0`) and whether GFD must eventually be replaced by Sentinel-1 extents.
5. **Google Earth Engine / GCP Credentials (for WS5):**
   - Confirm GCP project ID / Earth Engine account and GCS bucket when ready for WS5 (the Data Agent Kit plugin is currently unconfigured; not needed for Phase 0 or WS1, but relevant before WS5).
6. **Kannada Native-Speaker Reviewer (for WS8):**
   - Identify a native Kannada reviewer to verify citizen-facing risk explanations and emergency copy before shipping WS8.
