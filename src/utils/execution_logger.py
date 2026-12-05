
import json
import threading
from pathlib import Path
from datetime import datetime, timezone
from uuid import uuid4


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_LOG_PATH = PROJECT_ROOT / "logs" / "execution.jsonl"

_LOCK = threading.Lock()


class ExecutionLogger:

    def __init__(self, log_path=DEFAULT_LOG_PATH, run_id=None):
        self.log_path = Path(log_path)
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self.run_id = run_id or uuid4().hex

    def _write(self, event_type, **fields):

        event = {
            "event_id": uuid4().hex,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "run_id": self.run_id,
            "event_type": event_type,
            **fields
        }

        line = json.dumps(event, ensure_ascii=False)

        with _LOCK:
            with self.log_path.open("a", encoding="utf-8") as file:
                file.write(line + "\n")

        return event

    def log_tool_call(
        self,
        tool_name,
        success,
        latency_ms,
        session_id=None,
        error_type=None,
        attempt=1,
        test_case_id=None
    ):
        return self._write(
            "tool_call",
            tool_name=tool_name,
            success=success,
            latency_ms=latency_ms,
            session_id=session_id,
            error_type=error_type,
            attempt=attempt,
            test_case_id=test_case_id
        )

    
    def log_llm_call(
        self,
        model,
        stage,
        input_tokens,
        output_tokens,
        latency_ms,
        success=True,
        session_id=None,
        error_type=None,
        test_case_id=None,
        thinking_tokens=None,
        total_tokens=None,
        cached_tokens=None
    ):
        if total_tokens is None:
            if input_tokens is not None and output_tokens is not None:
                total_tokens = (
                    input_tokens
                    + output_tokens
                    + (thinking_tokens or 0)
                )

        return self._write(
            "llm_call",
            model=model,
            stage=stage,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            thinking_tokens=thinking_tokens,
            cached_tokens=cached_tokens,
            total_tokens=total_tokens,
            latency_ms=latency_ms,
            success=success,
            session_id=session_id,
            error_type=error_type,
            test_case_id=test_case_id
        )

    def log_lifecycle(
        self,
        stage,
        session_id=None,
        test_case_id=None
    ):
        return self._write(
            "agent_lifecycle",
            stage=stage,
            session_id=session_id,
            test_case_id=test_case_id
        )

    def log_test_result(
        self,
        test_case_id,
        passed,
        failure_reason_code=None
    ):
        return self._write(
            "test_result",
            test_case_id=test_case_id,
            passed=passed,
            failure_reason_code=failure_reason_code
        )
