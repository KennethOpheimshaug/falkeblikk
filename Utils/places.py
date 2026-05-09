import requests
import urllib.parse
import json

def search_places(query, fuzzy=False, utkoordsys=4258, treff_per_side=500, side=1):
    base_url = "https://api.kartverket.no/stedsnavn/v1/sted"
    params = {
        "sok": query,
        "fuzzy": str(fuzzy).lower(),
        "utkoordsys": utkoordsys,
        "treffPerSide": treff_per_side,
        "side": side,
    }
    
    url = f"{base_url}?{urllib.parse.urlencode(params)}"
    response = requests.get(url)
    
    if response.status_code == 200:
        return response.json()
    else:
        return {"error": f"Request failed with status code {response.status_code}"}

def print_turisthytte_places(data):
    if "error" in data:
        print(data["error"])
        return
    
    for place in data.get("navn", []):
        place_type = place.get("navneobjekttype", "Unknown")
        if place_type == "Turisthytte":
            name = place.get("stedsnavn", [{}])[0].get("skrivemåte", "Unknown")
            county = place.get("fylker", [{}])[0].get("fylkesnavn", "Unknown")
            kommunenavn = place.get("kommuner", [{}])[0].get("kommunenavn", "Unknown")
            print(f"{name} in {county}, municipality {kommunenavn}")
            
def display_results(data, search_term):
    if "error" in data:
        print(data["error"])
        return
    
    total_results = data.get("metadata", {}).get("totaltAntallTreff", 0)
    print(f"Total results: {total_results}")
    
    results = set()
    koordinater = set()
    page = 1
    while (page - 1) * 500 < total_results:
        page_data = search_places(search_term, side=page)
        for place in page_data.get("navn", []):
            name = place.get("stedsnavn", [{}])[0].get("skrivemåte", "Unknown")
            county = place.get("fylker", [{}])[0].get("fylkesnavn", "Unknown")
            place_type = place.get("navneobjekttype", "Unknown")
            kommunenavn = place.get("kommuner", [{}])[0].get("kommunenavn", "Unknown")
            representasjonspunkt = place.get("representasjonspunkt", "Unknown")
            results.add(f"{name} i {county}, av type {place_type} i kommune {kommunenavn}.")
            if isinstance(representasjonspunkt, dict):
                nord = representasjonspunkt.get("nord")
                øst = representasjonspunkt.get("øst")
                if nord is not None and øst is not None:
                    koordinater.add(f"{nord},{øst}")
            else:
                koordinater.add(str(representasjonspunkt))
        page += 1
    
    with open("search_results.txt", "a", encoding="utf-8") as file:
        file.write("\n".join(results) + "\n")
    with open("search_results_coordinates.txt", "a", encoding="utf-8") as file:
        file.write("\n".join(koordinater) + "\n")

if __name__ == "__main__":
    search_term = input("Enter search term (use * for wildcard): ")
    results = search_places(search_term)
    display_results(results, search_term)
    # print_turisthytte_places(results)
