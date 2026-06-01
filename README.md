# 🌍 FALKE+BLIKK — Geospatial Intelligence Toolkit (Windows + QGIS)

Automated tools for geospatial data collection, processing, and QGIS visualization. Integrates Norwegian weather (Frost API), webcams (Windy), radar overlays, aircraft tracking (FlightRadar24), terrain shadow analysis (GRASS r.sunmask), and cabin layer discovery from Airbnb, DNT, Inatur, and Statskog.

<div align="center">

```
______ ___   _      _   __ _____     ______ _     _____ _   __ _   __
|  ___/ _ \ | |    | | / /|  ___| _  | ___ \ |   |_   _| | / /| | / /
| |_ / /_\ \| |    | |/ / | |__ _| |_| |_/ / |     | | | |/ / | |/ /
|  _||  _  || |    |    \ |  __|_   _| ___ \ |     | | |    \ |    \
| |  | | | || |____| |\  \| |___ |_| | |_/ / |_____| |_| |\  \| |\  \
\_|  \_| |_/\_____/\_| \_/\____/     \____/\_____/\___/\_| \_/\_| \_/


Forsamling av Alskens Lure Knep samt Etterretning
+
Besynderlige Løsninger for Integrering og Kreasjoner til Kart
```

[![Python](https://img.shields.io/badge/Python-3.12+-blue.svg)](https://python.org)
[![QGIS](https://img.shields.io/badge/QGIS-3.x-green.svg)](https://qgis.org)
[![License](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

</div>

---

## Overview

FALKE+BLIKK targets Windows (OSGeo4W or standalone QGIS). GRASS is used via the QGIS-bundled GRASS 8.4. Everything is wired through `main.py`, an interactive CLI menu where the Cabins section opens dedicated Airbnb, DNT, Inatur, and Statskog submenus.

Primary capabilities:

- **Weather**: Hourly precipitation/sunshine to PostGIS plus Netatmo-south-of-Trondheim precipitation export and QGIS layer creation
- **Webcams**: Download Windy/Vegvesen/Kamerakartet previews, build GPKG, add as raster image markers
- **Radar**: Add georeferenced `.tif` overlays into a QGIS project with temporal ranges
- **Terrain shadow**: Batch r.sunmask for DTM10 UTM32 DEMs with duplicate prevention
- **Flight tracking**: Live tracking, DB storage by category, snapshot tables
- **Cabin layers**: Discover and add Airbnb, DNT, Inatur, and Statskog cabin locations to QGIS

---

## Key modules

### Weather/

| Script | Description |
|---|---|
| `weather.py` | Precipitation/sunshine ingestion from Frost API to PostGIS |
| `netatmo_precipitation.py` | Uses the county picker, queries `getpublicdata` once for the selected county-area bbox, hydrates with `getmeasure`, and merges `getstationsdata` when available |
| `overlay.py` | Color extraction helper for PNG radar images |

### Cabins/

| Script | Description |
|---|---|
| `airbnb.py` | Searches Airbnb cabins and fetches listing calendars |
| `dnt.py` | Verifies DNT cabin coordinates; derives booking availability from `hyttebestilling.dnt.no` |
| `inatur.py` | Searches Inatur cabin availability for a chosen date |
| `statskog.py` | Scrapes 247 Statskog entries from `statskog.no` (EPSG:25833) and checks availability via Inatur dates plus Statskog `Driftstatus` |

### Qgis/

| Script | Output | QGIS group |
|---|---|---|
| `add_temporal_props.py` | Adds radar `.tif` overlays with temporal ranges | configurable |
| `netatmo_precipitation.py` | Writes `netatmo_precipitation.gpkg` from `netatmo_results.json` with `precipitation_mm`, coordinates, and Netatmo provenance fields | `Prod/Weather` |
| `webcams_last15.py` | Downloads webcam images, builds per-county GPKG layers | `Prod/Webcams last 15` |
| `airbnb_cabins.py` | Writes `airbnb-cabins.gpkg` | `Prod/Fritidsboliger` |
| `dnt_cabins.py` | Writes `dnt_cabins.gpkg` + `unavailable_dnt.gpkg` | `Prod/Fritidsboliger` |
| `inatur_cabins.py` | Writes `inatur-cabins.gpkg` + `inatur-cabins-not-available.gpkg` | `Prod/Fritidsboliger` |
| `statskog_cabins.py` | Writes `statskog_cabins.gpkg` (247 features, EPSG:25832) plus `unavailable_statskog_cabins.gpkg` for date-unavailable or non-`Tilgjengelig` rows | `Prod/Fritidsboliger` |
| `sunmaskV2.py` | GRASS r.sunmask batch processing; exports to `sunmaskRes/` | `Sunmask Layers` |
| `sunmask_parallel.py` | Parallel county sunrise/sunset sunmask runs | `Prod/` |
| `sunmask_time_series_processor.py` | Time-series shadow interval generation | `Prod/` |

### Utils/

| Module | Description |
|---|---|
| `paths.py` | Centralised path constants for all scripts and launchers |
| `gis_tools.py` | PyQGIS helpers (group management, layer creation, symbology) |
| `utils.py` | Shared CLI helpers (date picker, menus) |

### database/

`create_tables.py`, `insert.py`, `config.py` — reads `database.ini` at repo root.

---

## Setup (Windows)

Prerequisites:

- QGIS installed (standalone or OSGeo4W)
  - The launcher auto-detects `python-qgis.bat` then falls back to `python-qgis-ltr.bat` via `Utils/paths.py`
- PostgreSQL with PostGIS (optional; required for weather/flight tracking storage)
- Python 3.12+ for non-QGIS scripts

Environment and config:

- `.env` (repo root):
  ```env
  WINDY_KEY=your_windy_api_key
  FROST_API_KEY=your_met_api_key
  NETATMO_ACCESS_TOKEN=your_netatmo_token  # optional
  NETATMO_CLIENT_ID=your_netatmo_client_id
  NETATMO_CLIENT_SECRET=your_netatmo_client_secret
  NETATMO_REFRESH_TOKEN=your_netatmo_refresh_token  # optional
  NETATMO_AUTHORIZATION_CODE=one_time_auth_code  # optional
  NETATMO_REDIRECT_URI=http://127.0.0.1:8765/netatmo/callback
  NETATMO_SCOPE=read_station
  ```
- `database.ini` (repo root, optional):
  ```ini
  [postgresql]
  host=localhost
  port=5432
  dbname=falkeblikk
  user=postgres
  password=your_password
  ```

### Install Python dependencies

```powershell
# For non-QGIS scripts (use your venv or system Python)
pip install -r requirements.txt

# For PyQGIS scripts (install into the QGIS Python environment)
python-qgis.bat -m pip install -r requirements.txt
```

---

## Basic usage

```powershell
# Interactive CLI menu (weather, cabins, aircraft, webcams, sun analysis, tests)
python .\main.py

# Or run individual scripts directly:

# Weather ingestion -> PostGIS
python .\Weather\weather.py

# Netatmo precipitation export -> netatmo_results.json
python .\Weather\netatmo_precipitation.py

# Or pick the area non-interactively
python .\Weather\netatmo_precipitation.py --area trondelag

# One-time Netatmo OAuth setup (opens browser, captures callback, stores tokens in .env)
python .\Weather\netatmo_precipitation.py --authorize

# The exporter then uses the stored refresh/access tokens automatically.
# Register http://127.0.0.1:8765/netatmo/callback in the Netatmo app settings first.

# Workflow:
# - the county picker selects the target area
# - getpublicdata discovers public rain stations within the selected county-area bbox
# - getmeasure hydrates the latest precipitation/timestamp per module
# - getstationsdata adds owned/favorite stations into the same export when available
#
# Netatmo rate-limit tuning (optional .env overrides):
# - NETATMO_PUBLIC_REQUEST_MAX_ATTEMPTS defaults to 3
# - NETATMO_PUBLIC_REQUEST_RETRY_BACKOFF_SECONDS defaults to 2
# - NETATMO_PUBLIC_REQUEST_MAX_RETRY_DELAY_SECONDS defaults to 15
# - NETATMO_PUBLIC_RATE_LIMIT_BLOCK_SECONDS defaults to 900
# - NETATMO_PUBLIC_CANDIDATE_CACHE_SECONDS defaults to 86400
#
# If Netatmo returns repeated 429 responses, the exporter retries the single county-bbox
# discovery request, records a Netatmo rate-limit block when that request still fails,
# and reuses cached Netatmo public station discovery on later runs when available.
# A recent Netatmo 429 is also persisted in `.netatmo_publicdata_state.json`,
# so repeated reruns skip the Netatmo API pass entirely until that block window expires.
# Successful public discovery is cached in `.netatmo_public_candidates_cache.json`
# by selected area; cached entries store station inventory only,
# not stale inline precipitation values from `getpublicdata`.

# Netatmo precipitation layer -> geosint.qgz
python-qgis.bat .\Qgis\netatmo_precipitation.py

# Radar overlays -> add to QGIS project
python-qgis.bat .\Qgis\add_temporal_props.py

# Webcam layer (last 15 minutes)
python-qgis.bat .\Qgis\webcams_last15.py

# Cabin layers
python-qgis.bat .\Qgis\statskog_cabins.py
python-qgis.bat .\Qgis\dnt_cabins.py
python-qgis.bat .\Qgis\inatur_cabins.py
python-qgis.bat .\Qgis\airbnb_cabins.py

# Terrain shadow (interactive region selection)
python-qgis.bat .\Qgis\sunmaskV2.py
```

> `python-qgis.bat` resolves to `C:\Users\Kenne\AppData\Local\Programs\OSGeo4W\bin\python-qgis.bat` (or the ltr variant). `Utils/paths.py` auto-selects whichever is installed.

Notes:
- QGIS project: `geosint.qgz` in repo root
- GRASS paths in `sunmaskV2.py` target QGIS 3.40.x + GRASS 8.4; adjust if your install differs
- `sunmaskV2.py` expects Norwegian DTM10 DEM files under `C:\Users\KennethOpheimshaug\Downloads\DTM10 UTM32` by default

---

## Cabin layers

All cabin QGIS updater scripts write persistent GeoPackage files and register layers under `Prod/Fritidsboliger` in `geosint.qgz`.

| Source | Extractor | QGIS updater | Output file(s) | Features |
|---|---|---|---|---|
| Airbnb | `Cabins/airbnb.py` | `Qgis/airbnb_cabins.py` | `airbnb-cabins.gpkg` | varies |
| DNT | `Cabins/dnt.py` | `Qgis/dnt_cabins.py` | `dnt_cabins.gpkg`, `unavailable_dnt.gpkg` | varies |
| Inatur | `Cabins/inatur.py` | `Qgis/inatur_cabins.py` | `inatur-cabins.gpkg`, `inatur-cabins-not-available.gpkg` | varies |
| Statskog | `Cabins/statskog.py` | `Qgis/statskog_cabins.py` | `statskog_cabins.gpkg`, `unavailable_statskog_cabins.gpkg` | 247 |

Statskog data is scraped from the embedded `<cabins-component>` map payload on `statskog.no`. Source coordinates are EPSG:25833 (UTM33N); the QGIS updater reprojects to the project CRS (EPSG:25832, UTM32N). Availability handling runs as one 247-row pass across 124 Inatur-booked cabins (date-based API), 118 direct Statskog `vis-*` pages (structured `Driftstatus` + detail scraping), and 5 åremål lease rows that are extracted but skipped from day-by-day availability checks.

---

## Testing

Run the regression suite from the repo root:

```powershell
python -m unittest discover -s Tests
```

The suite covers shared workflow wiring, path constants, database config, QGIS project archive integrity, and all cabin extractors including Statskog. It is also accessible from the interactive CLI (`main.py -> Run tests`).

---

## Module highlights

### Qgis/webcams_last15.py

- Downloads webcam previews from Windy, Vegvesen DATEX, Kamerakartet, and direct JPG sources
- Groups images by Norwegian county using `Data/fylker.geojson` boundaries
- Creates per-county GeoPackage layers with raster image marker symbology
- Adds layers under `Prod/Webcams last 15` in `geosint.qgz`

### Qgis/sunmaskV2.py

- Interactive selection of DTM10 UTM32 DEM sets
- For each DEM: creates a temporary GRASS location/mapset, sets region to DEM extent
- Runs `r.sunmask` for a fixed date/time (2024-05-07 05:45:00, timezone +2)
- Exports scaled Byte GeoTIFFs to `Qgis/sunmaskRes/` and prevents duplicates

### Flight tracking (Aircraft/)

- Uses FlightRadar24 API with retry/backoff; filters ground units and gliders
- Categorizes by engine type (jets, propellers, helicopters); UFO fallback + ICAO enrichment
- Writes to `tracking`, `trackingv2`, and per-category tables; session snapshot tables `flight_DD_HHMM`

---

## Known issues

- GRASS/PROJ paths may vary by QGIS install; update paths in `sunmaskV2.py` accordingly
- Some FlightRadar24 data/features may require a subscription
- DEM base path in `sunmaskV2.py` is machine-specific; update for a new computer

---

## API references

- MET Norway (Frost API): https://frost.met.no/observations/v0.jsonld
- Windy Webcams API: https://api.windy.com/webcams/api/v3/webcams
- Statskog cabins: https://www.statskog.no/hytter-og-friluftsliv/hytter-koier-og-aremal
- FlightRadar24: handled in `Aircraft/script.py`

---

## License

MIT — see [LICENSE](LICENSE).

---

## Support

- Issues: open on the repository's tracker
- See module scripts for inline comments
