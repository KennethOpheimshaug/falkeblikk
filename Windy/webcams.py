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

# Windy API authentication key
# auth: pRCaj7iE2XyUCFZOhVAilhU3anLTPzkX 

# Bounding box coordinates for Norway
# Format: {north_latitude},{east_longitude},{south_latitude},{west_longitude}
norwaycoordinateBounds = 63.91, 12.72, 57.95, 4.72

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
        if last_updated_str:
            try:
                # Parse ISO format timestamp and convert to UTC
                last_updated = datetime.fromisoformat(last_updated_str.replace('Z', '+00:00'))
                last_updated = last_updated.replace(tzinfo=None)  # Remove timezone info for comparison
                
                # Check if webcam was updated within the specified time window
                if last_updated >= threshold:
                    recent_webcams.append(webcam)
                    
            except ValueError as e:
                # Handle invalid timestamp formats
                print(f"Error parsing timestamp for webcam {webcam.get('title', 'Unknown')}: {e}")
        print(f"Webcams updated within the last {hours} hour(s): {len(recent_webcams)}")
    
    # Display details of recently updated webcams
    for webcam in recent_webcams:
        last_updated_str = webcam.get('lastUpdatedOn', 'N/A')
        if last_updated_str != 'N/A':
            try:
                # Parse timestamp and format to show only time
                last_updated = datetime.fromisoformat(last_updated_str.replace('Z', '+00:00'))
                time_only = last_updated.strftime('%H:%M:%S')  # Format as HH:MM:SS
                print(f"- {webcam.get('title', 'Unknown')}: {time_only}")
            except ValueError:
                # Fallback to raw timestamp if parsing fails
                print(f"- {webcam.get('title', 'Unknown')}: {last_updated_str}")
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
    
    # HTTP headers required for API authentication
    headers = {
        'accept': 'application/json',
        'x-windy-api-key': 'pRCaj7iE2XyUCFZOhVAilhU3anLTPzkX'
    }
    
    # Initialize data collection variables
    all_webcams = []  # Master list to store all webcam data
    limit = 50  # Number of webcams per API request (max allowed by API)
    total_pages = 25  # Total pages to fetch (based on empirical data: ~1200 webcams / 50 per page)
    
    # Iterate through all pages to collect complete dataset
    for page in range(total_pages):
        # API request parameters for this page
        params = {
            'lang': 'en',  # Language for webcam titles and descriptions
            'limit': limit,  # Number of results per page
            'offset': page * limit,  # Skip previous pages' results
            'bbox': '63.91,12.72,57.95,4.72',  # Bounding box for Norway
            'continents': 'EU',  # Filter to European continent
            'countries': 'NO'  # Filter to Norway only
        }
        
        try:
            print(f"Fetching page {page + 1}/{total_pages} (offset: {page * limit})")
            # Make HTTP GET request to Windy API
            response = requests.get(url, params=params, headers=headers)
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
        'countries': 'NO'  # Norway country filter
    }
    
    # HTTP headers with API key
    headers = {
        'accept': 'application/json',
        'x-windy-api-key': 'pRCaj7iE2XyUCFZOhVAilhU3anLTPzkX'
    }
    
    try:
        # Make API request
        response = requests.get(url, params=params, headers=headers)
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

