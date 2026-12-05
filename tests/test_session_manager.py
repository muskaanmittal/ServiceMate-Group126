import sqlite3
from pathlib import Path
import pytest
from src.agent.session_manager import (start_session, resume_session, load_state,
                                      save_state, end_session)


@pytest.fixture
def db(tmp_path):
    path = tmp_path / 'library.db'
    schema = Path(__file__).resolve().parents[1] / 'src/database/schema.sql'
    with sqlite3.connect(path) as conn:
        conn.executescript(schema.read_text(encoding='utf-8'))
        conn.executemany('INSERT INTO members VALUES(?,?,?,?,?,?)', [
            (m, 'Synthetic member', 'STANDARD', 'ACTIVE', '2026-01-01', '2099-12-31')
            for m in ('M0001', 'M0002')])
    return path


def test_start(db):
    sid = start_session('M0001', db_path=db)
    assert resume_session(sid, 'M0001', db_path=db)['member_id'] == 'M0001'
    assert load_state(sid, 'M0001', db_path=db) == {}


def test_unknown_member(db):
    with pytest.raises(ValueError):
        start_session('UNKNOWN', db_path=db)


def test_state_persistence(db):
    sid = start_session('M0001', db_path=db)
    save_state(sid, 'M0001', {'book_id': 'B000001'}, db_path=db)
    assert load_state(sid, 'M0001', db_path=db) == {'book_id': 'B000001'}


def test_new_session_is_fresh(db):
    a = start_session('M0001', db_path=db)
    save_state(a, 'M0001', {'query': 'History'}, db_path=db)
    b = start_session('M0001', db_path=db)
    assert a != b
    assert load_state(b, 'M0001', db_path=db) == {}


def test_cross_member_isolation(db):
    sid = start_session('M0001', db_path=db)
    for operation in (resume_session, load_state, end_session):
        with pytest.raises(ValueError):
            operation(sid, 'M0002', db_path=db)
    with pytest.raises(ValueError):
        save_state(sid, 'M0002', {'bad': True}, db_path=db)
    assert load_state(sid, 'M0001', db_path=db) == {}


def test_invalid_state(db):
    sid = start_session('M0001', db_path=db)
    with pytest.raises(ValueError):
        save_state(sid, 'M0001', [], db_path=db)


def test_close_declines_pending(db):
    sid = start_session('M0001', db_path=db)
    with sqlite3.connect(db) as conn:
        conn.execute('INSERT INTO pending_actions VALUES(?,?,?,?,?,?,?,?)',
                     ('A1',sid,'M0001','RESERVE','{}','PENDING','2026-12-05','2026-12-05'))
    end_session(sid, 'M0001', db_path=db)
    with pytest.raises(ValueError):
        resume_session(sid, 'M0001', db_path=db)
    with sqlite3.connect(db) as conn:
        assert conn.execute('SELECT status FROM pending_actions').fetchone()[0] == 'DECLINED'
        assert conn.execute('SELECT COUNT(*) FROM reservations').fetchone()[0] == 0
