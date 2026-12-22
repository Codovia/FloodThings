# FloodPulse Statewide Flood-Risk Screening Method (`flood_grid_v2`)

> This is a rule-based screening index at ~28 km resolution. It identifies areas where rainfall, terrain, antecedent wetness and river state combine into elevated flood risk. It does not predict flooding at a specific address, it is not a calibrated probability, and it is not an official warning. The river term is modelled GloFAS flow, not observed water level.

## 1. Overview

- **`method_version`**: `flood_grid_v2`
- **Coverage**: All 31 districts of Karnataka across **256 grid areas** (`0.25° × 0.25°`, roughly `28 km × 28 km`).
- **Horizon**: Next 3 days (`Day 1`, `Day 2`, `Day 3`) via `GET /api/flood-risk/v1/statewide?day=1|2|3` and `GET /api/flood-risk/v1/cell?lat=&lon=&day=`.
- **Unit of prediction**: An **area** (~28 km grid cell), never a street, neighbourhood, or building.
- **No probabilities / no drainage terms**: Outputs a transparent additive rule-based score (`0–15`) mapped to four bands (`Low`, `Moderate`, `High`, `Severe`). Urban stormwater/drainage terms are intentionally excluded from this index.
- **Missing data contract**: Any cell missing required rainfall, terrain, or zone inputs returns `status: "unavailable"` with an explicit `reason` — never a default `"Low"`.
- **Official warnings stay separate**: IMD district warnings, IMD's official 24-hour rainfall categories (`heavy ≥ 64.5 mm`, `very heavy ≥ 115.6 mm`, `extremely heavy ≥ 204.5 mm`), and NDMA SACHET alerts are displayed separately and attributed to their issuing agencies. They do not drive the `flood_grid_v2` score.
- **Existing 6-river AI model preserved**: The statewide screening grid sits alongside — and does not replace — the validated 6-river AI flood model (`backend/app/river_forecast.py`).

## 2. Four Rainfall Zones (`karnataka_zones_v1`)

All 31 Karnataka districts are assigned to one of four rainfall zones (`3 + 4 + 13 + 11 = 31` unique districts; `backend/app/zones.py`):

| Zone | Nominal annual range | Districts | IMD 0.25° nodes | 1995–2024 mean annual | SW monsoon (JJAS) share |
| --- | --- | --- | ---: | ---: | ---: |
| `coastal` | 3,000–4,000 mm | Uttara Kannada, Udupi, Dakshina Kannada (3) | 25 | 3,179.3 mm | 85.3% |
| `malnad` | 1,500–3,000 mm | Kodagu, Chikkamagaluru, Shivamogga, Hassan (4) | 36 | 1,553.8 mm | 74.4% |
| `north_interior` | 500–700 mm | Belagavi, Bagalkot, Vijayapura, Kalaburagi, Bidar, Yadgir, Raichur, Koppal, Gadag, Dharwad, Haveri, Ballari, Vijayanagara (13) | 118 | 684.1 mm | 68.3% |
| `south_maidan` | 700–900 mm | Bengaluru Urban, Bengaluru Rural, Ramanagara, Tumakuru, Kolar, Chikkaballapura, Mysuru, Mandya, Chamarajanagar, Davanagere, Chitradurga (11) | 74 | 794.9 mm | 52.1% |

### Computed 30-year IMD Percentiles (`1995–2024`, `percentile_basis: "wet_days_ge_1.0_mm"`)

**Rationale for `wet_days_ge_1.0_mm`:** Computing percentiles across all 365 days collapses `P50` to `0.0 mm` and `P90` to `4.7–5.9 mm` in the interior because most non-monsoon days are dry. Using WMO wet days (`≥ 1.0 mm`) keeps thresholds meteorologically meaningful while retaining all-day percentiles in `zones.json` for transparency.

| Zone | 1d wet P50 / P90 / P95 / P99 (mm) | 1d all-day P50 / P90 / P95 / P99 (mm) | 3d wet P90 / P95 / P99 (mm) | 5d wet P90 / P95 / P99 (mm) |
| --- | --- | --- | --- | --- |
| `coastal` | 12.4 / 57.8 / 80.8 / 135.2 | 0.0 / 28.3 / 49.0 / 102.3 | 140.3 / 197.8 / 323.8 | 214.7 / 300.7 / 485.6 |
| `malnad` | 7.1 / 33.9 / 50.6 / 95.8 | 0.0 / 12.4 / 23.7 / 61.7 | 65.6 / 104.1 / 221.1 | 93.1 / 149.5 / 330.7 |
| `north_interior` | 5.2 / 23.6 / 33.9 / 61.0 | 0.0 / 4.7 / 11.2 / 33.0 | 39.4 / 55.0 / 96.2 | 52.6 / 72.1 / 123.1 |
| `south_maidan` | 5.5 / 24.6 / 35.2 / 61.7 | 0.0 / 5.9 / 13.1 / 36.1 | 41.1 / 57.4 / 97.4 | 54.7 / 75.4 / 125.4 |

