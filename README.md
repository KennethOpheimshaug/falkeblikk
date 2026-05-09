# 🌍 FALKE+BLIKK — Geospatial Intelligence Toolkit (Windows + QGIS)

Comprehensive tools for automated geospatial data collection, processing, and QGIS visualization. This repo integrates Norwegian weather (Frost API), webcams (Windy), radar overlays, aircraft tracking (FlightRadar24), and terrain shadow analysis (GRASS r.sunmask).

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

FALKE+BLIKK combines real-time flight tracking, weather ingestion, webcam downloads, radar overlays, and terrain shadow analysis with QGIS integration. The code targets Windows (OSGeo4W or standalone QGIS). GRASS is used via the QGIS-bundled GRASS 8.4.

Primary capabilities:

- Weather: Hourly precipitation and sunshine to PostGIS (Frost API)
- Webcams: Download previews, build GPKG, add as raster image markers
- Radar: Add existing .tif overlays into a QGIS project with temporal ranges
- Terrain shadow: Batch r.sunmask for DTM10 UTM32 DEMs with duplicate prevention
- Flight tracking: Live tracking, DB storage by category, snapshot tables

---

## Cleanup updates (2026-05)

- Centralized shared launcher/script paths in `Utils/paths.py`.
- Refactored root `main.py` to import and reuse those path constants instead of repeating inline paths.
- Removed unused duplicate scripts:
  - `Aircraft/script copy.py`
  - `Qgis/sunmask_time_series_processor copy.py`
  - `Qgis/webcams_last15 copy.py`
  - `kamerakartet/download_all_images copy.py`
- Removed dead code in `main.py` (`launch_sun_analysis`) to reduce maintenance overhead.

---

## Key modules (as implemented)

- Weather/
  - `weather.py` — precipitation/sunshine ingestion to PostGIS
  - `overlay.py` — color extraction helper for PNG radar images
- Qgis/
  - `add_temporal_props.py` — add .tif overlays (temporal properties) to `geosint.qgz`
  - `webcam.py` — Windy API: download previews, build CSV/GPKG, add layer
  - `sunmaskV2.py` — GRASS r.sunmask batch processing and QGIS import
- database/
  - `create_tables.py`, `insert.py`, `config.py` (reads `database.ini` at repo root)
- Utils/
  - `gis_tools.py` — PyQGIS helpers used by the QGIS scripts
- Flight tracking
  - `main.py`, `script.py` — runner + logic; writes to `tracking`, `trackingv2`, and category tables

---

## Setup (Windows)

Prerequisites:

- QGIS 3.x installed; use `C:\OSGeo4W\bin\python-qgis-ltr.bat` to run PyQGIS scripts
- PostgreSQL with PostGIS enabled
- Python dependencies: FlightRadar24, psycopg2, requests, python-dotenv, prettytable, backoff, geopy

Environment and config:

- `.env` (repo root):
  - `WINDY_KEY=your_windy_api_key`
  - `FROST_API_KEY=your_met_api_key`
- `database.ini` (repo root): section `[postgresql]` with `host`, `dbname`, `user`, `password`, `port`

---

## Windows setup guide (new computer)

This section is meant as a “fresh Windows machine” checklist, assuming you want to run both:

- **Pure Python scripts** (weather ingestion, flight tracking, etc.)
- **PyQGIS/GRASS scripts** (QGIS project editing + `r.sunmask`)

### 1) Install required software

1. **Git** (to clone the repo)
2. **Python 3.12+** (recommended for the non-QGIS scripts)
3. **QGIS 3.x (LTR recommended) via OSGeo4W**
   - You should end up with `C:\OSGeo4W\bin\python-qgis-ltr.bat`
   - The QGIS bundle also ships **GRASS GIS** (used by `r.sunmask`)

Optional (only needed if you want database storage):

4. **PostgreSQL + PostGIS**

### 2) Clone the repository

```powershell
git clone https://github.com/KennethOlsen87/falkeblikk.git
cd falkeblikk
```

