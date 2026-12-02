"""SQLite connection and transaction helpers."""
import sqlite3
from pathlib import Path
from contextlib import contextmanager

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = ROOT / 'data/library.db'

def get_connection(db_path=DB_PATH):
    # mode=rw prevents accidentally creating an empty database.
    conn = sqlite3.connect(Path(db_path).resolve().as_uri() + '?mode=rw', uri=True, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys = ON')
    return conn

@contextmanager
def database_session(db_path=DB_PATH, *, write=False):
    conn = get_connection(db_path)
    try:
        conn.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
        yield conn
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()
