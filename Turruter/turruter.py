import psycopg2
from psycopg2 import sql
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database.config import load_config

# # Notes and data:
#     # Turruter
#         # Number of hits: 131773
#         # With "S" or "H" in sesong: 2132
#     # Cabins
#         # Number of cabins: 454.687
#         # Number of cabins with latitude below 64.0: 390.861

config = load_config()
config['sslmode'] = 'disable'

def get_turruter_below_64():
    with psycopg2.connect(**config) as conn:
        cur = conn.cursor()
        cur.execute('''
            SELECT ST_Y(ST_Transform(ST_StartPoint(senterlinje), 4326)) AS latitude, ST_X(ST_Transform(ST_StartPoint(senterlinje), 4326)) AS longitude
            FROM turogfriluftsruter.fotrute
            WHERE senterlinje IS NOT NULL
            AND ST_Y(ST_Transform(ST_StartPoint(senterlinje), 4326)) <= 64.0
            AND (sesong LIKE '%S%' OR sesong LIKE '%H%')
        ''')
        rows = cur.fetchall()
        print(f"Number of hits: {len(rows)}")
    cur.close()
    return rows

# def get_cabins_below_64():
#     with psycopg2.connect(**config) as conn:
#         cur = conn.cursor()
#         cur.execute('''
#             SELECT ST_Y(ST_Transform(representasjonspunkt, 4326)) AS latitude, ST_X(ST_Transform(representasjonspunkt, 4326)) AS longitude
#             FROM public.fritidsboliger
#             WHERE representasjonspunkt IS NOT NULL
#             AND ST_Y(ST_Transform(representasjonspunkt, 4326)) < 64.0
#         ''')
#         cabins = cur.fetchall()
#         print(f"Number of cabins: {len(cabins)}")
#         cur.close()

# def get_close_cabins():
#     with psycopg2.connect(**config) as conn:
#         cur = conn.cursor()
#         cur.execute('''
#             SELECT 
#                 ST_Y(ST_Transform(c.representasjonspunkt, 4326)) AS cabin_lat,
#                 ST_X(ST_Transform(c.representasjonspunkt, 4326)) AS cabin_lon,
#                 t.objid AS turrute_id
#             FROM public.fritidsboliger c
#             JOIN turogfriluftsruter.fotrute t
#               ON ST_DWithin(
#                    ST_Transform(c.representasjonspunkt, 32633),
#                    ST_Transform(t.senterlinje, 32633),
#                    200
#                  )
#             WHERE c.representasjonspunkt IS NOT NULL
#               AND t.senterlinje IS NOT NULL
#               AND ST_Y(ST_Transform(c.representasjonspunkt, 4326)) < 64.0
#               AND ST_Y(ST_Transform(ST_StartPoint(t.senterlinje), 4326)) <= 64.0
#               AND (t.sesong LIKE '%S%' OR t.sesong LIKE '%H%')
#         ''')
#         results = cur.fetchall()
#         print(f"Number of cabins within 200 meters of a turrute: {len(results)}")
#         for lat, lon, turrute_id in results[:10]:
#             print(f"Latitude: {lat}, Longitude: {lon}, Turrute ID: {turrute_id}")
#         cur.close()
        
def print_all_rutenavn():
    with psycopg2.connect(**config) as conn:
        cur = conn.cursor()
        cur.execute('SELECT rutenavn FROM turogfriluftsruter.fotruteinfo')
        rows = cur.fetchall()
        print(f"Number of entries: {len(rows)}")

        # Write next to this script to avoid confusion about current working directory
        output_path = os.path.join(os.path.dirname(__file__), "rutenavn.txt")
        written = 0
        with open(output_path, "w", encoding="utf-8", newline="\n") as f:
            for (name,) in rows:
                if name is None:
                    continue
                f.write(f"{name}\n")
                written += 1
        print(f"Wrote {written} lines to: {output_path}")
        cur.close()

