from database.config import load_config
import psycopg2

def create_tables():
    """Create tables and triggers in the PostgreSQL database"""
    commands = (
        """         
        CREATE TABLE IF NOT EXISTS lightning (
            timestamp timestamp with time zone not null,
            point geometry(POINT,25833) not null,
            peakcurr integer not null,
            multiplicy integer not null,
            sensors integer not null,
            dof integer not null,
            angle numeric(7,3) not null,
            semimaj numeric(6,3) not null,
            semimin numeric(6,3) not null,
            chi2 numeric(5,3) not null,
            risetime numeric(3,1) not null,
            peak2zerotime numeric(6,2) not null,
            maksror numeric(6,2) not null,
            cloud boolean not null,
            angleind boolean not null,
            signalind boolean not null,
            timingind boolean not null,
            ellipse geometry(POLYGON,25833),
            primary key (timestamp,point)
        )
        """,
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