An identical **80 mm** day therefore scores `R24 = 1 (p90)` in `coastal` (`57.8 ≤ 80 < 80.8`) and `R24 = 3 (p99)` in `north_interior` (`80 ≥ 61.0`), while the display-only IMD category reads `"heavy"` for both.

## 3. The `flood_grid_v2` Index (`0–15`)

Total score = `R24 + R72 + A + T + V + H`.

| Term | Description | Tiers / Points | Max |
| --- | --- | --- | ---: |
| `R24` | Forecast 24-hour rainfall vs zone wet-day daily percentiles | `3`: ≥ P99 · `2`: ≥ P95 · `1`: ≥ P90 · `0`: < P90 | 3 |
| `R72` | Forecast 72-hour rainfall vs zone wet-day 3-day percentiles | `2`: ≥ P99 · `1`: ≥ P95 · `0`: < P95 | 2 |
| `A` | Preceding 5-day rainfall vs zone wet-day 5-day percentiles | `2`: ≥ P95 · `1`: ≥ P90 · `0`: < P90 | 2 |
| `T` | GLO-90 3×3 Topographic Position Index (`TPI`) & Horn slope | `2`: `TPI < 0` **and** `slope < 2°` · `1`: `TPI < 0` **or** `slope < 2°` · `0`: otherwise | 2 |
| `V` | Modelled GloFAS river discharge vs 20-year Gumbel `rl2` / `rl5`, or OSM proximity fallback | `5`: `Q > rl5` · `4`: `Q > rl2` · `3`: `Q ≥ 0.9 × rl2` · `2`: GloFAS cell present, `Q < 0.9 × rl2` (`river_confidence: "high"`) · `1`: no GloFAS cell or unavailable, OSM river ≤ 5 km (`river_confidence: "low"`) · `0`: no river influence (`river_confidence: "low"`) | 5 |
| `H` | Historical flood cell (GFD) or approved citizen report in cell (72 h) | `1`: present · `0`: absent | 1 |

**Band boundaries (`max_score = 15`):**
- `0–3`: **Low**
- `4–6`: **Moderate**
- `7–9`: **High**
- `10–15`: **Severe**

Note: With the `flood_grid_v2` V-term replacement table, extreme riverine exceedance with flat hollow terrain and history clears `High` even with zero local rain (`T(2) + V(5) + H(1) = 8`).

## 4. Grid Resolution and Static-Grid Coverage

Each cell represents a **`0.25° × 0.25°` (~28 km × 28 km)** area across Karnataka (`karnataka_flood_grid_static_v1`). It **cannot** resolve street-level flooding, blocked drains, underpasses, building plinth heights, or local embankments.

| Static attribute | Coverage across 256 cells | Notes |
| --- | ---: | --- |
| Terrain (GLO-90 3×3 slope & TPI) | **256 / 256 (100.0%)** | Complete coverage across Karnataka |
| OSM `waterway=river` within 5 km | **158 / 256 (61.7%)** | Proximity fallback only (`V = 1`, `river_confidence: "low"`) when no GloFAS cell is matched |
| GloFAS 20-year `rl2 ≥ 20 m³/s` river cell | **75 / 256 (29.3%)** | `river_confidence: "high"` (modelled flow, not observed gauges) |
| GFD historical flood overlap | **3 / 256 (1.2%)** | Udupi 2005/2009 events only (`CC BY-NC 4.0`, frozen pending Sentinel-1 replacement) |

**Plainly:** the river term is weak (proximity-only `V ≤ 1`) or absent (`V = 0`) for **181 / 256 (70.7%)** of Karnataka's grid areas.

## 5. Backtest Results and No-Skill Baseline (`karnataka_flood_grid_backtest_v1`)

Pre-declared retrospective evaluation against three documented Karnataka floods using local IMD `0.25°` daily gridded rainfall (`rf25_{year}.grd`) and Open-Meteo consolidated GloFAS v4 historical discharge. Primary window uses day `t` rainfall (`R24`), forward perfect-prognosis `t..t+2` (`R72`), and preceding `t-5..t-1` (`A`).

### Post-patch `flood_grid_v2` vs Pre-patch `flood_grid_v1` (High or Severe)

| Event | Date | Affected / Outside mask | `v1` Hit | `v2` Hit | Δ Hit (`v2−v1`) | `v1` Outside Flagged* | `v2` Outside Flagged* | Δ Outside* |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Aug 2018 Kodagu & Hassan | 2018-08-16 | 15 / 241 | 4/15 (26.7%) | **5/15 (33.3%)** | +6.7% | 15/241 (6.2%) | 22/241 (9.1%) | +2.9% |
| Aug 2019 North Karnataka | 2019-08-08 | 58 / 198 | 10/58 (17.2%) | **15/58 (25.9%)** | +8.6% | 61/198 (30.8%) | 65/198 (32.8%) | +2.0% |
| Sep 2022 Bengaluru Urban | 2022-09-05 | 3 / 253 | 2/3 (66.7%) | **2/3 (66.7%)** | +0.0% | 3/253 (1.2%) | 7/253 (2.8%) | +1.6% |

