r"""
Radar Image Conversion Pipeline

Purpose
-------
Download latest MET Norway radar image, optionally post-process it via an overlay
module, convert to GeoTIFF, (optionally) apply GCPs if a POINTS file exists,
reproject to EPSG:25832, archive the result, and clean temporary files.

Also fetches the latest radar images for the last 3 hours based on a 30 minute interval.

Run this script with the QGIS Python environment:
    C:\\OSGeo4W\\bin\\python-qgis-ltr.bat convertion.py
    

Notes:
    Fetching back radar-images:
        Local time: 1020. time format example: 2025-08-27T06:15:00Z UTC. 
        Need to add 2 hours for local time.
        Last working - 05:25 UTC -> 07:25 local time
        Latest = 08:15. Updates every 5 minutes

        Can go about 3 hours back
"""

import urllib.request
import os
import re
import sys
import shutil
import time
from datetime import datetime, timezone, timedelta
from typing import Optional, Tuple, List

# Ensure project modules are importable when running this as a script.
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from Utils.gis_tools import initialize_qgis_application, load_project, setup_layer_group
from Utils.paths import (
        SRC,
        FOLDER,
        BEEN,
        POINTS,
        TRANS,
        FINAL_TIFF,
        QGIS_PROJECT_FILE,
        RADAR_LAST_3_HOURS_DIR,
)
from Qgis.add_temporal_props import (
    add_temporal_rasters_to_project,
    parse_timestamp_from_filename,
)

try:
    from Utils import overlay
    print("✅ Overlay module available")
except ImportError as e:
    print(f"ℹ️ Overlay module not available: {e}")
    print("   Continuing without overlay processing")
    overlay = None


# Base API endpoint for radar imagery
RADAR_API_URL = "https://api.met.no/weatherapi/radar/2.0/preciptype?area=southern_norway"
TARGET_CRS = "EPSG:25832"
GDAL_CREATE_OPTS_STR = "-co COMPRESS=LZW -co TILED=YES -co BIGTIFF=IF_SAFER"
GDAL_CREATE_OPTS_LIST = ["COMPRESS=LZW", "TILED=YES"]
SLEEP_BETWEEN_DOWNLOADS_SECONDS = 0.5
def _ensure_dir(path: str) -> None:
    os.makedirs(path, exist_ok=True)


def _validate_raster(path: str) -> Tuple[bool, str]:
    try:
        from qgis.core import QgsRasterLayer
        layer = QgsRasterLayer(path, "_validate")
        if not layer.isValid():
            return False, "layer invalid"
        if layer.bandCount() <= 0:
            return False, "no bands"
        return True, f"bands={layer.bandCount()} size={layer.width()}x{layer.height()} crs={layer.crs().authid()}"
    except Exception as e:
        return False, f"validation error: {e}"


def _raster_crs_authid(path: str) -> str:
    """Return a raster's CRS auth id, or "" when it carries no georeferencing."""
    try:
        from qgis.core import QgsRasterLayer
        layer = QgsRasterLayer(path, "_crs_check")
        return layer.crs().authid() if layer.isValid() else ""
    except Exception:
        return ""


def _ensure_processing() -> bool:
    """Attempt to enable QGIS processing and native algorithms."""
    try:
        import processing  # noqa: F401
        from qgis.core import QgsApplication
        from qgis.analysis import QgsNativeAlgorithms
        reg = QgsApplication.processingRegistry()
        # Add native provider if not already present
        if not any(p.id() == "native" for p in reg.providers()):
            reg.addProvider(QgsNativeAlgorithms())
        return True
    except Exception:
        return False


