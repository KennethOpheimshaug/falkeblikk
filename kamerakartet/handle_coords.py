import csv
import os
import sys
import json

"""


Notes:
    Kamerakartet: https://www.kamerakartet.no/              
        Totalt antal kameraer: 1677
        - Filtrert ut (nord for Trondheim): 380
        = Kameraer sør for Trondheim: 1297
    Windy:    
        Totalt antall kameraer sør for Trondheim: 1048
        
    Windy + kamerakartet (sør for Trondheim):
        1048 + 1297 - duplikater som er i kamerakartet. 
        
        
    Base count: 1048, Added from Kamerakartet: 1272, Total: 2320
"""





# Ensure we can import from the project-level Utils package
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)
if parent_dir not in sys.path:
    sys.path.append(parent_dir)

from Utils import paths


def load_kamerakartet_latlon_filtered(min_lat: float = 64.0):
    """Load webcams from kamerakartet.csv, convert to (lat, lon), and filter by latitude.

    Does exactly three things:
      1) Imports all rows from kamerakartet.csv (tries repo root, then kamerakartet/ folder).
      2) Converts coordinate order from CSV (lon, lat) to returned order (lat, lon).
    3) Filters out every entry with latitude >= min_lat (default 64.0), i.e. keeps south of Trondheim.

    Input CSV format:
        name,description,lon,lat

    Returns: list[dict] with keys: name, description, lat, lon, coordinates([lat, lon]).
    """
    # Resolve path (primary, then fallback)
    csv_path = paths.KAMERAKARTET_CSV
    if not os.path.exists(csv_path):
        csv_path = paths.KAMERAKARTET_CSV_FALLBACK
    if not os.path.exists(csv_path):
        print(f"kamerakartet.csv not found at {paths.KAMERAKARTET_CSV} or {paths.KAMERAKARTET_CSV_FALLBACK}")
        return []

    results = []
    try:
        with open(csv_path, mode='r', encoding='utf-8', newline='') as f:
            reader = csv.DictReader(f)
            # Expecting headers: name, description, lon, lat
            for row in reader:
                try:
                    lon = float(row.get('lon'))
                    lat = float(row.get('lat'))
                except (TypeError, ValueError):
                    continue
                # Filter: keep only latitude < min_lat
                if lat >= float(min_lat):
                    continue
                name = (row.get('name') or '').strip()
                desc = row.get('description') or ''
                results.append({
                    'name': name,
                    'description': desc,
                    'lat': lat,
                    'lon': lon,
                    'coordinates': [lat, lon],  # lat, lon order as required
                })
    except Exception as e:
        print(f"Failed to read kamerakartet.csv: {e}")
        return []

    return results


def _coord_key(lat: float, lon: float) -> str:
    """Build a normalized 5-decimal matching key for coordinates.

    The matching rule is: compare the first five values of latitude and longitude.
    We implement this by formatting to 5 decimal places for both lat and lon
    to ensure consistent comparison with preview.csv, which uses 5 decimals.
    """
    try:
        return f"{float(lat):.5f},{float(lon):.5f}"
    except Exception:
        return ""


def build_combined_csv(min_lat: float = 64.0) -> str:
    """Combine QGIS preview.csv with Kamerakartet entries into combined.csv.

    Rules:
    - Use preview.csv as the base.
    - Add Kamerakartet entries (filtered to lat < min_lat) only if their
      5-decimal (lat, lon) key does not already exist in preview.csv.
        - Output file: Qgis/combined.csv with columns:
                latitude,longitude,filename,image_path,name,description
            For new Kamerakartet-only rows, filename and image_path are left empty,
            while name and description are populated from Kamerakartet.

    Returns: absolute path to the written combined.csv
    """
    preview_path = paths.QGIS_PREVIEW_CSV
    out_path = os.path.join(paths.QGIS_DIR, "combined.csv")

    # Load base rows from preview.csv
    base_rows = []
    keys = set()
    try:
        with open(preview_path, mode='r', encoding='utf-8', newline='') as f:
            reader = csv.DictReader(f)
            # Expecting headers: latitude, longitude, filename, image_path
            for row in reader:
                try:
                    plat = float(row.get('latitude'))
                    plon = float(row.get('longitude'))
                except (TypeError, ValueError):
                    continue
                k = _coord_key(plat, plon)
                if not k:
                    continue
                keys.add(k)
                # Keep original row as-is to preserve filename/image_path
                base_rows.append({
                    'latitude': f"{plat:.5f}",
                    'longitude': f"{plon:.5f}",
                    'filename': row.get('filename', ''),
                    'image_path': row.get('image_path', ''),
                    'name': '',
                    'description': '',
                })
    except FileNotFoundError:
        # If preview.csv doesn't exist, we will just create from Kamerakartet
        pass

    # Load Kamerakartet (lat < min_lat already applied inside)
    kk_entries = load_kamerakartet_latlon_filtered(min_lat=min_lat)

    added = 0
    for ent in kk_entries:
        lat = ent.get('lat')
        lon = ent.get('lon')
        try:
            k = _coord_key(lat, lon)
        except Exception:
            continue
        if not k or k in keys:
            continue
        keys.add(k)
        base_rows.append({
            'latitude': f"{float(lat):.5f}",
            'longitude': f"{float(lon):.5f}",
            'filename': '',
            'image_path': '',
            'name': ent.get('name', ''),
            'description': ent.get('description', ''),
        })
        added += 1

    # Write combined.csv
    os.makedirs(paths.QGIS_DIR, exist_ok=True)
    with open(out_path, mode='w', encoding='utf-8', newline='') as f:
        fieldnames = ['latitude', 'longitude', 'filename', 'image_path', 'name', 'description']
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for r in base_rows:
            writer.writerow(r)

    print(f"combined.csv written: {out_path}")
    print(f"Base count: {len(base_rows) - added}, Added from Kamerakartet: {added}, Total: {len(base_rows)}")
    return out_path