def get_image(webcam_id):
    """
    Get current thumbnail image URL and location data for a specific webcam
    
    This function makes a detailed API call for a single webcam to retrieve
    its thumbnail image URL, geographical coordinates, and last update timestamp.
    
    Args:
        webcam_id (str): Unique identifier for the webcam
    
    Returns:
        dict: Dictionary containing thumbnail_url, latitude, longitude, and timestamp
        None: If webcam not found or error occurs
    """
    # Construct API endpoint for specific webcam
    url = f'https://api.windy.com/webcams/api/v3/webcams/{webcam_id}'
    
    # Request parameters to include specific data types
    params = {
        'lang': 'en',  # Language setting
        'include': 'images,location'  # Request image URLs and location data
    }
    
    # HTTP headers with authentication
    headers = {
        'accept': 'application/json',
        'x-windy-api-key': 'pRCaj7iE2XyUCFZOhVAilhU3anLTPzkX'
    }
    
    try:
        # Make API request for specific webcam
        response = requests.get(url, params=params, headers=headers)
        response.raise_for_status()  # Check for HTTP errors
        
        data = response.json()
        result = {}
        
        # Extract thumbnail URL from nested JSON structure
        # Path: data.images.current.thumbnail
        if 'images' in data and 'current' in data['images'] and 'thumbnail' in data['images']['current']:
            thumbnail_url = data['images']['current']['thumbnail']
            result['thumbnail_url'] = thumbnail_url
            print(f"Thumbnail URL for webcam {webcam_id}: {thumbnail_url}")
        else:
            # No thumbnail available for this webcam
            print(f"No thumbnail found for webcam {webcam_id}")
            return None
            
        # Extract geographical coordinates
        if 'location' in data:
            location = data['location']
            result['latitude'] = location.get('latitude')
            result['longitude'] = location.get('longitude')
        
        # Extract last update timestamp
        result['lastUpdatedOn'] = data.get('lastUpdatedOn')
        
        return result
            
    except requests.exceptions.RequestException as e:
        # Handle network/HTTP errors
        print(f"Error retrieving image data for webcam {webcam_id}: {e}")
        return None
    except json.JSONDecodeError as e:
        # Handle JSON parsing errors
        print(f"Error parsing JSON for webcam {webcam_id}: {e}")
        return None

