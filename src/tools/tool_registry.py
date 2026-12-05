
from src.database.connection import DB_PATH, database_session
from src.tools import library_tools as lib
from src.tools.recommendation_tools import recommend_books
from time import perf_counter
from src.utils.execution_logger import ExecutionLogger
from src.tools import reservation_tools as res

def string_param(description):
    return {
        "type": "string",
        "description": description,
        "minLength": 1
    }


LIMIT = {
    "type": "integer",
    "minimum": 1,
    "maximum": 20,
    "default": 5
}

BOOK_ID = string_param("Unique book ID")


def define_tool(name, description, function,
                properties=None, required=None,
                member_scoped=False):

    return {
        "name": name,
        "description": description,
        "function": function,
        "member_scoped": member_scoped,
        "parameters": {
            "type": "object",
            "properties": properties or {},
            "required": required or [],
            "additionalProperties": False
        }
    }


TOOLS = {
    "search_books": define_tool(
        "search_books",
        "Search the library catalogue by title, author or category.",
        lib.search_books,
        {
            "query": string_param("Search text"),
            "search_by": {
                "type": "string",
                "enum": ["title", "author", "category"],
                "default": "title"
            },
            "limit": LIMIT
        },
        ["query"]
    ),

    "get_book_details": define_tool(
        "get_book_details",
        "Retrieve detailed information about a book.",
        lib.get_book_details,
        {"book_id": BOOK_ID},
        ["book_id"]
    ),

    "check_availability": define_tool(
        "check_availability",
        "Check the current availability of a book.",
        lib.check_availability,
        {"book_id": BOOK_ID},
        ["book_id"]
    ),

    "check_membership": define_tool(
        "check_membership",
        "Retrieve the current customer's membership status.",
        lib.check_membership,
        member_scoped=True
    ),

    "check_fines": define_tool(
        "check_fines",
        "Retrieve the current customer's outstanding fines.",
        lib.check_fines,
        member_scoped=True
    ),

    "get_reservations": define_tool(
        "get_reservations",
        "Retrieve the current customer's reservations.",
        lib.get_reservations,
        {
            "active_only": {
                "type": "boolean",
                "default": False
            }
        },
        member_scoped=True
    ),

    "get_inquiry_history": define_tool(
        "get_inquiry_history",
        "Retrieve the current customer's consented inquiry history.",
        lib.get_inquiry_history,
        member_scoped=True
    ),

    "recommend_books": define_tool(
        "recommend_books",
        "Recommend available books in a specified category.",
        recommend_books,
        {
            "category": string_param("Book category"),
            "limit": LIMIT
        },
        ["category"]
    ),

    
}


TOOLS.update({

    "check_reservation_eligibility": define_tool(
        "check_reservation_eligibility",
        "Check whether the current customer can reserve a book.",
        res.check_reservation_eligibility,
        {
            "book_id": BOOK_ID
        },
        ["book_id"],
        member_scoped=True
    ),

    "request_reservation": define_tool(
        "request_reservation",
        "Prepare a book reservation and request customer "
        "confirmation. Does not create the reservation.",
        res.request_reservation,
        {
            "book_id": BOOK_ID
        },
        ["book_id"],
        member_scoped=True
    ),

    "request_cancellation": define_tool(
        "request_cancellation",
        "Prepare cancellation of the customer's reservation "
        "and request confirmation. Does not cancel the reservation.",
        res.request_cancellation,
        {
            "reservation_id": string_param(
                "Unique reservation ID"
            )
        },
        ["reservation_id"],
        member_scoped=True
    )
})




def get_tool_definitions():
    """Return tool descriptions and schemas for the LLM."""

    return [
        {
            "name": tool["name"],
            "description": tool["description"],
            "parameters": tool["parameters"]
        }
        for tool in TOOLS.values()
    ]


