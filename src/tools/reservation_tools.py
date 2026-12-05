"""Reservation operations. Only the trusted conversation manager may confirm.
Never register confirm_action, decline_action or internal write helpers as LLM tools.
"""
import json
from datetime import datetime, timezone, date
from uuid import uuid4
from src.database.connection import DB_PATH, database_session


def _now():
    return datetime.now(timezone.utc).isoformat()


class BusinessRuleError(ValueError):
    """Expected business refusal, not a transient backend failure."""


def _session(conn, session_id, member_id):
    row = conn.execute('SELECT member_id, ended_at FROM sessions WHERE session_id=?',
                       (session_id,)).fetchone()
    if row is None or row['member_id'] != member_id or row['ended_at'] is not None:
        raise BusinessRuleError('Invalid or closed customer session')


def _eligibility(conn, member_id, book_id):
    member = conn.execute('SELECT membership_status, expiry_date FROM members WHERE member_id=?',
                          (member_id,)).fetchone()
    if member is None:
        raise BusinessRuleError('Member not found')
    if member['membership_status'] != 'ACTIVE' or member['expiry_date'] < date.today().isoformat():
        raise BusinessRuleError('Membership is inactive or expired')
    stock = conn.execute('SELECT available_copies FROM inventory WHERE book_id=?', (book_id,)).fetchone()
    if stock is None:
        raise BusinessRuleError('Book not found')
    fine = conn.execute("SELECT COALESCE(SUM(amount_paise),0) FROM fines WHERE member_id=? AND status='UNPAID'", (member_id,)).fetchone()[0]
    if fine > 20000:
        raise BusinessRuleError('Outstanding fines exceed Rs 200')
    if conn.execute("SELECT 1 FROM reservations WHERE member_id=? AND book_id=? AND status='ACTIVE'", (member_id,book_id)).fetchone():
        raise BusinessRuleError('Book already reserved by this member')
    count = conn.execute("SELECT COUNT(*) FROM reservations WHERE member_id=? AND status='ACTIVE'", (member_id,)).fetchone()[0]
    if count >= 3:
        raise BusinessRuleError('Maximum of three active reservations reached')
    if stock['available_copies'] < 1:
        raise BusinessRuleError('Book is unavailable')
    return {'eligible': True, 'book_id': book_id, 'available_copies': stock['available_copies'], 'active_reservations': count, 'outstanding_paise': fine}


def check_reservation_eligibility(member_id, book_id, *, db_path=DB_PATH):
    with database_session(db_path) as conn:
        try:
            return _eligibility(conn, member_id, book_id)
        except BusinessRuleError as exc:
            return {'eligible': False, 'reason': str(exc)}


def _owned_active(conn, member_id, reservation_id):
    row = conn.execute("SELECT book_id FROM reservations WHERE reservation_id=? AND member_id=? AND status='ACTIVE'", (reservation_id,member_id)).fetchone()
    if row is None:
        raise BusinessRuleError('No matching active reservation for this member')
    return row['book_id']


def _request(session_id, member_id, action_type, payload, db_path):
    with database_session(db_path, write=True) as conn:
        _session(conn, session_id, member_id)
        if action_type == 'RESERVE':
            _eligibility(conn, member_id, payload['book_id'])
        else:
            _owned_active(conn, member_id, payload['reservation_id'])
        # Reuse an identical pending request. Reject ambiguous simultaneous actions.
        existing = conn.execute("SELECT action_id, action_type, payload_json FROM pending_actions WHERE session_id=? AND status='PENDING'", (session_id,)).fetchall()
        if existing:
            if len(existing) == 1 and existing[0]['action_type'] == action_type and json.loads(existing[0]['payload_json']) == payload:
                action_id = existing[0]['action_id']
            else:
                raise BusinessRuleError('Resolve the existing pending action first')
        else:
            action_id = uuid4().hex
            now = _now()
            conn.execute('INSERT INTO pending_actions(action_id,session_id,member_id,action_type,payload_json,status,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)', (action_id,session_id,member_id,action_type,json.dumps(payload),'PENDING',now,now))
        return {'status':'PENDING', 'action_id':action_id, 'action_type':action_type, 'payload':payload, 'confirmation_required':True}


