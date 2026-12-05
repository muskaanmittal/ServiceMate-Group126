
import json
import sqlite3
import tempfile

from contextlib import closing
from pathlib import Path
from datetime import datetime
from uuid import uuid4

from src.agent.conversation_manager import ConversationManager
from src.agent.react_agent import ReActAgent
from src.utils.execution_logger import ExecutionLogger


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SOURCE_DB = PROJECT_ROOT / "data" / "library.db"
LOG_DIR = PROJECT_ROOT / "logs"


def copy_database(destination):
    with closing(sqlite3.connect(SOURCE_DB)) as source:
        with closing(sqlite3.connect(destination)) as target:
            source.backup(target)


def snapshot(db_path, member_id):

    with closing(sqlite3.connect(db_path)) as conn:

        conn.row_factory = sqlite3.Row

        reservations = conn.execute(
            """
            SELECT reservation_id, book_id, status
            FROM reservations
            WHERE member_id = ?
            ORDER BY reservation_id
            """,
            (member_id,)
        ).fetchall()

        return [dict(row) for row in reservations]


def read_events(log_path):

    if not log_path.exists():
        return []

    return [
        json.loads(line)
        for line in log_path.read_text(
            encoding="utf-8"
        ).splitlines()
    ]


def display_metrics(events):

    llm_calls = [
        event for event in events
        if event["event_type"] == "llm_call"
    ]

    tool_calls = [
        event for event in events
        if event["event_type"] == "tool_call"
    ]

    print("\nEXECUTION METRICS")
    print("LLM calls:", len(llm_calls))
    print("Tool calls:", len(tool_calls))

    for field in [
        "input_tokens",
        "output_tokens",
        "thinking_tokens",
        "total_tokens"
    ]:

        values = [
            event.get(field)
            for event in llm_calls
        ]

        total = (
            sum(values)
            if all(value is not None for value in values)
            else None
        )

        print(f"{field}: {total}")

    print("\nLLM CALL BREAKDOWN")

    for event in llm_calls:

        print(json.dumps({
            "stage": event.get("stage"),
            "model": event.get("model"),
            "input_tokens": event.get("input_tokens"),
            "output_tokens": event.get("output_tokens"),
            "thinking_tokens": event.get("thinking_tokens"),
            "total_tokens": event.get("total_tokens"),
            "latency_ms": event.get("latency_ms")
        }, indent=2))


def run_scenario(
    manager,
    logger,
    member_id,
    session_id,
    message
):

    before = len(read_events(logger.log_path))

    print("\n" + "=" * 70)
    print("CUSTOMER:", message)

    result = manager.process_message(
        message,
        member_id=member_id,
        session_id=session_id
    )

    print("\nACTUAL SYSTEM OUTPUT")

    print(json.dumps(
        result,
        indent=2,
        ensure_ascii=False,
        default=str
    ))

    events = read_events(logger.log_path)[before:]

    display_metrics(events)

    return result


def main():

    LOG_DIR.mkdir(parents=True, exist_ok=True)

    run_id = uuid4().hex

    log_path = (
        LOG_DIR / f"lifecycle_{run_id}.jsonl"
    )

    logger = ExecutionLogger(
        log_path=log_path,
        run_id=run_id
    )

    print("SERVICEMATE — TASK 1(d)")
    print("Run ID:", run_id)
    print("Date:", datetime.now().isoformat())

    with tempfile.TemporaryDirectory() as directory:

        db_path = Path(directory) / "demo_library.db"

        copy_database(db_path)

        agent = ReActAgent(logger=logger)

        manager = ConversationManager(
            agent=agent,
            db_path=db_path
        )

        member_id = "M0001"

        session_id = manager.start(member_id)

        # Scenario 1: Direct response

        run_scenario(
            manager,
            logger,
            member_id,
            session_id,
            "What are the library reservation rules?"
        )

        # Scenario 2: Single-tool request

        run_scenario(
            manager,
            logger,
            member_id,
            session_id,
            "What are my outstanding fines?"
        )

        # Scenario 3: Multi-step request

        before = snapshot(db_path, member_id)

        result = run_scenario(
            manager,
            logger,
            member_id,
            session_id,
            "Find an available history book "
            "and reserve it for me."
        )

        after_request = snapshot(db_path, member_id)

        print("\nCONFIRMATION SAFETY CHECK")
        print(
            "No reservation changed before confirmation:",
            before == after_request
        )

        if result.get("status") == "awaiting_confirmation":

            run_scenario(
                manager,
                logger,
                member_id,
                session_id,
                "Yes, confirm"
            )

            after_confirmation = snapshot(
                db_path, member_id
            )

            print("\nDATABASE BEFORE:")
            print(json.dumps(before, indent=2))

            print("\nDATABASE AFTER CONFIRMATION:")
            print(json.dumps(
                after_confirmation,
                indent=2
            ))

            print(
                "\nReservation state changed:",
                before != after_confirmation
            )

        else:

            print(
                "\nReservation was not prepared. "
                "Confirmation was not executed."
            )

    print("\nExecution log:", log_path)
    print("Original database was not modified.")


if __name__ == "__main__":
    main()
