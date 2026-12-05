
from src.database.connection import database_session, DB_PATH


def search_books(query, search_by="title", limit=5, *, db_path=DB_PATH):
    """Search books by title, author or category."""

    allowed_columns = {
        "title": "title",
        "author": "authors",
        "category": "primary_category"
    }

    if search_by not in allowed_columns:
        raise ValueError("Invalid search type")

    if not isinstance(query, str) or not query.strip():
        raise ValueError("Search query cannot be empty")

    if type(limit) is not int or not 1 <= limit <= 20:
        raise ValueError("Limit must be between 1 and 20")

    column = allowed_columns[search_by]

    with database_session(db_path) as conn:
        rows = conn.execute(
            f"""
            SELECT b.book_id, b.title, b.authors,
                   b.primary_category, i.available_copies
            FROM books b
            JOIN inventory i ON b.book_id = i.book_id
            WHERE instr(lower(b.{column}), lower(?)) > 0
            ORDER BY b.title, b.book_id
            LIMIT ?
            """,
            (query.strip(), limit)
        ).fetchall()

        return [dict(row) for row in rows]


def get_book_details(book_id, *, db_path=DB_PATH):
    """Retrieve catalogue information for a book."""

    with database_session(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM books WHERE book_id = ?",
            (book_id,)
        ).fetchone()

        if row is None:
            raise ValueError("Book not found")

        return dict(row)


def check_availability(book_id, *, db_path=DB_PATH):
    """Check the current availability of a book."""

    with database_session(db_path) as conn:
        row = conn.execute(
            """
            SELECT b.book_id, b.title, i.available_copies,
                   i.total_copies, i.shelf_location
            FROM books b
            JOIN inventory i ON b.book_id = i.book_id
            WHERE b.book_id = ?
            """,
            (book_id,)
        ).fetchone()

        if row is None:
            raise ValueError("Book inventory not found")

        result = dict(row)
        result["is_available"] = result["available_copies"] > 0

        return result


def _require_member(conn, member_id):
    """Validate that a member exists."""

    row = conn.execute(
        "SELECT * FROM members WHERE member_id = ?",
        (member_id,)
    ).fetchone()

    if row is None:
        raise ValueError("Member not found")

    return dict(row)


def check_membership(member_id, *, db_path=DB_PATH):
    """Retrieve membership information."""

    with database_session(db_path) as conn:
        member = _require_member(conn, member_id)

        return {
            "member_id": member["member_id"],
            "membership_type": member["membership_type"],
            "membership_status": member["membership_status"],
            "expiry_date": member["expiry_date"]
        }


def check_fines(member_id, *, db_path=DB_PATH):
    """Calculate outstanding fines for a member."""

    with database_session(db_path) as conn:
        _require_member(conn, member_id)

        rows = conn.execute(
            """
            SELECT fine_id, amount_paise, reason, issued_date
            FROM fines
            WHERE member_id = ? AND status = 'UNPAID'
            ORDER BY issued_date, fine_id
            """,
            (member_id,)
        ).fetchall()

        total_paise = sum(row["amount_paise"] for row in rows)

        return {
            "member_id": member_id,
            "total_outstanding_paise": total_paise,
            "total_outstanding_rupees": total_paise / 100,
            "fine_limit_exceeded": total_paise > 20000,
            "fines": [dict(row) for row in rows]
        }


def get_reservations(member_id, active_only=False, *, db_path=DB_PATH):
    """Retrieve reservations belonging to a member."""

    with database_session(db_path) as conn:
        _require_member(conn, member_id)

        query = """
            SELECT r.reservation_id, r.book_id, b.title,
                   r.reservation_date, r.status,
                   r.cancellation_date
            FROM reservations r
            JOIN books b ON r.book_id = b.book_id
            WHERE r.member_id = ?
        """

        if active_only:
            query += " AND r.status = 'ACTIVE'"

        query += " ORDER BY r.reservation_date DESC, r.reservation_id"

        rows = conn.execute(
            query,
            (member_id,)
        ).fetchall()

        return [dict(row) for row in rows]


def get_inquiry_history(member_id, *, db_path=DB_PATH):
    """Retrieve consented previous book inquiries."""

    with database_session(db_path) as conn:
        _require_member(conn, member_id)

        consent = conn.execute(
            """
            SELECT granted FROM memory_consent
            WHERE member_id = ? AND scope = 'INQUIRY'
            """,
            (member_id,)
        ).fetchone()

        if consent is None or consent["granted"] != 1:
            return []

        rows = conn.execute(
            """
            SELECT h.inquiry_id, h.book_id, b.title,
                   h.inquiry_type, h.inquiry_date, h.outcome
            FROM inquiry_history h
            JOIN books b ON h.book_id = b.book_id
            WHERE h.member_id = ?
            ORDER BY h.inquiry_date DESC, h.inquiry_id
            """,
            (member_id,)
        ).fetchall()

        return [dict(row) for row in rows]
