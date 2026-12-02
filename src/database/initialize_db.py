"""Validate frozen seed data and atomically create a fresh SQLite database.
Run: python -m src.database.initialize_db
"""
import argparse
import csv
import json
import sqlite3
import tempfile
from pathlib import Path
from .connection import ROOT
from src.data_prep.validate_data import validate_baseline

TABLES = ('books','members','inventory','reservations','fines','inquiry_history','member_preferences')
INT_COLUMNS = {'publish_year','total_copies','available_copies','borrowed_copies','reserved_copies','amount_paise'}

def convert(key, value):
    if value == '': return None
    if key in INT_COLUMNS: return int(value)
    if key == 'consent_given':
        if value.lower() not in ('true','false'): raise ValueError('Invalid consent value')
        return int(value.lower() == 'true')
    return value

def import_table(conn, root, table):
    path = root / ('data/processed/books.csv' if table == 'books' else f'data/synthetic/{table}.csv')
    columns = [r[1] for r in conn.execute(f'PRAGMA table_info({table})')]
    with path.open(encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        if set(reader.fieldnames or []) != set(columns) or len(reader.fieldnames or []) != len(columns):
            raise ValueError(f'{table}: CSV columns do not match schema')
        sql = f'INSERT INTO {table} ({",".join(columns)}) VALUES ({",".join("?" for _ in columns)})'
        conn.executemany(sql, (tuple(convert(k,row[k]) for k in columns) for row in reader))

def verify_database(conn, expected):
    counts = {t:conn.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0] for t in TABLES}
    if counts != {t:expected[t] for t in TABLES}: raise ValueError('Imported counts do not match manifest')
    if conn.execute('PRAGMA foreign_key_check').fetchone(): raise ValueError('Foreign key violation')
    if conn.execute('PRAGMA integrity_check').fetchall() != [('ok',)]: raise ValueError('Database integrity failure')
    if conn.execute("""SELECT i.book_id FROM inventory i LEFT JOIN
      (SELECT book_id,COUNT(*) n FROM reservations WHERE status='ACTIVE' GROUP BY book_id) r
      ON i.book_id=r.book_id WHERE i.reserved_copies != COALESCE(r.n,0) LIMIT 1""").fetchone():
        raise ValueError('Reservation stock mismatch')
    return counts

def initialize(root=ROOT, db_path=None):
    root = Path(root).resolve()
    target = Path(db_path or root/'data/library.db').resolve()
    if target.exists(): raise FileExistsError(f'{target} already exists. Use a new path; never overwrite live memory.')
    expected = validate_baseline(root)
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        stage = Path(tmp)/'seed.db'
        conn = sqlite3.connect(stage)
        try:
            conn.execute('PRAGMA foreign_keys=ON')
            conn.executescript(Path(__file__).with_name('schema.sql').read_text(encoding='utf-8'))
            with conn:
                for table in TABLES: import_table(conn,root,table)
                # The generator's seeded preferences and inquiries are assumed consented synthetic history.
                conn.execute("INSERT INTO memory_consent SELECT member_id,'PREFERENCE',1,MAX(updated_at) FROM member_preferences GROUP BY member_id")
                conn.execute("INSERT INTO memory_consent SELECT member_id,'INQUIRY',1,MAX(inquiry_date) FROM inquiry_history GROUP BY member_id")
                counts = verify_database(conn, expected)
        finally: conn.close()
        # Hard link atomically publishes a completed database, failing if target exists.
        target.hardlink_to(stage)
    return counts

if __name__ == '__main__':
    p=argparse.ArgumentParser(); p.add_argument('--root',type=Path,default=ROOT); p.add_argument('--db',type=Path)
    a=p.parse_args(); print(json.dumps(initialize(a.root,a.db),indent=2)); print('PASS: database initialized; no agent tests executed.')
