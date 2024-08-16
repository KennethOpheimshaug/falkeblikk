import requests
import json
import paths

# Function to count the number of aircrafts
def count_aircrafts(file_path):
    try:
        with open(file_path, 'r') as file:
            data = json.load(file)
            return len(data['data'])
    except FileNotFoundError:
        # Return 0 if the file doesn't exist yet
        return 0

# Count the number of aircrafts before the update
before_update_count = count_aircrafts(paths.LUFTFARTOYREGISTER_FILE)

# CRON-job runs every day at 1200
response = requests.get("http://data.caa.no/nlr/norgesluftfartoyregister.json")
if response.status_code == 200:
    with open(paths.LUFTFARTOYREGISTER_FILE, 'w') as file:
        data = response.json()
        json.dump(data, file)
        norske_registreringsmerker = [flight['Registreringsmerke'] for flight in data['data']]
        print("Suksess!\nLuftfartøysregisteret er nå oppdatert.")
        print("Antall registreringsmerker: ", len(norske_registreringsmerker))

    # Count the number of aircrafts after the update
    after_update_count = len(norske_registreringsmerker)

    print(f"Antall fly før oppdatering: {before_update_count}")
    print(f"Antall fly etter oppdatering: {after_update_count}")
else:
    print("Søren! Kallet trynet da den skulle hente data fra luftfartøysregisteret.")
