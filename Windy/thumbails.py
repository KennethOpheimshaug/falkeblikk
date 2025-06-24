import requests
import os
import re
import json
from urllib.parse import urlparse
from datetime import datetime, timedelta

def load_thumbnail_cache():
    """Load the thumbnail cache from JSON file"""
    cache_file = "thumbnail_cache.json"
    if os.path.exists(cache_file):
        try:
            with open(cache_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        except (json.JSONDecodeError, IOError) as e:
            print(f"Error loading cache file: {e}")
            return {}
    return {}

def save_thumbnail_cache(cache):
    """Save the thumbnail cache to JSON file"""
    cache_file = "thumbnail_cache.json"
    try:
        with open(cache_file, 'w', encoding='utf-8') as f:
            json.dump(cache, f, indent=2, ensure_ascii=False)
    except IOError as e:
        print(f"Error saving cache file: {e}")

def is_thumbnail_up_to_date(cache, webcam_id, last_updated_str, filepath):
    """Check if thumbnail is already up-to-date"""
    # Check if file exists
    if not os.path.exists(filepath):
        return False
    
    # Check if we have cache entry for this webcam
    if str(webcam_id) not in cache:
        return False
    
    cached_entry = cache[str(webcam_id)]
    
    # Compare lastUpdatedOn timestamps
    cached_last_updated = cached_entry.get('lastUpdatedOn')
    if cached_last_updated != last_updated_str:
        return False
    
    # Check if cached filepath matches current filepath
    cached_filepath = cached_entry.get('filepath')
    if cached_filepath != filepath:
        return False
    
    return True

def extract_webcam_id_from_url(url):
    """Extract webcam ID from thumbnail URL"""
    # URL format: https://images-webcams.windy.com/public/XX/WEBCAMID/current/thumbnail/WEBCAMID.jpg
    match = re.search(r'/(\d+)/current/thumbnail/\d+\.jpg', url)
    if match:
        return match.group(1)
    return None

def download_thumbnails():
    """Download thumbnails from URLs in thumbnail_urls.txt file, only if updated"""
    
    # Load thumbnail cache
    cache = load_thumbnail_cache()
    print(f"Loaded cache with {len(cache)} entries")
    
    # Create thumbnails folder if it doesn't exist
    thumbnails_folder = "thumbnails"
    if not os.path.exists(thumbnails_folder):
        os.makedirs(thumbnails_folder)
        print(f"Created folder: {thumbnails_folder}")
    
    # Read the thumbnail_urls.txt file
    try:
        with open("../thumbnail_urls.txt", "r", encoding="utf-8") as f:
            lines = f.readlines()
    except FileNotFoundError:
        # Try in current directory if not found in parent
        try:
            with open("thumbnail_urls.txt", "r", encoding="utf-8") as f:
                lines = f.readlines()
        except FileNotFoundError:
            print("thumbnail_urls.txt file not found in current or parent directory")
            return
    
    print(f"Found {len(lines)} entries in thumbnail_urls.txt")
    
    downloaded_count = 0
    skipped_count = 0
    for i, line in enumerate(lines):
        line = line.strip()
        if not line:
            continue
            
        try:
            # Parse the line format: "Title. Location: lat, lon. updated X minutes and Y seconds ago. WebcamID: ID. LastUpdated: timestamp: URL"
            # Extract latitude, longitude, minutes, webcam ID, lastUpdatedOn, and URL
            match = re.search(r'Location: ([0-9.-]+), ([0-9.-]+)\. updated (\d+) minutes and \d+ seconds ago\. WebcamID: ([0-9]+)\. LastUpdated: ([^:]+): (https?://[^\s]+)', line)
            if not match:
                # Try old format for backward compatibility
                match = re.search(r'Location: ([0-9.-]+), ([0-9.-]+)\. updated (\d+) minutes and \d+ seconds ago: (https?://[^\s]+)', line)
                if not match:
                    print(f"Could not parse line {i+1}: {line}")
                    continue
                
                latitude = match.group(1)
                longitude = match.group(2) 
                minutes = match.group(3)
                url = match.group(4)
                
                # Extract webcam ID from URL (fallback)
                webcam_id = extract_webcam_id_from_url(url)
                last_updated_str = None
            else:
                latitude = match.group(1)
                longitude = match.group(2) 
                minutes = match.group(3)
                webcam_id = match.group(4)
                last_updated_str = match.group(5)
                url = match.group(6)
            
            if not webcam_id:
                print(f"Could not extract webcam ID from line {i+1}")
                continue
            
            # Get file extension from URL
            parsed_url = urlparse(url)
            file_extension = os.path.splitext(parsed_url.path)[1]
            if not file_extension:
                file_extension = '.jpg'  # Default to jpg if no extension
            
            # Create filename with new format: {latitude},{longitude} - {minutes}
            filename = f"{latitude},{longitude} - {minutes} minutes ago{file_extension}"
            filepath = os.path.join(thumbnails_folder, filename)
            
            # Use actual lastUpdatedOn if available, otherwise calculate from minutes
            if not last_updated_str:
                try:
                    current_time = datetime.utcnow()
                    minutes_ago = int(minutes)
                    last_updated = current_time - timedelta(minutes=minutes_ago)
                    last_updated_str = last_updated.isoformat() + 'Z'
                except:
                    last_updated_str = None
            
            # Check if thumbnail is already up-to-date
            if is_thumbnail_up_to_date(cache, webcam_id, last_updated_str, filepath):
                print(f"Skipping {i+1}/{len(lines)} (up-to-date): {filename}")
                skipped_count += 1
                continue
            
            # Download the image
            print(f"Downloading {i+1}/{len(lines)}: {filename}")
            response = requests.get(url, timeout=10)
            response.raise_for_status()
            
            # Save the image
            with open(filepath, 'wb') as img_file:
                img_file.write(response.content)
            
            # Update cache
            cache[str(webcam_id)] = {
                'webcamId': webcam_id,
                'latitude': latitude,
                'longitude': longitude,
                'lastUpdatedOn': last_updated_str,
                'filepath': filepath,
                'downloadedAt': datetime.utcnow().isoformat() + 'Z'
            }
            
            print(f"  Saved: {filepath}")
            downloaded_count += 1
            
        except requests.exceptions.RequestException as e:
            print(f"  Error downloading {url}: {e}")
        except Exception as e:
            print(f"  Error processing line {i+1}: {e}")
    
    # Save updated cache
    save_thumbnail_cache(cache)
    
    print(f"Download complete! Downloaded: {downloaded_count}, Skipped: {skipped_count}, Total: {len(lines)}")

def create_thumbnail_csv():
    """Create a CSV file with thumbnail metadata and cleaned filenames"""
    image_folder = r"C:\Users\KennethOpheimshaug\Dev\geosint\thumbnails"
    output_csv = r'C:\Users\KennethOpheimshaug\Dev\geosint\thumbnails.csv'
    rows = ["latitude,longitude,filename"]

    for fname in os.listdir(image_folder):
        if fname.lower().endswith(".jpg"):
            try:
                # Parse coordinates from filename like: 63.66617_8.26278-40minutesago.jpg
                # or: 58.12529,8.0835 - 11.jpg
                if " - " in fname:
                    # Format: "58.12529,8.0835 - 11.jpg"
                    coord_part = fname.split(" - ")[0].strip()
                    lat_str, lon_str = coord_part.split(",")
                elif "_" in fname and "-" in fname:
                    # Format: "63.66617_8.26278-40minutesago.jpg"
                    coord_part = fname.split("-")[0]  # Get part before the dash
                    lat_str, lon_str = coord_part.split("_")
                else:
                    print(f"⚠️ Skipping: {fname} — Unexpected filename format")
                    continue
                    
                lon = float(lon_str)
                lat = float(lat_str)

                # Sanitize filename: remove spaces, replace commas, normalize
                name_no_ext = os.path.splitext(fname)[0]
                name_clean = name_no_ext.replace(",", "_").replace(" ", "")
                new_fname = name_clean + ".jpg"

                # Rename file if needed
                old_path = os.path.join(image_folder, fname)
                new_path = os.path.join(image_folder, new_fname)
                if fname != new_fname:
                    os.rename(old_path, new_path)
                    print(f"Renamed: {fname} → {new_fname}")

                # Add row to CSV in format: latitude,longitude,filename
                rows.append(f"{lat},{lon},{new_fname}")

            except Exception as e:
                print(f"⚠️ Skipping: {fname} — Error: {e}")

    with open(output_csv, "w") as f:
        f.write("\n".join(rows))

    print("✅ CSV created:", output_csv)

if __name__ == "__main__":
    download_thumbnails()
    create_thumbnail_csv()