### 3) Create config files (`.env` and `database.ini`)

Create a `.env` in the repo root:

```env
WINDY_KEY=your_windy_api_key
FROST_API_KEY=your_met_api_key
```

Note: Some older scripts/docs might refer to `WINDY_API_KEY` / `FROST_API_KEY`. In this repo, the README uses `WINDY_KEY` + `FROST_API_KEY` above — keep those unless a specific script expects otherwise.

If you are using Postgres, create `database.ini` in the repo root:

```ini
[postgresql]
host=localhost
port=5432
dbname=falkeblikk
user=postgres
password=your_password
```

### 4) Install Python dependencies

There are **two Python environments** you might run:

- **System Python / venv**: best for normal scripts (`python ...`)
- **QGIS Python**: required for scripts launched via `python-qgis-ltr.bat`

#### Option A (recommended): install deps in a venv for non-QGIS scripts

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Run non-QGIS scripts with:

```powershell
python .\Weather\weather.py
python .\main.py
```

#### Option B: install deps into the QGIS Python environment (for PyQGIS scripts)

If your PyQGIS scripts import third-party libs from `requirements.txt`, install them using the QGIS Python launcher:

```powershell
C:\OSGeo4W\bin\python-qgis-ltr.bat -m pip install --upgrade pip
C:\OSGeo4W\bin\python-qgis-ltr.bat -m pip install -r requirements.txt
```

Run PyQGIS scripts with:

```powershell
C:\OSGeo4W\bin\python-qgis-ltr.bat .\Qgis\add_temporal_props.py
C:\OSGeo4W\bin\python-qgis-ltr.bat .\Qgis\webcam.py
C:\OSGeo4W\bin\python-qgis-ltr.bat .\Qgis\sunmaskV2.py
```

### 5) (Optional) Set up PostgreSQL + PostGIS

If you want database persistence:

1. Install PostgreSQL
2. Install/enable the PostGIS extension
3. Create your database and user (or use `postgres`)
4. Ensure `database.ini` points to the correct instance

Then initialize the tables:

```powershell
python .\database\create_tables.py
```

### 6) Quick verification (sanity checks)

From the repo root:

```powershell
# Check the QGIS Python launcher exists
Test-Path C:\OSGeo4W\bin\python-qgis-ltr.bat

# Verify PyQGIS can import
C:\OSGeo4W\bin\python-qgis-ltr.bat -c "from qgis.core import QgsApplication; print('PyQGIS import OK')"
```

If `sunmaskV2.py` fails to find GRASS/PROJ, update the install-specific paths inside `Qgis/sunmaskV2.py` (QGIS/OSGeo4W installs vary).

### 7) Data paths you may need to adjust

- `Qgis/sunmaskV2.py` expects Norwegian DTM10 DEM files under `C:\Users\KennethOpheimshaug\Downloads\DTM10 UTM32` by default.
  - On a new machine, either place the DEMs there or update the path in the script.

---

## Basic usage

```powershell
# 0) Initialize database tables (once)
python .\database\create_tables.py

# 1) Weather ingestion (Frost API) → PostGIS tables rain_observations, sunshine_last_24
python .\Weather\weather.py

# 2) Radar overlays → add .tif files under Weather\log\radar\been to QGIS project
C:\OSGeo4W\bin\python-qgis-ltr.bat .\Qgis\add_temporal_props.py

# 3) Webcams → download previews, build CSV/GPKG, add to project
C:\OSGeo4W\bin\python-qgis-ltr.bat .\Qgis\webcam.py

# 4) Terrain shadow (interactive region selection; GRASS r.sunmask)
C:\OSGeo4W\bin\python-qgis-ltr.bat .\Qgis\sunmaskV2.py

# 5) Flight tracking → prompts: jet | helikopter | propeller | all
python .\main.py
```

Notes:

- QGIS project: `geosint.qgz` in repo root
- GRASS paths in `sunmaskV2.py` target QGIS 3.40.x + GRASS 8.4; adjust if your install differs

