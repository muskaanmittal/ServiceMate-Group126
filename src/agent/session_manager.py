"""Persistent session management for trusted synthetic member identities."""
import json
from datetime import datetime, timezone
from uuid import uuid4
from src.database.connection import DB_PATH, database_session


def _now():
    return datetime.now(timezone.utc).isoformat()


def _require_session(conn, session_id, member_id):
    row = conn.execute(
        'SELECT * FROM sessions WHERE session_id=? AND member_id=?',
        (session_id, member_id)).fetchone()
    if row is None or row['ended_at'] is not None:
        raise ValueError('Invalid or closed customer session')
    return dict(row)


def start_session(member_id, *, db_path=DB_PATH):
    """Create a fresh conversation, not a new customer."""
    with database_session(db_path, write=True) as conn:
        if conn.execute('SELECT 1 FROM members WHERE member_id=?',
                        (member_id,)).fetchone() is None:
            raise ValueError('Member not found')
        session_id = 'S-' + uuid4().hex
        now = _now()
        conn.execute('INSERT INTO sessions(session_id,member_id,started_at) VALUES(?,?,?)',
                     (session_id, member_id, now))
        conn.execute('INSERT INTO conversation_state(session_id,state_json,updated_at) VALUES(?,?,?)',
                     (session_id, '{}', now))
        return session_id


def resume_session(session_id, member_id, *, db_path=DB_PATH):
    """Resume an existing open session for the same trusted member."""
    with database_session(db_path) as conn:
        return _require_session(conn, session_id, member_id)


def load_state(session_id, member_id, *, db_path=DB_PATH):
    with database_session(db_path) as conn:
        _require_session(conn, session_id, member_id)
        row = conn.execute('SELECT state_json FROM conversation_state WHERE session_id=?',
                           (session_id,)).fetchone()
        return json.loads(row['state_json']) if row else {}


def save_state(session_id, member_id, state, *, db_path=DB_PATH):
    """Replace session-local state. Do not store long-term memories here."""
    if not isinstance(state, dict):
        raise ValueError('State must be a dictionary')
    payload = json.dumps(state, allow_nan=False)
    with database_session(db_path, write=True) as conn:
        _require_session(conn, session_id, member_id)
        conn.execute('''INSERT INTO conversation_state(session_id,state_json,updated_at)
                        VALUES(?,?,?) ON CONFLICT(session_id) DO UPDATE SET
                        state_json=excluded.state_json, updated_at=excluded.updated_at''',
                     (session_id, payload, _now()))


def end_session(session_id, member_id, *, db_path=DB_PATH):
    """Close a session and decline unresolved pending actions atomically."""
    with database_session(db_path, write=True) as conn:
        _require_session(conn, session_id, member_id)
        now = _now()
        conn.execute("UPDATE pending_actions SET status='DECLINED',updated_at=? WHERE session_id=? AND member_id=? AND status='PENDING'",
                     (now, session_id, member_id))
        conn.execute('UPDATE sessions SET ended_at=? WHERE session_id=?', (now, session_id))
