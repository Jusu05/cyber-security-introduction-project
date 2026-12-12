import os
from datetime import datetime
from datatypes import Boardgame
from db import SqlConnection


def format_time(time: datetime) -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


def insert_reservation(
    user_id: int,
    boardgame_id: int,
    start: datetime,
    end: datetime
) -> bool:
    conn = SqlConnection(os.getenv("DATABASE_NAME"))
    start_text, end_text = format_time(start), format_time(end)

    with conn.transaction() as conn:
        overlapping_count = conn.execute("""
            SELECT COUNT(*)
            FROM reservation
            WHERE boardgame_id = ?
                AND NOT (end_time <= ? OR start_time >= ?);
        """, (boardgame_id, start_text, end_text)).fetchone()[0]

        total_copies = conn.execute("""
            SELECT COALESCE(SUM(user_games + reserved_user_games), 0)
            FROM users_boardgames
            WHERE boardgame_id = ?;
        """, (boardgame_id,)).fetchone()[0]

        if overlapping_count >= total_copies:
            return False

        owner = conn.execute("""
            SELECT user_id
            FROM users_boardgames
            WHERE boardgame_id = ? AND user_games > 0
            ORDER BY user_id
            LIMIT 1;
        """, (boardgame_id,)).fetchone()
        if owner is None:
            return False

        conn.execute("""
            UPDATE users_boardgames
            SET user_games = user_games - 1,
                reserved_user_games = reserved_user_games + 1
            WHERE user_id = ? AND boardgame_id = ?;
        """, (owner[0], boardgame_id))
        conn.execute("""
            INSERT INTO reservation
                (start_time, end_time, reserver, game_owner, boardgame_id)
            VALUES (?, ?, ?, ?, ?);
        """, (start_text, end_text, user_id, owner[0], boardgame_id))
    return True


def has_user_reserved_boardgame(user_id: int, boardgame_id: int) -> bool:
    conn = SqlConnection(os.getenv("DATABASE_NAME"))
    now = datetime.now()
    reserved = conn.read("""
        SELECT 1
        FROM reservation
        WHERE reserver = ?
            AND boardgame_id = ?
            AND end_time > ?
        LIMIT 1;
    """, (user_id, boardgame_id, format_time(now)))
    return bool(reserved)


def can_be_reserved(boardgame_id: int, start: datetime, end: datetime) -> bool:
    conn = SqlConnection(os.getenv("DATABASE_NAME"))
    result = conn.read("""
        SELECT
            (
                SELECT COUNT(*)
                FROM reservation
                WHERE boardgame_id = ?
                    AND NOT (end_time <= ? OR start_time >= ?)
            ) < (
                SELECT COALESCE(SUM(user_games + reserved_user_games), 0)
                FROM users_boardgames
                WHERE boardgame_id = ?
            );
    """, (boardgame_id, format_time(start), format_time(end), boardgame_id))
    return bool(result[0][0])


def get_boardgame_names_with_user_has_active_reservation(
    user_id: int,
    page_num: int
) -> list[str] | None:
    conn = SqlConnection(os.getenv("DATABASE_NAME"))
    reservations = conn.read("""
        SELECT b.name
        FROM reservation r
        JOIN boardgames b ON b.id = r.boardgame_id
        WHERE r.end_time > ?
            AND r.reserver = ?
        ORDER BY r.id
        LIMIT ? OFFSET ?;
    """, (
        format_time(datetime.now()),
        user_id,
        int(os.getenv("PAGE_SIZE")),
        page_num * int(os.getenv("PAGE_SIZE"))
    ))
    return [row[0] for row in reservations] or None


def set_boardgame_returned(boardgame: Boardgame, user_id: int) -> None:
    conn = SqlConnection(os.getenv("DATABASE_NAME"))
    now = format_time(datetime.now())

    with conn.transaction() as conn:
        reservation = conn.execute("""
            SELECT id, game_owner
            FROM reservation
            WHERE boardgame_id = ? AND reserver = ? AND end_time > ?
            ORDER BY id DESC
            LIMIT 1;
        """, (boardgame.id, user_id, now)).fetchone()
        if reservation is None:
            return

        conn.execute("""
            UPDATE reservation
            SET end_time = ?, start_time = MIN(start_time, ?)
            WHERE id = ?;
        """, (now, now, reservation[0]))
        conn.execute("""
            UPDATE users_boardgames
            SET reserved_user_games = MAX(reserved_user_games - 1, 0),
                user_games = user_games + 1
            WHERE boardgame_id = ? AND user_id = ?;
        """, (boardgame.id, reservation[1]))


def get_number_of_user_reservations(user_id: int) -> int:
    conn = SqlConnection(os.getenv("DATABASE_NAME"))
    n = conn.read("""
        SELECT COUNT(*)
        FROM reservation
        WHERE reserver = ? AND end_time > ?;
    """, (user_id, format_time(datetime.now())))
    return n[0][0]
