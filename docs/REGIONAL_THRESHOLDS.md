# Regional Rainfall Thresholds and Terrain Shape in the FloodPulse Risk Index

FloodPulse replaces uniform statewide rainfall and elevation cutoffs with **local rainfall return-level thresholds** from 30 years of official IMD Pune 0.25° daily gridded rainfall (`1995–2024`) paired with **3×3 terrain shape metrics** (Horn slope, Topographic Position Index, and coastal-lowland detection) from Copernicus GLO-90 elevation.

The risk index remains **experimental, rule-based, not validated against flood outcomes, and never a calibrated flood probability or official warning**.

---

## 1. Method

### 1.1 Local Rainfall Climatology (`data/reference/karnataka_rain_climatology_v1/climatology.json`)

- **Data source:** IMD Pune `0.25° × 0.25°` daily gauge-based gridded rainfall (`1995–2024`, 30 years; Pai D.S. et al., 2014, *Mausam* 65(1):1–18). Raw annual binary grids (`rf25_<year>.grd`) are validated for exact byte size and SHA-256 in gitignored `data/tmp/imd_rain_025/`; only derived statistics for the 669 land nodes covering `11.0°–19.0°N, 73.5°–79.0°E` (each requiring `≥25` valid years with `≥95%` non-missing days) are committed.
- **Per-node return levels:** Method-of-moments Gumbel fit to annual 1-day maxima (`rl2_1d`, `rl5_1d`, `rl10_1d`) and annual rolling 5-day maxima (`rl2_5d`, `rl5_5d`), plus mean annual rainfall (`mean_annual_mm`).
- **Spatial lookup:** Bilinear interpolation across the 4 surrounding `0.25°` nodes (`RainClimatology.at`), renormalising weights over valid land corners so coastal points are not diluted by ocean nodata (`-999`). All 256 Karnataka statewide-grid cell centres receive non-null thresholds.
- **Rainfall regime labels:**
  - `≥ 3000 mm/yr`: `very wet (Western Ghats / coast)`
  - `1500–2999.9 mm/yr`: `wet (Malnad / coast)`
  - `800–1499.9 mm/yr`: `moderate`
  - `< 800 mm/yr`: `dry interior`
- **Threshold formulas (with physical minimum floors):**
  - **24-hour forecast rain (`0–4` pts):**
    - `t1 = max(15.6, 0.25 · rl2_1d)` (`1 pt`)
    - `t2 = max(35.0, 0.50 · rl2_1d, t1)` (`2 pts`)
    - `t3 = max(50.0, rl2_1d, t2)` (`3 pts`)
    - `t4 = max(64.5, rl5_1d, t3)` (`4 pts`)
  - **5-day antecedent rain (`0–2` pts):**
    - `p1 = max(50.0, 0.50 · rl2_5d)` (`1 pt`)
    - `p2 = max(100.0, rl2_5d, p1)` (`2 pts`)
  - **Peak hourly intensity (`0–2` pts, drainage only):** Remains `10 / 20 mm/h` (urban drain capacity).
  - **Fallback:** If `climatology.json` is unavailable, `risk.py` logs a warning and falls back cleanly to statewide IMD categories (`15.6 / 64.5 / 115.6 / 204.5 mm`) and `50 / 150 mm`.

### 1.2 Terrain Shape (`terrain_metrics` on a 3×3 Copernicus GLO-90 Stencil)

For point and area assessments, FloodPulse fetches a `3×3` elevation stencil on a `0.01°` (~1.1 km) lattice (`rows N→S, cols W→E`) in a single deduplicated Open-Meteo Elevation API batch and computes:

- **Horn slope (`slope_deg`)** and **Topographic Position Index (`tpi_m = z_centre − mean(z_8_neighbours)`)**.
- **Flags and scoring (`−1` to `+2` pts, total flood/drainage score floored at `0`):**
  - `coastal_lowland` (`+1 pt`): `slope < 2°` and either `z_centre < 10 m` or (`z_centre < 30 m` and `min(z_3x3) < 10 m`), capturing flat coastal plains and low lateritic coastal towns adjacent within ~1.1 km to `<10 m` estuarine floodplains (impossible on the `300–1200 m` interior plateau).
  - `hollow` (`+1 pt`): `tpi_m ≤ −5 m` and `slope < 3°` (local depressions/valleys anywhere in Karnataka, coastal or interior).
  - `steep` (`−1 pt` when neither coastal lowland nor hollow): `slope ≥ 5°` (steep escarpments/hillslopes shed surface water rapidly, reducing ponding/waterlogging risk; accompanied by an explicit notice that **landslide and flash-runoff hazards are not assessed**).

