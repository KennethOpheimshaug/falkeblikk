import sys
from pathlib import Path
from time import time

import psycopg2
from psycopg2.extras import RealDictCursor


def _extend_sys_path() -> None:
    project_root = Path(__file__).resolve().parents[1]
    if str(project_root) not in sys.path:
        sys.path.insert(0, str(project_root))


def count_fritidsboliger() -> None:
    _extend_sys_path()
    from database.config import load_config

    params = load_config()
    try:
        with psycopg2.connect(**params) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) FROM fritidsboliger")
                total = cur.fetchone()[0]
                print(f"Number of entries in fritidsboliger: {total}")
    except psycopg2.Error as exc:
        print(f"Database error: {exc}")


def count_neighbors_within_radius(distance_m: float = 100.0, 
                                 output_file: str = "neighbor_counts.txt") -> None:
    """Count neighbors within distance_m for each cabin and save to file.
    
    Args:
        distance_m: Radius in meters to search for neighbors
        output_file: Output file path for results
    
    SPEED TIPS:
    1. Create a spatial index: CREATE INDEX IF NOT EXISTS idx_fritidsboliger_geom 
       ON fritidsboliger USING GIST(representasjonspunkt);
    2. Increase work_mem: SET work_mem = '256MB';
    """
    _extend_sys_path()
    from database.config import load_config

    params = load_config()

    print(f"Counting neighbors within {distance_m}m for each cabin...")
    print("TIP: Ensure spatial index exists for better performance:\n")
    print("  CREATE INDEX IF NOT EXISTS idx_fritidsboliger_geom")
    print("  ON fritidsboliger USING GIST(representasjonspunkt);\n")
    
    # Query that counts neighbors for each cabin
    query = """
        SELECT 
            f.objid,
            COUNT(g.objid) as neighbor_count
        FROM fritidsboliger f
        LEFT JOIN fritidsboliger g 
            ON g.ctid <> f.ctid
            AND ST_DWithin(f.representasjonspunkt, g.representasjonspunkt, %s)
        GROUP BY f.objid
        ORDER BY f.objid
    """

    try:
        with psycopg2.connect(**params) as conn:
            # Set session parameters for better performance
            with conn.cursor() as setup_cur:
                setup_cur.execute("SET work_mem = '256MB'")
                setup_cur.execute("SET max_parallel_workers_per_gather = 4")
            
            print("Executing query...\n")
            
            # Use server-side cursor for large result sets
            with conn.cursor(name='neighbor_cursor') as cur:
                cur.itersize = 1000  # Fetch 1000 rows at a time
                cur.execute(query, (distance_m,))
                
                processed_count = 0
                
                # Open output file
                with open(output_file, 'w', encoding='utf-8') as f:
                    while True:
                        rows = cur.fetchmany(1000)
                        if not rows:
                            break
                        
                        # Write batch to file
                        for row in rows:
                            cabin_id, neighbor_count = row
                            f.write(f"id: {cabin_id}, neighbours_100_meters: {neighbor_count}\n")
                        
                        processed_count += len(rows)
                        
                        # Progress update every 1000
                        if processed_count % 1000 == 0:
                            print(f"--- Progress: {processed_count} entries processed ---")
                
                print(f"\n{'='*60}")
                print(f"COMPLETED: Processed {processed_count} cabins")
                print(f"Results saved to: {output_file}")
                print(f"{'='*60}")
                        
    except psycopg2.Error as exc:
        print(f"Database error: {exc}")


