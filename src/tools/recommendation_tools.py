
from src.database.connection import database_session, DB_PATH


def recommend_books(category, limit=5, *, db_path=DB_PATH):
    """
    Recommend available books based on a category.

    Books with more available copies are ranked higher.
    Books with unknown categories are excluded.
    """

    if not isinstance(category, str) or not category.strip():
        raise ValueError("Category cannot be empty")

    if type(limit) is not int or not 1 <= limit <= 20:
        raise ValueError("Limit must be between 1 and 20")

    category = category.strip()

    with database_session(db_path) as conn:
        rows = conn.execute(
            """
            SELECT b.book_id,
                   b.title,
                   b.authors,
                   b.primary_category,
                   b.publish_year,
                   i.available_copies
            FROM books b
            JOIN inventory i
                ON b.book_id = i.book_id
            WHERE lower(b.primary_category) = lower(?)
              AND lower(b.primary_category) != 'unknown'
              AND i.available_copies > 0
            ORDER BY i.available_copies DESC,
                     b.title ASC,
                     b.book_id ASC
            LIMIT ?
            """,
            (category, limit)
        ).fetchall()

        return {
            "category": category,
            "recommendation_basis": "Category and availability",
            "count": len(rows),
            "recommendations": [dict(row) for row in rows]
        }
