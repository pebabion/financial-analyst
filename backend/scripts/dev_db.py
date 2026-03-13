"""Manage a local PostgreSQL server for development via pgserver.

Usage:
    python scripts/dev_db.py start   # Start server, create DB, print connection URL
    python scripts/dev_db.py stop    # Stop server
    python scripts/dev_db.py status  # Check if server is running
    python scripts/dev_db.py url     # Print connection URL (server must be running)
"""

import sys
from pathlib import Path

import pgserver
from sqlalchemy import create_engine, text

PGDATA = Path(__file__).resolve().parent.parent.parent / "pgdata"
DB_NAME = "app"


DB_URL_FILE = PGDATA.parent / ".db_url"


def start():
    pg = pgserver.get_server(pgdata=str(PGDATA), cleanup_mode=None)
    engine = create_engine(pg.get_uri())
    with engine.connect() as conn:
        exists = conn.execute(
            text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": DB_NAME}
        ).scalar()
        if not exists:
            conn.execute(text("COMMIT"))
            conn.execute(text(f"CREATE DATABASE {DB_NAME}"))
    engine.dispose()
    uri = pg.get_uri(database=DB_NAME)
    DB_URL_FILE.write_text(uri)
    print(uri)


def stop():
    pg = pgserver.get_server(pgdata=str(PGDATA), cleanup_mode="stop")
    pg.cleanup()
    DB_URL_FILE.unlink(missing_ok=True)
    print("PostgreSQL stopped")


def status():
    pgdata = Path(PGDATA)
    if not pgdata.exists():
        print("Not initialized (run 'just db-start' first)")
        sys.exit(1)
    try:
        engine = create_engine(DB_URL_FILE.read_text().strip())
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        engine.dispose()
        print("PostgreSQL is running")
    except Exception:
        print("PostgreSQL is not running")
        sys.exit(1)


def url():
    pg = pgserver.get_server(pgdata=str(PGDATA), cleanup_mode=None)
    print(pg.get_uri(database=DB_NAME))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "start"
    commands = {"start": start, "stop": stop, "status": status, "url": url}
    if cmd not in commands:
        print(f"Unknown command: {cmd}. Use: {', '.join(commands)}")
        sys.exit(1)
    commands[cmd]()
