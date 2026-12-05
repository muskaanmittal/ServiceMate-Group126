"""Consent-gated SQLite memory; no customer text is written to execution logs."""
import json
from datetime import datetime, timezone
from uuid import uuid4
from src.database.connection import DB_PATH, database_session


def now():
    return datetime.now(timezone.utc).isoformat()


def units(value):
    """Conservative UTF-8 byte budget proxy, not measured model tokens."""
    return len(json.dumps(value, ensure_ascii=False).encode('utf-8'))


class MemoryManager:
    def __init__(self, db_path=DB_PATH):
        self.db_path = db_path

    def _member(self, c, member):
        if not c.execute('SELECT 1 FROM members WHERE member_id=?', (member,)).fetchone():
            raise ValueError('Unknown member')

    def _consent(self, c, member, scope):
        row = c.execute('SELECT granted FROM memory_consent WHERE member_id=? AND scope=?', (member, scope)).fetchone()
        return bool(row and row[0])

    def _grant(self, c, member, scope):
        c.execute('INSERT INTO memory_consent VALUES(?,?,1,?) ON CONFLICT(member_id,scope) DO UPDATE SET granted=1,updated_at=excluded.updated_at', (member, scope, now()))

    def save_preference(self, member, category, *, confirmed=False):
        if not confirmed:
            raise ValueError('Explicit consent required')
        category = category.strip()
        with database_session(self.db_path, write=True) as c:
            self._member(c, member)
            row = c.execute(
                """
                SELECT ?
                FROM books
                WHERE primary_category = ? COLLATE NOCASE
                OR subcategory = ? COLLATE NOCASE
                OR category = ? COLLATE NOCASE
                LIMIT 1
                """,
                (category, category, category, category)).fetchone()
            if not row or row[0].casefold() == 'unknown':
                raise ValueError('Unknown category')
            self._grant(c, member, 'PREFERENCE')
            stamp=now()
            c.execute('''INSERT INTO member_preferences(preference_id,member_id,preference_type,preference_value,consent_given,created_at,updated_at)
                VALUES(?,?, 'genre', ?,1,?,?) ON CONFLICT(member_id,preference_type) DO UPDATE SET preference_value=excluded.preference_value,updated_at=excluded.updated_at''', (uuid4().hex,member,row[0],stamp,stamp))
            # Remove older textual copies and transient contexts on replacement.
            self._purge_transient(c, member)
            return row[0]

    def save_inquiry(self, member, book_id, *, confirmed=False):
        if not confirmed:
            raise ValueError('Explicit consent required')
        with database_session(self.db_path, write=True) as c:
            self._member(c, member)
            row=c.execute('SELECT available_copies FROM inventory WHERE book_id=?',(book_id,)).fetchone()
            if row is None: raise ValueError('Unknown book')
            self._grant(c, member, 'INQUIRY')
            c.execute('INSERT INTO inquiry_history VALUES(?,?,?,?,?,?)',(uuid4().hex,member,book_id,'AVAILABILITY',now(),'AVAILABLE' if row[0]>0 else 'UNAVAILABLE'))
            return book_id

    def recall(self, member, query='', *, strategy='relevance', limit=5):
        if strategy not in {'relevance','recency'}: raise ValueError('Unknown retrieval strategy')
        with database_session(self.db_path) as c:
            self._member(c,member)
            rows=[]
            if self._consent(c,member,'PREFERENCE'):
                rows.extend(dict(kind='preference',key=r[0],value=r[1],date=r[2]) for r in c.execute('SELECT preference_type,preference_value,updated_at FROM member_preferences WHERE member_id=?',(member,)))
            if self._consent(c,member,'INQUIRY'):
                rows.extend(dict(kind='inquiry',book_id=r[0],title=r[1],past_outcome=r[2],date=r[3],current_available_copies=r[4]) for r in c.execute('''SELECT h.book_id,b.title,h.outcome,h.inquiry_date,i.available_copies FROM inquiry_history h JOIN books b ON b.book_id=h.book_id LEFT JOIN inventory i ON i.book_id=h.book_id WHERE h.member_id=?''',(member,)))
        words=set(query.casefold().split())
        def score(r):
            terms=set(' '.join(str(x) for x in r.values()).casefold().split())
            return (len(words&terms) if strategy=='relevance' else 0,r['date'])
        return sorted(rows,key=score,reverse=True)[:limit]

    def _purge_transient(self,c,member):
        c.execute('DELETE FROM conversation_history WHERE session_id IN (SELECT session_id FROM sessions WHERE member_id=?)',(member,))
        for row in c.execute('SELECT st.session_id,st.state_json FROM conversation_state st JOIN sessions s ON s.session_id=st.session_id WHERE s.member_id=?',(member,)).fetchall():
            # Preserve only transactional confirmation pointers.
            state=json.loads(row[1]); keep={k:state[k] for k in ('presented_action_id','last_completed_action_id') if k in state}
            c.execute('UPDATE conversation_state SET state_json=?,updated_at=? WHERE session_id=?',(json.dumps(keep),now(),row[0]))

    def forget(self,member,*,confirmed=False):
        if not confirmed: raise ValueError('Explicit confirmation required')
        with database_session(self.db_path,write=True) as c:
            self._member(c,member)
            for table in ('member_preferences','inquiry_history'):
                c.execute(f'DELETE FROM {table} WHERE member_id=?',(member,))
            c.execute('UPDATE memory_consent SET granted=0,updated_at=? WHERE member_id=?',(now(),member))
            self._purge_transient(c,member)

    def history(self,member,session):
        with database_session(self.db_path) as c:
            if not c.execute('SELECT 1 FROM sessions WHERE session_id=? AND member_id=? AND ended_at IS NULL',(session,member)).fetchone(): raise ValueError('Invalid session')
            return [dict(r) for r in c.execute('SELECT role,content FROM conversation_history WHERE session_id=? ORDER BY message_id',(session,))]

    def context(self,member,session,query,state,*,strategy='state_recent',retrieval='relevance',budget=1600,window=6):
        if strategy not in {'window','state_recent'}: raise ValueError('Unknown context strategy')
        if budget<64: raise ValueError('Budget too small')
        history=self.history(member,session)
        result={'state':{},'memory':[],'history':[]}
        def put(key,item):
            candidate=dict(result)
            candidate[key]=item if key=='state' else result[key]+[item]
            if units(candidate)<=budget:
                result.update(candidate); return True
            return False
        if strategy=='state_recent':
            put('state',state)
            for item in self.recall(member,query,strategy=retrieval,limit=5): put('memory',item)
        # Newest first, restore chronological order afterwards.
        for item in reversed(history[-window:]):
            if not put('history',item): break
        result['history'].reverse()
        return result
