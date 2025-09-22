import requests
from bs4 import BeautifulSoup
import json
import string
import re

def fetch_aircraft_data():
    base_url = "http://melwin.nlf.no/4DAction/w_Mikroflyregister/"
    aircraft_data = []

    for letter in string.ascii_uppercase:
        url = f"{base_url}{letter}"
        response = requests.get(url)

        if response.status_code != 200:
            print(f"Failed to fetch data for {letter}")
            continue

        soup = BeautifulSoup(response.text, 'html.parser')
        text_data = soup.get_text()

        # Split the data into entries based on the pattern observed in the input
        entries = text_data.split('LN-')
        for entry in entries[1:]:  # Skip the first split part as it is not relevant
            entry = 'LN-' + entry
            aircraft_info = parse_entry(entry)
            aircraft_data.append(aircraft_info)

    return json.dumps(aircraft_data, indent=4, ensure_ascii=False)

def parse_entry(entry):
    lines = entry.strip().split('\n')
    current_aircraft = {}

    # Initialize all required fields with "N/A"
    required_fields = ["Registreringsmerke", "Kategori", "Antall seter", "Serienummer", "Fabrikasjonsår", "Utstedt", "Fornyet", "Utløper", "Eier", "Klubbtilhørighet"]
    for field in required_fields:
        current_aircraft[field] = "N/A"

    current_aircraft["Registreringsmerke"] = lines[0].strip()

    field_patterns = {
        "Kategori": re.compile(r'Kategori:\s*(.*)'),
        "Antall seter": re.compile(r'Antall seter:\s*(.*)'),
        "Serienummer": re.compile(r'Serienummer:\s*(.*)'),
        "Fabrikasjonsår": re.compile(r'Fabrikasjonsår:\s*(.*)'),
        "Utstedt": re.compile(r'Utstedt:\s*(.*)'),
        "Fornyet": re.compile(r'Fornyet:\s*(.*)'),
        "Utløper": re.compile(r'Utløper:\s*(.*)'),
        "Eier": re.compile(r'Eier:\s*(.*)'),
        "Klubbtilhørighet": re.compile(r'Klubbtilhørighet:\s*(.*)')
    }

    owner_info = []
    for line in lines[1:]:
        line = line.strip()
        matched = False
        for field, pattern in field_patterns.items():
            match = pattern.match(line)
            if match:
                current_aircraft[field] = match.group(1).strip()
                matched = True
                if field == "Eier":
                    owner_info.append(match.group(1).strip())
                break
        if not matched and owner_info and not any(pat.match(line) for pat in field_patterns.values()):
            owner_info.append(line)
    
    if owner_info:
        current_aircraft["Eier"] = ' '.join(owner_info).strip()

    return current_aircraft

# Example usage
if __name__ == "__main__":
    aircraft_json_data = fetch_aircraft_data()
    with open('mikro_scraped.json', 'w', encoding='utf-8') as json_file:
        json_file.write(aircraft_json_data)
    print("Aircraft data saved to mikro_scraped.json")
