# import subprocess
# import re
# import shutil  # <-- Import shutil for moving files
# from datetime import datetime, timedelta

# ### DEPRECATED ###
# ### convertion.py is main getter for radar images ###

# def fetch_weather_radar():
#     output_dir = r"C:\Users\KennethOpheimshaug\Dev\geosint\Weather\log"
    
#     curl_command = [
#         "curl", "-X", "GET", 
#         "--header", "Accept: image/png",
#         "--verbose",
#         "https://api.met.no/weatherapi/radar/2.0/preciptype?area=southern_norway",
#         "--output", "temp.png"
#     ]
    
#     result = subprocess.run(curl_command, check=True, capture_output=True, text=True)
#     metadata = result.stderr
    
#     last_modified_match = re.search(r'last-modified: (.+)', metadata, re.IGNORECASE)
    
#     if last_modified_match:
#         last_modified_str = last_modified_match.group(1)
#         last_modified_dt = datetime.strptime(last_modified_str, "%a, %d %b %Y %H:%M:%S %Z")
#         adjusted_time = last_modified_dt + timedelta(hours=1)
#         output_filename = adjusted_time.strftime("%d%m%H%M.png")
#         output_path = f"{output_dir}\\{output_filename}"
        
#         shutil.move("temp.png", output_path)
#         print(f"Saved radar image as {output_path}")
#     else:
#         print("Failed to extract last-modified timestamp.")

# if __name__ == "__main__":
#     fetch_weather_radar()
