
import json
import pytest

from unittest.mock import Mock
from types import SimpleNamespace

from src.agent.llm_client import LLMClient, LLMError
from src.utils.execution_logger import ExecutionLogger


@pytest.fixture
def mock_client():

    client = Mock()

    client.models.generate_content.return_value = (
        SimpleNamespace(
            text="Hello ServiceMate",
            usage_metadata=SimpleNamespace(
                prompt_token_count=48,
                candidates_token_count=33,
                thoughts_token_count=283,
                cached_content_token_count=None,
                total_token_count=364
            )
        )
    )

    return client


@pytest.fixture
def llm(tmp_path, mock_client):

    return LLMClient(
        model="test-model",
        client=mock_client,
        logger=ExecutionLogger(
            tmp_path / "llm.jsonl"
        )
    )


def test_text_generation(llm):

    result = llm.generate("Say hello")

    assert result["success"] is True
    assert result["text"] == "Hello ServiceMate"


def test_token_usage(llm):

    result = llm.generate("Say hello")

    assert result["usage"]["input_tokens"] == 48
    assert result["usage"]["output_tokens"] == 33
    assert result["usage"]["thinking_tokens"] == 283
    assert result["usage"]["total_tokens"] == 364


def test_structured_generation(llm, mock_client):

    mock_client.models.generate_content.return_value.text = (
        '{"intent": "search_books", "query": "History"}'
    )

    result = llm.generate(
        "Identify the customer intent",
        structured=True
    )

    assert result["data"]["intent"] == "search_books"
    assert result["data"]["query"] == "History"


def test_invalid_json(llm, mock_client):

    mock_client.models.generate_content.return_value.text = (
        "Invalid JSON"
    )

    with pytest.raises(LLMError):
        llm.generate("Return JSON", structured=True)


def test_api_failure(llm, mock_client):

    mock_client.models.generate_content.side_effect = (
        RuntimeError("Simulated API failure")
    )

    with pytest.raises(LLMError):
        llm.generate("Say hello")


def test_empty_prompt(llm):

    with pytest.raises(ValueError):
        llm.generate("")


def test_execution_logging(llm):

    llm.generate("Say hello", stage="understand")

    events = [
        json.loads(line)
        for line in llm.logger.log_path.read_text(
            encoding="utf-8"
        ).splitlines()
    ]

    assert len(events) == 1
    assert events[0]["event_type"] == "llm_call"
    assert events[0]["total_tokens"] == 364
    assert events[0]["thinking_tokens"] == 283
    assert events[0]["stage"] == "understand"
    assert events[0]["success"] is True
