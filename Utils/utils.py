import json

def load_json(file_path):
    # with open(file_path) as f:
    with open(file_path, "r", encoding="utf-8") as f:  # ✅ Force UTF-8 encoding
        return json.load(f)

def write_to_file(file_path, data, title):
    with open(file_path, 'w') as file:
        file.write(f"{title}:\n")
        for item in data:
            file.write(str(item) + "\n")
            file.write("\n")
            file.write("\n")

def append_to_file(file_path, data):
    with open(file_path, 'a') as file:  # Open in append mode
        for item in data:
            file.write(str(item) + "\n")

def write_to_summary(file_path, data):
    with open(file_path, 'w') as file:
        if isinstance(data, str):
            file.write(data)
        else:
            for item in data:
                file.write(str(item) + "\n")

def check_for_duplicate_ICAO():
    aircraft_codes_path = '/home/kenneth/Desktop/prosjekt/geosint/Data/aircraft_codes.json'
    
    with open(aircraft_codes_path, 'r') as file:
        data = json.load(file)
    
    seen_codes = set()
    
    for aircraft_code in data:
        normalized_code = aircraft_code.strip().upper()

        if normalized_code in seen_codes:
            print(f"Duplicate aircraft code found: {normalized_code}")
        else:
            seen_codes.add(aircraft_code)