if __name__ == "__main__":
    # Optional: pass min_lat as first CLI arg, defaults to 64.0
    try:
        min_lat_arg = float(sys.argv[1]) if len(sys.argv) > 1 else 64.0
    except ValueError:
        min_lat_arg = 64.0
    entries = load_kamerakartet_latlon_filtered(min_lat=min_lat_arg)
    # Print kept count
    print(len(entries))
    # Compute and print filtered-out count (valid rows with lat >= min_lat)
    csv_path = paths.KAMERAKARTET_CSV if os.path.exists(paths.KAMERAKARTET_CSV) else paths.KAMERAKARTET_CSV_FALLBACK
    total_valid = 0
    try:
        with open(csv_path, mode='r', encoding='utf-8', newline='') as f:
            reader = csv.DictReader(f)
            for row in reader:
                try:
                    float(row.get('lon'))
                    lat_val = float(row.get('lat'))
                except (TypeError, ValueError):
                    continue
                total_valid += 1
        filtered_out = total_valid - len(entries)
        print(filtered_out)
    except Exception:
        # If any issue reading, skip filtered-out print to avoid noisy errors
        pass

    # Do the same for QGIS preview.csv: count kept (lat < min_lat) and filtered-out
    try:
        preview_path = paths.QGIS_PREVIEW_CSV
        kept_preview = 0
        total_valid_preview = 0
        with open(preview_path, mode='r', encoding='utf-8', newline='') as f:
            reader = csv.DictReader(f)
            for row in reader:
                try:
                    lat_p = float(row.get('latitude'))
                    float(row.get('longitude'))
                except (TypeError, ValueError):
                    continue
                total_valid_preview += 1
                if lat_p < float(min_lat_arg):
                    kept_preview += 1
        print(kept_preview)
        print(total_valid_preview - kept_preview)
    except Exception:
        pass

    # Build the combined file as requested
    try:
        build_combined_csv(min_lat=min_lat_arg)
    except Exception as e:
        print(f"Failed to build combined.csv: {e}")




# {"name": "Åfjord", "description": "<a href=\"https://aarnescam.fosendrift.no/\">Vis kamera</a>", "lat": 63.96836, "lon": 10.22236, "coordinates": [63.96836, 10.22236]}
# {"name": "Sparbu", "description": "<a href=\"http://weather.dyndns.org/www_docs/recent2.html\">Vis kamera</a>", "lat": 63.95297, "lon": 11.43415, "coordinates": [63.95297, 11.43415]}
# {"name": "Hesthagan Marina - Mot vest", "description": "<a href=\"https://hesthaganmarina.no/____impro/1/cam_westbound/webcam000M.jpg\">Vis kamera</a>", "lat": 63.93397, "lon": 10.01933, "coordinates": [63.93397, 10.01933]}
# {"name": "Hesthagan Marina - Mot nord", "description": "<a href=\"https://hesthaganmarina.no/____impro/1/cam_northbound/webcam000M.jpg\">Vis kamera</a>", "lat": 63.93368, "lon": 10.0183, "coordinates": [63.93368, 10.0183]}
# {"name": "Lysøysund Havn", "description": "<a href=\"https://www.ipcamlive.com/lysoysund\">Vis kamera</a>", "lat": 63.88566, "lon": 9.86415, "coordinates": [63.88566, 9.86415]}        
# {"name": "Frøya - Sula", "description": "<a href=\"https://www.videoavisa.net/bilde2/kamera1000M.jpg\">Vis kamera</a>", "lat": 63.84603, "lon": 8.46257, "coordinates": [63.84603, 8.46257]}
# {"name": "Mosvik", "description": "<a href=\"http://178.164.20.9/\">Vis kamera</a>", "lat": 63.82163, "lon": 11.01783, "coordinates": [63.82163, 11.01783]}
# {"name": "Frøya - Strømsholmen Marina", "description": "<a href=\"http://www.videoavisa.com/hamarvikF714/hamarvikF71000M.jpg\">Vis kamera</a>", "lat": 63.79713, "lon": 8.67874, "coordinates": [63.79713, 8.67874]}
# {"name": "Frøya - Svellingen", "description": "<a href=\"https://alvinge.no/\">Vis kamera</a>", "lat": 63.79389, "lon": 8.79729, "coordinates": [63.79389, 8.79729]}
# {"name": "Verdal - Ørmelen(E6)", "description": "<a href=\"https://www.vegvesen.no/trafikk/vaerveikamera/3001037\">Vis kamera</a>", "lat": 63.78593, "lon": 11.464039, "coordinates": [63.78593, 11.464039]}



# 1.
#   KK:     Verdal - Ørmelen(E6) | lat=63.78593, lon=11.46404
#   Preview lat=63.78593, lon=11.46404, 
# 2.
#   KK:     Hjellset(E39) | lat=62.77702, lon=7.45462
#   Preview lat=62.77702, lon=7.45462, 
# 3.
#   KK:     Trollstigen(Fv63) | lat=62.45173, lon=7.66212
#   Preview lat=62.45173, lon=7.66212, 
# 4.
#   KK:     Eidsdal - Indreeide(Fv63) | lat=62.17567, lon=7.16723
#   Preview lat=62.17567, lon=7.16723, 
# 5.
#   KK:     Ospeli bru(Rv15) | lat=61.93815, lon=7.26243
#   Preview lat=61.93815, lon=7.26243, 