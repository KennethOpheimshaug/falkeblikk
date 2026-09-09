import os

# Define base directory
BASE_DIR = r"C:\Users\Kenne\dev\falkeblikk"

# Data files
LUFTFARTOYREGISTER_FILE = os.path.join(BASE_DIR, "Data", "luftfartoyregister.json")
AIRCRAFT_CODES_FILE = os.path.join(BASE_DIR, "Data", "aircraft_codes.json")
MIKROFLYREGISTER_FILE = os.path.join(BASE_DIR, "Data", "new_mikroflyregister.json")
AIRCRAFT_CODES_PATH = os.path.join(BASE_DIR, "Data", "aircraft_codes.json")

# Links
LINKS_FILE = os.path.join(BASE_DIR, "links.txt")

# Log files
LOGS_DIR = os.path.join(BASE_DIR, "logs")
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
WEATHER_DIR = os.path.join(BASE_DIR, "Weather")
PRECIPITATION_BASES_FILE = os.path.join(WEATHER_DIR, "precipitationBases.json")
SUNSHINE_BASES_FILE = os.path.join(WEATHER_DIR, "sunshineBases.json")
TEMPERATURE_BASES_FILE = os.path.join(WEATHER_DIR, "temperatureBases.json")

# Kamerakartet CSV (primary at repo root; fallback inside folder)
KAMERAKARTET_CSV = os.path.join(BASE_DIR, "kamerakartet.csv")
KAMERAKARTET_CSV_FALLBACK = os.path.join(BASE_DIR, "kamerakartet", "kamerakartet.csv")

# QGIS preview CSV
QGIS_DIR = os.path.join(BASE_DIR, "Qgis")
QGIS_PREVIEW_CSV = os.path.join(QGIS_DIR, "preview.csv")

# QGIS LTR launcher (OSGeo4W)
QGIS_LTR_BAT = r"C:\OSGeo4W\bin\qgis-ltr.bat"

# Radar directory
SRC = os.path.join(WEATHER_DIR, "log", "radar", "current", "radar_image.png")
FOLDER = os.path.join(WEATHER_DIR, "log", "radar", "current")
BEEN = os.path.join(WEATHER_DIR, "log", "radar", "been")
POINTS = os.path.join(WEATHER_DIR, "log", "georeferencertest.points")
TRANS = os.path.join(WEATHER_DIR, "log", "radar", "current", "georeferencertest_trans.tif")
FINAL_TIFF = os.path.join(WEATHER_DIR, "log", "radar", "current", "radar_current.tif")
RADAR_LAST_3_HOURS_DIR = os.path.join(WEATHER_DIR, "log", "radar", "radar_last_3_hours")

