import subprocess
import re
from datetime import datetime, timedelta

def fetch_weather_radar():
    output_dir = "/home/kenneth/Desktop/prosjekt/geosint/FrostAPI/log"
    
    curl_command = [
        "curl", "-X", "GET", 
        "--header", "Accept: image/png",
        "--verbose",
        "https://api.met.no/weatherapi/radar/2.0/preciptype?area=southern_norway",
        "--output", "temp.png"
    ]
    
    result = subprocess.run(curl_command, check=True, capture_output=True, text=True)
    metadata = result.stderr
    
    last_modified_match = re.search(r'last-modified: (.+)', metadata, re.IGNORECASE)
    
    if last_modified_match:
        last_modified_str = last_modified_match.group(1)
        last_modified_dt = datetime.strptime(last_modified_str, "%a, %d %b %Y %H:%M:%S %Z")
        adjusted_time = last_modified_dt + timedelta(hours=1)
        output_filename = adjusted_time.strftime("%d%m%H%M.png")
        output_path = f"{output_dir}/{output_filename}"
        subprocess.run(["mv", "temp.png", output_path], check=True)
        print(f"Saved radar image as {output_path}")
    else:
        print("Failed to extract last-modified timestamp.")

if __name__ == "__main__":
    fetch_weather_radar()







    # (76, 115, 160)
    # (116, 157, 201)
    # (140, 182, 226)

    # (226, 226, 92)

    # (168, 32, 56)
    # (198, 81, 107)
    # (211, 110, 124)