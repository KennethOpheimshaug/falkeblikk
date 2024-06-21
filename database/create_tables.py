import psycopg2
from config import load_config


def create_tables():
    """Create tables in the PostgreSQL database"""
    commands = (
        """         
        CREATE TABLE IF NOT EXISTS flightRadar_infos (
                flight_id VARCHAR(30) PRIMARY KEY,
                coordinates GEOGRAPHY NOT NULL,
                heading INTEGER NOT NULL,
                altitude INTEGER NOT NULL,
                groundSpeed INTEGER NOT NULL,
                reverse_heading INTEGER NOT NULL,
                registration VARCHAR(20) NOT NULL,
                formated_time VARCHAR(250) NOT NULL,
                on_ground BOOLEAN NOT NULL,
                timestamp INTEGER NOT NULL
        )
        """
        ,
        """         
        CREATE TABLE IF NOT EXISTS norwegian_flights (
                flight_id VARCHAR(30) PRIMARY KEY,
                model VARCHAR(250) NOT NULL,
                coordinates GEOGRAPHY NOT NULL,
                heading INTEGER NOT NULL,
                altitude INTEGER NOT NULL,
                groundSpeed INTEGER NOT NULL,
                registration VARCHAR(10) NOT NULL,
                formated_time VARCHAR(250) NOT NULL,
                uts_time INTEGER NOT NULL
        )
        """
        ,
        """
        CREATE TABLE IF NOT EXISTS trail (
                flight_id VARCHAR(30) PRIMARY KEY,
                closest_5 GEOGRAPHY NOT NULL,
                closest_10 GEOGRAPHY NOT NULL,
                closest_15 GEOGRAPHY NOT NULL,
                closest_20 GEOGRAPHY NOT NULL,
                FOREIGN KEY (flight_id)
                REFERENCES flightRadar_infos (flight_id)
                ON UPDATE CASCADE ON DELETE CASCADE
        )
        """
)

    config = load_config()
    with psycopg2.connect(**config) as conn:
        cur = conn.cursor()
        for command in commands:  
                cur.execute(command) 

if __name__ == '__main__':
    create_tables()