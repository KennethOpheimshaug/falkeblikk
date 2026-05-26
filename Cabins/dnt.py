import httpx
import json
import asyncio
# from Utils import places


"""
Ubetjente hytter
Dette er som regel små hytter, ofte med sikringsbu med ekstraplasser. 
Det finnes også større ubetjente hytter. 
Hyttene er utstyrt med senger og dyner (på enkelte kun tepper), kokemuligheter med kjeler, dekketøy og ved. 
Hyttene er åpne eller låst med DNTs standardnøkkel.


Selvbetjent hytte
Som en ubetjent hytte, men med et rikholdig matvarelager med middagsretter, pålegg, knekkebrød og lignende, som kan kjøpes på hytta. 
Hyttene er åpne eller låst med DNTs standardnøkkel, og kan ha hyttevakt i sesongene.

Fra https://www.dnt.no/sok/?tab=cabins
    Ubetjent
        353

    Selvbetjent
        216

SELECT * FROM turogfriluftsruter.friluftslivtilrettelegging
    "4"	"Benker/bord"
    "5"	"Bro"
    "6"	"Brygge"
    "7"	"Bål-/grillplasser"
    "8"	"Båtutsettingsrampe"
    "12"	"Hytte"
    "13"	"Informasjonsskilt/tavle"
    "14"	"Kiosk/serveringssted"
    "18"	"Markbearbeiding"
    "22"	"Parkeringsplass"
    "28"	"Skitrekk"
    "30"	"Stupebrett/badetrapp"
    "32"	"Teltplass"
    "35"	"Toalett"
    "38"	"Baderampe"
    "40"	"AnnenTilrettelegging"
    "41"	"Badeplass"
    "42"	"Hytte betjent"
    "43"	"Hytte selvbetjent"
    "44"	"Hytte ubetjent"
    "45"	"Gapahuk"
    "46"	"Utsiktspunkt"
    "50"	"Severdighet"
    "51"	"Kulturminne"
    "52"	"Trimpost/turkasse"

Statsskog bruker Inatur for sine hytter. 
DNT er egen. 



TEST-SQL:

    SELECT * FROM turogfriluftsruter.ruteinfopunkt
    WHERE tilrettelegging IN ('12','42','43','44') AND opphav ILIKE '%elgstølen%'

Finne selvbetjent og ubetjente hytter fra DNT:
    "43"	"Hytte selvbetjent"
    "44"	"Hytte ubetjent"
    
    SELECT * FROM turogfriluftsruter.ruteinfopunkt
        WHERE
	        TILRETTELEGGING LIKE '43'
	    AND OPPHAV LIKE 'Røvollen'
        
    SELECT * FROM turogfriluftsruter.ruteinfopunkt
    WHERE tilrettelegging IN ('44')
    // 615 results

    
    SELECT * FROM turogfriluftsruter.ruteinfopunkt
    WHERE tilrettelegging Like '12' AND '44'
    
    
    SELECT * FROM turogfriluftsruter.ruteinfopunkt
    WHERE 12 and 44
    
        Ubetjent
        357

    Selvbetjent
        219
"""




# Define the URL and base parameters
async def fetch_cabins():
    url = "https://www.dnt.no/api/search"
    base_params = {
        "servicelevel": "no-service",
        "tab": "cabins",
        "cabinPage": 1,
    }

    first_page_data = None
    total_matching = None
    printed = 0  # count how many cabins we've printed in detail
    MAX_PRINT = 3  # print first 3 ubetjente cabins

    async with httpx.AsyncClient() as client:
        while True:
            params = dict(base_params)
            response = await client.get(url, params=params)
            print("response: ", response.status_code)
            if response.status_code == 200:
                data = response.json()
                if "cabinSearchResult" in data:
                    result = data["cabinSearchResult"]
                    print("result: ", result)
                    if result is None:
                        print("cabinSearchResult is None")
                        break
                    if total_matching is None:
                        total_matching = result.get("totalMatching", 0)
                        print(f"Total Matching: {total_matching}")
                    pages = result.get("pages", [])
                    if base_params["cabinPage"] == 1 and pages:
                        first_page_data = pages[0]
                        first_ten_pages = pages[:10]

                    # Pretty-print full info for the first 3 ubetjente cabins overall
                    for page in pages:
                        if printed < MAX_PRINT:
                            title = page.get("pageTitle") or page.get("title") or "(untitled)"
                            print("\n==============================")
                            print(f"Cabin #{printed + 1}: {title}")
                            print("==============================")
                            print(json.dumps(page, ensure_ascii=False, indent=2))
                            printed += 1

                    # Stop early if we've printed 3 already
                    if printed >= MAX_PRINT:
                        break

                    # Continue paging if needed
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

def main():
    asyncio.run(fetch_cabins())


if __name__ == "__main__":
    main()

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
# 		TILRETTELEGGING LIKE '12' = Hytte
# 		OR TILRETTELEGGING LIKE '42' = Hytte betjent
# 		OR TILRETTELEGGING LIKE '43' = Hytte selvbetjent
# 		OR TILRETTELEGGING LIKE '44' = Hytte ubetjent
# 	)

# DNT:

    # Ubetjent
        # 348 -> 351 -> 353 -> 357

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