---

## Module highlights

### Weather/weather.py

- Fetches hourly precipitation and sunshine for stations south of Trondheim
- Uses `.env` `FROST_API_KEY`; stores to PostGIS tables with geometry Point (EPSG:4326)
- Timestamps are converted to local Oslo time (+02:00)

### Weather/overlay.py

- Utility to extract specific color ranges from PNG radar images and merge into a single RGBA layer

### Qgis/hadd_temporal_props.py

- Scans `Weather/log/radar/been` for `.tif`
- Parses timestamps from filenames like `MMDD_HHMM.tif` and applies a +2h correction
- Configures fixed temporal ranges and adds layers to `geosint.qgz` (group configurable in script)

### Qgis/webcam.py

- Calls Windy API (requires `WINDY_KEY`) for webcams in Norway bounds `63.91,12.72,57.95,4.72`
- Downloads current previews to `Qgis/preview_folder/` (cleans old images), writes `Qgis/preview.csv`
- Creates permanent `webcams.gpkg` and adds layer to the project group “Windy Webcams”
- Sets Raster Image Marker symbology with data-defined path and scale-based sizing

### Qgis/webcams_last_15.py

- Same as webcam.py - however only shows webcams that are updated within 15 minutes timeframe.
- Downloads current previews to `Qgis/Filtered webcams/` (cleans old images). Stores images based on counties.
- Creates permanent `{county_name}.gpkg` and adds layer to the project group “Webcams last 15”
- Sets Raster Image Marker symbology with data-defined path and scale-based sizing

### Qgis/sunmaskV2.py

