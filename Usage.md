# FALKE+BLIKK - Usage Guide

## Overview

FALKE+BLIKK is a geospatial intelligence toolkit for automated data collection and QGIS visualization. Start with the modules below in order.

---

## Core Modules

### 🌦️ Weather Data

**`Weather/weather.py`**

- Collects precipitation data from 600+ Norwegian weather stations
- Saves to database with timestamps
- Use with QGIS temporal controller for rain_observations layer

### 📸 Webcam Management

**`Qgis/webcam.py`**

- End-to-end Windy webcams workflow for Norway (paginate, download, CSV, QGIS)
- Downloads fresh images into `Qgis/preview_folder/` (cleans old images per run)
- Builds `Qgis/preview.csv` with lat/lon and file paths
- Integrates a permanent layer "webcams" into `geosint.qgz` under group "Windy Webcams"
- Uses Raster Image Marker symbology with dynamic image paths
- Usage: `C:\OSGeo4W\bin\python-qgis-ltr.bat Qgis\webcam.py`

**`webcams_last_15.py`** (file: `Qgis/webcams_last15.py`)

- Filters webcams updated in the last 15 minutes
- Groups downloads by county using `Data/fylker.geojson` (auto-fetched if missing)
- Saves images under `Qgis/Filtered webcams/<County>/`
- Builds `Qgis/webcams15/preview15.csv` and per-county CSVs
- Integrates per-county layers into `geosint.qgz` under `Prod/Webcams last 15`
- Uses Raster Image Marker symbology reading the `image_path` attribute
- Usage: `C:\OSGeo4W\bin\python-qgis-ltr.bat Qgis\webcams_last15.py`

### 🗺️ Radar Processing

**`Qgis/add_temporal_props.py`**

- Adds radar images to QGIS with temporal properties
- Usage: `C:\OSGeo4W\bin\python-qgis-ltr.bat Qgis\add_temporal_props.py`

**`Qgis/convertion.py`**

- Downloads and processes radar images to GeoTIFF
- Applies GCPs and coordinate reprojection
- Usage: `C:\OSGeo4W\bin\python-qgis-ltr.bat Qgis\convertion.py`

### 🔍 Analysis Tools

**`Utils/places.py`**

- Norwegian place name search using Kartverket data
- Outputs: `search_results.txt`

**`Utils/anagram.py`**

- Text analysis with dictionary integration
- Example: Input "pateon" → 7 anagrams + synonyms in 2.93s
- Outputs: `anagram_synonyms_results.txt`

**`main.py`**

- Audio processing and aircraft tracking

---

## Quick Setup

1. Install dependencies: `pip install requests qgis-python gdal`
2. Set API keys for Windy and Frost APIs
3. Run scripts in order: `Weather/weather.py` → `Qgis/webcam.py` (optional: `Qgis/webcams_last15.py`)
4. Load CSV files in QGIS for visualization

---

## QGIS Integration

- Load `Qgis/preview.csv` (from `Qgis/webcam.py`) or `Qgis/webcams15/preview15.csv` (from `Qgis/webcams_last15.py`) as point layer(s)
- Set "Raster image marker" symbology
- For `Qgis/webcam.py`: images live in `Qgis/preview_folder/`
- For `Qgis/webcams_last15.py`: images live in `Qgis/Filtered webcams/<County>/`
- Project integration: layers are added to `geosint.qgz` under "Windy Webcams" or `Prod/Webcams last 15`
- Enable temporal controller if using time-aware layers