### No-Skill Baseline Comparison (`rainfall_only_baseline`: `T = V = H = 0`)

| Event | Date | `v2` Full Hit | Rain-Only Hit | Δ Hit vs Rain-Only | `v2` Outside Flagged* | Rain-Only Outside Flagged* |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Aug 2018 Kodagu & Hassan | 2018-08-16 | 5/15 (33.3%) | 1/15 (6.7%) | +26.7% | 22/241 (9.1%) | 1/241 (0.4%) |
| Aug 2019 North Karnataka | 2019-08-08 | 15/58 (25.9%) | 6/58 (10.3%) | +15.5% | 65/198 (32.8%) | 28/198 (14.1%) |
| Sep 2022 Bengaluru Urban | 2022-09-05 | 2/3 (66.7%) | 0/3 (0.0%) | +66.7% | 7/253 (2.8%) | 0/253 (0.0%) |

### Downstream Riverine Cap Diagnosis (Aug 2019)

Under `flood_grid_v1`, `max(T + V + H) = 2 + 3 + 1 = 6 < 7 (High)`, so dry-sky downstream riverine flooding could never reach `High`:
- **Pre-patch `v1`**: `Bagalkot 0/9`, `Yadgir 0/9`, `Raichur 0/10`, `Kalaburagi 0/12` → **`0/40`** combined (`Belagavi 10/18`).
- **Post-patch `v2`**: `Bagalkot 0/9`, `Yadgir 2/9`, `Raichur 1/10`, `Kalaburagi 0/12` → **`3/40`** combined (`Belagavi 12/18`).

**Why `*` outside-mask cells are labelled `"not verified as true negatives"`:** The backtest mask lists only each event's primary target districts. Flagged cells outside that mask are **not verified as true negatives** because other districts may have experienced separate or concurrent flooding on the same date. For `2019-08-08`, two outside-mask flagged districts have cited August 2019 flood reports already recorded in `data/reference/karnataka_river_points_v1/points.json`:
- **Uttara Kannada** (12 flagged cells): Kali river floods following Kadra dam releases, 6 Aug 2019 (SANDRP, 31 Aug 2019).
- **Dakshina Kannada** (8 flagged cells): Netravati at Bantwal reached 11.6 m vs 8.5 m danger level, 10 Aug 2019 (Deccan Herald, 10 Aug 2019).

No verified flood or non-flood claim is made for the remaining outside-mask districts flagged during any of the three events.

### GloFAS Reanalysis Limitation

Open-Meteo returns `null` for historical `river_discharge_member01..50` ensemble columns. Both the backtest and live deterministic forecast path compare consolidated daily `river_discharge` (`Q`) directly against each cell's 20-year Gumbel `rl5`, `rl2`, and `0.9 × rl2` thresholds. This makes `V` coarser than a 50-member ensemble exceedance probability spread.

## 6. Data Sources and Licences

| Source | Used for | Licence / Terms |
| --- | --- | --- |
| IMD Pune `0.25°` daily gridded rainfall (`1995–2024`, Pai D.S. et al. 2014) | Zone climatology percentiles (`karnataka_zones_v1`) & backtest rainfall | Official IMD data; cited (raw grids not redistributed) |
| Open-Meteo Forecast API | Live daily `precipitation_sum` (`past_days=5`, `forecast_days=5`) | CC BY 4.0 |
| Open-Meteo Flood API (Copernicus GloFAS v4) | Modelled daily river discharge & 20-year Gumbel `rl2` / `rl5` | CC BY 4.0 |
| Open-Meteo Elevation API (Copernicus GLO-90) | 3×3 elevation stencils for Horn slope and TPI (`T` term) | Copernicus DEM licence; attribution required |
| Global Flood Database V1 (Udupi 2005, 2009) | Historical flood overlap (`H` term; frozen, no new dependencies) | CC BY-NC 4.0 (non-commercial) |
| OpenStreetMap (Overpass API) | `waterway=river` proximity fallback & dissolved ADM2 zone outlines | ODbL 1.0 |
| FloodPulse moderated citizen reports | Optional `H` term (only `APPROVED` reports, 72 h) | Private moderated evidence; counts only |

## Display and trigger rules (22 December 2026)

- **Point and nearby risk:** ground height and past floods never raise the level by themselves. A level above Low needs
  rain (24 h forecast, past 5 days or hourly peak), a high river or an approved report.
- **Statewide map:** scores and the backtest are unchanged. A cell is shaded only when it is above Low and has rain
  points now or a river at or above 90% of its 2-year level. Unavailable cells are still shown.
