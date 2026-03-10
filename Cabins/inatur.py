import requests
import argparse
import json
import time

"""
These counters are perfect!
    Vacant and not vacant cabins: 692
    Vacant cabins: 298
"""

def fetch_inatur_all_cabins():
    url = "https://www.inatur.no/internal/search"
    params = {
        "f": (
            '[{"felt":"type","sokeord":"hyttetilbud"},'
            '{"felt":"amenities","amenities":{"electricity":true,"cellularCoverage":true,"parking":true}}]'
        ),
        "fra": "1765368834000",   # from timestamp 10.12.2025 13:20
        "til": "1765455234000",   # to timestamp 11.12.2025 13:20
        "ledig": "false",          # or "false"
        "p": 0
    }

    extracted = []
    # Iterate pages 0..56 (57 pages total)
    for page in range(58):
        params["p"] = page
        resp = requests.get(url, params=params)
        resp.raise_for_status()
        data = resp.json()

        results = data.get("resultat", [])
        if not results:
            break

        for r in results:
            item = {
                "id": r.get("id"),
                "type": r.get("type"),
                "tittel": r.get("tittel"),
                "url": r.get("url"),
                "fylker": r.get("fylker"),
                "antallSenger": r.get("antallSenger"),
                "winterDistanceFromRoadInKilometers": r.get("winterDistanceFromRoadInKilometers"),
                "summerDistanceFromRoadInKilometers": r.get("summerDistanceFromRoadInKilometers"),
                "thumbnailImageSrc": r.get("thumbnailImageSrc"),
            }
            extracted.append(item)

    return extracted


def fetch_inatur_cabins_vacant():
    url = "https://www.inatur.no/internal/search"
    params = {
        "f": (
            '[{"felt":"type","sokeord":"hyttetilbud"},'
            '{"felt":"amenities","amenities":{"electricity":true,"cellularCoverage":true,"parking":true}}]'
        ),
        "fra": "1765368834000",   # from timestamp 10.12.2025 13:20
        "til": "1765455234000",   # to timestamp 11.12.2025 13:20
        "ledig": "true",          # or "false"
        "p": 0
    }

    extracted = []
    for page in range(58):
        params["p"] = page
        resp = requests.get(url, params=params)
        resp.raise_for_status()
        data = resp.json()

        results = data.get("resultat", [])
        if not results:
            break

        for r in results:
            item = {
                "id": r.get("id"),
                "type": r.get("type"),
                "tittel": r.get("tittel"),
                "url": r.get("url"),
                "fylker": r.get("fylker"),
                "antallSenger": r.get("antallSenger"),
                "winterDistanceFromRoadInKilometers": r.get("winterDistanceFromRoadInKilometers"),
                "summerDistanceFromRoadInKilometers": r.get("summerDistanceFromRoadInKilometers"),
                "thumbnailImageSrc": r.get("thumbnailImageSrc"),
            }
            extracted.append(item)

    return extracted


def fetch_inatur_cabins_booked():
    """Return cabins that are *not* vacant (in all_cabins but not in vacant_cabins)."""
    start = time.perf_counter()

    all_cabins = fetch_inatur_all_cabins()
    vacant_cabins = fetch_inatur_cabins_vacant()

    vacant_ids = {c.get("id") for c in vacant_cabins if c.get("id") is not None}
    booked = [c for c in all_cabins if c.get("id") not in vacant_ids]

    elapsed = time.perf_counter() - start
    print(len(all_cabins), len(vacant_cabins), len(booked))
    print(f"fetch_inatur_cabins_booked() took {elapsed:.2f} seconds")

# 668 443 225
# fetch_inatur_cabins_booked() took 56.14 seconds

    return booked


def test():
    """Fetch the first page independently and print the full JSON of the first cabin.

    Does not rely on the other fetch functions.
    """
    url = "https://www.inatur.no/internal/search"
    f_value = (
        '[{"felt":"type","sokeord":"hyttetilbud"},'
        '{"felt":"amenities","amenities":{' 
        '"electricity":true,"cellularCoverage":true,"parking":true}}]'
    )
    params = {
        "f": f_value,
        "ledig": "true",
        "p": 0,
    }
    resp = requests.get(url, params=params)
    resp.raise_for_status()
    data = resp.json()
    results = data.get("resultat", [])
    print(f"Number of results on this page: {len(results)}")
    if not results:
        print("No cabins found.")
        return
    first = results[0]
    print(json.dumps(first, ensure_ascii=False, indent=2))



def main():
    # test()
    fetch_inatur_cabins_booked()

if __name__ == "__main__":
    main()


