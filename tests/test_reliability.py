from unittest.mock import Mock
from src.reliability import ReliableDispatcher, FailureSimulator


def invoke(d,tool='search_books',logger=None):
    return d(tool,{},member_id='M1',session_id='S1',db_path='unused',logger=logger)


def build(seq,**kw):
    backend=Mock(return_value={'success':True,'data':[]})
    d=ReliableDispatcher(backend,simulator=FailureSimulator(0,sequences={'search_books':seq}),sleeper=Mock(),**kw)
    return d,backend


def test_first_attempt():
    d,b=build([False]); assert invoke(d)['backend_attempts']==1; b.assert_called_once()


def test_one_failure():
    d,b=build([True,False]); logger=Mock(); r=invoke(d,logger=logger)
    assert r['success'] and r['backend_attempts']==2; b.assert_called_once(); d.sleeper.assert_called_once()
    assert [x.kwargs['success'] for x in logger.log_tool_call.call_args_list]==[False,True]


def test_two_failures():
    d,b=build([True,True,False]); assert invoke(d)['backend_attempts']==3; b.assert_called_once(); assert d.sleeper.call_count==2


def test_three_failures_and_block():
    d,b=build([True]*3); assert invoke(d)['error_type']=='CIRCUIT_OPEN'; assert invoke(d)['backend_attempts']==0; b.assert_not_called()


def test_tool_isolation():
    d,b=build([True]*3); invoke(d); assert invoke(d,'check_fines')['success']; b.assert_called_once()


def test_reset_on_success():
    d,b=build([True,False,True,True,False]); assert invoke(d)['success']; assert invoke(d)['success']; assert not d.breaker.blocked('search_books')


def test_business_error_not_retried():
    d,b=build([False]); b.return_value={'success':False,'error_type':'VALIDATION_ERROR'}
    assert invoke(d)['error_type']=='VALIDATION_ERROR'; b.assert_called_once()


def test_unknown_write_outcome_not_retried():
    d,b=build([False]); b.side_effect=RuntimeError('unknown outcome')
    assert invoke(d,'request_reservation')['error_type']=='BACKEND_ERROR'; b.assert_called_once()


def test_seeded_failure_rate():
    f=FailureSimulator(seed=126); rate=sum(f.fails('search_books') for _ in range(10000))/10000
    assert 0.18 <= rate <= 0.22
