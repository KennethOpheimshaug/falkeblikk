# 🌍 Falkeblikk - Geospatial Intelligence Toolkit

<div align="center">

```
______ ___   _      _   __ _____     ______ _     _____ _   __ _   __
|  ___/ _ \ | |    | | / /|  ___| _  | ___ \ |   |_   _| | / /| | / /
| |_ / /_\ \| |    | |/ / | |__ _| |_| |_/ / |     | | | |/ / | |/ /
|  _||  _  || |    |    \ |  __|_   _| ___ \ |     | | |    \ |    \
| |  | | | || |____| |\  \| |___ |_| | |_/ / |_____| |_| |\  \| |\  \
\_|  \_| |_/\_____/\_| \_/\____/     \____/\_____/\___/\_| \_/\_| \_/


Forsamling av Alskens Lure Knep samt Etteretning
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
FALKE+BLIKK/
├── 🌦️  FrostAPI/           # Weather data collection
│   ├── weather.py          # Station data retrieval
│   ├── overlay.py          # Radar processing
│   └── logs/               # Processing logs
├── 📸  Windy/              # Webcam management
│   ├── webcams.py          # API data retrieval
│   ├── thumbails.py        # Smart thumbnail downloader
│   └── thumbnail_cache.json # Update tracking
├── 🗺️  Qgis/               # QGIS integration
│   ├── handle_overlay.py   # Layer management
│   ├── convertion.py       # Image processing
│   └── sunmaskV2.py        # Terrain shadow analysis
├── ✈️  tracker/            # Aircraft monitoring
├── 🔍  Utils/              # Analysis tools
│   ├── places.py           # Geographic search
│   └── anagram.py          # Text analysis
└── 📊  database/           # Data persistence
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
python FrostAPI/weather.py

# 2. Download webcam thumbnails
python Windy/webcams.py
python Windy/thumbails.py

# 3. Process radar images
C:\OSGeo4W\bin\python-qgis-ltr.bat Qgis/handle_overlay.py

# 4. Generate terrain shadows
C:\OSGeo4W\bin\python-qgis-ltr.bat Qgis/sunmaskV2.py

# 5. Load data in QGIS
# Import generated CSV files as point layers
```

---

## 📖 Module Documentation

### 🌦️ Weather Intelligence (`FrostAPI/`)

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

#### `handle_overlay.py`

Manages radar layers in QGIS with temporal properties.

**Usage:**

```bash
C:\OSGeo4W\bin\python-qgis-ltr.bat handle_overlay.py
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
from FrostAPI.weather import WeatherCollector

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

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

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
- **Email**: [Your contact information]

---

<div align="center">

**FALKE+BLIKK** - _Empowering geospatial intelligence through automation_

⭐ Star this repository if you find it useful!

</div>
