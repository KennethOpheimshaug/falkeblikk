"""
Windy Webcam Data Retrieval and Thumbnail Download Script

This script interfaces with the Windy API to:
- Retrieve webcam data for Norway
- Check for recently updated webcams
- Download thumbnail images with location metadata
- Generate files for QGIS integration

Author: Kenneth Opheimshaug
Date: June 2025
"""

import requests
import json
import os
from datetime import datetime, timedelta, timezone
import concurrent.futures
import threading
from typing import List, Dict, Tuple, Optional

# Windy API authentication key
# auth: pRCaj7iE2XyUCFZOhVAilhU3anLTPzkX 

# Global session for connection reuse
session = requests.Session()
session.headers.update({
    'accept': 'application/json',
    'x-windy-api-key': 'pRCaj7iE2XyUCFZOhVAilhU3anLTPzkX'
})

# Thread-safe print lock
print_lock = threading.Lock()

def thread_safe_print(message):
    """Thread-safe printing for concurrent operations"""
    with print_lock:
        print(message)

def parse_timestamp(timestamp_str):
    """
    Utility function to parse timestamp strings consistently
    
    Args:
        timestamp_str (str): ISO format timestamp string
    
    Returns:
        datetime: Parsed datetime object, or None if parsing fails
    """
    if not timestamp_str:
        return None
    try:
        # Parse ISO format timestamp and convert to UTC
        return datetime.fromisoformat(timestamp_str.replace('Z', '+00:00')).replace(tzinfo=None)
    except ValueError:
        return None

def check_recent_webcams(data, hours=1):
    """
    Check for webcams updated within the last specified hours
    
    This function filters webcam data to find cameras that have been updated recently.
    It parses timestamps and compares them against a time threshold.
    
    Args:
        data (dict): Webcam data containing 'webcams' list
        hours (int): Number of hours to look back for updates (default: 1)
    
    Returns:
        list: List of recently updated webcam objects
    """
    # Validate input data structure
    if not data or 'webcams' not in data:
        print("No webcam data available")
        return []
    
    # Calculate time threshold for "recent" updates
    now = datetime.utcnow()  # Get current UTC time
    threshold = now - timedelta(hours=hours)  # Subtract specified hours
    
    recent_webcams = []
    
    # Iterate through all webcams to check update times
    for webcam in data['webcams']:
        # Extract timestamp string from webcam data
        last_updated_str = webcam.get('lastUpdatedOn')
        last_updated = parse_timestamp(last_updated_str)
        
        if last_updated and last_updated >= threshold:
            recent_webcams.append(webcam)
        elif not last_updated and last_updated_str:
            print(f"Error parsing timestamp for webcam {webcam.get('title', 'Unknown')}")
    
    print(f"Webcams updated within the last {hours} hour(s): {len(recent_webcams)}")
    
    # Display details of recently updated webcams
    for webcam in recent_webcams:
        last_updated_str = webcam.get('lastUpdatedOn', 'N/A')
        last_updated = parse_timestamp(last_updated_str)
        if last_updated:
            time_only = last_updated.strftime('%H:%M:%S')  # Format as HH:MM:SS
            print(f"- {webcam.get('title', 'Unknown')}: {time_only}")
        else:
            print(f"- {webcam.get('title', 'Unknown')}: {last_updated_str}")
    
    return recent_webcams

