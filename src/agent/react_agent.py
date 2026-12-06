
import json

from src.agent.prompt_manager import PromptManager
from src.database.connection import DB_PATH
from src.tools.tool_registry import execute_tool
from src.utils.execution_logger import ExecutionLogger


class ReActAgent:

    def __init__(
        self,
        prompt_manager=None,
        logger=None,
        max_steps=6,
        dispatcher=None
    ):

        if type(max_steps) is not int or max_steps < 1:
            raise ValueError("Invalid maximum step limit")

        self.logger = (
            logger if logger is not None
            else ExecutionLogger()
        )

        self.prompt_manager = (
            prompt_manager if prompt_manager is not None
            else PromptManager()
        )

        self.prompt_manager.llm.logger = self.logger

        self.max_steps = max_steps

        self.dispatcher = (
            dispatcher if dispatcher is not None
            else execute_tool
        )

    def run(
        self,
        customer_message,
        *,
        member_id,
        session_id,
        context=None,
        db_path=DB_PATH,
        test_case_id=None
    ):

        observations = []
        trace = []
        executed_calls = set()

        context = context or {}

        def log_stage(stage):

            self.logger.log_lifecycle(
                stage=stage,
                session_id=session_id,
                test_case_id=test_case_id
            )

        def finish(message, status, pending_action=None):

            log_stage("respond")

            trace.append({
                "stage": "respond",
                "message": message
            })

            return {
                "status": status,
                "message": message,
                "observations": observations,
                "trace": trace,
                "pending_action": pending_action,
                "steps": len(observations)
            }

        log_stage("understand")

        for step in range(self.max_steps):

            log_stage("plan")

            result = self.prompt_manager.get_decision(
                customer_message,
                context=context,
                observations=observations,
                session_id=session_id,
                test_case_id=test_case_id,
                stage="understand" if step == 0 else "plan"
            )

            decision = result["decision"]

            trace.append({
                "stage": "understand" if step == 0 else "plan",
                "step": step + 1,
                "decision": decision,
                "usage": result.get("usage", [])
            })

            if not result["success"]:
                return finish(
                    decision["message"],
                    "llm_error"
                )

            action = decision["action"]

            if action in {"clarify", "respond", "refuse"}:

                return finish(
                    decision["message"],
                    action
                )

            tool_name = decision["tool_name"]
            arguments = decision["arguments"]

            call_signature = json.dumps(
                {
                    "tool": tool_name,
                    "arguments": arguments
                },
                sort_keys=True
            )

            if call_signature in executed_calls:

                return finish(
                    "I couldn't make further progress "
                    "without repeating the same operation. "
                    "Please clarify your request.",
                    "repeated_call"
                )

            executed_calls.add(call_signature)

            log_stage("act")

            try:

                tool_result = self.dispatcher(
                    tool_name,
                    arguments,
                    member_id=member_id,
                    session_id=session_id,
                    db_path=db_path,
                    logger=self.logger,
                    test_case_id=test_case_id
                )

            except Exception as error:

                tool_result = {
                    "success": False,
                    "tool": tool_name,
                    "error_type": type(error).__name__,
                    "error": "The backend operation failed."
                }

            trace.append({
                "stage": "act",
                "step": step + 1,
                "tool": tool_name,
                "arguments": arguments
            })

            log_stage("observe")

            observation = {
                "tool": tool_name,
                "arguments": arguments,
                "result": tool_result
            }

            observations.append(observation)

            trace.append({
                "stage": "observe",
                "step": step + 1,
                "result": tool_result
            })


            if not tool_result.get("success"):
                  error_type = tool_result.get("error_type")
                  if error_type in {
                    "CIRCUIT_OPEN",
                    "RETRY_EXHAUSTED"
                }:
                    return finish(
                        f"The {tool_name.replace('_', ' ')} service "
                        "is temporarily unavailable after repeated "
                        "backend failures. I could not complete this "
                        "operation. Please try again later.",
                        "backend_unavailable"
                    )

                  if error_type == "BACKEND_ERROR":
                    return finish(
                        "I could not verify the backend outcome. "
                        "Please check your records before retrying.",
                        "backend_error"
                    )

            if (
                tool_result["success"]
                and tool_name in {
                    "request_reservation",
                    "request_cancellation"
                }
            ):

                operation = (
                    "reservation"
                    if tool_name == "request_reservation"
                    else "cancellation"
                )

                return finish(
                    f"Please confirm the proposed "
                    f"{operation} before I proceed.",
                    "awaiting_confirmation",
                    pending_action=tool_result["data"]
                )

        return finish(
            "I couldn't complete your request within "
            "the allowed number of steps. "
            "Please try a simpler request.",
            "step_limit"
        )
