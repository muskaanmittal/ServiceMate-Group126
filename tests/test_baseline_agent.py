from types import SimpleNamespace
from unittest.mock import Mock
import pytest
from src.agent.baseline_agent import BaselineAgent

@pytest.fixture
def setup():
    prompt=Mock(); prompt.llm=SimpleNamespace()
    dispatch=Mock(); logger=Mock()
    agent=BaselineAgent(prompt,logger,dispatch)
    return agent,prompt,dispatch

def decision(prompt,action='call_tool',tool='check_fines',args=None,message=None,success=True):
    prompt.get_decision.return_value=dict(success=success,usage=[],decision=dict(
        action=action,tool_name=tool,arguments=args or {},message=message,intent='test'))

def run(agent):
    return agent.run('request',member_id='M0001',session_id='test')

def test_single_call(setup):
    a,p,d=setup; decision(p); d.return_value=dict(success=True,data={'total_outstanding_paise':0})
    assert run(a)['message']=='You have no outstanding fines.'
    p.get_decision.assert_called_once(); d.assert_called_once()

def test_nonzero_fines(setup):
    a,p,d=setup; decision(p); d.return_value=dict(success=True,data={'total_outstanding_paise':20100})
    assert '201.00' in run(a)['message']

def test_no_iterative_reservation(setup):
    a,p,d=setup; decision(p,tool='search_books',args={'query':'History'})
    d.return_value=dict(success=True,data=[dict(book_id='B000004',title='History',available_copies=1)])
    r=run(a); assert r['status']=='respond' and r['steps']==1 and r['pending_action'] is None
    assert d.call_count==p.get_decision.call_count==1

def test_pending_confirmation(setup):
    a,p,d=setup; decision(p,tool='request_reservation',args={'book_id':'B000004'})
    d.return_value=dict(success=True,data=dict(status='PENDING',confirmation_required=True,action_id='A1'))
    assert run(a)['status']=='awaiting_confirmation'
    assert d.call_count==1

def test_backend_failure(setup):
    a,p,d=setup; decision(p); d.side_effect=RuntimeError('offline')
    assert run(a)['status']=='backend_error'; assert d.call_count==1

@pytest.mark.parametrize('action',['respond','clarify','refuse'])
def test_no_tool(setup,action):
    a,p,d=setup; decision(p,action=action,tool=None,message='answer')
    assert run(a)['status']==action; d.assert_not_called()

def test_llm_failure(setup):
    a,p,d=setup; decision(p,action='respond',tool=None,message='error',success=False)
    assert run(a)['status']=='llm_error'; d.assert_not_called()
