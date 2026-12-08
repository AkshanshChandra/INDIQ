# Data sources, methods and coverage

Every source below was checked for accessibility and terms on **5 December 2026** before integration. Nothing in CivicPulse is typed in by hand: all values come from these files and feeds.

## Integrated sources

| Dataset | Publisher | Access | Licence / terms | Coverage | Refresh |
|---|---|---|---|---|---|
| Real-time AQI (CAAQMS) | Central Pollution Control Board | Public XML feed `airquality.cpcb.gov.in/caaqms/rss_feed`, no key | Government Open Data License – India (same data is data.gov.in resource `3b01bcb8-0b14-4abf-b6f2-c1bfd384ba69`) | ~570 stations, ~290 cities, 30+ states/UTs | Hourly (worker, minute 25) |
| Gridded daily rainfall 0.25° | IMD, Climate Research & Services, Pune | Public NetCDF download (POST `RF25=<year>`), no registration | Open download with attribution; cite Pai et al. 2014. Check IMD's data policy before commercial redistribution | 1901 to the latest complete year; CivicPulse loads `RAINFALL_YEARS` (default 2015–2025) | Monthly check for a new year |
| Census 2011 Table A-01 | Office of the Registrar General & Census Commissioner | Public XLSX from the NADA catalogue (id 42526) | Government of India open data, attribution required | India, 35 states/UTs, 640 districts (2011 boundaries) | Static (decennial) |
| Administrative boundaries | DataMeet (states), Pathways Data / LGD (districts), via geoBoundaries gbOpen | Public API | CC BY 2.5 IN (states), ODbL 1.0 (districts) | 36 states/UTs, 735 districts (2021) | Static |

| Base map (water, roads, towns) | OpenStreetMap contributors via OpenMapTiles / OpenFreeMap | Public vector tiles, no key | OSM data ODbL; OpenMapTiles schema BSD-3 / design CC BY 4.0. Attribution shown on the map | Weekly (upstream) |

The base map draws no borders and no country or state names. See [ADR 0005](adr/0005-basemap-without-borders.md).

## Sources documented but not integrated

| Source | Status | Why |
|---|---|---|
| data.gov.in OGD API | Adapter built (`data-gov-in`), **disabled until `DATA_GOV_IN_API_KEY` is set** | Requires a free personal key. The public sample key is shared and rate-limited (HTTP 429 during development). With a key the adapter registers configured resources as catalogued datasets. **Its response parsing follows the published OGD API format and has only been exercised against mocked responses.** |
| OpenAQ v3 | Not integrated | Requires an API key (HTTP 401 without one). Would duplicate CPCB stations. |
| cpcb.nic.in AQI bulletins (PDF) | Not integrated | Host timed out during verification; PDFs need fragile parsing. Candidate for historic daily city AQI. |
| NDAP (NITI Aayog) | Not integrated | Reachable, but bulk access requires sign-in. |
| mausam.imd.gov.in district bulletins | Not integrated | HTML/PDF only; the gridded archive is the better long-term source. |

## Methods

### Air quality (CPCB)
* Stored: station AQI and pollutant **sub-indices** (0–500 NAQI scale) exactly as published, with the timestamp (IST) of each station's `lastupdate`.
* Not stored as values: the feed's Min/Max/Avg pollutant numbers. Their units are not documented and do not match the sub-indices, so they are kept only as raw attributes.
* Stations are joined to districts with `ST_DWithin(…, 0.1°)` ordered by distance (exact containment first; coastal stations just outside a simplified polygon still match).
* City, district and state values are **CivicPulse means of station AQIs** at a common hour, labelled as such. They are not official CPCB bulletins.
* Observations more than 24 h old at poll time are flagged `stale`.

### Rainfall (IMD)
* Daily grids (mm, rainfall day ending 08:30 IST) are summed per cell into monthly, June–September (JJAS) and annual totals. A cell-period with any missing day is excluded.
* A region's value is the **unweighted mean** of the totals of cells whose centres fall in its polygon, published only when ≥50% of those cells have data. Districts too small to contain a cell centre use the nearest valid cell and are flagged `estimated` (35 districts, e.g. Mumbai City).
* **Validation against IMD's published figures:** CivicPulse's all-India JJAS total for 2024 is 942 mm; IMD reported 934.8 mm (108% of LPA). The 0.8% difference comes from unweighted cell means and land-mask differences.

### Census 2011
* Total/Rural/Urban rows from A-01. Sex ratio (females per 1,000 males) and urban share are derived.
* 2011 entities are matched to today's regions by name, then **accepted only if the published area is within ±20% of the polygon area**. 532 of 640 districts map; 102 are rejected as redrawn since 2011, and the rest no longer exist under that name. Every rejection is recorded in the version's validation report.
* Documented exceptions (`AREA_CHECK_OVERRIDES`): Mumbai City, where the Census area includes intertidal/harbour area while the district boundary is unchanged.
* Jammu & Kashmir (2011) and Andhra Pradesh (2011) become `former_state` regions because their territory is now split. Dadra & Nagar Haveli and Daman & Diu are summed into the merged UT (a pure union), flagged `derived`.

### Insights
Rule-based, in `backend/app/services/insights.py`. Each rule states its method and minimum data requirements, and stays silent below them:

| Rule | Requirement | Output |
|---|---|---|
| Monsoon anomaly (state, district) | ≥5 baseline years | Departure of the latest JJAS from the mean of earlier stored years, using IMD's departure categories (±20% threshold). The baseline is **not** IMD's 1971–2020 LPA, and the text says so. |
| Rainfall trend (state) | ≥10 years, Mann–Kendall p < 0.05 and a 95% Theil–Sen interval excluding 0 | Slope in mm/year and %/decade |
| Rainfall contrast | ≥10 states | Wettest vs driest state/UT > 3,000 km² |
| AQI hotspots | ≥20 cities reporting at the latest hour | Ranking of city station-means |
| AQI 24 h change | ≥18 hourly snapshots in each 24 h window | Change ≥50 points and ≥25% |
| Census rankings | Mapped districts/states | Densest districts; urbanisation range |

### Map values
* Every shaded map carries a `value_type`. `station_mean` is the mean of the CPCB stations inside a region at one hour. It describes those stations, not every location in the region, so it is drawn more lightly than measured station points, and regions without a station are hatched as "no data". `gridded_area_mean` is the area mean of IMD gridded cells. `census_enumeration` is a Census 2011 count.
* Nothing is interpolated in space or time. The timeline lists only stored periods. A requested date resolves to the latest stored period at or before it, and to nothing if no such period exists.
* Legend classes are quantiles of the selected period's values. AQI uses the CPCB category bands.

## Manual CSV import
Administrators can upload a UTF-8 CSV (≤10 MB) with `region_id` or `region_name` (+ optional `state`), `period` (`YYYY`, `YYYY-MM` or `YYYY-MM-DD`) and `value`, plus provenance metadata (title, provider, source URL, licence). Rows with unknown regions, invalid periods or non-numeric values are rejected and reported. The dataset is labelled "user-imported".

## Boundaries disclaimer
Boundaries are for visualisation and statistical aggregation only and are not authoritative. They follow the DataMeet and LGD-derived sources listed above. For legal or survey purposes consult the Survey of India.
