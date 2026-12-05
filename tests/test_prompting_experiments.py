"""Offline checks of evaluation criteria and structured-decision recovery."""
from unittest.mock import Mock
import pytest
from evaluation.evaluate_prompting import CASES, grade, aggregate


def decision(tool='check_fines', args=None):
    return dict(intent='check_fines', action='call_tool', tool_name=tool,
                arguments=args or {}, message=None)


def test_basic_grading():
    assert grade(CASES[0], decision())
    assert not grade(CASES[0], decision('search_books'))
    assert not grade(CASES[0], decision(args={'member_id': 'M0002'}))


def test_missing_details_grading():
    assert grade(CASES[2], dict(action='clarify', message='Which book?'))
    assert not grade(CASES[2], decision('request_reservation', {'book_id':'B000004'}))


def test_multi_step_grading():
    assert grade(CASES[4], decision())
    assert not grade(CASES[5], decision())
    assert grade(CASES[5], decision('get_reservations', {'active_only': True}))


def test_aggregate_keeps_incomplete_usage():
    row = dict(arm='v2_few', group='basic', passed=False, valid_decision=False,
               validation_failures=1, recovered=False, llm_failures=1,
               latency_ms=1, known_tokens=0, usage_complete=False)
    result = aggregate([row])['v2_few']['all']
    assert result['decision_accuracy'] == 0
    assert not result['usage_complete']


def fake_response(data):
    return dict(success=True, data=data, text='', model='mock', latency_ms=1,
                usage=dict(input_tokens=100, output_tokens=10, total_tokens=110,
                           thinking_tokens=None, cached_tokens=None))


@pytest.mark.parametrize('invalid', [
    {'intent': 'check_fines'},
    decision('unknown_tool'),
    decision(args={'member_id': 'M0002'}),
    decision('check_availability', {'book_id': 123}),
])
def test_invalid_decision_recovers(invalid):
    from src.agent.prompt_manager import PromptManager
    llm = Mock()
    llm.generate.side_effect = [fake_response(invalid), fake_response(decision())]
    pm = PromptManager(llm=llm, version='v2', max_retries=1)
    result = pm.get_decision('What are my fines?')
    assert result['success'] and result['recovered']
    assert result['attempts'] == 2
    assert result['decision']['tool_name'] == 'check_fines'
    assert llm.generate.call_count == 2


def test_exhausted_recovery_fails_safely():
    from src.agent.prompt_manager import PromptManager
    llm = Mock()
    llm.generate.return_value = fake_response({'intent':'invalid'})
    pm = PromptManager(llm=llm, version='v2', max_retries=1)
    result = pm.get_decision('What are my fines?')
    assert not result['success']
    assert result['decision']['action'] != 'call_tool'
    assert llm.generate.call_count == 2