def get_30_minutes_times(base: Optional[datetime] = None) -> List[str]:
    """Return 30-minute timestamps (UTC, ISO8601 Z) for the last 3 hours, starting at 'now'.

    Behavior:
    - Uses local time to determine "now" and aligns down to the nearest 30-minute boundary.
    - Returns 7 timestamps at 30-minute steps: now, -30m, -60m, ..., -180m (3 hours back).
    - Output format: YYYY-MM-DDTHH:MM:SSZ (UTC)
    """
    # Determine local 'now' if not provided, then align to the last 30-minute boundary
    if base is None:
        base = datetime.now().astimezone()
    else:
        # If a naive datetime is passed, attach the local timezone (avoid ValueError)
        if base.tzinfo is None:
            local_tz = datetime.now().astimezone().tzinfo
            base = base.replace(tzinfo=local_tz)

    minute = 30 if base.minute >= 30 else 0
    aligned_local = base.replace(minute=minute, second=0, microsecond=0)

    # Generate 7 half-hour steps going back 3 hours
    steps = [aligned_local - timedelta(minutes=30 * i) for i in range(7)]
    # Convert to UTC and format
    return [dt.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ') for dt in steps]


# Note: We compute and print the 30-minute timestamps in main() to avoid side effects on import.


def download_last_3h_radar_images(timestamps: List[str]) -> List[str]:
    """Download radar images for the provided UTC timestamps into RADAR_LAST_3_HOURS_DIR.

    Returns a list of saved file paths (PNG). Any failed downloads are skipped.
    """
    print("📥 Downloading last 3 hours (every 30 minutes) …")
    saved = []
    try:
        _ensure_dir(RADAR_LAST_3_HOURS_DIR)
        for ts in timestamps:
            # Construct a filesystem-safe filename (Windows doesn't allow ':')
            safe_ts = ts.replace(":", "").replace("-", "")  # e.g., 20250827T083000Z
            out_path = os.path.join(RADAR_LAST_3_HOURS_DIR, f"radar_{safe_ts}.png")
            try:
                # Append time parameter to the base URL (expects ISO8601 UTC Z)
                dl_url = f"{RADAR_API_URL}&time={ts}"
                print(f"   URL: {dl_url}")
                # Small delay to avoid rate limiting (HTTP 429)
                time.sleep(SLEEP_BETWEEN_DOWNLOADS_SECONDS)
                urllib.request.urlretrieve(dl_url, out_path)
                if os.path.exists(out_path):
                    print(f"   ✅ {ts} → {out_path}")
                    saved.append(out_path)
                else:
                    print(f"   ❌ Failed to save for {ts}")
            except Exception as e:
                print(f"   ℹ️ Download failed for {ts}: {e}")
        return saved
    except Exception as e:
        print(f"❌ Error during last-3-hours download: {e}")
        return saved


def _parse_utc_timestamp(timestamp: str) -> datetime:
    return datetime.strptime(timestamp, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def build_last_3_hours_group_name(timestamps: List[str], final_tif_paths: Optional[List[str]] = None) -> str:
    """Build the Prod/Weather subgroup name for the current last-3-hours radar window."""
    if final_tif_paths and timestamps:
        actual_slot_labels = {
            f"{info['month']:02d}{info['day']:02d}_{info['hour']:02d}{info['minute']:02d}"
            for info in (
                parse_timestamp_from_filename(os.path.basename(file_path))
                for file_path in final_tif_paths
            )
            if info
        }
        matched_local_times = [
            local_time
            for local_time in (
                _parse_utc_timestamp(timestamp).astimezone()
                for timestamp in timestamps
            )
            if local_time.strftime("%m%d_%H%M") in actual_slot_labels
        ]
        if matched_local_times:
            from_time = matched_local_times[-1]
            to_time = matched_local_times[0]
            return f"radar_last_3_hours{from_time:%H-%M}-{to_time:%H-%M}"

    if final_tif_paths:
        valid_infos = sorted(
            (
                info
                for info in (
                    parse_timestamp_from_filename(os.path.basename(file_path))
                    for file_path in final_tif_paths
                )
                if info
            ),
            key=lambda info: (info["month"], info["day"], info["hour"], info["minute"]),
        )
        if valid_infos:
            from_info = valid_infos[0]
            to_info = valid_infos[-1]
            return (
                f"radar_last_3_hours"
                f"{from_info['hour']:02d}-{from_info['minute']:02d}-"
                f"{to_info['hour']:02d}-{to_info['minute']:02d}"
            )

    if not timestamps:
        return "radar_last_3_hours"

    local_times = sorted(_parse_utc_timestamp(timestamp).astimezone() for timestamp in timestamps)
    from_time = local_times[0]
    to_time = local_times[-1]
    return f"radar_last_3_hours{from_time:%H-%M}-{to_time:%H-%M}"


def _find_direct_child_group(parent_group, group_name: str):
    if parent_group is None or not hasattr(parent_group, "children"):
        return None

    try:
        children = list(parent_group.children())
    except TypeError:
        return None

    for child in children:
        child_name = child.name() if hasattr(child, "name") else None
        if child_name == group_name:
            return child

    return None


def _build_unique_last_3_hours_group_path(project, base_group_name: str) -> str:
    parent_group = setup_layer_group(project, "Prod/Weather")
    if parent_group is None:
        return f"Prod/Weather/{base_group_name}"

    candidate_name = base_group_name
    suffix = 2
    while _find_direct_child_group(parent_group, candidate_name) is not None:
        candidate_name = f"{base_group_name}_{suffix:02d}"
        suffix += 1

    return f"Prod/Weather/{candidate_name}"


def add_last_3_hours_temporal_layers(final_tif_paths: List[str], timestamps: List[str], project_path: str = QGIS_PROJECT_FILE) -> int:
    """Add the current last-3-hours TIFFs into a run-specific Prod/Weather group."""
    if not final_tif_paths:
        print("ℹ️ No final last-3-hours TIFFs available for QGIS layer update")
        return 0

    base_group_name = build_last_3_hours_group_name(timestamps, final_tif_paths=final_tif_paths)

    project = load_project(project_path)
    if not project:
        print("❌ Cannot load QGIS project for last-3-hours temporal layers")
        return 0

    group_path = _build_unique_last_3_hours_group_path(project, base_group_name)

    processed_count = add_temporal_rasters_to_project(
        project,
        group_path,
        file_paths=final_tif_paths,
        clear_existing_group=False,
    )
    if processed_count == 0:
        return 0

    if not project.write():
        print(f"❌ Error saving project after updating {group_path}")
        return 0

    print(f"✅ Project saved successfully with {processed_count} radar layer(s) in {group_path}")
    return processed_count

def download_radar_image() -> Optional[str]:
    """Download radar image to SRC and optionally run overlay; returns PNG path."""
    print("📥 Downloading radar image …")
    print(f"   URL: {RADAR_API_URL}")
    try:
        _ensure_dir(FOLDER)
        urllib.request.urlretrieve(RADAR_API_URL, SRC)
        if not os.path.exists(SRC):
            print("❌ Download failed")
            return None
        print(f"✅ Downloaded: {SRC}")

        # If overlay available, process into a cleaned PNG next to SRC
        if overlay is not None:
            try:
                print("🔄 Running overlay processing …")
                output_path = os.path.join(FOLDER, "radar_image.png")
                overlay.process_images(FOLDER, output_path)
                if os.path.exists(output_path):
                    print(f"✅ Overlay produced: {output_path}")
                    return output_path
                print("ℹ️ Overlay did not produce expected file; using raw download")
            except Exception as ov_err:
                print(f"ℹ️ Overlay failed ({ov_err}); using raw download")
        return SRC
    except Exception as e:
        print(f"❌ Error downloading radar image: {e}")
        return None


def convert_png_to_tif(src_png: str, out_tif: Optional[str] = None) -> bool:
    """Convert PNG to GeoTIFF using QGIS processing, with a simple fallback.

    If out_tif is None, uses TRANS global; otherwise writes to out_tif.
    """
    print("🖼️  Converting PNG → GeoTIFF …")
    try:
        if not os.path.exists(src_png):
            print(f"❌ Source PNG not found: {src_png}")
            return False
        target_tif = out_tif or TRANS
        _ensure_dir(os.path.dirname(target_tif))

        used_processing = _ensure_processing()
        if used_processing:
            try:
                import processing
                params = {
                    "INPUT": src_png,
                    "OUTPUT": target_tif,
                    "DATA_TYPE": 0,
                    "OPTIONS": GDAL_CREATE_OPTS_STR,
                }
                processing.run("gdal:translate", params)
                ok, info = _validate_raster(target_tif)
                if ok:
                    print(f"✅ Converted with processing ({info})")
                    return True
                print("ℹ️ Processing output invalid; removing and falling back")
                if os.path.exists(target_tif):
                    os.remove(target_tif)
            except Exception as e:
                print(f"ℹ️ Processing translate failed: {e}")

        # Fallback 1: GDAL directly. `processing` is not importable from the
        # standalone QGIS Python, so in practice this is the path that runs.
        # An ungeoreferenced PNG makes GDAL log "no affine transformation and no
        # GCPs" at error level, but the translate itself still succeeds.
        try:
            from osgeo import gdal
            dataset = gdal.Translate(
                target_tif,
                src_png,
                format="GTiff",
                creationOptions=GDAL_CREATE_OPTS_LIST,
            )
            dataset = None
            ok, info = _validate_raster(target_tif)
            if ok:
                print(f"✅ Converted with GDAL ({info})")
                return True
            print("ℹ️ GDAL output invalid; falling back to the QGIS raster writer")
            if os.path.exists(target_tif):
                os.remove(target_tif)
        except Exception as e:
            print(f"ℹ️ GDAL translate failed: {e}")

        # Fallback 2: QgsRasterFileWriter. writeRaster() takes a QgsRasterPipe —
        # handing it the provider raises "arguments did not match any overloaded call".
        try:
            from qgis.core import QgsRasterLayer, QgsRasterFileWriter, QgsRasterPipe
            layer = QgsRasterLayer(src_png, "src_png")
            if not layer.isValid() or layer.bandCount() == 0:
                print("❌ PNG could not be loaded as raster")
                return False
            provider = layer.dataProvider()
            pipe = QgsRasterPipe()
            # clone(), because the pipe takes ownership of the interface it is given.
            if not pipe.set(provider.clone()):
                print("❌ Could not build a raster pipe for the PNG")
                return False
            writer = QgsRasterFileWriter(target_tif)
            writer.setOutputFormat("GTiff")
            writer.setCreateOptions(GDAL_CREATE_OPTS_LIST)
            err = writer.writeRaster(
                pipe, provider.xSize(), provider.ySize(), provider.extent(), provider.crs()
            )
            if err == QgsRasterFileWriter.NoError and os.path.exists(target_tif):
                ok, info = _validate_raster(target_tif)
                if ok:
                    print(f"✅ Converted with file writer ({info})")
                    return True
            print(f"❌ Raster write error code: {err}")
            return False
        except Exception as e:
            print(f"❌ Fallback conversion failed: {e}")
            return False
    except Exception as e:
        print(f"❌ Error converting PNG: {e}")
        return False


def apply_gcps(src_png: str, out_tif: Optional[str] = None) -> bool:
    """Apply GCPs from POINTS to src_png using gdal_translate into the provided output.

    If out_tif is None, uses TRANS global; otherwise writes to out_tif.
    """
    print("📍 Applying Ground Control Points …")
    try:
        if not os.path.exists(POINTS):
            print(f"⚠️ No GCP file at {POINTS}")
            print("   Without it the radar raster cannot be georeferenced — the run will")
            print("   still produce a TIFF, but it will have no CRS and will not line up")
            print("   on the map. Restore the QGIS georeferencer .points file to fix this.")
            return False

        from osgeo import gdal
        gdal.UseExceptions()

        # Parse simple CSV-like points file, skip 2 header lines
        gcp_list = []
        with open(POINTS, "r", encoding="utf-8") as f:
            lines = f.readlines()[2:]
        for line in lines:
            parts = [p.strip() for p in line.split(",")]
            if len(parts) < 4:
                continue
            try:
                mapX, mapY, px, py = map(float, parts[:4])
                gcp_list.append(gdal.GCP(mapX, mapY, 0, px, py))
            except Exception:
                continue
        if not gcp_list:
            print("ℹ️ No valid GCP rows; skipping GCPs")
            return False

        # Use subprocess gdal_translate; most robust and simple
        import subprocess
        target_tif = out_tif or TRANS
        _ensure_dir(os.path.dirname(target_tif))
        cmd = [
            "gdal_translate",
            "-of", "GTiff",
            "-a_srs", TARGET_CRS,
            "-co", GDAL_CREATE_OPTS_LIST[0],
            "-co", GDAL_CREATE_OPTS_LIST[1],
        ]
        for g in gcp_list:
            cmd += ["-gcp", str(g.GCPPixel), str(g.GCPLine), str(g.GCPX), str(g.GCPY)]
        cmd += [src_png, target_tif]

        print("🛠️  Running:", " ".join(cmd))
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0:
            print("❌ gdal_translate failed")
            if res.stderr:
                print(res.stderr)
            return False
        ok, info = _validate_raster(target_tif)
        if ok:
            print(f"✅ GCPs applied ({info})")
            return True
        print("❌ GCP output invalid")
        return False
    except Exception as e:
        print(f"❌ Error applying GCPs: {e}")
        return False

def process_last_3h_images(file_paths: List[str]) -> List[str]:
    """For each downloaded PNG: apply overlay, convert/apply GCPs, and reproject.

    Outputs per file inside RADAR_LAST_3_HOURS_DIR:
      - *_clean.png (overlay output, temporary)
      - *_trans.tif (TIFF after translate/GCPs, temporary)
            - MMDD_HHMM.tif (final reprojected, local time + local date)
    """
    if not file_paths:
        return []
    out_dir = RADAR_LAST_3_HOURS_DIR
    _ensure_dir(out_dir)
    generated_tifs: List[str] = []

    for src_png in file_paths:
        try:
            base = os.path.splitext(os.path.basename(src_png))[0]  # e.g., radar_20250827T083000Z
            clean_png = os.path.join(out_dir, f"{base}_clean.png")
            trans_tif = os.path.join(out_dir, f"{base}_trans.tif")
            # Derive local-time label (MMDD_HHMM) from UTC timestamp in the filename
            ts_str = base.replace("radar_", "", 1)
            try:
                utc_dt = datetime.strptime(ts_str, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
                local_dt = utc_dt.astimezone()
                # Example: 07:00 on 11th of January -> 0111_0700.tif
                final_stem = local_dt.strftime('%m%d_%H%M')
                final_name = f"{final_stem}.tif"
            except Exception:
                # Fallback to original base if parsing fails
                final_stem = base
                final_name = f"{base}.tif"

            final_tif = os.path.join(out_dir, final_name)
            slot_pattern = re.compile(rf"^{re.escape(final_stem)}(?:_\d+)?\.tif$", re.IGNORECASE)
            for existing_name in os.listdir(out_dir):
                if not slot_pattern.match(existing_name):
                    continue
                existing_path = os.path.join(out_dir, existing_name)
                try:
                    os.remove(existing_path)
                except OSError as remove_err:
                    print(f"ℹ️ Could not remove existing slot output {existing_path}: {remove_err}")

            # OVERLAY per image (use overlay.extract_colors_from_image for single file)
            if overlay is not None:
                try:
                    print(f"🔄 Overlay processing {src_png} …")
                    from PIL import Image
                    img = Image.open(src_png).convert("RGBA")
                    out_img = overlay.extract_colors_from_image(img)
                    out_img.save(clean_png, "PNG")
                    png_for_next = clean_png
                    print(f"✅ Overlay produced: {clean_png}")
                except Exception as ov_err:
                    print(f"ℹ️ Overlay failed for {src_png} ({ov_err}); using raw file")
                    png_for_next = src_png
            else:
                png_for_next = src_png

            # Apply GCPs if available, else simple translate
            if not apply_gcps(png_for_next, out_tif=trans_tif):
                if not convert_png_to_tif(png_for_next, out_tif=trans_tif):
                    print(f"❌ Failed to create intermediate TIFF for {src_png}")
                    continue

            # Reproject to EPSG:25832 into final tif
            if reproject(input_file=trans_tif, out_tif=final_tif):
                print(f"🎯 Final reprojected: {final_tif}")
                generated_tifs.append(final_tif)
            else:
                print(f"❌ Reprojection failed for {src_png}")
        except Exception as e:
            print(f"ℹ️ Error processing {src_png}: {e}")
    return generated_tifs

def cleanup_radar_intermediates() -> None:
    """Remove intermediates (_trans, _clean) and raw downloaded PNGs from radar_last_3_hours."""
    target_dir = RADAR_LAST_3_HOURS_DIR
    if not os.path.isdir(target_dir):
        return
    removed = 0
    for name in os.listdir(target_dir):
        path = os.path.join(target_dir, name)
        if not os.path.isfile(path):
            continue
        stem, _ext = os.path.splitext(name)
        # Remove intermediates by stem suffix
        if stem.endswith("_trans") or stem.endswith("_clean"):
            try:
                os.remove(path)
                removed += 1
            except Exception as e:
                print(f"ℹ️ Could not remove {path}: {e}")
            continue
        # Remove the originally downloaded radar_*.png (but keep *_clean.png handled above)
        if name.startswith("radar_") and name.lower().endswith(".png") and not stem.endswith("_clean"):
            try:
                os.remove(path)
                removed += 1
            except Exception as e:
                print(f"ℹ️ Could not remove {path}: {e}")
    if removed:
        print(f"🧹 Cleaned {removed} files from {target_dir}")

def reproject(input_file: Optional[str] = None, out_tif: Optional[str] = None) -> bool:
    """Reproject a raster into EPSG:25832 using processing; fallback to a simple copy.

    Defaults:
    - input_file: TRANS if it exists, otherwise SRC
    - out_tif: FINAL_TIFF
    """
    print("🌍 Reprojecting to EPSG:25832 …")
    try:
        input_file = input_file or (TRANS if os.path.exists(TRANS) else SRC)
        if not os.path.exists(input_file):
            print(f"❌ Input not found: {input_file}")
            return False
        ok, info = _validate_raster(input_file)
        if not ok:
            print(f"❌ Input invalid: {info}")
            return False
        if not _raster_crs_authid(input_file):
            # The fallback below copies the input verbatim, so an unreferenced input
            # yields an unreferenced "reprojected" file. Say so instead of claiming success.
            print(f"⚠️ {os.path.basename(input_file)} has no CRS; it cannot be reprojected")
            print(f"   to {TARGET_CRS}. Apply GCPs from {POINTS} first, or the output will")
            print("   carry no georeferencing.")
        target_final = out_tif or FINAL_TIFF
        if os.path.exists(target_final):
            os.remove(target_final)

        used_processing = _ensure_processing()
        if used_processing:
            try:
                import processing
                params = {
                    "INPUT": input_file,
                    "TARGET_CRS": TARGET_CRS,
                    "RESAMPLING": 0,
                    "OUTPUT": target_final,
                    "OPTIONS": GDAL_CREATE_OPTS_STR,
                }
                processing.run("gdal:warpreproject", params)
                ok2, info2 = _validate_raster(target_final)
                if ok2:
                    print(f"✅ Reprojected ({info2})")
                    return True
                print("ℹ️ Reprojection output invalid; removing")
                if os.path.exists(target_final):
                    os.remove(target_final)
            except Exception as e:
                print(f"ℹ️ Processing warp failed: {e}")

        # Fallback 1: GDAL warp. `processing` is not importable from the standalone
        # QGIS Python, so this is the path that actually runs. It also consumes the
        # GCPs that apply_gcps() attached — a plain copy leaves them unapplied, so the
        # raster keeps an identity geotransform and lands nowhere near Norway.
        try:
            from osgeo import gdal
            warped = gdal.Warp(
                target_final,
                input_file,
                dstSRS=TARGET_CRS,
                resampleAlg="near",
                creationOptions=GDAL_CREATE_OPTS_LIST,
            )
            warped = None
            ok2, info2 = _validate_raster(target_final)
            if ok2:
                print(f"✅ Reprojected with GDAL ({info2})")
                return True
            print("ℹ️ GDAL warp output invalid; removing")
            if os.path.exists(target_final):
                os.remove(target_final)
        except Exception as e:
            print(f"ℹ️ GDAL warp failed: {e}")

        # Fallback 2: just copy input as final (better than nothing)
        try:
            shutil.copy2(input_file, target_final)
            ok3, info3 = _validate_raster(target_final)
            if ok3:
                print(f"⚠️ Copied input as final without reprojecting ({info3})")
                return True
            print("❌ Fallback copy invalid")
            return False
        except Exception as e:
            print(f"❌ Fallback copy failed: {e}")
            return False
    except Exception as e:
        print(f"❌ Error during reprojection: {e}")
        return False

def cleanup_temp_files(extra_files: Optional[List[str]] = None) -> None:
    """Remove TRANS, downloaded SRC copy, and any extras (not FINAL_TIFF)."""
    print("🧹 Cleaning up …")
    temp_files = [TRANS]
    if extra_files:
        temp_files.extend(extra_files)
    for f in temp_files:
        try:
            if f and os.path.exists(f) and os.path.abspath(f) != os.path.abspath(FINAL_TIFF):
                os.remove(f)
                print(f"   Removed: {os.path.basename(f)}")
        except Exception as e:
            print(f"ℹ️ Could not remove {f}: {e}")

def archive_final() -> bool:
    """Copy FINAL_TIFF into BEEN with a timestamped filename."""
    print("📦 Archiving …")
    try:
        if not os.path.exists(FINAL_TIFF):
            print("❌ FINAL_TIFF not found; cannot archive")
            return False
        _ensure_dir(BEEN)
        timestamp = datetime.now().strftime("%m%d_%H%M")
        dest = os.path.join(BEEN, f"{timestamp}.tif")
        shutil.copy2(FINAL_TIFF, dest)
        print(f"✅ Archived to: {dest}")
        return True
    except Exception as e:
        print(f"❌ Archive failed: {e}")
        return False

def main():
    print("🚀 Radar Image Conversion Pipeline")
    print("=" * 50)

    qgs = None
    downloaded_file: Optional[str] = None
    try:
        # First, compute and show the last 3 hours timestamps at 30-min intervals (UTC)
        times = get_30_minutes_times()
        print("ℹ️ 30-minute times for last 3 hours (UTC):")
        for t in times:
            print(f"   - {t}")

        # Then, download the images (does not require QGIS)
        last_3h_files = download_last_3h_radar_images(times)
        if last_3h_files:
            print(f"📚 Saved {len(last_3h_files)} images to {RADAR_LAST_3_HOURS_DIR}")
        else:
            print("ℹ️ No last-3-hours images saved (possible API/time unavailability)")

        # Initialize QGIS (required for the pipeline)
        qgs = initialize_qgis_application()
        if not qgs:
            print("❌ QGIS environment not available")
            print("   Run with: C\\OSGeo4W\\bin\\python-qgis-ltr.bat convertion.py")
            sys.exit(1)

        # Process last 3h files (overlay → tif/gcps → reproject) into radar_last_3_hours
        if last_3h_files:
            last_3h_tifs = process_last_3h_images(last_3h_files)
            # Remove intermediates (_clean, _trans) after final outputs are produced
            cleanup_radar_intermediates()
            if last_3h_tifs:
                added_count = add_last_3_hours_temporal_layers(last_3h_tifs, times)
                if added_count == 0:
                    raise RuntimeError("failed to add last-3-hours temporal layers to project")
            else:
                print("ℹ️ No last-3-hours TIFFs were produced; skipping QGIS temporal layer update")

        # 1) Download (and overlay if available)
        downloaded_file = download_radar_image()
        if not downloaded_file:
            raise RuntimeError("download failed")

        # 2) Apply GCPs if POINTS exists, else simple translate
        applied_gcps = apply_gcps(downloaded_file)
        if not applied_gcps:
            if not convert_png_to_tif(downloaded_file):
                raise RuntimeError("PNG→TIFF conversion failed")

        # 3) Reproject to target CRS
        if not reproject():
            raise RuntimeError("reprojection failed")

        # 4) Archive
        archive_final()

        # 5) Cleanup
        cleanup_temp_files(extra_files=[downloaded_file])

        print("\n" + "=" * 50)
        print("🎉 Success")
        print(f"📄 Final output: {FINAL_TIFF}")
    except KeyboardInterrupt:
        print("\n⚠️ Interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ Failed: {e}")
        sys.exit(1)
    finally:
        if qgs:
            try:
                qgs.exitQgis()
                print("✅ QGIS cleaned up")
            except Exception as e:
                print(f"ℹ️ Cleanup error: {e}")

if __name__ == "__main__":
    main()