def validate_arguments(arguments, schema):
    """Validate arguments before invoking a tool."""

    if not isinstance(arguments, dict):
        raise ValueError("Arguments must be a dictionary")

    properties = schema["properties"]
    required = schema["required"]

    unknown = set(arguments) - set(properties)

    if unknown:
        raise ValueError(
            f"Unexpected parameters: {sorted(unknown)}"
        )

    missing = set(required) - set(arguments)

    if missing:
        raise ValueError(
            f"Missing required parameters: {sorted(missing)}"
        )

    validated = {}

    for name, rules in properties.items():

        if name not in arguments:
            if "default" in rules:
                validated[name] = rules["default"]
            continue

        value = arguments[name]
        expected_type = rules["type"]

        type_mapping = {
            "string": str,
            "integer": int,
            "boolean": bool
        }

        if type(value) is not type_mapping[expected_type]:
            raise ValueError(f"Invalid type for {name}")

        if expected_type == "string":
            value = value.strip()

            if not value:
                raise ValueError(f"{name} cannot be empty")

        if "enum" in rules and value not in rules["enum"]:
            raise ValueError(f"Invalid value for {name}")

        if expected_type == "integer":
            if "minimum" in rules and value < rules["minimum"]:
                raise ValueError(f"{name} is below minimum")

            if "maximum" in rules and value > rules["maximum"]:
                raise ValueError(f"{name} exceeds maximum")

        validated[name] = value

    return validated


def _execute_tool(tool_name, arguments, *,
                 member_id, session_id, db_path=DB_PATH):
    """Safely execute an authorised tool."""

    try:
        if not isinstance(tool_name, str) or tool_name not in TOOLS:
            raise ValueError("Unknown or unauthorised tool")

        tool = TOOLS[tool_name]

        params = validate_arguments(
            arguments,
            tool["parameters"]
        )

        # Verify customer and session ownership.
        with database_session(db_path) as conn:
            session = conn.execute(
                """
                SELECT member_id, ended_at
                FROM sessions
                WHERE session_id = ?
                """,
                (session_id,)
            ).fetchone()

            if session is None:
                raise ValueError("Session not found")

            if session["member_id"] != member_id:
                raise ValueError("Session ownership mismatch")

            if session["ended_at"] is not None:
                raise ValueError("Session is closed")

        # Customer identity comes from the application,
        # never from LLM-generated arguments.
        if tool["member_scoped"]:
            params["member_id"] = member_id

        result = tool["function"](
            **params,
            db_path=db_path
        )

        if tool_name in {
             "request_reservation",
             "request_cancellation"
             }:
            params["session_id"] = session_id

        return {
            "success": True,
            "tool": tool_name,
            "data": result
        }

    except ValueError as error:
        return {
            "success": False,
            "tool": tool_name,
            "error_type": "VALIDATION_ERROR",
            "error": str(error)
        }


def execute_tool(
    tool_name,
    arguments,
    *,
    member_id,
    session_id,
    db_path=DB_PATH,
    logger=None,
    test_case_id=None
):
    """Execute a tool and record its execution metrics."""

    if logger is None:
        logger = ExecutionLogger()

    start_time = perf_counter()

    success = False
    error_type = None

    try:
        result = _execute_tool(
            tool_name,
            arguments,
            member_id=member_id,
            session_id=session_id,
            db_path=db_path
        )

        success = result["success"]
        error_type = result.get("error_type")

        return result

    except Exception as error:
        error_type = type(error).__name__
        raise

    finally:
        latency_ms = round(
            (perf_counter() - start_time) * 1000,
            3
        )

        logger.log_tool_call(
            tool_name=(
                tool_name if tool_name in TOOLS
                else "UNREGISTERED_TOOL"
            ) if isinstance(tool_name, str)
            else "INVALID_TOOL_NAME",
            success=success,
            latency_ms=latency_ms,
            session_id=session_id,
            error_type=error_type,
            test_case_id=test_case_id
        )