def get_thumbnails_urls(webcam_data, limit=None):
    """
    Process webcam data to download thumbnail images and generate metadata files
    
    This is the main processing function that:
    - Extracts thumbnail URLs for each webcam
    - Downloads and saves images to local filesystem
    - Calculates time since last update
    - Generates filenames with coordinate and timestamp info
    - Creates a text file with all metadata for QGIS integration
    
    Args:
        webcam_data (dict): Dictionary containing 'webcams' list
        limit (int, optional): Maximum number of webcams to process. None = process all
    
    Returns:
        list: List of thumbnail dictionaries with metadata
    """
    # Validate input data
    if not webcam_data or 'webcams' not in webcam_data:
        print("No webcam data available")
        return []
    
    # Initialize processing variables
    thumbnails = []  # List to store processed thumbnail metadata
    
    # Determine how many webcams to process
    if limit is None:
        webcams_to_process = webcam_data['webcams']  # Process all webcams
    else:
        webcams_to_process = webcam_data['webcams'][:limit]  # Process limited number
    
    print(f"Getting thumbnails for {len(webcams_to_process)} webcams...")
    
    # Create output directory for thumbnail images
    thumbnails_folder = "thumbnails"
    if not os.path.exists(thumbnails_folder):
        os.makedirs(thumbnails_folder)
        print(f"Created folder: {thumbnails_folder}")
    
    # Initialize list for thumbnail URL metadata (for text file output)
    thumbnail_urls_data = []
    
    # Process each webcam individually
    for i, webcam in enumerate(webcams_to_process):
        # Extract basic webcam information
        webcam_id = webcam.get('webcamId')
        title = webcam.get('title', 'Unknown')
        last_updated_str = webcam.get('lastUpdatedOn', 'N/A')
        
        print(f"Processing {i+1}/{len(webcams_to_process)}: {title}")
        
        # Get detailed image and location data for this webcam
        image_data = get_image(webcam_id)
        if image_data:  # Only proceed if we successfully got image data
            
            # Create thumbnail metadata object
            thumbnail_item = {
                'webcamId': webcam_id,
                'title': title,
                'thumbnail_url': image_data['thumbnail_url'],
                'latitude': image_data.get('latitude'),
                'longitude': image_data.get('longitude'),
                'lastUpdatedOn': image_data.get('lastUpdatedOn', last_updated_str)
            }
            thumbnails.append(thumbnail_item)
            
            # Extract coordinates and timestamp for filename and metadata
            lat = image_data.get('latitude', 'N/A')
            lon = image_data.get('longitude', 'N/A')
            last_updated_timestamp = image_data.get('lastUpdatedOn', last_updated_str)
            
            # Calculate human-readable time since last update
            time_str = 'N/A'
            minutes = 0  # Default value for filename
            if last_updated_timestamp != 'N/A':
                try:
                    # Parse timestamp and calculate time difference
                    last_updated = datetime.fromisoformat(last_updated_timestamp.replace('Z', '+00:00'))
                    now = datetime.utcnow()
                    time_diff = (now - last_updated.replace(tzinfo=None)).total_seconds()
                    
                    # Convert to minutes and seconds
                    minutes = int(time_diff // 60)
                    seconds = int(time_diff % 60)
                    time_str = f"updated {minutes} minutes and {seconds} seconds ago"
                except ValueError:
                    # Handle timestamp parsing errors
                    time_str = 'N/A'
            
            # Create formatted string for thumbnail_urls.txt file
            thumbnail_urls_data.append(f"{title}. Location: {lat}, {lon}. {time_str}. WebcamID: {webcam_id}. LastUpdated: {last_updated_timestamp}: {image_data['thumbnail_url']}")
            
            # Download the thumbnail image immediately
            try:
                # Request the actual image file
                img_response = requests.get(image_data['thumbnail_url'])
                img_response.raise_for_status()  # Check for HTTP errors
                
                # Create filename with coordinates and timestamp (compatible with thumbails.py)
                filename = f"{lat},{lon} - {minutes} minutes ago.jpg"
                
                # Save image to thumbnails folder
                filepath = os.path.join(thumbnails_folder, filename)
                with open(filepath, 'wb') as img_file:
                    img_file.write(img_response.content)  # Write binary image data
                
                print(f"  Downloaded {i+1}/{len(webcams_to_process)}: {filepath}")
                
            except requests.exceptions.RequestException as e:
                # Handle image download errors
                print(f"  Error downloading {i+1}/{len(webcams_to_process)} - {title}: {e}")
            
    print(f"Successfully processed {len(thumbnails)} thumbnails out of {len(webcams_to_process)} webcams")
    
    # Save all thumbnail metadata to text file for external use
    with open("thumbnail_urls.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(thumbnail_urls_data) + "\n")    
    print(f"Thumbnail URLs saved to thumbnail_urls.txt")
    
    return thumbnails

def main():
    """
    Main function to orchestrate the complete webcam data retrieval and processing workflow
    
    This function coordinates the entire process:
    1. Fetches all available webcam data from Windy API (paginated)
    2. Analyzes which webcams have been updated recently
    3. Downloads thumbnail images for all webcams
    4. Generates metadata files for QGIS integration
    5. Provides progress feedback and summary statistics
    
    Output files created:
    - thumbnails/ directory with all downloaded images
    - thumbnail_urls.txt with metadata for each webcam
    
    The process is designed to be robust and handle API errors gracefully.
    """
    print("Starting webcam data retrieval...")
    
    # Step 1: Fetch complete dataset from Windy API
    print("Fetching all webcam data...")
    data = get_all_webcams_data()  # Get all pages of webcam data
    
    # Validate that we got data before proceeding
    if not data:
        print("Failed to retrieve webcam data. Exiting.")
        return
    
    # Step 2: Analyze recent activity (optional analysis step)
    print("\nChecking for recent webcam updates...")
    recent_webcams = check_recent_webcams(data, hours=1)  # Find webcams updated in last hour
    
    # Step 3: Process all webcams to download thumbnails and create metadata
    print("\nStarting thumbnail download process...")
    thumbnails = get_thumbnails_urls(data)  # Process all webcams (no limit)
    
    # Step 4: Display completion summary
    print(f"\nProcess completed! Downloaded {len(thumbnails)} thumbnails.")
    print("Files created:")
    print("- thumbnails/ (folder with all thumbnail images)")
    print("- thumbnail_urls.txt (list of all thumbnail URLs and metadata)")

# Script entry point - only run main() when script is executed directly
if __name__ == "__main__":
    main()