def get_all_webcams_data():
    """
    Retrieve all webcam data from Windy API by paginating through all pages
    
    This function makes multiple API calls to get complete webcam data for Norway.
    It handles pagination to ensure all available webcams are retrieved.
    
    Returns:
        dict: Dictionary containing 'webcams' list with all webcam data
    """
    # Windy API endpoint for webcam data
    url = 'https://api.windy.com/webcams/api/v3/webcams'
    
    # Initialize data collection variables
    all_webcams = []  # Master list to store all webcam data
    limit = 50  # Number of webcams per API request (max allowed by API)
    total_pages = 25  # Total pages to fetch (based on empirical data: ~1200 webcams / 50 per page)
    
    # Iterate through all pages to collect complete dataset
    for page in range(total_pages):
        # API request parameters for this page - include images and location data
        params = {
            'lang': 'en',  # Language for webcam titles and descriptions
            'limit': limit,  # Number of results per page
            'offset': page * limit,  # Skip previous pages' results
            'bbox': '63.91,12.72,57.95,4.72',  # Bounding box for Norway
            'continents': 'EU',  # Filter to European continent
            'countries': 'NO',  # Filter to Norway only
            'include': 'images,location'  # Include image URLs and location data to reduce API calls later
        }
        
        try:
            print(f"Fetching page {page + 1}/{total_pages} (offset: {page * limit})")
            # Make HTTP GET request to Windy API using session for connection reuse
            response = session.get(url, params=params)
            response.raise_for_status()  # Raise exception for HTTP errors
            
            # Parse JSON response
            data = response.json()
            
            # Check if response contains webcam data
            if 'webcams' in data and data['webcams']:
                all_webcams.extend(data['webcams'])  # Add webcams to master list
                print(f"Retrieved {len(data['webcams'])} webcams from page {page + 1}")
            else:
                print(f"No webcams found on page {page + 1}")
                break  # Stop pagination if no more webcams found
                
        except requests.exceptions.RequestException as e:
            # Handle HTTP/network errors
            print(f"Error retrieving page {page + 1}: {e}")
            break
        except json.JSONDecodeError as e:
            # Handle JSON parsing errors
            print(f"Error parsing JSON for page {page + 1}: {e}")
            break
    
    print(f"Total webcams retrieved: {len(all_webcams)}")
    return {'webcams': all_webcams}  # Return in expected format

def get_webcams_data():
    """
    Retrieve single page of webcam data from Windy API
    
    This function gets the first 50 webcams from the API, primarily used for testing
    or when you only need a small sample of webcam data.
    
    Returns:
        dict: Dictionary containing webcam data, or None if error occurs
    """
    # Windy API endpoint
    url = 'https://api.windy.com/webcams/api/v3/webcams'
    
    # API request parameters for single page
    params = {
        'lang': 'en',  # Language setting
        'limit': 50,  # Maximum results per request
        'offset': 0,  # Start from first result (no pagination)
        'bbox': '63.91,12.72,57.95,4.72',  # Norway bounding box
        'continents': 'EU',  # European continent filter
        'countries': 'NO',  # Norway country filter
        'include': 'images,location'  # Include image URLs and location data
    }
    
    try:
        # Make API request using session
        response = session.get(url, params=params)
        response.raise_for_status()  # Check for HTTP errors
        
        # Parse JSON response
        data = response.json()
        
        # Display count of retrieved webcams
        if 'webcams' in data:
            print(f"Number of webcam entries retrieved: {len(data['webcams'])}")
        else:
            print("No webcams found in response")
            
        return data
        
    except requests.exceptions.RequestException as e:
        # Handle network/HTTP errors
        print(f"Error retrieving data: {e}")
        return None
    except json.JSONDecodeError as e:
        # Handle JSON parsing errors
        print(f"Error parsing JSON: {e}")
        return None

