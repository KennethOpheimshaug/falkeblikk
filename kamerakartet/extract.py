import requests
import zipfile
import io
import csv
from lxml import etree

# URL fra NetworkLink
URL = "https://kmz.kamerakartet.no/pm/alle.kmz"

# Last ned KMZ
print("Laster ned KMZ...")
resp = requests.get(URL)
resp.raise_for_status()

# Pakk ut KMZ (zip)
with zipfile.ZipFile(io.BytesIO(resp.content)) as kmz:
    # Standard er doc.kml, men vi sjekker alle KML-filer
    kml_files = [f for f in kmz.namelist() if f.endswith(".kml")]
    if not kml_files:
        raise RuntimeError("Fant ingen KML-filer i KMZ.")
    kml_name = kml_files[0]
    print(f"Bruker KML: {kml_name}")
    kml_data = kmz.read(kml_name)

# Parse KML med lxml
ns = {
    "kml": "http://www.opengis.net/kml/2.2",
}
root = etree.fromstring(kml_data)

placemarks = root.findall(".//kml:Placemark", namespaces=ns)

# Lagre til CSV
with open("kamerakartet.csv", "w", newline="", encoding="utf-8") as f:
    writer = csv.writer(f)
    writer.writerow(["name", "description", "lon", "lat"])
    
    for pm in placemarks:
        name = pm.findtext("kml:name", namespaces=ns) or ""
        desc = pm.findtext("kml:description", namespaces=ns) or ""
        
        coord_el = pm.find(".//kml:Point/kml:coordinates", namespaces=ns)
        if coord_el is not None:
            coords = coord_el.text.strip().split(",")
            lon, lat = coords[0], coords[1]
        else:
            lon, lat = "", ""
        
        writer.writerow([name, desc, lon, lat])

print("✅ Ferdig! Lagret som kamerakartet.csv")