def request_reservation(session_id, member_id, book_id, *, db_path=DB_PATH):
    return _request(session_id,member_id,'RESERVE',{'book_id':book_id},db_path)


def request_cancellation(session_id, member_id, reservation_id, *, db_path=DB_PATH):
    return _request(session_id,member_id,'CANCEL',{'reservation_id':reservation_id},db_path)


def _reserve_book(conn, member_id, book_id):
    _eligibility(conn, member_id, book_id)
    reservation_id = 'R-' + uuid4().hex
    conn.execute('INSERT INTO reservations(reservation_id,member_id,book_id,reservation_date,status,cancellation_date) VALUES(?,?,?,?,?,NULL)', (reservation_id,member_id,book_id,date.today().isoformat(),'ACTIVE'))
    updated = conn.execute('UPDATE inventory SET available_copies=available_copies-1,reserved_copies=reserved_copies+1,last_updated=? WHERE book_id=? AND available_copies>0', (_now(),book_id))
    if updated.rowcount != 1:
        raise BusinessRuleError('Book is unavailable')
    return {'status':'COMPLETED','reservation_id':reservation_id,'book_id':book_id,'operation':'RESERVE'}


def _cancel_reservation(conn, member_id, reservation_id):
    book_id = _owned_active(conn,member_id,reservation_id)
    conn.execute("UPDATE reservations SET status='CANCELLED',cancellation_date=? WHERE reservation_id=? AND member_id=?", (date.today().isoformat(),reservation_id,member_id))
    updated = conn.execute('UPDATE inventory SET available_copies=available_copies+1,reserved_copies=reserved_copies-1,last_updated=? WHERE book_id=? AND reserved_copies>0', (_now(),book_id))
    if updated.rowcount != 1:
        raise BusinessRuleError('Inventory inconsistency; cancellation not performed')
    return {'status':'COMPLETED','reservation_id':reservation_id,'book_id':book_id,'operation':'CANCEL'}


def _get_action(conn, session_id, member_id, action_id):
    _session(conn,session_id,member_id)
    row = conn.execute('SELECT * FROM pending_actions WHERE action_id=? AND session_id=? AND member_id=?', (action_id,session_id,member_id)).fetchone()
    if row is None:
        raise BusinessRuleError('No matching action for this session')
    return row


def confirm_action(session_id, member_id, action_id, *, db_path=DB_PATH):
    """Trusted entry point; call only after explicit customer confirmation."""
    with database_session(db_path, write=True) as conn:
        action = _get_action(conn,session_id,member_id,action_id)
        if action['status'] == 'COMPLETED':
            stored = conn.execute('SELECT result_json FROM idempotency_records WHERE request_id=? AND member_id=? AND action_type=?', (action_id,member_id,action['action_type'])).fetchone()
            if stored is None:
                raise RuntimeError('Completed action is missing its transaction record')
            return {**json.loads(stored['result_json']), 'replayed':True}
        if action['status'] != 'PENDING':
            raise BusinessRuleError('Action is no longer pending')
        payload = json.loads(action['payload_json'])
        if action['action_type'] == 'RESERVE':
            result = _reserve_book(conn,member_id,payload['book_id'])
        elif action['action_type'] == 'CANCEL':
            result = _cancel_reservation(conn,member_id,payload['reservation_id'])
        else:
            raise BusinessRuleError('Unsupported action')
        now = _now()
        conn.execute('INSERT INTO idempotency_records(request_id,member_id,action_type,result_json,created_at) VALUES(?,?,?,?,?)', (action_id,member_id,action['action_type'],json.dumps(result),now))
        conn.execute("UPDATE pending_actions SET status='COMPLETED',updated_at=? WHERE action_id=?", (now,action_id))
        return {**result,'replayed':False}


def decline_action(session_id, member_id, action_id, *, db_path=DB_PATH):
    with database_session(db_path, write=True) as conn:
        action = _get_action(conn,session_id,member_id,action_id)
        if action['status'] not in ('PENDING','DECLINED'):
            raise BusinessRuleError('Action is no longer pending')
        conn.execute("UPDATE pending_actions SET status='DECLINED',updated_at=? WHERE action_id=?", (_now(),action_id))
        return {'status':'DECLINED','action_id':action_id}
