import requests
from Utils import places

# Define the URL and base parameters
url = "https://www.dnt.no/api/search"
base_params = {
    "servicelevel": "no-service",
    "tab": "cabins",
    "cabinPage": 1,
}

first_page_data = None
total_matching = None

while True:
    params = dict(base_params)
    response = requests.get(url, params=params)
    if response.status_code == 200:
        data = response.json()
        if "cabinSearchResult" in data:
            result = data["cabinSearchResult"]
            if total_matching is None:
                total_matching = result.get("totalMatching", 0)
                print(f"Total Matching: {total_matching}")
            pages = result.get("pages", [])
            if base_params["cabinPage"] == 1 and pages:
                first_page_data = pages[0]
                first_ten_pages = pages[:10]
            for page in pages:
                print(page.get("pageTitle"))
            if not pages or len(pages) < 10 or (base_params["cabinPage"] * 10) >= total_matching:
                break
            base_params["cabinPage"] += 1
        else:
            print("cabinSearchResult not found in the response.")
            break
    else:
        print(f"Failed to fetch data. Status code: {response.status_code}")
        print(response.text)
        break

if first_page_data:
    print("\nFull data for the first pageTitle:")
    print(first_page_data)

# if first_ten_pages:
#     print("\nFirst 10 pages:")
#     for page in first_ten_pages:
#         search_term = page.get("pageTitle")
#         print(f"\nSearching for places related to: {search_term}")
#         results = places.search_places(search_term)
#         places.display_results(results, search_term)

# Statskog har omlag 120 utleiehytter og mer enn 130 åpne buer i norsk natur.

# SELECT
# 	*
# FROM
# 	TUROGFRILUFTSRUTER_E27054BE3BED4022846A33FF6FE6D865.RUTEINFOPUNKT
# WHERE
# 	VEDLIKEHOLDSANSVARLIG LIKE 'Statskog'
# 	AND (
# 		TILRETTELEGGING LIKE '12'
# 		OR TILRETTELEGGING LIKE '42'
# 		OR TILRETTELEGGING LIKE '43'
# 		OR TILRETTELEGGING LIKE '44'
# 	)

# DNT:

    # Ubetjent
        # 348

    # Selvbetjent
        # 220

    # Betjent
        # 60

    # Nødbu
        # 35

    # Servering
        # 11

    # Dagshytte
        # 10