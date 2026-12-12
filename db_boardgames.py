import os
import sqlite3
from datatypes import Boardgame, DatabaseError
from db import SqlConnection


SELECT_BOARDGAME = """
    SELECT
        b.name,
        b.number_of_players,
        b.duration,
        b.id,
        b.description,

        COALESCE(
            (
                SELECT SUM(user_games)
                FROM users_boardgames
                WHERE boardgame_id = b.id
            ),
            0
        ) AS total_user_games,

        COALESCE(
            (
                SELECT SUM(reserved_user_games)
                FROM users_boardgames
                WHERE boardgame_id = b.id
            ),
            0
        ) AS total_reserved_user_games,

        (
            SELECT GROUP_CONCAT(category, ', ')
            FROM (
                SELECT c.category
                FROM boardgame_categories bc
                JOIN categories c
                    ON c.id = bc.category_id
                WHERE bc.boardgame_id = b.id
                ORDER BY IIF(c.id = 0, 1, 0), c.id
            )
        ) AS categories,

        CAST(
            ROUND(
                (
                    SELECT AVG(rating)
                    FROM ratings
                    WHERE boardgame_id = b.id
                ) * 2
            ) AS INTEGER
        ) / 2 AS average_rating,

        CAST(
            ROUND(
                (
                    SELECT AVG(rating)
                    FROM ratings
                    WHERE boardgame_id = b.id
                ) * 2
            ) AS INTEGER
        ) % 2 AS rating_half,

        (
            SELECT GROUP_CONCAT(category_id)
            FROM boardgame_categories
            WHERE boardgame_id = b.id
        ) AS category_ids,

        (
            SELECT COUNT(*)
            FROM photos
            WHERE boardgame_id = b.id
        ) AS photo_count

    FROM boardgames b;
"""


def row_to_boardgame(row: tuple) -> Boardgame:
    return Boardgame(
        row[0], row[1], row[2], row[3], row[4], row[5], row[6],
        category=row[7],
        category_ids=[int(i) for i in row[10].split(",")] if row[10] else [],
        stars=row[8],
        half_star=bool(row[9]),
        number_of_photos=row[11]
    )


def get_page_size() -> int:
    return int(os.getenv("PAGE_SIZE"))


def insert_boardgame(boardgame_name: str, user_id: int) -> int:
    if len(boardgame_name) > 100:
        raise ValueError("Boardgame's name is longer than 100 character")
    conn = SqlConnection(os.getenv("DATABASE_NAME"))
    try:
        with conn.transaction() as conn:
            boardgame_id = conn.execute(
                "INSERT INTO boardgames (name) VALUES (?);",
                (boardgame_name,)
            ).lastrowid
            conn.execute("""
                INSERT INTO users_boardgames (user_id, boardgame_id, user_games)
                VALUES (?, ?, 0);
            """, (user_id, boardgame_id))
    except sqlite3.Error as e:
        raise DatabaseError from e
    return boardgame_id


def update_boardgame(
    boardgame: Boardgame,
    user_id: int,
    users_games: int | None = None,
    update_details: bool = True
) -> None:
    if update_details:
        if not boardgame.category_ids:
            raise ValueError("Boardgame does not have category")
        if len(boardgame.name) > 100:
            raise ValueError("Boardgame's name is longer than 100 character")

    conn = SqlConnection(os.getenv("DATABASE_NAME"))
    try:
        with conn.transaction() as conn:
            if update_details:
                conn.execute("""
                    UPDATE boardgames
                    SET name = ?,
                        description = ?,
                        number_of_players = ?,
                        duration = ?
                    WHERE id = ?;
                """, (
                    boardgame.name,
                    boardgame.description,
                    boardgame.number_of_players,
                    boardgame.duration,
                    boardgame.id
                ))
                conn.execute(
                    "DELETE FROM boardgame_categories WHERE boardgame_id = ?;",
                    (boardgame.id,)
                )
                conn.executemany("""
                    INSERT INTO boardgame_categories (boardgame_id, category_id)
                    VALUES (?, ?);
                """, [(boardgame.id, i) for i in set(boardgame.category_ids)])

            if users_games is not None:
                updated = conn.execute("""
                    UPDATE users_boardgames
                    SET user_games = ?
                    WHERE user_id = ? AND boardgame_id = ?;
                """, (users_games, user_id, boardgame.id)).rowcount
                if updated == 0:
                    conn.execute("""
                        INSERT INTO users_boardgames
                            (user_id, boardgame_id, user_games)
                        VALUES (?, ?, ?);
                    """, (user_id, boardgame.id, users_games))
    except sqlite3.Error as e:
        raise DatabaseError from e


def delete_boardgame(boardgame: Boardgame, user_id: int) -> None:
    conn = SqlConnection(os.getenv("DATABASE_NAME"))
    with conn.transaction() as conn:
        conn.execute("""
            DELETE FROM users_boardgames
            WHERE boardgame_id = ? AND user_id = ? AND reserved_user_games = 0;
        """, (boardgame.id, user_id))

        owners = conn.execute(
            "SELECT COUNT(*) FROM users_boardgames WHERE boardgame_id = ?;",
            (boardgame.id,)
        ).fetchone()[0]
        if owners > 0:
            return

        for table in (
            "photos", "ratings", "reservation", "boardgame_categories"
        ):
            conn.execute(
                f"DELETE FROM {table} WHERE boardgame_id = ?;",
                (boardgame.id,)
            )
        conn.execute(
            "DELETE FROM boardgames WHERE id = ?;", (boardgame.id,)
        )