- Interactive selection of DTM10 UTM32 DEM sets (expects files under `C:\Users\KennethOpheimshaug\Downloads\DTM10 UTM32`)
- For each DEM: creates a temporary GRASS location/mapset, sets region to DEM extent (50–100m res)
- Runs `r.sunmask` for a fixed date/time (2024‑05‑07 05:45:00, timezone +2)
- Exports scaled Byte GeoTIFFs to `Qgis/sunmaskRes\` and prevents duplicates
- Optionally loads new layers into `geosint.qgz` under group “Sunmask Layers”

### Flight tracking (main.py, script.py)

- Uses FlightRadar24 API with retry/backoff; filters ground units and gliders
- Categorizes flights by engine type (jets, propellers, helicopters); UFO fallback + ICAO enrichment
- Writes current tracking to `tracking`, `trackingv2` (with timestamp), and category tables; session snapshot tables `flight_DD_HHMM`
- `database/insert.py` upserts flights to category tables

---

## Known issues and notes

- GRASS/PROJ paths may vary by QGIS install; update paths in `sunmaskV2.py` accordingly
- Spinner/progress display may vary by terminal
- Some FlightRadar24 data/features may require a subscription
- Windows path handling is stricter; keep absolute paths in QGIS/GRASS calls

---

## API references

- MET Norway (Frost API): https://frost.met.no/observations/v0.jsonld
- Windy Webcams API: https://api.windy.com/webcams/api/v3/webcams
- FlightRadar24: handled in `script.py`/`main.py`

---

## License

MIT — see [LICENSE](LICENSE).

---

## Support

- Issues: open on the repository’s tracker
- Docs: see `Usage.md` and module scripts for inline comments

# 🌍 Falkeblikk - Geospatial Intelligence Toolkit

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

**A comprehensive toolkit for automated geospatial data collection, processing, and visualization**

[![Python](https://img.shields.io/badge/Python-3.8+-blue.svg)](https://python.org)
[![QGIS](https://img.shields.io/badge/QGIS-3.x-green.svg)](https://qgis.org)
[![License](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

</div>

---

## 📋 Table of Contents

- [Overview](#-overview)
- [Features](#-features)
- [Architecture](#-architecture)
- [Quick Start](#-quick-start)
- [Module Documentation](#-module-documentation)
- [Aircraft Registry](#-aircraft-registry)
- [Installation](#-installation)
- [Usage Examples](#-usage-examples)
- [Development](#-development)
- [API References](#-api-references)

---

## 🎯 Overview

FALKE+BLIKK is a powerful geospatial intelligence platform designed for real-time data collection and analysis. The system integrates multiple Norwegian data sources including weather stations, webcams, radar imagery, and aircraft registries to provide comprehensive situational awareness through QGIS visualization.

**Primary Use Cases:**

- 🌦️ Weather monitoring and precipitation tracking
- 📸 Real-time webcam surveillance with smart caching
- 🗺️ Radar image processing and temporal visualization
- ✈️ Aircraft tracking and flight pattern analysis
- 🔍 Geographic search and location intelligence

---

## ✨ Features

### 🌦️ **Weather Intelligence**

- **600+ Weather Stations**: Real-time precipitation data from MET API
- **Temporal Analysis**: Database storage with timestamp tracking
- **QGIS Integration**: Seamless visualization with temporal controller

### 📸 **Webcam Management**

- **Smart Caching**: Only downloads updated thumbnails using timestamp comparison
- **Nationwide Coverage**: 1000+ Norwegian webcams from Windy API
- **Automated Processing**: Batch download with coordinate extraction
- **QGIS Ready**: CSV output for direct map integration

### 🗺️ **Radar Processing**

- **Image Pipeline**: PNG to GeoTIFF conversion with GCP application
- **Coordinate Systems**: EPSG:25832 reprojection for Norwegian mapping
- **Temporal Layers**: Automatic QGIS layer management
- **Real-time Updates**: Continuous radar image processing

### 🌄 **Terrain Shadow Analysis**

- **Sunmask Calculation**: GRASS GIS r.sunmask integration for terrain shadow modeling
- **Regional Coverage**: 9 Norwegian regions with interactive selection menu
- **Batch Processing**: Automated processing of multiple DEM files with progress tracking
- **Smart Workflow**: Duplicate detection, GRASS automation, and QGIS integration

### ✈️ **Aircraft Tracking**

- **Registry Integration**: Norwegian Civil Aviation Authority data
- **Flight Monitoring**: Real-time position tracking with trail visualization
- **Type Classification**: Jets, helicopters, gliders, and microlight aircraft
- **Snapshot Functionality**: Historical flight pattern analysis

---

## 🏗️ Architecture

```
geosint/
├── 🌦️  Weather/                  # Weather ingestion & radar helpers
│   ├── weather.py                # Fetch MET/Frost data → PostGIS
│   ├── overlay.py                # Radar color extraction utilities
│   ├── radar.py                  # Radar handling
│   ├── sun_times_places.py       # Sunrise/sunset helpers
│   ├── precipitationBases.json   # Config bases
│   ├── sunshineBases.json
│   ├── temperatureBases.json
│   └── Lightning/                # (placeholder for lightning)
├── 🗺️  Qgis/                     # PyQGIS integration & GRASS r.sunmask
│   ├── add_temporal_props.py     # Add GeoTIFFs with temporal props
│   ├── convertion.py             # Image processing helpers
│   ├── sunmaskV2.py              # Batch r.sunmask + QGIS import
│   ├── sunmask_parallel.py       # Parallel sunmask runner
│   ├── sunmask_time_series_processor.py
│   ├── webcam.py                 # Windy webcams → CSV/GPKG + layer
│   ├── webcams_last15.py         # Recent webcams only
│   ├── preview.csv
│   ├── preview_folder/
│   └── sunmaskRes/               # Sunmask results (GeoTIFF)
├── ✈️  Aircraft/                  # Flight tracking logic & runners
│   ├── main.py
│   ├── script.py
│   ├── tracking.py
│   └── mikrofly/
├── 🧭  Cabins/                    # DNT and related cabin sources
│   ├── dnt.py
│   ├── dntCabins.json
│   └── ungdomslag.txt
├── 📦  Data/                      # Static data, symbols, and caches
│   ├── aircraft_codes.json
│   ├── fylker.geojson
│   ├── cabin_coordinates/
│   └── …                         # SVG/XML symbols, registries
├── 🧰  Utils/                     # Shared helpers & small tools
│   ├── gis_tools.py
│   ├── overlay.py
│   ├── paths.py
│   ├── places.py
│   ├── anagram.py
│   ├── collectICAO.py
│   ├── extract_all_cabins.py
│   ├── update_luftfartsregisteret.py
│   └── utils.py
├── ⭐  Stars/                     # Astronomical utilities
│   ├── celestial_geolocate.py
│   └── Sky/
├── 🥾  Turruter/                  # Hiking routes utilities
│   └── turruter.py
├── �️  database/                  # Postgres/PostGIS schema & loaders
│   ├── config.py
│   ├── create_tables.py
│   ├── insert.py
│   ├── insert_bases_db.py
│   ├── insert_tidligere_funnsted.py
│   ├── db_tracking.py
│   └── uts.py
├── 📝 logs/                       # Runtime and category logs
├── geosint.qgz                    # QGIS project
├── main.py                        # CLI entry for flight tracking
└── README.md
```

---

## 🚀 Quick Start

### Prerequisites

```bash
# Required software
- Python 3.8+
- QGIS 3.x with PyQGIS
- OSGeo4W (Windows)
- PostgreSQL (optional, for database storage)
```

### Installation

```bash
# Clone repository
git clone https://github.com/KennethOlsen87/falkeblikk.git
cd falkeblikk

