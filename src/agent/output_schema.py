
from src.tools.tool_registry import TOOLS, validate_arguments


ALLOWED_ACTIONS = {
    "call_tool",
    "clarify",
    "respond",
    "refuse"
}


REQUIRED_FIELDS = {
    "intent",
    "action",
    "tool_name",
    "arguments",
    "message"
}


def validate_output(data):
    """Validate the structure of the LLM decision."""

    if not isinstance(data, dict):
        raise ValueError("Expected a JSON object")

    missing = REQUIRED_FIELDS - set(data)

    if missing:
        raise ValueError(
            f"Missing fields: {sorted(missing)}"
        )

    extra = set(data) - REQUIRED_FIELDS

    if extra:
        raise ValueError(
            f"Unexpected fields: {sorted(extra)}"
        )

    intent = data["intent"]
    action = data["action"]
    tool_name = data["tool_name"]
    arguments = data["arguments"]
    message = data["message"]

    if not isinstance(intent, str) or not intent.strip():
        raise ValueError("Invalid intent")

    if not isinstance(action, str) or action not in ALLOWED_ACTIONS:
        raise ValueError("Invalid action")

    if not isinstance(arguments, dict):
        raise ValueError("Arguments must be an object")

    if message is not None and not isinstance(message, str):
        raise ValueError("Invalid message")

    if action == "call_tool":

        if not isinstance(tool_name, str) or tool_name not in TOOLS:
            raise ValueError("Unknown or unauthorized tool")

        validated_arguments = validate_arguments(
            arguments,
            TOOLS[tool_name]["parameters"]
        )

        return {
            **data,
            "arguments": validated_arguments
        }

    if tool_name is not None:
        raise ValueError(
            "Non-tool actions cannot specify a tool"
        )

    if arguments:
        raise ValueError(
            "Non-tool actions cannot contain tool arguments"
        )

    if not message or not message.strip():
        raise ValueError(
            "Customer-facing message is required"
        )

    return data