def calculate_time_since_update(timestamp_str):
    """
    Calculate human-readable time since last update and minutes for filename
    
    Args:
        timestamp_str (str): ISO format timestamp string
    
    Returns:
        tuple: (time_str, minutes) - human readable string and minutes as integer
    """
    if not timestamp_str or timestamp_str == 'N/A':
        return 'N/A', 0
    
    last_updated = parse_timestamp(timestamp_str)
    if not last_updated:
        return 'N/A', 0
    
    now = datetime.utcnow()
    time_diff = (now - last_updated).total_seconds()
    
    # Convert to minutes and seconds
    minutes = int(time_diff // 60)
    seconds = int(time_diff % 60)
    time_str = f"updated {minutes} minutes and {seconds} seconds ago"
    
    return time_str, minutes

def check_existing_thumbnail(latitude, longitude, minutes, thumbnails_folder):
    """
    Check if a thumbnail with the same coordinates and timestamp already exists
    
    Args:
        latitude (float): Webcam latitude
        longitude (float): Webcam longitude
        minutes (int): Minutes since last update
        thumbnails_folder (str): Path to thumbnails directory
    
    Returns:
        bool: True if file already exists, False otherwise
    """
    filename = f"{latitude},{longitude} - {minutes} minutes ago.jpg"
    filepath = os.path.join(thumbnails_folder, filename)
    return os.path.exists(filepath)

def filter_valid_webcams(webcam_data: Dict) -> List[Dict]:
    """
    Pre-filter webcam data to only include webcams with valid thumbnail and location data
    
    Args:
        webcam_data (dict): Dictionary containing 'webcams' list
    
    Returns:
        list: List of valid webcam objects with required data
    """
    if not webcam_data or 'webcams' not in webcam_data:
        return []
    
    valid_webcams = []
    for webcam in webcam_data['webcams']:
        # Check for required thumbnail URL
        has_thumbnail = (
            'images' in webcam and 
            'current' in webcam['images'] and 
            'thumbnail' in webcam['images']['current'] and
            webcam['images']['current']['thumbnail']
        )
        
        # Check for required location data
        has_location = (
            'location' in webcam and
            webcam['location'].get('latitude') is not None and
            webcam['location'].get('longitude') is not None
        )
        
        if has_thumbnail and has_location:
            valid_webcams.append(webcam)
    
    return valid_webcams

def download_single_thumbnail(webcam_data: Tuple[int, Dict, str]) -> Dict:
    """
    Download a single thumbnail image (designed for concurrent execution)
    
    Args:
        webcam_data: Tuple of (index, webcam_dict, thumbnails_folder)
    
    Returns:
        dict: Result with success status and metadata
    """
    index, webcam, thumbnails_folder = webcam_data
    
    # Extract data
    webcam_id = webcam.get('webcamId')
    title = webcam.get('title', 'Unknown')
    last_updated_str = webcam.get('lastUpdatedOn', 'N/A')
    
    # Get thumbnail URL and location (already validated in filter)
    thumbnail_url = webcam['images']['current']['thumbnail']
    location = webcam['location']
    latitude = location['latitude']
    longitude = location['longitude']
    
    # Calculate time since update
    time_str, minutes = calculate_time_since_update(last_updated_str)
    
    # Create thumbnail metadata
    thumbnail_item = {
        'webcamId': webcam_id,
        'title': title,
        'thumbnail_url': thumbnail_url,
        'latitude': latitude,
        'longitude': longitude,
        'lastUpdatedOn': last_updated_str
    }
    
    # Create metadata string for file output
    metadata_string = f"{title}. Location: {latitude}, {longitude}. {time_str}. WebcamID: {webcam_id}. LastUpdated: {last_updated_str}: {thumbnail_url}"
    
    # Check if file already exists
    if check_existing_thumbnail(latitude, longitude, minutes, thumbnails_folder):
        return {
            'status': 'skipped',
            'index': index,
            'title': title,
            'thumbnail_item': thumbnail_item,
            'metadata_string': metadata_string,
            'filename': f"{latitude},{longitude} - {minutes} minutes ago.jpg"
        }
    
    # Download the image
    try:
        img_response = session.get(thumbnail_url)
        img_response.raise_for_status()
        
        filename = f"{latitude},{longitude} - {minutes} minutes ago.jpg"
        filepath = os.path.join(thumbnails_folder, filename)
        
        with open(filepath, 'wb') as img_file:
            img_file.write(img_response.content)
        
        return {
            'status': 'downloaded',
            'index': index,
            'title': title,
            'thumbnail_item': thumbnail_item,
            'metadata_string': metadata_string,
            'filename': filename,
            'filepath': filepath
        }
        
    except requests.exceptions.RequestException as e:
        return {
            'status': 'error',
            'index': index,
            'title': title,
            'thumbnail_item': thumbnail_item,
            'metadata_string': metadata_string,
            'error': str(e)
        }

def get_thumbnails_urls(webcam_data, limit=None, max_workers=10):
    """
    Process webcam data to download thumbnail images and generate metadata files
    
    Optimized version with concurrent downloads and batch processing for maximum performance.
    
    Args:
        webcam_data (dict): Dictionary containing 'webcams' list
        limit (int, optional): Maximum number of webcams to process. None = process all
        max_workers (int): Maximum number of concurrent download threads (default: 10)
    
    Returns:
        list: List of thumbnail dictionaries with metadata
    """
    # Validate input data
    if not webcam_data or 'webcams' not in webcam_data:
        print("No webcam data available")
        return []
    
    # Pre-filter to only valid webcams
    print("Filtering webcams with valid data...")
    valid_webcams = filter_valid_webcams(webcam_data)
    
    if not valid_webcams:
        print("No valid webcams found with thumbnail and location data")
        return []
    
    # Apply limit if specified
    if limit is not None:
        valid_webcams = valid_webcams[:limit]
    
    print(f"Processing {len(valid_webcams)} valid webcams with {max_workers} concurrent workers...")
    
    # Create output directory
    thumbnails_folder = "thumbnails"
    if not os.path.exists(thumbnails_folder):
        os.makedirs(thumbnails_folder)
        print(f"Created folder: {thumbnails_folder}")
    
    # Prepare data for concurrent processing
    webcam_tasks = [(i, webcam, thumbnails_folder) for i, webcam in enumerate(valid_webcams)]
    
    # Process downloads concurrently
    thumbnails = []
    thumbnail_urls_data = []
    downloaded_count = 0
    skipped_count = 0
    error_count = 0
    
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
        # Submit all tasks
        future_to_webcam = {executor.submit(download_single_thumbnail, task): task for task in webcam_tasks}
        
        # Process completed tasks
        for future in concurrent.futures.as_completed(future_to_webcam):
            result = future.result()
            
            # Add thumbnail metadata
            thumbnails.append(result['thumbnail_item'])
            thumbnail_urls_data.append(result['metadata_string'])
            
            # Handle result based on status
            if result['status'] == 'downloaded':
                downloaded_count += 1
                thread_safe_print(f"  ✓ Downloaded {result['index']+1}/{len(valid_webcams)}: {result['filename']}")
            elif result['status'] == 'skipped':
                skipped_count += 1
                thread_safe_print(f"  ⏭ Skipped {result['index']+1}/{len(valid_webcams)}: {result['filename']} (already exists)")
            elif result['status'] == 'error':
                error_count += 1
                thread_safe_print(f"  ❌ Error {result['index']+1}/{len(valid_webcams)}: {result['title']} - {result['error']}")
    
    # Print summary statistics
    print(f"\n📊 Processing Summary:")
    print(f"   Total processed: {len(thumbnails)}")
    print(f"   Downloaded: {downloaded_count}")
    print(f"   Skipped (already exist): {skipped_count}")
    print(f"   Errors: {error_count}")
    
    # Save metadata to file
    with open("thumbnail_urls.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(thumbnail_urls_data) + "\n")
    print(f"   Thumbnail URLs saved to thumbnail_urls.txt")
    
    return thumbnails

def main(max_workers=10):
    """
    Main function to orchestrate the complete webcam data retrieval and processing workflow
    
    This function coordinates the entire process:
    1. Fetches all available webcam data from Windy API (paginated)
    2. Analyzes which webcams have been updated recently
    3. Downloads thumbnail images for all webcams using concurrent processing
    4. Generates metadata files for QGIS integration
    5. Provides progress feedback and summary statistics
    
    Args:
        max_workers (int): Maximum number of concurrent download threads (default: 10)
    
    Output files created:
    - thumbnails/ directory with all downloaded images
    - thumbnail_urls.txt with metadata for each webcam
    
    The process is designed to be robust and handle API errors gracefully.
    """
    print("🚀 Starting optimized webcam data retrieval...")
    
    # Step 1: Fetch complete dataset from Windy API
    print("📡 Fetching all webcam data...")
    data = get_all_webcams_data()  # Get all pages of webcam data
    
    # Validate that we got data before proceeding
    if not data:
        print("❌ Failed to retrieve webcam data. Exiting.")
        return
    
    # Step 2: Analyze recent activity (optional analysis step)
    print("\n🔍 Checking for recent webcam updates...")
    recent_webcams = check_recent_webcams(data, hours=1)  # Find webcams updated in last hour
    
    # Step 3: Process all webcams to download thumbnails and create metadata
    print(f"\n⚡ Starting concurrent thumbnail download process with {max_workers} workers...")
    thumbnails = get_thumbnails_urls(data, max_workers=max_workers)  # Process all webcams with concurrency
    
    # Step 4: Display completion summary
    print(f"\n✅ Process completed! Processed {len(thumbnails)} webcams.")
    print("📁 Files created:")
    print("   - thumbnails/ (folder with all thumbnail images)")
    print("   - thumbnail_urls.txt (list of all thumbnail URLs and metadata)")
    print(f"🔧 Used {max_workers} concurrent workers for optimal performance")

# Script entry point - only run main() when script is executed directly
if __name__ == "__main__":
    # You can adjust max_workers based on your system capabilities
    # Default: 10 workers, can be increased for faster systems
    main(max_workers=15)  # Increased from 10 for better performance

