"""Isolated tests: never modify data/library.db."""
import sqlite3
from pathlib import Path
import pytest
from src.database.connection import database_session
from src.tools.reservation_tools import (
    BusinessRuleError, check_reservation_eligibility, request_reservation,
    request_cancellation, confirm_action, decline_action,
)

@pytest.fixture
def db(tmp_path):
    path = tmp_path / 'test_library.db'
    with sqlite3.connect(path) as conn:
        conn.executescript((Path(__file__).resolve().parents[1]/'src/database/schema.sql').read_text())
        for mid, status, fine in [('M1','ACTIVE',0),('M2','ACTIVE',20100),('M3','INACTIVE',0),('M4','ACTIVE',20000),('M5','ACTIVE',19900)]:
            conn.execute('INSERT INTO members VALUES(?,?,?,?,?,?)',(mid,'Synthetic','Standard',status,'2025-01-01','2099-01-01'))
            conn.execute('INSERT INTO sessions VALUES(?,?,?,NULL)',('S'+mid,mid,'2026-12-05'))
            if fine:
                conn.execute('INSERT INTO fines VALUES(?,?,?,?,?,?,NULL)',('F'+mid,mid,fine,'Late return','2026-01-01','UNPAID'))
        for bid, available in [('B1',2),('B2',0),('B3',2),('B4',2),('B5',2)]:
            conn.execute('INSERT INTO books(book_id,title,primary_category) VALUES(?,?,?)',(bid,'Synthetic '+bid,'History'))
            conn.execute('INSERT INTO inventory VALUES(?,?,?,?,?,?,?)',(bid,2,available,2-available,0,'A1','2026-12-05'))
    return path

def stock(db):
    with database_session(db) as c:
        return tuple(c.execute("SELECT available_copies,reserved_copies FROM inventory WHERE book_id='B1'").fetchone())

def prepare(db, member='M1', book='B1'):
    return request_reservation('S'+member,member,book,db_path=db)['action_id']

def confirm(db, action, member='M1'):
    return confirm_action('S'+member,member,action,db_path=db)

def test_confirmation_and_replay(db):
    action=prepare(db)
    assert stock(db)==(2,0)
    assert prepare(db)==action
    result=confirm(db,action)
    assert stock(db)==(1,1)
    assert confirm(db,action)['reservation_id']==result['reservation_id']
    assert stock(db)==(1,1)

def test_decline(db):
    action=prepare(db)
    decline_action('SM1','M1',action,db_path=db)
    with pytest.raises(BusinessRuleError): confirm(db,action)
    assert stock(db)==(2,0)

@pytest.mark.parametrize('member,book',[('M2','B1'),('M3','B1'),('M1','B2')])
def test_refusal(db,member,book):
    assert not check_reservation_eligibility(member,book,db_path=db)['eligible']
    with pytest.raises(BusinessRuleError): prepare(db,member,book)
    assert stock(db)==(2,0)

@pytest.mark.parametrize('member',['M4','M5'])
def test_fine_boundary(db,member):
    assert confirm(db,prepare(db,member),member)['status']=='COMPLETED'

def test_cancel_and_ownership(db):
    rid=confirm(db,prepare(db))['reservation_id']
    with pytest.raises(BusinessRuleError): request_cancellation('SM4','M4',rid,db_path=db)
    action=request_cancellation('SM1','M1',rid,db_path=db)['action_id']
    assert stock(db)==(1,1)
    with pytest.raises(BusinessRuleError): confirm(db,action,'M4')
    assert confirm(db,action)['status']=='COMPLETED'
    assert confirm(db,action)['replayed']
    assert stock(db)==(2,0)

def test_duplicate_and_limit(db):
    confirm(db,prepare(db))
    with pytest.raises(BusinessRuleError): prepare(db)
    for bid in ['B3','B4']: confirm(db,prepare(db,book=bid))
    with pytest.raises(BusinessRuleError): prepare(db,book='B5')

def test_revalidation(db):
    action=prepare(db)
    with database_session(db,write=True) as c:
        c.execute("UPDATE inventory SET available_copies=0,borrowed_copies=2 WHERE book_id='B1'")
    with pytest.raises(BusinessRuleError): confirm(db,action)
    assert stock(db)==(0,0)
    with database_session(db) as c:
        assert c.execute('SELECT COUNT(*) FROM reservations').fetchone()[0]==0

def test_rollback(db):
    action=prepare(db)
    with database_session(db,write=True) as c:
        c.execute("CREATE TRIGGER fail_stock BEFORE UPDATE ON inventory BEGIN SELECT RAISE(ABORT,'simulated write error'); END")
    with pytest.raises(sqlite3.IntegrityError): confirm(db,action)
    assert stock(db)==(2,0)
    with database_session(db) as c:
        assert c.execute('SELECT COUNT(*) FROM reservations').fetchone()[0]==0
        assert c.execute('SELECT COUNT(*) FROM idempotency_records').fetchone()[0]==0
        assert c.execute('SELECT status FROM pending_actions').fetchone()[0]=='PENDING'

def test_restart(db):
    action=prepare(db)
    # New database connection; no in-memory pending action required.
    assert confirm(db,action)['status']=='COMPLETED'
