import sqlite3
from pathlib import Path
from unittest.mock import Mock
import pytest
from src.agent.conversation_manager import ConversationManager
from src.tools.reservation_tools import request_reservation

@pytest.fixture
def setup(tmp_path):
    db=tmp_path/'library.db'
    with sqlite3.connect(db) as c:
        c.executescript((Path(__file__).resolve().parents[1]/'src/database/schema.sql').read_text())
        for mid in ['M1','M2']:
            c.execute('INSERT INTO members VALUES(?,?,?,?,?,?)',(mid,'Synthetic','STANDARD','ACTIVE','2020-01-01','2099-01-01'))
        c.execute("INSERT INTO books(book_id,title,primary_category) VALUES('B1','Example Book','History')")
        c.execute("INSERT INTO inventory VALUES('B1',2,2,0,0,'A1','2026-01-01')")
    agent=Mock(); manager=ConversationManager(agent,db_path=db); sid=manager.start('M1')
    def run(message,**kw):
        if message=='reserve':
            data=request_reservation(kw['session_id'],kw['member_id'],'B1',db_path=db)
            return {'status':'awaiting_confirmation','message':'confirm','observations':[{'result':{'success':True,'data':data}}]}
        return {'status':'respond','message':'Available','observations':[{'result':{'success':True,'data':{'book_id':'B1'}}}]}
    agent.run.side_effect=run
    return db,manager,sid,agent

def send(m,s,msg): return m.process_message(msg,member_id='M1',session_id=s)
def stock(db):
    with sqlite3.connect(db) as c: return c.execute('SELECT available_copies FROM inventory').fetchone()[0]
def test_confirm_and_repeat(setup):
    db,m,s,a=setup; r=send(m,s,'reserve'); assert 'Example Book' in r['message']; assert stock(db)==2
    assert send(m,s,'yes')['status']=='completed'; assert stock(db)==1
    assert send(m,s,'yes')['status']=='no_pending_action'; assert stock(db)==1

def test_decline(setup):
    db,m,s,a=setup; send(m,s,'reserve'); assert send(m,s,'no')['status']=='declined'; assert stock(db)==2

def test_ambiguous_confirmation(setup):
    db,m,s,a=setup; send(m,s,'reserve'); assert send(m,s,'yes but do not reserve')['status']=='awaiting_confirmation'; assert stock(db)==2

def test_restart(setup):
    db,m,s,a=setup; send(m,s,'reserve'); restarted=ConversationManager(a,db_path=db); assert send(restarted,s,'yes')['status']=='completed'; assert stock(db)==1

def test_unpresented_action(setup):
    db,m,s,a=setup; request_reservation(s,'M1','B1',db_path=db); assert send(m,s,'yes')['status']=='awaiting_confirmation'; assert stock(db)==2

def test_isolation(setup):
    db,m,s,a=setup
    with pytest.raises(ValueError): m.process_message('yes',member_id='M2',session_id=s)
    a.run.assert_not_called()

def test_context_and_history(setup):
    db,m,s,a=setup; send(m,s,'available?'); send(m,s,'reserve'); assert a.run.call_args.kwargs['context']['book_id']=='B1'
    with sqlite3.connect(db) as c: assert c.execute('SELECT count(*) FROM conversation_history').fetchone()[0]==4

def test_direct_rules(setup):
    db,m,s,a=setup; assert send(m,s,'What are the library reservation rules?')['status']=='respond'; a.run.assert_not_called()
