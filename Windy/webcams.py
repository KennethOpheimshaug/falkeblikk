import requests
import json
from datetime import datetime, timedelta

# auth: pRCaj7iE2XyUCFZOhVAilhU3anLTPzkX 

# {north_latitude},{east_longitude},{south_latitude},{west_longitude}
norwaycoordinateBounds = 63.91, 12.72, 57.95, 4.72

def check_recent_webcams(data, hours=1):
    """Check for webcams updated within the last specified hours"""
    if not data or 'webcams' not in data:
        print("No webcam data available")
        return []
    
    # Calculate time threshold
    now = datetime.utcnow()
    threshold = now - timedelta(hours=hours)
    
    recent_webcams = []
    
    for webcam in data['webcams']:
        # Parse the lastUpdatedOn timestamp
        last_updated_str = webcam.get('lastUpdatedOn')
        if last_updated_str:
            try:
                # Parse ISO format timestamp
                last_updated = datetime.fromisoformat(last_updated_str.replace('Z', '+00:00'))
                # Convert to UTC if needed
                last_updated = last_updated.replace(tzinfo=None)
                
                # Check if updated within the last hour
                if last_updated >= threshold:
                    recent_webcams.append(webcam)
                    
            except ValueError as e:
                print(f"Error parsing timestamp for webcam {webcam.get('title', 'Unknown')}: {e}")
        print(f"Webcams updated within the last {hours} hour(s): {len(recent_webcams)}")
    
    for webcam in recent_webcams:
        last_updated_str = webcam.get('lastUpdatedOn', 'N/A')
        if last_updated_str != 'N/A':
            try:
                # Parse and format to show only time
                last_updated = datetime.fromisoformat(last_updated_str.replace('Z', '+00:00'))
                time_only = last_updated.strftime('%H:%M:%S')
                print(f"- {webcam.get('title', 'Unknown')}: {time_only}")
            except ValueError:
                print(f"- {webcam.get('title', 'Unknown')}: {last_updated_str}")
        else:
            print(f"- {webcam.get('title', 'Unknown')}: {last_updated_str}")
    
    return recent_webcams

def get_all_webcams_data():
    """Retrieve all webcam data from Windy API by paginating through all pages"""
    url = 'https://api.windy.com/webcams/api/v3/webcams'
    
    headers = {
        'accept': 'application/json',
        'x-windy-api-key': 'pRCaj7iE2XyUCFZOhVAilhU3anLTPzkX'
    }
    
    all_webcams = []
    page = 0
    limit = 50
    total_pages = 25  # Based on your comment: 24 pages + 1 (0-indexed)
    
    for page in range(total_pages):
        params = {
            'lang': 'en',
            'limit': limit,
            'offset': page * limit,
            'bbox': '63.91,12.72,57.95,4.72',
            'continents': 'EU',
            'countries': 'NO'
        }
        
        try:
            print(f"Fetching page {page + 1}/{total_pages} (offset: {page * limit})")
            response = requests.get(url, params=params, headers=headers)
            response.raise_for_status()
            
            data = response.json()
            
            if 'webcams' in data and data['webcams']:
                all_webcams.extend(data['webcams'])
                print(f"Retrieved {len(data['webcams'])} webcams from page {page + 1}")
            else:
                print(f"No webcams found on page {page + 1}")
                break  # Stop if no more webcams
                
        except requests.exceptions.RequestException as e:
            print(f"Error retrieving page {page + 1}: {e}")
            break
        except json.JSONDecodeError as e:
            print(f"Error parsing JSON for page {page + 1}: {e}")
            break
    
    print(f"Total webcams retrieved: {len(all_webcams)}")
    return {'webcams': all_webcams}

def get_webcams_data():
    """Retrieve webcam data from Windy API and print number of entries"""
    url = 'https://api.windy.com/webcams/api/v3/webcams'
    
    params = {
        'lang': 'en',
        'limit': 50,
        'offset': 0, #pagination
        'bbox': '63.91,12.72,57.95,4.72',
        'continents': 'EU',
        'countries': 'NO'
    }
    
    headers = {
        'accept': 'application/json',
        'x-windy-api-key': 'pRCaj7iE2XyUCFZOhVAilhU3anLTPzkX'
    }
    
    try:
        response = requests.get(url, params=params, headers=headers)
        response.raise_for_status()
        
        data = response.json()
        
        # Print number of entries
        if 'webcams' in data:
            print(f"Number of webcam entries retrieved: {len(data['webcams'])}")
        else:
            print("No webcams found in response")
            
        return data
        
    except requests.exceptions.RequestException as e:
        print(f"Error retrieving data: {e}")
        return None
    except json.JSONDecodeError as e:
        print(f"Error parsing JSON: {e}")
        return None

