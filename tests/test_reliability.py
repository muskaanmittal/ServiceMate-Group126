from unittest.mock import Mock
from src.reliability import ReliableDispatcher, FailureSimulator
import pytest
from types import SimpleNamespace

import src.agent.conversation_manager as cm
from src.memory.memory_conversation import _ContextAgent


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

@pytest.mark.parametrize("tool", [
    "confirm_action",
    "decline_action"
])
def test_trusted_operation_retry(tool):
    operation = Mock(return_value={
        "success": True,
        "data": {"status": "COMPLETED"}
    })

    dispatcher = ReliableDispatcher(
        simulator=FailureSimulator(
            probability=0,
            sequences={tool: [True, True, False]}
        ),
        sleeper=Mock()
    )

    result = dispatcher.execute_trusted(
        tool, operation, session_id="S1"
    )

    assert result["success"]
    assert result["backend_attempts"] == 3
    operation.assert_called_once()
    assert dispatcher.sleeper.call_count == 2
    dispatcher.sleeper.assert_called_with(0.1)


@pytest.mark.parametrize("tool", [
    "confirm_action",
    "decline_action"
])
def test_trusted_operation_circuit_breaker(tool):
    operation = Mock()

    dispatcher = ReliableDispatcher(
        simulator=FailureSimulator(
            probability=0,
            sequences={tool: [True, True, True]}
        ),
        sleeper=Mock()
    )

    first = dispatcher.execute_trusted(
        tool, operation, session_id="S1"
    )

    second = dispatcher.execute_trusted(
        tool, operation, session_id="S1"
    )

    assert first["error_type"] == "CIRCUIT_OPEN"
    assert first["backend_attempts"] == 3
    assert second["backend_attempts"] == 0
    operation.assert_not_called()


def test_trusted_unknown_outcome_not_retried():
    operation = Mock(
        side_effect=RuntimeError("Unknown outcome")
    )

    dispatcher = ReliableDispatcher(
        simulator=FailureSimulator(probability=0),
        sleeper=Mock()
    )

    result = dispatcher.execute_trusted(
        "confirm_action", operation, session_id="S1"
    )

    assert result["error_type"] == "BACKEND_ERROR"
    operation.assert_called_once()


def test_memory_wrapper_exposes_dispatcher():
    dispatcher = ReliableDispatcher(
        simulator=FailureSimulator(probability=0)
    )

    agent = SimpleNamespace(dispatcher=dispatcher)

    wrapper = _ContextAgent(
        agent, Mock(), "state_recent", "relevance", 1600
    )

    assert wrapper.dispatcher is dispatcher


@pytest.mark.parametrize("message,tool", [
    ("yes", "confirm_action"),
    ("no", "decline_action")
])
def test_confirmation_backend_failure(
    monkeypatch, message, tool
):
    operation = Mock()
    monkeypatch.setattr(cm, tool, operation)

    state = {"presented_action_id": "A1"}

    monkeypatch.setattr(
        cm, "load_state", lambda *a, **kw: state
    )
    monkeypatch.setattr(cm, "save_state", Mock())

    dispatcher = ReliableDispatcher(
        simulator=FailureSimulator(
            probability=0,
            sequences={tool: [True, True, True]}
        ),
        sleeper=Mock()
    )

    agent = SimpleNamespace(
        dispatcher=dispatcher,
        logger=None
    )

    manager = cm.ConversationManager(
        agent, db_path="unused"
    )

    manager.resume = Mock()
    manager._history = Mock()
    manager._pending = Mock(return_value={
        "action_id": "A1",
        "action_type": "RESERVE",
        "description": "reserve test book"
    })

    result = manager.process_message(
        message,
        member_id="M1",
        session_id="S1"
    )

    assert result["status"] == "backend_unavailable"
    assert "not executed" in result["message"]
    assert state["presented_action_id"] == "A1"
    operation.assert_not_called()

