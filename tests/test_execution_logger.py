
import json

from src.utils.execution_logger import ExecutionLogger


def read_logs(path):
    return [
        json.loads(line)
        for line in path.read_text(
            encoding="utf-8"
        ).splitlines()
    ]


def test_tool_logging(tmp_path):

    path = tmp_path / "test.jsonl"
    logger = ExecutionLogger(path)

    logger.log_tool_call(
        tool_name="search_books",
        success=True,
        latency_ms=12.5
    )

    events = read_logs(path)

    assert len(events) == 1
    assert events[0]["tool_name"] == "search_books"
    assert events[0]["success"] is True


def test_llm_token_logging(tmp_path):

    path = tmp_path / "test.jsonl"
    logger = ExecutionLogger(path)

    logger.log_llm_call(
        model="test-model",
        stage="plan",
        input_tokens=100,
        output_tokens=50,
        latency_ms=200
    )

    event = read_logs(path)[0]

    assert event["total_tokens"] == 150


def test_append_logging(tmp_path):

    path = tmp_path / "test.jsonl"
    logger = ExecutionLogger(path)

    logger.log_lifecycle("understand")
    logger.log_lifecycle("plan")
    logger.log_lifecycle("respond")

    assert len(read_logs(path)) == 3


def test_failure_logging(tmp_path):

    path = tmp_path / "test.jsonl"
    logger = ExecutionLogger(path)

    logger.log_tool_call(
        tool_name="search_books",
        success=False,
        latency_ms=10,
        error_type="BACKEND_ERROR",
        attempt=2
    )

    event = read_logs(path)[0]

    assert event["success"] is False
    assert event["attempt"] == 2
    assert event["error_type"] == "BACKEND_ERROR"


def test_missing_token_usage(tmp_path):

    path = tmp_path / "test.jsonl"
    logger = ExecutionLogger(path)

    logger.log_llm_call(
        model="test-model",
        stage="plan",
        input_tokens=None,
        output_tokens=None,
        latency_ms=10,
        success=False
    )

    event = read_logs(path)[0]

    assert event["total_tokens"] is None


def test_evaluation_logging(tmp_path):

    path = tmp_path / "test.jsonl"
    logger = ExecutionLogger(path)

    logger.log_test_result("TC01", True)

    event = read_logs(path)[0]

    assert event["test_case_id"] == "TC01"
    assert event["passed"] is True