def test_neighbors_sample(distance_m: float = 100.0, sample_size: int = 100) -> None:
    """Test function: Count neighbors within distance_m for first sample_size cabins.
    
    Test completed: 5000 cabins processed
    Time used: 1951.39 seconds
    
    Args:
        distance_m: Radius in meters to search for neighbors
        sample_size: Number of cabins to test
    """
    _extend_sys_path()
    from database.config import load_config

    params = load_config()

    print(f"Testing neighbor count for first {sample_size} cabins within {distance_m}m radius...\n")
    
    start_time = time()
    
    # Query that counts neighbors for sample cabins
    query = """
        SELECT 
            f.objid,
            COUNT(g.objid) as neighbor_count
        FROM (
            SELECT objid, representasjonspunkt 
            FROM fritidsboliger 
            ORDER BY objid 
            LIMIT %s
        ) f
        LEFT JOIN fritidsboliger g 
            ON g.objid <> f.objid
            AND ST_DWithin(f.representasjonspunkt, g.representasjonspunkt, %s)
        GROUP BY f.objid
        ORDER BY f.objid
    """
    
    # Query to get full details for cabins with many neighbors
    detail_query = """
        SELECT *
        FROM fritidsboliger
        WHERE objid = %s
    """

    try:
        with psycopg2.connect(**params) as conn:
            with conn.cursor() as cur:
                cur.execute(query, (sample_size, distance_m))
                rows = cur.fetchall()
                
                print(f"Results for first {sample_size} cabins:\n")
                
                high_neighbor_ids = []
                for cabin_id, neighbor_count in rows:
                    print(f"id: {cabin_id}, neighbours_100_meters: {neighbor_count}")
                    if neighbor_count > 10:
                        high_neighbor_ids.append(cabin_id)
                
                # Print full details for cabins with >10 neighbors
                if high_neighbor_ids:
                    print(f"\n{'='*60}")
                    print(f"Full details for cabins with >10 neighbors:")
                    print(f"{'='*60}\n")
                    
                    with conn.cursor(cursor_factory=RealDictCursor) as detail_cur:
                        for cabin_id in high_neighbor_ids:
                            detail_cur.execute(detail_query, (cabin_id,))
                            cabin_details = detail_cur.fetchone()
                            print(f"Cabin {cabin_id}:")
                            for key, value in cabin_details.items():
                                print(f"  {key}: {value}")
                            print()
                
                elapsed_time = time() - start_time
                
                print(f"{'='*60}")
                print(f"Test completed: {len(rows)} cabins processed")
                print(f"Cabins with >10 neighbors: {len(high_neighbor_ids)}")
                print(f"Time used: {elapsed_time:.2f} seconds")
                print(f"{'='*60}")
                        
    except psycopg2.Error as exc:
        print(f"Database error: {exc}")


def find_neighbors_from_point(longitude: float, latitude: float, distance_m: float = 100.0) -> None:
    """Find all cabins within distance_m from a specific point.
    
    Args:
        longitude: Longitude of the point (X coordinate)
        latitude: Latitude of the point (Y coordinate)
        distance_m: Search radius in meters
    """
    _extend_sys_path()
    from database.config import load_config

    params = load_config()

    print(f"Finding cabins within {distance_m}m of POINT({longitude} {latitude})...\n")
    
    # Query to find neighbors from a specific point
    # Transform WGS84 coordinates to match the native SRID of representasjonspunkt
    # Then use planar ST_DWithin which works in meters for projected coordinate systems
    query = """
        SELECT 
            f.objid,
            ST_Distance(
                f.representasjonspunkt,
                ST_Transform(ST_SetSRID(ST_MakePoint(%s, %s), 4326), ST_SRID(f.representasjonspunkt))
            ) as distance_meters,
            ST_X(ST_Transform(f.representasjonspunkt, 4326)) as longitude,
            ST_Y(ST_Transform(f.representasjonspunkt, 4326)) as latitude
        FROM fritidsboliger f
        WHERE ST_DWithin(
            f.representasjonspunkt,
            ST_Transform(ST_SetSRID(ST_MakePoint(%s, %s), 4326), ST_SRID(f.representasjonspunkt)),
            %s
        )
        ORDER BY distance_meters
    """
    
    # Query to get full details
    detail_query = """
        SELECT *
        FROM fritidsboliger
        WHERE objid = %s
    """

    try:
        with psycopg2.connect(**params) as conn:
            with conn.cursor() as cur:
                cur.execute(query, (longitude, latitude, longitude, latitude, distance_m))
                rows = cur.fetchall()
                
                print(f"Found {len(rows)} cabin(s) within {distance_m}m:\n")
                
                for cabin_id, distance, lon, lat in rows:
                    print(f"id: {cabin_id}, distance: {distance:.2f}m, coordinates: ({lon:.7f}, {lat:.7f})")
                
                # Print full details for all found cabins
                if rows:
                    print(f"\n{'='*60}")
                    print(f"Full details for found cabins:")
                    print(f"{'='*60}\n")
                    
                    with conn.cursor(cursor_factory=RealDictCursor) as detail_cur:
                        for cabin_id, distance, lon, lat in rows:
                            detail_cur.execute(detail_query, (cabin_id,))
                            cabin_details = detail_cur.fetchone()
                            print(f"Cabin {cabin_id} (distance: {distance:.2f}m, coords: ({lon:.7f}, {lat:.7f})):")
                            for key, value in cabin_details.items():
                                print(f"  {key}: {value}")
                            print()
                
                print(f"{'='*60}")
                print(f"Search completed: {len(rows)} cabins found")
                print(f"{'='*60}")
                        
    except psycopg2.Error as exc:
        print(f"Database error: {exc}")


if __name__ == "__main__":
    count_fritidsboliger()
    print("")
    # test_neighbors_sample()
    # print("\n")
    
    find_neighbors_from_point(7.858682, 59.367688)
    # find_neighbors_from_point(9.5794585, 59.6596129)