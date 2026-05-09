import json

def parse_aircraft_data(data):
    aircraft_data = []
    lines = data.strip().split('\n')
    
    current_aircraft = {}
    for line in lines:
        line = line.strip()
        if line.startswith('LN-'):
            # Save the current aircraft entry if it exists
            if current_aircraft:
                aircraft_data.append(current_aircraft)
                current_aircraft = {}
            
            # Start a new aircraft entry
            current_aircraft["Registreringsmerke"] = line
        
        elif 'Kategori:' in line:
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
    
    # Append the last aircraft entry
    if current_aircraft:
        aircraft_data.append(current_aircraft)
    
    return json.dumps(aircraft_data, indent=4, ensure_ascii=False)

# Example usage
data = """
LN-YAB - MAINAIR - GEMINI FLASH 2

Kategori:	UV
Antall seter:	2
Serienummer:	W-183-386-2
Fabrikasjonsår:	1986
Utstedt:	23.06.1989
Fornyet:	28.09.2021
Utløper:	21.09.2022
Eier:	Nybakk Arve Roger
    Øvre Ranumsvegen 375
    
    2436 VÅLER I SOLØR
Klubbtilhørighet:	SOLUNGEN MIKROFLYKLUBB

LN-YAC - ING.NANDO GROPPO s.r.l - TRIAL

Kategori:	UR
Antall seter:	2
Serienummer:	043/8
Fabrikasjonsår:	2010
Utstedt:	16.07.2010
Fornyet:	14.06.2023
Utløper:	14.06.2024
Eier:	Rohrmuller David
    Bergesideveien 671
    
    2436 VÅLER I SOLØR
Klubbtilhørighet:	PHOENIX SPORTSFLYKLUBB
"""

print(parse_aircraft_data(data))