# Install dependencies
pip install -r requirements.txt

# Configure API keys
export WINDY_API_KEY="your_windy_api_key"
export FROST_API_KEY="your_met_api_key"
```

### Basic Usage

```bash
# 1. Collect weather data
python Weather/weather.py

# 2. Download webcam thumbnails
python Windy/webcams.py
python Windy/thumbails.py

# 3. Process radar images
C:\OSGeo4W\bin\python-qgis-ltr.bat Qgis/add_temporal_props.py

# 4. Generate terrain shadows
C:\OSGeo4W\bin\python-qgis-ltr.bat Qgis/sunmaskV2.py

# 5. Load data in QGIS
# Import generated CSV files as point layers
```

---

## 📖 Module Documentation

### 🌦️ Weather Intelligence (`Weather/`)

#### `weather.py`

Collects real-time precipitation data from 600+ Norwegian weather stations.

**Features:**

- MET API integration with automatic pagination
- Database storage with temporal indexing
- Quality control and data validation
- QGIS temporal controller compatibility

**Output:** Database records for `rain_observations` layer

#### `overlay.py`

Processes radar imagery for temporal visualization.

**Features:**

- PNG to GeoTIFF conversion
- Ground Control Points (GCP) application
- EPSG:25832 coordinate system reprojection
- Automated QGIS layer management

---

### 📸 Webcam Management (`Windy/`)

#### `webcams.py`

Retrieves comprehensive webcam data from Windy API.

**Features:**

- Paginated API calls for complete dataset coverage
- Norwegian webcam filtering by geographic bounds
- Metadata extraction (coordinates, timestamps, IDs)
- Structured output formatting

**API Bounds:** `63.91,12.72,57.95,4.72` (Norway)

#### `thumbails.py` ⭐ **Smart Caching System**

Intelligent thumbnail management with update detection.

**Key Features:**

- **Timestamp Comparison**: Only downloads changed images
- **JSON Cache**: Persistent storage of download metadata
- **File Integrity**: Path consistency and validation
- **Performance Optimization**: 70-90% skip rate for unchanged content
- **QGIS Integration**: Automatic CSV generation with coordinates

**Cache Logic:**

```python
def is_thumbnail_up_to_date(cache, webcam_id, last_updated_str, filepath):
    # Checks file existence, cache entry, and timestamp comparison
    return cached_timestamp == current_timestamp and file_exists
