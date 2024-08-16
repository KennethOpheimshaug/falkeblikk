import requests
import json
import paths


# CRON-job runs every day at 1200
response = requests.get("http://data.caa.no/nlr/norgesluftfartoyregister.json")
if response.status_code == 200:
    with open(paths.LUFTFARTOYREGISTER_FILE, 'w') as file:
        data = response.json()
        json.dump(data, file)
        norske_registreringsmerker = [flight['Registreringsmerke'] for flight in data['data']]
        print("Suksess!\nLuftfartøysregisteret er nå oppdatert.")
        print("Antall registreringsmerker: ", len(norske_registreringsmerker))
else:
    print("Søren! Kallet trynet da den skulle hente data fra luftfartøysregisteret.")