---

## 2. Representative Places Across Karnataka

Reproduced by `backend/.venv/bin/python -B scripts/compare_regional_thresholds.py`:

| Place | Lat, Lon | Regime | Mean annual (mm) | rl2_1d / rl5_1d | rl2_5d | 24h thresholds (t1/t2/t3/t4 mm) | 5d thresholds (p1/p2 mm) | Terrain (elev, slope, TPI -> pts) |
|---|---|---|---:|---|---|---|---|:---|
| Agumbe | 13.50, 75.09 | very wet (Western Ghats / coast) | 4076.0 | 154.4 / 223.0 | 501.0 | 38.6 / 77.2 / 154.4 / 223.0 | 250.5 / 501.0 | 658 m, 5.8°, +62.5 m -> -1 |
| Udupi | 13.34, 74.74 | very wet (Western Ghats / coast) | 4513.4 | 167.4 / 207.6 | 492.5 | 41.9 / 83.7 / 167.4 / 207.6 | 246.2 / 492.5 | 27 m, 0.4°, +11.6 m -> +1 |
| Mangaluru | 12.87, 74.88 | very wet (Western Ghats / coast) | 3910.9 | 156.1 / 191.2 | 443.3 | 39.0 / 78.0 / 156.1 / 191.2 | 221.7 / 443.3 | 23 m, 0.7°, +6.6 m -> +1 |
| Madikeri | 12.42, 75.74 | wet (Malnad / coast) | 1826.0 | 85.5 / 117.8 | 238.3 | 21.4 / 42.8 / 85.5 / 117.8 | 119.2 / 238.3 | 1153 m, 4.1°, +40.9 m -> +0 |
| Bengaluru | 12.97, 77.59 | moderate | 919.4 | 66.9 / 96.4 | 123.3 | 16.7 / 35.0 / 66.9 / 96.4 | 61.6 / 123.3 | 914 m, 0.7°, +1.6 m -> +0 |
| Belagavi | 15.85, 74.50 | moderate | 852.9 | 63.4 / 83.1 | 125.5 | 15.8 / 35.0 / 63.4 / 83.1 | 62.8 / 125.5 | 782 m, 0.7°, +15.9 m -> +0 |
| Ballari | 15.14, 76.92 | dry interior | 547.1 | 53.3 / 71.2 | 97.1 | 15.6 / 35.0 / 53.3 / 71.2 | 50.0 / 100.0 | 454 m, 1.4°, -15.4 m -> +1 |
| Kalaburagi | 17.33, 76.83 | dry interior | 762.2 | 60.3 / 82.5 | 108.9 | 15.6 / 35.0 / 60.3 / 82.5 | 54.5 / 108.9 | 456 m, 0.5°, -10.4 m -> +1 |

*Why Agumbe and Udupi share similar `rl2_1d` in `0.25°` IMD data:* At `0.25°` (~28 km) grid resolution, both coastal Udupi (`4,513 mm/yr`) and the Agumbe cell (`4,684 mm/yr` at node `13.50, 75.00`; `4,076 mm/yr` interpolated across the leeward transition at `75.09°E`) lie in Karnataka's very-wet coastal/Ghats belt (`rl2_1d ~ 154–169 mm`, ~2.5–3× higher than Bengaluru or Kalaburagi), while Agumbe has higher 5-year 1-day (`223.0` vs `207.6 mm`) and 5-day (`501.0` vs `492.5 mm`) return levels. Their flood susceptibility diverges sharply through **terrain** (Agumbe's `5.8°` escarpment sheds water with `−1 pt`, whereas Udupi's flat coastal plain adjacent to `5 m` floodplain adds `+1 pt`, plus river and historical flood exposure).

---

## 3. Same-Rain Scenarios (Old Uniform vs New Regional + Terrain)

Flood score (`0–1` low · `2–3` moderate · `4–5` high · `6+` severe) with `past5d_mm = 1.5 × next24_mm` (river and Udupi historical polygon factors excluded so all 8 places are compared on identical rainfall + terrain):