def get_boardgame_by_name(boardgame_name: str) -> Boardgame | None:
    conn = SqlConnection(os.getenv("DATABASE_NAME"))
    result = conn.read(
        SELECT_BOARDGAME
        + " WHERE b.name = ?;", (boardgame_name,)
    )
    return row_to_boardgame(result[0]) if result else None


def get_boardgame_by_id(boardgame_id: int) -> Boardgame | None:
    conn = SqlConnection(os.getenv("DATABASE_NAME"))
    result = conn.read(
        SELECT_BOARDGAME
        + " WHERE b.id = ?;", (boardgame_id,)
    )
    return row_to_boardgame(result[0]) if result else None


def get_number_of_boardgames() -> int:
    conn = SqlConnection(os.getenv("DATABASE_NAME"))
    n = conn.read("""
        SELECT COUNT(*)
            FROM boardgames b
            WHERE EXISTS
                    (SELECT 1
                    FROM users_boardgames
                    WHERE boardgame_id = b.id
                        AND user_games + reserved_user_games > 0)""")
    return n[0][0]


def get_boardgame_page(page_num: int) -> list[Boardgame] | None:
    conn = SqlConnection(os.getenv("DATABASE_NAME"))
    result = conn.read(
        SELECT_BOARDGAME + """
        WHERE EXISTS
            (SELECT 1
            FROM users_boardgames
            WHERE boardgame_id = b.id
                AND user_games + reserved_user_games > 0)
        ORDER BY b.id
        LIMIT ?
        OFFSET ?;
    """, (get_page_size(), page_num * get_page_size()))
    return [row_to_boardgame(row) for row in result] or None


def get_user_boardgames(user_id: int, page_num: int) -> list[Boardgame] | None:
    conn = SqlConnection(os.getenv("DATABASE_NAME"))
    result = conn.read(
        SELECT_BOARDGAME + """
        WHERE b.id IN (
            SELECT boardgame_id FROM users_boardgames WHERE user_id = ?
        )
        ORDER BY b.id
        LIMIT ? OFFSET ?;
    """, (user_id, get_page_size(), page_num * get_page_size()))
    return [row_to_boardgame(row) for row in result] or None


def get_number_of_user_boardgames(user_id: int) -> int:
    conn = SqlConnection(os.getenv("DATABASE_NAME"))
    n = conn.read(
        "SELECT COUNT(*) FROM users_boardgames WHERE user_id = ?;",
        (user_id,)
    )
    return n[0][0]


def create_like_pattern(search_word: str) -> str:
    escaped = search_word.replace("\\", "\\\\")
    escaped = escaped.replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def search_boardgames(
    search_word: str,
    longer_duration: int,
    shorter_duration: int,
    category_id: int | None,
    more_players: int,
    less_players: int,
    page_num: int
) -> list[Boardgame] | None:
    conn = SqlConnection(os.getenv("DATABASE_NAME"))
    result = conn.read(
        SELECT_BOARDGAME + """
        WHERE b.name LIKE ? ESCAPE '\\'
            AND b.number_of_players BETWEEN ? AND ?
            AND b.duration BETWEEN ? AND ?
            AND (? IS NULL
                OR EXISTS
                    (SELECT 1
                    FROM boardgame_categories
                    WHERE boardgame_id = b.id
                        AND category_id = ?))
            AND EXISTS
                (SELECT 1
                FROM users_boardgames
                WHERE boardgame_id = b.id
                    AND user_games + reserved_user_games > 0)
        ORDER BY b.id
        LIMIT ? OFFSET ?;
    """, (
            create_like_pattern(search_word),
            more_players,
            less_players,
            longer_duration,
            shorter_duration,
            category_id,
            category_id,
            get_page_size(),
            page_num * get_page_size()
        )
    )
    return [row_to_boardgame(row) for row in result] or None


def count_search_boardgames(
    search_word: str,
    longer_duration: int,
    shorter_duration: int,
    category_id: int | None,
    more_players: int,
    less_players: int
) -> int:
    conn = SqlConnection(os.getenv("DATABASE_NAME"))
    n = conn.read("""
        SELECT COUNT(*)
        FROM boardgames b
            WHERE b.name LIKE ? ESCAPE '\\'
        AND b.number_of_players BETWEEN ? AND ?
        AND b.duration BETWEEN ? AND ?
        AND (? IS NULL
            OR EXISTS
                (SELECT 1
                FROM boardgame_categories
                WHERE boardgame_id = b.id
                    AND category_id = ?))
        AND EXISTS
            (SELECT 1
            FROM users_boardgames
            WHERE boardgame_id = b.id
                AND user_games + reserved_user_games > 0);
    """, (
        create_like_pattern(search_word),
        more_players,
        less_players,
        longer_duration,
        shorter_duration,
        category_id,
        category_id,
    ))
    return n[0][0]


def get_boardgame_categories() -> list[tuple[int, str]]:
    conn = SqlConnection(os.getenv("DATABASE_NAME"))
    result = conn.read("""
        SELECT id, category
        FROM categories
        ORDER BY IIF(id = 0, 1, 0), id;
    """)
    return result or [(0, "muu")]


def get_max_boardgame_category_id() -> int:
    conn = SqlConnection(os.getenv("DATABASE_NAME"))
    result = conn.read("SELECT MAX(id) FROM categories;")
    return result[0][0] or 0