def _get_geometry_column(cur, schema: str, table: str):
    """Return the geometry column name for schema.table, or None if not found."""
    # 1) Try geometry_columns view
    try:
        cur.execute(
            """
            SELECT f_geometry_column
            FROM public.geometry_columns
            WHERE f_table_schema=%s AND f_table_name=%s
            LIMIT 1
            """,
            (schema, table),
        )
        row = cur.fetchone()
        if row and row[0]:
            return row[0]
    except Exception:
        pass

    # 2) Try information_schema for geometry udt
    try:
        cur.execute(
            """
            SELECT column_name
            FROM information_schema.columns
            WHERE table_schema=%s AND table_name=%s AND udt_name='geometry'
            LIMIT 1
            """,
            (schema, table),
        )
        row = cur.fetchone()
        if row and row[0]:
            return row[0]
    except Exception:
        pass

    # 3) Guess common names
    try:
        cur.execute(
            """
            SELECT column_name FROM information_schema.columns
            WHERE table_schema=%s AND table_name=%s
            """,
            (schema, table),
        )
        cols = {r[0] for r in cur.fetchall()}
        for candidate in (
            "representasjonspunkt",
            "geom",
            "geometri",
            "punkt",
            "punktgeom",
            "shape",
            "wkb_geometry",
            "the_geom",
        ):
            if candidate in cols:
                return candidate
    except Exception:
        pass

    return None

def punktinfo():
    """Report counts from turogfriluftsruter.ruteinfopunkt for the
    tilrettelegging column with identifiers 12, 22, 43, and 44, only
    for points with latitude <= 64.0 (EPSG:4326).
    """
    labels = {
        12: "Hytter",
        22: "Parkeringsplasser",
        43: "Selvbethjente hytter",
        44: "Ubetjente hytter",
    }
    schema = "turogfriluftsruter"
    table = "ruteinfopunkt"
    with psycopg2.connect(**config) as conn:
        cur = conn.cursor()
        geom_col = _get_geometry_column(cur, schema, table)
        if not geom_col:
            print("Geometry column not found for turogfriluftsruter.ruteinfopunkt")
            for code in [12, 22, 43, 44]:
                print(f"{labels[code]}: 0")
            return

        query = sql.SQL(
            """
            SELECT CAST(tilrettelegging AS text) AS code, COUNT(*) AS cnt
            FROM {}.{}
            WHERE CAST(tilrettelegging AS text) IN ('12','22','43','44')
              AND ST_Y(ST_Transform({}, 4326)) <= %s
            GROUP BY CAST(tilrettelegging AS text)
            """
        ).format(sql.Identifier(schema), sql.Identifier(table), sql.Identifier(geom_col))

        cur.execute(query, (64.0,))
        results_raw = cur.fetchall()
        results = {int(code): int(cnt) for code, cnt in results_raw}

        for code in [12, 22, 43, 44]:
            print(f"{labels[code]}: {results.get(code, 0)}")

def print_ubetjente_hytter(limit: int = 5):
    """Print all columns for the first N rows where tilrettelegging=44
    (Ubetjente hytter) with latitude <= 64.0 (EPSG:4326).
    """
    schema = "turogfriluftsruter"
    table = "ruteinfopunkt"
    with psycopg2.connect(**config) as conn:
        cur = conn.cursor()
        geom_col = _get_geometry_column(cur, schema, table)
        if not geom_col:
            print("Geometry column not found for turogfriluftsruter.ruteinfopunkt")
            return

        query = sql.SQL(
            """
            SELECT *
            FROM {}.{}
            WHERE CAST(tilrettelegging AS text) = '44'
              AND ST_Y(ST_Transform({}, 4326)) <= %s
            LIMIT %s
            """
        ).format(sql.Identifier(schema), sql.Identifier(table), sql.Identifier(geom_col))

        cur.execute(query, (64.0, limit))
        rows = cur.fetchall()
        cols = [desc[0] for desc in cur.description]

        print(f"Ubetjente hytter (first {len(rows)} below 64.0):")
        for idx, row in enumerate(rows, start=1):
            print(f"- Row {idx}:")
            for c, v in zip(cols, row):
                print(f"  {c}: {v}")

# def find_similar_rutenavn(word_list, filename="rutenavn.txt"):
#     matches = {}
#     with open(filename, "r", encoding="utf-8") as f:
#         lines = f.readlines()
#         for word in word_list:
#             found_set = set()
#             for line in lines:
#                 if word.lower() in line.lower():
#                     found_set.add(line.strip())
#             matches[word] = list(found_set)
#     for word, found in matches.items():
#         print(f"Matches for '{word}': {len(found)}")
#         for entry in found:
#             print(f"  {entry}")
#     return matches

# Example usage:
# find_similar_rutenavn(["gull", "horde", "jakt", "skatt", "penger"])

# get_turruter_below_64() 
    # Number of hits: 2132
# get_cabins_below_64()
# get_close_cabins()

# print_all_rutenavn()
punktinfo()
print_ubetjente_hytter(5)

    # Hytter: 210
    # Parkeringsplasser: 1850
    # Selvbethjente hytter: 181
    # Ubetjente hytter: 377