```

---

### 🗺️ QGIS Integration (`Qgis/`)

#### `add_temporal_props.py`

Manages radar layers in QGIS with temporal properties.

**Usage:**

```bash
C:\OSGeo4W\bin\python-qgis-ltr.bat add_temporal_props.py
```

#### `convertion.py`

Complete image processing pipeline for radar data.

**Process Flow:**

1. Download radar images from MET API
2. Apply Ground Control Points (GCP)
3. Convert PNG to GeoTIFF format
4. Reproject to EPSG:25832 (UTM Zone 32N)
5. Add to QGIS project with temporal properties

#### `sunmaskV2.py` ⭐ **Shadow Analysis System**

Advanced terrain shadow calculation using GRASS GIS and Norwegian DEM data.

**Key Features:**

- **Interactive Regional Selection**: Choose from 9 Norwegian regions (Vestland, Rogaland, Agder, etc.)
- **Automated GRASS Setup**: Dynamic location/mapset creation with UTM Zone 32 projection
- **Batch Processing**: Process multiple DEM files with intelligent duplicate detection
- **Real-time Progress**: Live progress bars with phase-specific updates
- **Smart Caching**: Skip existing sunmask calculations to prevent duplicates
- **QGIS Integration**: Automatic layer import with proper styling

**Technical Specifications:**

```yaml
Input: Norwegian DTM10 UTM32 DEM files (10m resolution)
Processing Resolution: 100m (optimized for performance)
Date/Time: 2024-05-07 05:45:00 (timezone +2)
Output Format: Compressed GeoTIFF
Performance: ~2-6 minutes per DEM file
```

**Usage:**

```bash
# Run interactive sunmask calculation
C:\OSGeo4W\bin\python-qgis-ltr.bat sunmaskV2.py

# Select region from menu:
# vestland, rogaland, agder, telemark, buskerud,
# osloAkershusVestfoldOstfold, moreOgRomsdal, trondelag, innlandet
```

**Processing Workflow:**

1. **Area Selection**: Interactive menu with arrow key navigation
2. **DEM Discovery**: Automatic file detection from DTM10 UTM32 directory
3. **GRASS Environment**: Dynamic location/mapset setup with proper CRS
4. **Shadow Calculation**: r.sunmask execution with Norwegian coordinates
5. **Export**: GeoTIFF creation with EPSG:25832 projection
6. **QGIS Import**: Automatic layer addition with grouped organization

**Output Structure:**

```
sunmaskRes/
├── sunmask_6603_2_10m_z32.tif    # Individual DEM shadows
├── sunmask_6604_1_10m_z32.tif
└── ...                          # One file per processed DEM
```

**Performance Metrics:**

- Vestland (24 files): ~50 minutes total processing
- Rogaland (12 files): ~35 minutes total processing
- Individual DEM: 2-6 minutes depending on terrain complexity
- Memory usage: ~2-4GB during GRASS operations

---

## ✈️ Aircraft Registry

### Norwegian Aviation Data Sources

| **Prefix** | **Aircraft Type** | **Registry**                          |
| ---------- | ----------------- | ------------------------------------- |
| `LN-C__`   | Balloons          | CAA Norway                            |
| `LN-G__`   | Gliders           | CAA Norway                            |
| `LN-O__`   | Helicopters       | CAA Norway                            |
| `LN-Y__`   | Microlight        | NLF (Norwegian Air Sports Federation) |

**Data Source:** [Norwegian Aircraft Registry](http://data.caa.no/nlr/norgesluftfartoyregister.json)

### Flight Tracking Features

- **Real-time Monitoring**: Position updates with trail visualization
- **Type Classification**: Automatic aircraft categorization
- **Snapshot System**: Historical pattern analysis
- **Database Storage**: Separate tables for each aircraft type
- **UFO Detection**: Unidentified flight objects tracking

---

## 🛠️ Installation & Setup

### System Requirements

```yaml
Operating System: Windows 10/11 (primary), Linux (experimental)
Python Version: 3.8 or higher
Memory: 4GB RAM minimum, 8GB recommended
Storage: 10GB for data cache and processing
```

### QGIS Environment Setup

```bash
# Windows OSGeo4W installation required
# Add to PATH:
C:\OSGeo4W\bin
C:\OSGeo4W\apps\Python312

