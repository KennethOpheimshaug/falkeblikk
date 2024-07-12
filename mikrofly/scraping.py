import requests
from bs4 import BeautifulSoup
import json
import string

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

    current_aircraft["Registreringsmerke"] = lines[0].strip()

    for line in lines[1:]:
        line = line.strip()
        if 'Kategori:' in line:
            current_aircraft["Kategori"] = line.split(':')[1].strip()
        elif 'Antall seter:' in line:
            current_aircraft["Antall seter"] = line.split(':')[1].strip()
        elif 'Serienummer:' in line:
            current_aircraft["Serienummer"] = line.split(':')[1].strip()
        elif 'Fabrikasjonsår:' in line:
            current_aircraft["Fabrikasjonsår"] = line.split(':')[1].strip()
        elif 'Utstedt:' in line:
            current_aircraft["Utstedt"] = line.split(':')[1].strip()
        elif 'Fornyet:' in line:
            current_aircraft["Fornyet"] = line.split(':')[1].strip()
        elif 'Utløper:' in line:
            current_aircraft["Utløper"] = line.split(':')[1].strip()
        elif 'Eier:' in line:
            # Combine 'Eier' and the following lines until 'Klubbtilhørighet' or empty line
            owner_info = [line.split(':')[1].strip()]
            while lines and not lines[0].startswith('Klubbtilhørighet:') and lines[0].strip():
                owner_info.append(lines.pop(0).strip())
            current_aircraft["Eier"] = ' '.join(owner_info)
        elif 'Klubbtilhørighet:' in line:
            current_aircraft["Klubbtilhørighet"] = line.split(':')[1].strip()
    
    return current_aircraft

# Example usage
if __name__ == "__main__":
    aircraft_json_data = fetch_aircraft_data()
    with open('aircraft_data.json', 'w') as json_file:
        json_file.write(aircraft_json_data)
    print("Aircraft data saved to aircraft_data.json")
