# GEOSINT - Usage Guide

**Author:** Kenneth Opheimshaug | **Version:** 2.0 | **Updated:** June 2025

---

## Overview

GEOSINT is a geospatial intelligence toolkit for automated data collection and QGIS visualization. Start with the modules below in order.

---

## Core Modules

### 🌦️ Weather Data

**`weather.py`**

- Collects precipitation data from 600+ Norwegian weather stations
- Saves to database with timestamps
- Use with QGIS temporal controller for rain_observations layer

### 📸 Webcam Management

**`webcams.py`**

- Retrieves all webcam data from Windy API (paginated)
- Extracts thumbnail URLs and metadata
- Outputs: `thumbnail_urls.txt`

**`thumbails.py`**

- **Smart Downloads:** Only downloads updated thumbnails
- **Caching:** Compares timestamps to skip unchanged images
- **QGIS Ready:** Creates CSV with coordinates for map integration
- Outputs: `thumbnails/` folder + `thumbnails.csv`

### 🗺️ Radar Processing

**`handle_overlay.py`**

- Adds radar images to QGIS with temporal properties
- Usage: `C:\OSGeo4W\bin\python-qgis-ltr.bat handle_overlay.py`

**`convertion.py`**

- Downloads and processes radar images to GeoTIFF
- Applies GCPs and coordinate reprojection
- Usage: `C:\OSGeo4W\bin\python-qgis-ltr.bat convertion.py`

### 🔍 Analysis Tools

**`places.py`**

- Norwegian place name search using Kartverket data
- Outputs: `search_results.txt`

**`anagram.py`**

- Text analysis with dictionary integration
- Example: Input "pateon" → 7 anagrams + synonyms in 2.93s
- Outputs: `anagram_synonyms_results.txt`

**`main.py`**

- Audio processing and aircraft tracking

---

## Quick Setup

1. Install dependencies: `pip install requests qgis-python gdal`
2. Set API keys for Windy and Frost APIs
3. Run scripts in order: `weather.py` → `webcams.py` → `thumbails.py`
4. Load CSV files in QGIS for visualization

---

## QGIS Integration

- Load `thumbnails.csv` as point layer
- Set "Raster image marker" symbology
- Point to `thumbnails/` folder for images
- Enable temporal controller for time-based data
