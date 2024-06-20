import psycopg2
from config import load_config


def create_tables():
    """Create tables in the PostgreSQL database"""
    commands = (
        """         
        CREATE TABLE flightRadar_infos (
                flight_id VARCHAR(30) PRIMARY KEY,
                coordinates GEOGRAPHY NOT NULL,
                heading INTEGER NOT NULL,
                altitude INTEGER NOT NULL,
                groundSpeed INTEGER NOT NULL,
                reverse_heading INTEGER NOT NULL,
                registration VARCHAR(10) NOT NULL,
                formated_time VARCHAR(250) NOT NULL
        )
        """
        ,
        """         
        CREATE TABLE norwegian_flights (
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
)

    config = load_config()
    with psycopg2.connect(**config) as conn:
        cur = conn.cursor()
        # for command in commands:  
        cur.execute(commands) 

if __name__ == '__main__':
    create_tables()