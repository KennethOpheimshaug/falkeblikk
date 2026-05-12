r"""Extract ALL cabin coordinates from the GeoPackage to a CSV.

Run with QGIS Python environment for PyQGIS support.

Outputs:
  cabins_all_coordinates.csv         (layer CRS coords)
  cabins_all_coordinates_wgs84.csv   (lon/lat WGS84)
"""
from pathlib import Path
from Utils.gis_tools import initialize_qgis_application, extract_all_coordinates

GPKG_PATH = Path(r"C:/Users/KennethOpheimshaug/Documents/alle_fritidsboliger__matrikkelen.gpkg") // TODO
OUT_CRS = Path("cabins_all_coordinates.csv")
OUT_WGS84 = Path("cabins_all_coordinates_wgs84.csv")


def main():
    qgs = initialize_qgis_application()
    if not qgs:
        print("Failed to initialize QGIS. Aborting.")
        return

    print("\n--- Export original layer CRS coordinates ---")
    res1 = extract_all_coordinates(str(GPKG_PATH), output_file=str(OUT_CRS))
    print(res1)

    print("\n--- Export WGS84 (lon/lat) coordinates ---")
    res2 = extract_all_coordinates(str(GPKG_PATH), output_file=str(OUT_WGS84), as_wgs84=True)
    print(res2)

    qgs.exitQgis()


if __name__ == "__main__":
    main()
