import os


def repo_path(*parts: str) -> str:
    return os.path.join(BASE_DIR, *parts)


def _first_existing_path(*candidates: str) -> str:
    for candidate in candidates:
        if candidate and os.path.isfile(candidate):
            return candidate
    return candidates[0] if candidates else ""


# Define base directory (repo root), overrideable for external runtime setups.
BASE_DIR = os.path.abspath(os.getenv("FALKEBLIKK_BASE_DIR", os.path.join(os.path.dirname(__file__), os.pardir)))

# Shared launch paths
QGIS_LTR_BAT = os.getenv(
    "QGIS_LTR_BAT",
    _first_existing_path(
        r"C:\Users\Kenne\AppData\Local\Programs\OSGeo4W\bin\python-qgis.bat",
        r"C:\Users\Kenne\AppData\Local\Programs\OSGeo4W\bin\python-qgis-ltr.bat",
    ),
)

# Main launcher script targets
AIRCRAFT_MAIN_SCRIPT = repo_path("Aircraft", "main.py")
AIRCRAFT_SNAPSHOT_SCRIPT = repo_path("Aircraft", "handle_aircraft.py")
WEATHER_SCRIPT = repo_path("Weather", "weather.py")
WEATHER_NETATMO_PRECIPITATION_SCRIPT = repo_path("Weather", "netatmo_precipitation.py")
CABINS_AIRBNB_SCRIPT = repo_path("Cabins", "airbnb.py")
CABINS_DNT_SCRIPT = repo_path("Cabins", "dnt.py")
CABINS_INATUR_SCRIPT = repo_path("Cabins", "inatur.py")
CABINS_STATSKOG_SCRIPT = repo_path("Cabins", "statskog.py")
QGIS_CONVERTION_SCRIPT = repo_path("Qgis", "convertion.py")
QGIS_ADD_TEMPORAL_PROPS_SCRIPT = repo_path("Qgis", "add_temporal_props.py")
QGIS_NETATMO_PRECIPITATION_SCRIPT = repo_path("Qgis", "netatmo_precipitation.py")
QGIS_AIRBNB_CABINS_SCRIPT = repo_path("Qgis", "airbnb_cabins.py")
QGIS_DNT_CABINS_SCRIPT = repo_path("Qgis", "dnt_cabins.py")
QGIS_INATUR_CABINS_SCRIPT = repo_path("Qgis", "inatur_cabins.py")
QGIS_STATSKOG_CABINS_SCRIPT = repo_path("Qgis", "statskog_cabins.py")
QGIS_SUNMASK_PARALLEL_SCRIPT = repo_path("Qgis", "sunmask_parallel.py")
QGIS_SUNMASK_TIME_SERIES_SCRIPT = repo_path("Qgis", "sunmask_time_series_processor.py")
QGIS_WEBCAMS_LAST15_SCRIPT = repo_path("Qgis", "webcams_last15.py")

# Data files
LUFTFARTOYREGISTER_FILE = repo_path("Data", "luftfartoyregister.json")
AIRCRAFT_CODES_FILE = repo_path("Data", "aircraft_codes.json")
MIKROFLYREGISTER_FILE = repo_path("Data", "new_mikroflyregister.json")
AIRCRAFT_CODES_PATH = repo_path("Data", "aircraft_codes.json")

# Links
LINKS_FILE = repo_path("links.txt")

# Log files
LOGS_DIR = repo_path("logs")
FLIGHTS_FILE = os.path.join(LOGS_DIR, "flights.txt")
NORWEGIAN_FLIGHTS = os.path.join(LOGS_DIR, "norwegian_flights.txt")
MICROFLIGHTS_FILE = os.path.join(LOGS_DIR, "microflights.txt")
GROUND_UNITS_FILE = os.path.join(LOGS_DIR, "ground_units.txt")
HELICOPTERS_FILE = os.path.join(LOGS_DIR, "helicopters.txt")
NONFLIGHTS_FILE = os.path.join(LOGS_DIR, "nonflights.txt")
JETS_FILE = os.path.join(LOGS_DIR, "jets.txt")
PROPELLERS_FILE = os.path.join(LOGS_DIR, "propellers.txt")
UFOS_FILE = os.path.join(LOGS_DIR, "ufos.txt")
GLIDERS_FILE = os.path.join(LOGS_DIR, "gliders.txt")
ERRORS_FILE = os.path.join(LOGS_DIR, "errors.txt")
SUMMARY_FILE = os.path.join(LOGS_DIR, "summary.txt")
LOG_FILE = os.path.join(LOGS_DIR, "collectICAO.txt")
TRACKING_FILE = os.path.join(LOGS_DIR, "tracking.txt")

# Weather files
WEATHER_DIR = repo_path("Weather")
PRECIPITATION_BASES_FILE = os.path.join(WEATHER_DIR, "precipitationBases.json")
SUNSHINE_BASES_FILE = os.path.join(WEATHER_DIR, "sunshineBases.json")
TEMPERATURE_BASES_FILE = os.path.join(WEATHER_DIR, "temperatureBases.json")

# Kamerakartet CSV (primary at repo root; fallback inside folder)
KAMERAKARTET_CSV = repo_path("kamerakartet.csv")
KAMERAKARTET_CSV_FALLBACK = repo_path("kamerakartet", "kamerakartet.csv")

# QGIS preview CSV
QGIS_DIR = repo_path("Qgis")
# The live QGIS project lives outside this repo, so it cannot derive from BASE_DIR.
QGIS_PROJECT_FILE = os.getenv("GEOSINT_PROJECT_FILE", r"C:\Users\Kenne\dev\oggeosint\geosint.qgz")
QGIS_PREVIEW_CSV = os.path.join(QGIS_DIR, "preview.csv")
QGIS_FILTERED_WEBCAMS_DIR = os.path.join(QGIS_DIR, "Filtered webcams")
QGIS_WEBCAMS15_DIR = os.path.join(QGIS_DIR, "webcams15")
QGIS_SUNMASK_RESULTS_DIR = os.path.join(QGIS_DIR, "sunmaskRes")

# Radar directory
SRC = os.path.join(WEATHER_DIR, "log", "radar", "current", "radar_image.png")
FOLDER = os.path.join(WEATHER_DIR, "log", "radar", "current")
BEEN = os.path.join(WEATHER_DIR, "log", "radar", "been")
POINTS = os.path.join(WEATHER_DIR, "log", "georeferencertest.points")
TRANS = os.path.join(WEATHER_DIR, "log", "radar", "current", "georeferencertest_trans.tif")
FINAL_TIFF = os.path.join(WEATHER_DIR, "log", "radar", "current", "radar_current.tif")
RADAR_LAST_3_HOURS_DIR = os.path.join(WEATHER_DIR, "log", "radar", "radar_last_3_hours")

# Shared data files
FYLKER_GEOJSON_FILE = repo_path("Data", "fylker.geojson")
