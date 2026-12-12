import os
from datatypes import Review, User
from db import SqlConnection


def get_reviews_by_boardgame_id(
    boardgame_id: int,
    page_num: int
) -> list[Review] | None:
    conn = SqlConnection(os.getenv("DATABASE_NAME"))
    result = conn.read("""
        SELECT
            u.id,
            u.username,
            r.review,
            r.rating,
            CAST(ROUND(r.rating * 2) AS INTEGER) / 2,
            CAST(ROUND(r.rating * 2) AS INTEGER) % 2
        FROM ratings r
        JOIN users u ON u.id = r.user_id
        WHERE r.boardgame_id = ?
        ORDER BY r.rowid DESC
        LIMIT ? OFFSET ?;
    """, (
        boardgame_id,
        int(os.getenv("PAGE_SIZE")),
        page_num * int(os.getenv("PAGE_SIZE"))
    ))

    return [
        Review(User(r[0], r[1], None), r[2], r[3], r[4], bool(r[5]))
        for r in result
    ] or None


def get_number_of_boardgame_reviews(boardgame_id: int) -> int:
    conn = SqlConnection(os.getenv("DATABASE_NAME"))
    n = conn.read(
        "SELECT COUNT(*) FROM ratings WHERE boardgame_id = ?;",
        (boardgame_id,)
    )
    return n[0][0]


def get_user_review_stats(user_id: int) -> tuple[int, int, bool] | None:
    conn = SqlConnection(os.getenv("DATABASE_NAME"))
    result = conn.read("""
        SELECT
            COUNT(*),
            COALESCE(CAST(ROUND(AVG(rating) * 2) AS INTEGER) / 2, 0),
            COALESCE(CAST(ROUND(AVG(rating) * 2) AS INTEGER) % 2, 0)
        FROM ratings
        WHERE user_id = ?;
    """, (user_id,))
    return result[0] if result else None


def upsert_review(boardgame_id: int, review: Review) -> None:
    conn = SqlConnection(os.getenv("DATABASE_NAME"))
    conn.write("""
        INSERT INTO ratings (boardgame_id, user_id, rating, review)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(boardgame_id, user_id) DO UPDATE SET
            rating = excluded.rating,
            review = excluded.review;
    """, (boardgame_id, review.user.id, review.rating, review.text))