def get_image(webcam_id):
    """Get current thumbnail image URL and location for a specific webcam"""
    url = f'https://api.windy.com/webcams/api/v3/webcams/{webcam_id}'
    
    params = {
        'lang': 'en',
        'include': 'images,location'
    }
    
    headers = {
        'accept': 'application/json',
        'x-windy-api-key': 'pRCaj7iE2XyUCFZOhVAilhU3anLTPzkX'
    }
    
    try:
        response = requests.get(url, params=params, headers=headers)
        response.raise_for_status()
        
        data = response.json()
        
        result = {}
        
        # Navigate to images/current/thumbnail
        if 'images' in data and 'current' in data['images'] and 'thumbnail' in data['images']['current']:
            thumbnail_url = data['images']['current']['thumbnail']
            result['thumbnail_url'] = thumbnail_url
            print(f"Thumbnail URL for webcam {webcam_id}: {thumbnail_url}")
        else:
            print(f"No thumbnail found for webcam {webcam_id}")
            return None
          # Get location data
        if 'location' in data:
            location = data['location']
            result['latitude'] = location.get('latitude')
            result['longitude'] = location.get('longitude')
        
        # Get lastUpdatedOn from the detailed API response
        result['lastUpdatedOn'] = data.get('lastUpdatedOn')
        
        return result
            
    except requests.exceptions.RequestException as e:
        print(f"Error retrieving image data for webcam {webcam_id}: {e}")
        return None
    except json.JSONDecodeError as e:
        print(f"Error parsing JSON for webcam {webcam_id}: {e}")
        return None

def get_thumbnails_urls(webcam_data, limit=None):
    """Get thumbnail URLs for all or specified number of webcams"""
    if not webcam_data or 'webcams' not in webcam_data:
        print("No webcam data available")
        return []
    
    thumbnails = []
    if limit is None:
        webcams_to_process = webcam_data['webcams']  # Process all webcams
    else:
        webcams_to_process = webcam_data['webcams'][:limit]  # Process limited number
    
    print(f"Getting thumbnails for {len(webcams_to_process)} webcams...")
    for i, webcam in enumerate(webcams_to_process):
        webcam_id = webcam.get('webcamId')
        title = webcam.get('title', 'Unknown')
        last_updated_str = webcam.get('lastUpdatedOn', 'N/A')
        
        print(f"Processing {i+1}/{len(webcams_to_process)}: {title}")
        
        image_data = get_image(webcam_id)
        if image_data:
            thumbnails.append({
                'webcamId': webcam_id,
                'title': title,
                'thumbnail_url': image_data['thumbnail_url'],
                'latitude': image_data.get('latitude'),
                'longitude': image_data.get('longitude'),
                'lastUpdatedOn': image_data.get('lastUpdatedOn', last_updated_str)
            })
    print(f"Successfully retrieved {len(thumbnails)} thumbnails out of {len(webcams_to_process)} webcams")    # Save thumbnail URLs to file
    with open("thumbnail_urls.txt", "w", encoding="utf-8") as f:
        for item in thumbnails:
            lat = item.get('latitude', 'N/A')
            lon = item.get('longitude', 'N/A')
            last_updated_str = item.get('lastUpdatedOn', 'N/A')
            webcam_id = item.get('webcamId', 'N/A')
            
            # Calculate time since last update
            time_str = 'N/A'
            if last_updated_str != 'N/A':
                try:
                    last_updated = datetime.fromisoformat(last_updated_str.replace('Z', '+00:00'))
                    now = datetime.utcnow()
                    time_diff = (now - last_updated.replace(tzinfo=None)).total_seconds()
                    
                    minutes = int(time_diff // 60)
                    seconds = int(time_diff % 60)
                    time_str = f"updated {minutes} minutes and {seconds} seconds ago"
                except ValueError:
                    time_str = 'N/A'
            
            # Include webcam ID and lastUpdatedOn in the file for better tracking
            f.write(f"{item['title']}. Location: {lat}, {lon}. {time_str}. WebcamID: {webcam_id}. LastUpdated: {last_updated_str}: {item['thumbnail_url']}\n")
    
    print(f"Thumbnail URLs saved to thumbnail_urls.txt")
    return thumbnails

# Example usage:
# get_image(1235134756)

# Get all webcam data from all pages and check for recent updates
data = get_all_webcams_data()
if data:
    check_recent_webcams(data, hours=1)
      # Get images for the first 5 webcams
    if 'webcams' in data and data['webcams']:
        print("\nGetting images for first 5 webcams:")
        for i, webcam in enumerate(data['webcams'][:5]):
            webcam_id = webcam.get('webcamId')
            title = webcam.get('title', 'Unknown')
            last_updated_str = webcam.get('lastUpdatedOn', 'N/A')            # Format last updated time
            time_str = 'N/A'
            if last_updated_str != 'N/A':
                try:
                    last_updated = datetime.fromisoformat(last_updated_str.replace('Z', '+00:00'))
                    # Calculate minutes ago
                    now = datetime.utcnow()
                    minutes_ago = int((now - last_updated.replace(tzinfo=None)).total_seconds() / 60)
                    time_str = f"Updated {minutes_ago} minutes ago"
                except ValueError:
                    time_str = last_updated_str
            
            print(f"\n{i+1}. {title} (ID: {webcam_id}) - Last updated: {time_str}")
            get_image(webcam_id)

# Get thumbnails for ALL webcams instead of just first 50
if data:
    get_thumbnails_urls(data)  # Remove limit parameter to get all webcams