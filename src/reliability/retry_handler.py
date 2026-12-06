
"""Reliability adapter for ordinary tools and trusted transactions."""
from time import perf_counter, sleep

from .failure_simulator import FailureSimulator
from .circuit_breaker import CircuitBreaker


class ReliableDispatcher:
    def __init__(
        self,
        dispatcher=None,
        *,
        simulator=None,
        max_attempts=3,
        wait_seconds=0.1,
        breaker=None,
        sleeper=sleep
    ):
        if max_attempts < 1 or wait_seconds < 0:
            raise ValueError("Invalid retry policy")

        if dispatcher is None:
            from src.tools.tool_registry import execute_tool
            dispatcher = execute_tool

        self.dispatcher = dispatcher
        self.simulator = (
            simulator if simulator is not None
            else FailureSimulator()
        )
        self.breaker = (
            breaker if breaker is not None
            else CircuitBreaker()
        )
        self.max_attempts = max_attempts
        self.wait_seconds = wait_seconds
        self.sleeper = sleeper

    def __call__(
        self, tool_name, arguments, *,
        member_id, session_id, db_path,
        logger=None, test_case_id=None
    ):
        def operation():
            return self.dispatcher(
                tool_name,
                arguments,
                member_id=member_id,
                session_id=session_id,
                db_path=db_path,
                logger=None,
                test_case_id=test_case_id
            )

        return self._execute(
            tool_name, operation,
            session_id=session_id,
            logger=logger,
            test_case_id=test_case_id
        )

    def execute_trusted(
        self, tool_name, operation, *,
        session_id, logger=None, test_case_id=None
    ):
        """Only trusted application code may invoke this method."""
        if tool_name not in {"confirm_action", "decline_action"}:
            raise ValueError("Unsupported trusted operation")

        return self._execute(
            tool_name, operation,
            session_id=session_id,
            logger=logger,
            test_case_id=test_case_id
        )

    def _execute(
        self, tool_name, operation, *,
        session_id, logger=None, test_case_id=None
    ):
        def fail(code, message, attempts):
            return {
                "success": False,
                "tool": tool_name,
                "error_type": code,
                "error": message,
                "backend_attempts": attempts
            }

        def log(start, success, code, attempt):
            if logger is not None:
                logger.log_tool_call(
                    tool_name=tool_name,
                    success=success,
                    latency_ms=round(
                        (perf_counter() - start) * 1000, 3
                    ),
                    session_id=session_id,
                    error_type=code,
                    attempt=attempt,
                    test_case_id=test_case_id
                )

        if self.breaker.blocked(tool_name):
            return fail(
                "CIRCUIT_OPEN",
                "This service is temporarily unavailable. "
                "No new backend attempt was made.",
                0
            )

        for attempt in range(1, self.max_attempts + 1):
            start = perf_counter()

            if self.simulator.fails(tool_name):
                self.breaker.failure(tool_name)

                log(
                    start, False,
                    "SIMULATED_BACKEND_FAILURE", attempt
                )

                if self.breaker.blocked(tool_name):
                    return fail(
                        "CIRCUIT_OPEN",
                        "Service unavailable after repeated "
                        "failures. This request was not executed.",
                        attempt
                    )

                if attempt < self.max_attempts:
                    self.sleeper(self.wait_seconds)

                continue

            try:
                result = operation()

            except Exception as exc:
                self.breaker.failure(tool_name)
                log(start, False, type(exc).__name__, attempt)

                return fail(
                    "BACKEND_ERROR",
                    "Could not verify the backend outcome. "
                    "Check your records before retrying.",
                    attempt
                )

            self.breaker.success(tool_name)

            log(
                start,
                bool(result.get("success")),
                result.get("error_type"),
                attempt
            )

            return {
                **result,
                "backend_attempts": attempt
            }

        return fail(
            "RETRY_EXHAUSTED",
            "Service unavailable. This request was not executed.",
            self.max_attempts
        )
