import psycopg2
from config import load_config

def create_tables():
    """Create tables and triggers in the PostgreSQL database"""
    commands = (
        """         
        CREATE TABLE IF NOT EXISTS jets (
            flight_id VARCHAR(30) PRIMARY KEY,
            aircraft_code VARCHAR(20) NOT NULL,
            model VARCHAR(250),
            coordinates GEOGRAPHY NOT NULL,
            heading INTEGER NOT NULL,
            reverse_heading INTEGER NOT NULL,
            altitude INTEGER NOT NULL,
            groundspeed INTEGER NOT NULL,
            registration VARCHAR(20) NOT NULL,
            timestamp INTEGER NOT NULL,
            formatted_time VARCHAR(250) NOT NULL,
            closest_timestamps_info JSONB,
            closest_five GEOGRAPHY NOT NULL,
            closest_ten GEOGRAPHY NOT NULL,
            closest_fIfteen GEOGRAPHY,
            closest_twenty GEOGRAPHY
        )
        """,
        """         
        CREATE TABLE IF NOT EXISTS propellers (
            flight_id VARCHAR(30) PRIMARY KEY,
            aircraft_code VARCHAR(20) NOT NULL,
            model VARCHAR(250),
            coordinates GEOGRAPHY NOT NULL,
            heading INTEGER NOT NULL,
            reverse_heading INTEGER NOT NULL,
            altitude INTEGER NOT NULL,
            groundspeed INTEGER NOT NULL,
            registration VARCHAR(20) NOT NULL,
            timestamp INTEGER NOT NULL,
            formatted_time VARCHAR(250) NOT NULL,
            closest_timestamps_info JSONB NOT NULL,
            closest_five GEOGRAPHY NOT NULL,
            closest_ten GEOGRAPHY NOT NULL,
            closest_fIfteen GEOGRAPHY,
            closest_twenty GEOGRAPHY
        )
        """,
        """         
        CREATE TABLE IF NOT EXISTS helicopters (
            flight_id VARCHAR(30) PRIMARY KEY,
            aircraft_code VARCHAR(20) NOT NULL,
            model VARCHAR(250),
            coordinates GEOGRAPHY NOT NULL,
            heading INTEGER NOT NULL,
            reverse_heading INTEGER NOT NULL,
            altitude INTEGER NOT NULL,
            groundspeed INTEGER NOT NULL,
            registration VARCHAR(20) NOT NULL,
            timestamp INTEGER NOT NULL,
            formatted_time VARCHAR(250) NOT NULL,
            closest_timestamps_info JSONB NOT NULL,
            closest_five GEOGRAPHY NOT NULL,
            closest_ten GEOGRAPHY NOT NULL,
            closest_fIfteen GEOGRAPHY,
            closest_twenty GEOGRAPHY
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS trail (
            flight_id VARCHAR(30),
            ts INTEGER,
            coordinates GEOGRAPHY NOT NULL,
            alt INTEGER,
            spd INTEGER,
            hd INTEGER,
            PRIMARY KEY (flight_id, ts)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS tracking (
            flight_id VARCHAR(30),
            coordinates GEOGRAPHY NOT NULL,
            PRIMARY KEY (flight_id)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS icon (
            flight_id VARCHAR(30) PRIMARY KEY,
            coordinates GEOGRAPHY NOT NULL,
            aircraft_type VARCHAR(20),
            heading INTEGER
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS rain_observations (
            source_id VARCHAR(50),
            coordinates GEOGRAPHY NOT NULL,
            value DOUBLE PRECISION NOT NULL,
            unit VARCHAR(10) NOT NULL,
            reference_time TIMESTAMP NOT NULL,
            time_resolution VARCHAR(50) NOT NULL,
            time_offset VARCHAR(50) NOT NULL,
            quality_code INTEGER NOT NULL,
            PRIMARY KEY (source_id, reference_time)
        )
        """,
        """
        CREATE OR REPLACE FUNCTION enforce_flight_id_constraint()
        RETURNS TRIGGER AS $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM jets WHERE flight_id = NEW.flight_id
            ) AND NOT EXISTS (
                SELECT 1 FROM propellers WHERE flight_id = NEW.flight_id
            ) AND NOT EXISTS (
                SELECT 1 FROM helicopters WHERE flight_id = NEW.flight_id
            ) THEN
                RAISE EXCEPTION 'flight_id % does not exist in jets, propellers, or helicopters', NEW.flight_id;
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        """,
        """
        DO $$ 
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM pg_trigger WHERE tgname = 'check_flight_id'
            ) THEN
                CREATE TRIGGER check_flight_id
                BEFORE INSERT OR UPDATE ON trail
                FOR EACH ROW EXECUTE FUNCTION enforce_flight_id_constraint();
            END IF;
        END $$;
        """,
        # """ 
        # CREATE FUNCTION notify_qgis() RETURNS trigger
        # LANGUAGE plpgsql
        # AS $$
        # BEGIN
        #     NOTIFY qgis_channel, 'Layer updated';
        #     RETURN NULL;
        # END;
        # $$;

        # CREATE TRIGGER notify_qgis_edit
        # AFTER INSERT OR UPDATE OR DELETE ON tracking
        # FOR EACH STATEMENT
        # EXECUTE FUNCTION notify_qgis();
        # """
    )

    config = load_config()
    with psycopg2.connect(**config) as conn:
        cur = conn.cursor()
        for command in commands:
            cur.execute(command)
        conn.commit()


if __name__ == '__main__':
    create_tables()
    print("Tables created successfully")