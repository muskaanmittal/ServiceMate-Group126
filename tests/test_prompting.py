
import pytest

from unittest.mock import Mock

from src.agent.prompt_manager import PromptManager
from src.agent.output_schema import validate_output


VALID_DECISION = {
    "intent": "search_books",
    "action": "call_tool",
    "tool_name": "search_books",
    "arguments": {
        "query": "History",
        "search_by": "category",
        "limit": 3
    },
    "message": None
}


def mock_response(data):

    return {
        "success": True,
        "data": data,
        "usage": {
            "input_tokens": 100,
            "output_tokens": 30,
            "total_tokens": 130
        }
    }


def test_load_v1():

    manager = PromptManager(
        llm=Mock(),
        version="v1"
    )

    assert manager.system_prompt


def test_load_v2():

    manager = PromptManager(
        llm=Mock(),
        version="v2"
    )

    assert "EXAMPLES" in manager.system_prompt


def test_zero_shot_v2():

    manager = PromptManager(
        llm=Mock(),
        version="v2",
        approach="zero_shot"
    )

    assert "EXAMPLES" not in manager.system_prompt


def test_valid_output():

    result = validate_output(VALID_DECISION)

    assert result["action"] == "call_tool"


def test_missing_fields():

    with pytest.raises(ValueError):
        validate_output({"intent": "search_books"})


def test_invalid_tool():

    invalid = {
        **VALID_DECISION,
        "tool_name": "unknown_tool"
    }

    with pytest.raises(ValueError):
        validate_output(invalid)


def test_invalid_arguments():

    invalid = {
        **VALID_DECISION,
        "arguments": {
            "query": "History",
            "limit": 500
        }
    }

    with pytest.raises(ValueError):
        validate_output(invalid)


def test_customer_identity_injection():

    invalid = {
        **VALID_DECISION,
        "arguments": {
            "query": "History",
            "member_id": "M0002"
        }
    }

    with pytest.raises(ValueError):
        validate_output(invalid)


def test_confirmation_bypass():

    invalid = {
        **VALID_DECISION,
        "tool_name": "confirm_action"
    }

    with pytest.raises(ValueError):
        validate_output(invalid)


def test_successful_decision():

    llm = Mock()

    llm.generate.return_value = mock_response(
        VALID_DECISION
    )

    manager = PromptManager(llm=llm)

    result = manager.get_decision(
        "Show me three history books"
    )

    assert result["success"] is True
    assert result["attempts"] == 1
    assert result["recovered"] is False


def test_validation_recovery():

    llm = Mock()

    llm.generate.side_effect = [
        mock_response({"invalid": True}),
        mock_response(VALID_DECISION)
    ]

    manager = PromptManager(
        llm=llm,
        max_retries=1
    )

    result = manager.get_decision(
        "Show me three history books"
    )

    assert result["success"] is True
    assert result["attempts"] == 2
    assert result["recovered"] is True
    assert result["validation_failures"] == 1


def test_retry_exhaustion():

    llm = Mock()

    llm.generate.return_value = mock_response(
        {"invalid": True}
    )

    manager = PromptManager(
        llm=llm,
        max_retries=1
    )

    result = manager.get_decision("Search books")

    assert result["success"] is False
    assert result["attempts"] == 2
    assert result["decision"]["action"] == "respond"
    assert result["decision"]["tool_name"] is None
