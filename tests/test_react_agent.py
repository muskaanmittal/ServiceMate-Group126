
from unittest.mock import Mock

from src.agent.react_agent import ReActAgent
from src.utils.execution_logger import ExecutionLogger


def decision(
    action,
    intent="test",
    tool_name=None,
    arguments=None,
    message=None
):

    return {
        "success": True,
        "decision": {
            "intent": intent,
            "action": action,
            "tool_name": tool_name,
            "arguments": arguments or {},
            "message": message
        },
        "usage": []
    }


def create_agent(tmp_path, decisions, results=None,
                 max_steps=6):

    prompt_manager = Mock()
    prompt_manager.get_decision.side_effect = decisions

    dispatcher = Mock()
    dispatcher.side_effect = results or []

    agent = ReActAgent(
        prompt_manager=prompt_manager,
        dispatcher=dispatcher,
        logger=ExecutionLogger(
            tmp_path / "react.jsonl"
        ),
        max_steps=max_steps
    )

    return agent, dispatcher


def run_agent(agent):

    return agent.run(
        "Test customer request",
        member_id="M0001",
        session_id="TEST_SESSION"
    )


def test_direct_response(tmp_path):

    agent, dispatcher = create_agent(
        tmp_path,
        [
            decision(
                "respond",
                message="Maximum three reservations."
            )
        ]
    )

    result = run_agent(agent)

    assert result["status"] == "respond"
    assert result["steps"] == 0

    dispatcher.assert_not_called()


def test_single_tool_call(tmp_path):

    agent, dispatcher = create_agent(
        tmp_path,
        [
            decision(
                "call_tool",
                tool_name="check_fines"
            ),
            decision(
                "respond",
                message="You have no outstanding fines."
            )
        ],
        [
            {
                "success": True,
                "data": {
                    "total_outstanding_rupees": 0
                }
            }
        ]
    )

    result = run_agent(agent)

    assert result["steps"] == 1
    assert dispatcher.call_count == 1


def test_multi_step_reservation(tmp_path):

    agent, dispatcher = create_agent(
        tmp_path,
        [
            decision(
                "call_tool",
                tool_name="search_books",
                arguments={"query": "History"}
            ),
            decision(
                "call_tool",
                tool_name="request_reservation",
                arguments={"book_id": "B000001"}
            )
        ],
        [
            {
                "success": True,
                "data": [
                    {"book_id": "B000001"}
                ]
            },
            {
                "success": True,
                "data": {
                    "action_id": "A001"
                }
            }
        ]
    )

    result = run_agent(agent)

    assert result["steps"] == 2
    assert result["status"] == "awaiting_confirmation"
    assert result["pending_action"]["action_id"] == "A001"
    assert dispatcher.call_count == 2


def test_missing_information(tmp_path):

    agent, dispatcher = create_agent(
        tmp_path,
        [
            decision(
                "clarify",
                message="Which book?"
            )
        ]
    )

    result = run_agent(agent)

    assert result["status"] == "clarify"
    dispatcher.assert_not_called()


def test_repeated_call_stops(tmp_path):

    repeated = decision(
        "call_tool",
        tool_name="check_fines"
    )

    agent, dispatcher = create_agent(
        tmp_path,
        [repeated, repeated],
        [
            {
                "success": True,
                "data": {}
            }
        ]
    )

    result = run_agent(agent)

    assert result["status"] == "repeated_call"
    assert dispatcher.call_count == 1


def test_step_limit(tmp_path):

    agent, dispatcher = create_agent(
        tmp_path,
        [
            decision(
                "call_tool",
                tool_name="check_fines"
            )
        ],
        [
            {
                "success": True,
                "data": {}
            }
        ],
        max_steps=1
    )

    result = run_agent(agent)

    assert result["status"] == "step_limit"


def test_adapt_after_tool_error(tmp_path):

    agent, dispatcher = create_agent(
        tmp_path,
        [
            decision(
                "call_tool",
                tool_name="check_availability",
                arguments={"book_id": "INVALID"}
            ),
            decision(
                "call_tool",
                tool_name="search_books",
                arguments={"query": "History"}
            ),
            decision(
                "respond",
                message="I found alternative books."
            )
        ],
        [
            {
                "success": False,
                "error": "Book not found"
            },
            {
                "success": True,
                "data": [
                    {"book_id": "B000004"}
                ]
            }
        ]
    )

    result = run_agent(agent)

    assert result["steps"] == 2
    assert result["status"] == "respond"
    assert dispatcher.call_count == 2


def test_out_of_scope(tmp_path):

    agent, dispatcher = create_agent(
        tmp_path,
        [
            decision(
                "refuse",
                message="I only support library services."
            )
        ]
    )

    result = run_agent(agent)

    assert result["status"] == "refuse"
    dispatcher.assert_not_called()
