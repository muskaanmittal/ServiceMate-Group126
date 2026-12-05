import sqlite3
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock
import pytest
from src.memory.memory_manager import MemoryManager, units
from src.memory.memory_conversation import MemoryConversationManager

@pytest.fixture
def setup(tmp_path):
    db=tmp_path/'memory.db'
    with closing(sqlite3.connect(db)) as c, c:
        c.executescript((Path(__file__).resolve().parents[1]/'src/database/schema.sql').read_text())
        for mid in ('M1','M2'):
            c.execute('INSERT INTO members VALUES(?,?,?,?,?,?)',(mid,'Synthetic','STANDARD','ACTIVE','2020-01-01','2099-01-01'))
        for bid,title,cat,available in [('B1','Example History','History',1),('B2','Example Mystery','Mystery',0)]:
            c.execute('INSERT INTO books(book_id,title,primary_category) VALUES(?,?,?)',(bid,title,cat))
            c.execute('INSERT INTO inventory VALUES(?,?,?,?,?,?,?)',(bid,1,available,1-available,0,'A1','2026-01-01'))
        c.execute("INSERT INTO reservations VALUES('R1','M1','B1','2026-01-01','ACTIVE',NULL)")
        c.execute("UPDATE inventory SET available_copies=0,reserved_copies=1 WHERE book_id='B1'")
    agent=Mock(); agent.run.return_value={'message':'Example reply','status':'respond','observations':[]}
    m=MemoryConversationManager(agent,db_path=db)
    return db,m,m.start('M1'),agent

def send(m,s,text,member='M1'):
    return m.process_message(text,member_id=member,session_id=s)

def test_consent(setup):
    db,m,s,a=setup
    assert send(m,s,'I prefer History')['status']=='memory_confirmation'
    assert m.memory.recall('M1')==[]
    send(m,s,'yes'); assert m.memory.recall('M1')[0]['value']=='History'

def test_decline(setup):
    db,m,s,a=setup; send(m,s,'I prefer History'); send(m,s,'no'); assert m.memory.recall('M1')==[]

def test_replacement(setup):
    db,m,s,a=setup; send(m,s,'I prefer History'); send(m,s,'yes'); send(m,s,'I prefer Mystery'); send(m,s,'yes'); assert [r['value'] for r in m.memory.recall('M1')]==['Mystery']

def test_fresh_manager(setup):
    db,m,s,a=setup; send(m,s,'I prefer History'); send(m,s,'yes'); m.end(s,'M1'); new=MemoryConversationManager(a,db_path=db); s2=new.start('M1'); assert 'History' in send(new,s2,'What do you remember about me?')['message']; send(new,s2,'Recommend something'); assert a.run.call_args.kwargs['context']['memory'][0]['value']=='History'

def test_inquiry_live_state(setup):
    db,m,s,a=setup; send(m,s,'Save my inquiry about B2'); send(m,s,'yes')
    with closing(sqlite3.connect(db)) as c,c: c.execute("UPDATE inventory SET available_copies=1,borrowed_copies=0 WHERE book_id='B2'")
    r=m.memory.recall('M1')[0]; assert r['past_outcome']=='UNAVAILABLE' and r['current_available_copies']==1

def test_forget(setup):
    db,m,s,a=setup; send(m,s,'I prefer History'); send(m,s,'yes'); send(m,s,'Save my inquiry about B2'); send(m,s,'yes'); send(m,s,'History please'); send(m,s,'Forget my memory'); send(m,s,'yes'); assert m.memory.recall('M1')==[]; assert m.memory.history('M1',s)==[]
    with closing(sqlite3.connect(db)) as c:
        assert c.execute('SELECT count(*) FROM reservations').fetchone()[0]==1
        assert c.execute('SELECT sum(granted) FROM memory_consent').fetchone()[0]==0
        assert c.execute('SELECT count(*) FROM member_preferences').fetchone()[0]==0
        assert c.execute('SELECT count(*) FROM inquiry_history').fetchone()[0]==0

def test_isolation(setup):
    db,m,s,a=setup; send(m,s,'I prefer History'); send(m,s,'yes'); s2=m.start('M2'); assert 'no saved' in send(m,s2,'What do you remember about me?',member='M2')['message'];
    with pytest.raises(ValueError): send(m,s,'What do you remember about me?',member='M2')

def test_budget_and_strategy(setup):
    db,m,s,a=setup; send(m,s,'I prefer History'); send(m,s,'yes'); send(m,s,'Hello');
    for strategy in ('window','state_recent'):
        ctx=m.memory.context('M1',s,'History',{'book_id':'B1'},strategy=strategy,budget=256)
        assert units(ctx)<=256
        assert bool(ctx['memory'])==(strategy=='state_recent')

def test_retrieval(setup):
    db,m,s,a=setup; m.memory.save_preference('M1','History',confirmed=True); m.memory.save_inquiry('M1','B2',confirmed=True); assert m.memory.recall('M1','History',strategy='relevance',limit=1)[0]['kind']=='preference'; assert m.memory.recall('M1','History',strategy='recency',limit=1)[0]['kind']=='inquiry'

def test_no_unconfirmed_write(setup):
    db,m,s,a=setup
    with pytest.raises(ValueError): m.memory.save_preference('M1','History')
    with pytest.raises(ValueError): m.memory.save_inquiry('M1','B2')
    with pytest.raises(ValueError): m.memory.forget('M1')