| Place | 60 mm / 90 mm 5d (Old -> New) | 100 mm / 150 mm 5d (Old -> New) | 150 mm / 225 mm 5d (Old -> New) | 200 mm / 300 mm 5d (Old -> New) |
|---|---|---|---|---|
| Agumbe | 2 (moderate) -> 0 (low) | 4 (high) -> 1 (low) | 5 (high) -> 1 (low) | 5 (high) -> 3 (moderate) |
| Udupi | 2 (moderate) -> 2 (moderate) | 4 (high) -> 3 (moderate) | 5 (high) -> 3 (moderate) | 5 (high) -> 5 (high) |
| Mangaluru | 2 (moderate) -> 2 (moderate) | 4 (high) -> 3 (moderate) | 5 (high) -> 4 (high) | 5 (high) -> 6 (severe) |
| Madikeri | 2 (moderate) -> 2 (moderate) | 4 (high) -> 4 (high) | 5 (high) -> 5 (high) | 5 (high) -> 6 (severe) |
| Bengaluru | 2 (moderate) -> 3 (moderate) | 4 (high) -> 6 (severe) | 5 (high) -> 6 (severe) | 5 (high) -> 6 (severe) |
| Belagavi | 2 (moderate) -> 3 (moderate) | 4 (high) -> 6 (severe) | 5 (high) -> 6 (severe) | 5 (high) -> 6 (severe) |
| Ballari | 2 (moderate) -> 5 (high) | 4 (high) -> 7 (severe) | 5 (high) -> 7 (severe) | 5 (high) -> 7 (severe) |
| Kalaburagi | 2 (moderate) -> 4 (high) | 4 (high) -> 7 (severe) | 5 (high) -> 7 (severe) | 5 (high) -> 7 (severe) |

---

## 4. 2019 IMD Annual 1-Day Maximum Check (Rain-Only Grid)

Each place's observed 2019 annual 1-day maximum from `rf25_2019.grd` at its nearest `0.25°` node (with `past5d_mm = 0`):

| Place | Grid node | 2019 1-day max (mm) | Old rain-only score (level) | New rain-only score (level) |
|---|---|---:|---|---|
| Agumbe | (13.50, 75.00) | 227.0 | 4 (high) | 4 (high) |
| Udupi | (13.25, 74.75) | 132.1 | 3 (moderate) | 2 (moderate) |
| Mangaluru | (12.75, 75.00) | 226.1 | 4 (high) | 4 (high) |
| Madikeri | (12.50, 75.75) | 103.1 | 2 (moderate) | 3 (moderate) |
| Bengaluru | (13.00, 77.50) | 82.3 | 2 (moderate) | 3 (moderate) |
| Belagavi | (15.75, 74.50) | 67.8 | 2 (moderate) | 3 (moderate) |
| Ballari | (15.25, 77.00) | 63.3 | 1 (low) | 3 (moderate) |
| Kalaburagi | (17.25, 76.75) | 41.3 | 1 (low) | 2 (moderate) |

---

## 5. Limitations

1. **Forecast-model vs gauge-grid parity:** Live Open-Meteo numerical weather forecasts are scored directly against IMD gauge-based `0.25°` climatology thresholds with no forecast-to-gauge bias correction, and rolling 24-hour UTC forecast windows differ from IMD's 08:30 IST reporting day.
2. **0.25° (~28 km) climatology resolution:** Narrow orographic rainfall peaks along the Western Ghats escarpment (such as Agumbe village vs adjacent leeward slopes) are smoothed across ~28 km grid cells and bilinear interpolation.
3. **1.1 km terrain stencil (`±0.01°` Copernicus GLO-90):** Captures broad valley/escarpment/coastal-plain geometry, not street-level micro-drainage, culverts, storm-sewer capacity, or building obstructions.
4. **Steep-terrain hazard scope:** Steep ground (`≥5°`) reduces **surface ponding / flood-accumulation** score (`−1 pt`), **not** landslide, debris-flow, or downstream flash-runoff risk.
5. **Experimental index:** Still a transparent rule-based index (Phase 12G NO-GO on flood-occurrence ML training stands), never a calibrated flood probability or an official warning.
