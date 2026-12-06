from types import SimpleNamespace
from unittest.mock import Mock
from src.agent.optimized_agent import OptimizedAgent, select_fast_route
from src.agent.react_agent import ReActAgent


def test_exact_read_routes():
    assert select_fast_route('What are my outstanding fines?') == ('check_fines',{})
    assert select_fast_route('How many copies of book B000004 are available?') == ('check_availability',{'book_id':'B000004'})


def test_compound_and_write_fall_back():
    for message in ['Reserve B000004','What are my outstanding fines and reserve a book','Yes, confirm','What are their outstanding fines?']:
        assert select_fast_route(message) is None


def make_agent(output):
    pm=SimpleNamespace(llm=SimpleNamespace(),get_decision=Mock(side_effect=AssertionError('unexpected LLM call')))
    return OptimizedAgent(prompt_manager=pm,logger=Mock(),dispatcher=Mock(return_value=output))


def test_fast_path_uses_tool_not_llm():
    a=make_agent({'success':True,'data':{'total_outstanding_paise':25000}})
    r=a.run('What are my outstanding fines?',member_id='M0001',session_id='S1')
    assert r['status']=='respond' and '250.00' in r['message']
    assert a.dispatcher.call_args.kwargs['member_id']=='M0001'
    a.prompt_manager.get_decision.assert_not_called()


def test_failure_does_not_invent_fines():
    a=make_agent({'success':False})
    assert a.run('What are my outstanding fines?',member_id='M0001',session_id='S1')['status']=='backend_error'


def test_write_delegates(monkeypatch):
    monkeypatch.setattr(ReActAgent,'run',lambda *a,**kw:{'status':'delegated'})
    a=make_agent({})
    assert a.run('Reserve B000004',member_id='M0001',session_id='S1')['status']=='delegated'
    a.dispatcher.assert_not_called()