# Verify installation:
python-qgis-ltr --version
```

### Database Configuration (Optional)

```sql
-- PostgreSQL setup for data persistence
CREATE DATABASE falkeblikk;
CREATE USER falkeblikk_user WITH PASSWORD 'your_password';
GRANT ALL PRIVILEGES ON DATABASE falkeblikk TO falkeblikk_user;
```

---

## 📊 Usage Examples

### Weather Data Workflow

```python
# Collect precipitation data
from Weather.weather import WeatherCollector

collector = WeatherCollector()
data = collector.get_precipitation_data()
collector.save_to_database(data)
```

### Webcam Processing

```python
# Smart thumbnail management
from Windy.thumbails import download_thumbnails

# Only downloads changed images based on lastUpdatedOn timestamp
download_thumbnails()  # Automatically skips up-to-date thumbnails
```

### QGIS Integration

```python
# Load webcam data in QGIS
layer = QgsVectorLayer('thumbnails.csv', 'Webcams', 'delimitedtext')
QgsProject.instance().addMapLayer(layer)

# Configure raster image markers
symbol = QgsMarkerSymbol.createSimple({
    'name': 'raster_marker',
    'path': 'thumbnails/',
    'size': '20'
})
```

### Terrain Shadow Analysis

```python
# Interactive sunmask calculation
from Qgis.sunmaskV2 import select_area_interactive, import_dem

# Select region and process DEMs
area_name, dem_files = select_area_interactive()
# Automated GRASS setup and r.sunmask execution
# Output: GeoTIFF files in sunmaskRes/ directory
```

---

## 🔧 Development

### Priority Tasks

- [ ] **Automated Radar Pipeline**: Scheduled radar image processing
- [ ] **Menu System**: Interactive CLI for module selection
- [ ] **Enhanced Error Handling**: Robust retry mechanisms
- [ ] **Performance Optimization**: Multi-threading for data collection
- [ ] **Lightning Data**: Integration with meteorological lightning detection

### Completed Features

- [x] Smart thumbnail caching system
- [x] Aircraft type classification and separate database tables
- [x] Snapshot functionality for flight tracking
- [x] Trail visualization with configurable intervals
- [x] UFO detection and logging
- [x] Weather data integration with Frost API
- [x] **Terrain shadow analysis with GRASS GIS integration**
- [x] **Interactive regional DEM processing with automated workflows**
- [x] **Real-time progress tracking for batch sunmask calculations**

### Known Issues

- **Spinner Display**: Terminal progress indicators need improvement
- **Premium APIs**: Some FlightRadar features require subscription
- **Windows Paths**: Cross-platform path handling improvements needed

---

## 📚 API References

### MET Norway (Frost API)

```python
# Weather data endpoint
https://frost.met.no/observations/v0.jsonld
# Authentication: Client ID required
```

### Windy API

```python
# Webcam data endpoint
https://api.windy.com/webcams/api/v3/webcams
# Authentication: API key required
# Rate Limit: 1000 requests/day
```

### FlightRadar24 API

```python
# Basic flight tracking (limited)
flights = fr_api.get_flights(bounds="63.91,4.72,57.95,12.72")
# Premium features require subscription
```

---

## 📄 License

This project is licensed under the MIT License.

---

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/AmazingFeature`)
3. Commit your changes (`git commit -m 'Add some AmazingFeature'`)
4. Push to the branch (`git push origin feature/AmazingFeature`)
5. Open a Pull Request

---

## 📞 Support

For questions, issues, or contributions:

- **Issues**: [GitHub Issues](https://github.com/KennethOlsen87/falkeblikk/issues)
- **Documentation**: Check the `Usage.md` file for detailed module documentation
- **Email**: falkeblikk@proton.me

---

<div align="center">

**FALKE+BLIKK** - _Empowering geospatial intelligence through automation_

⭐ Star this repository if you find it useful!

</div>
