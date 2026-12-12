import os
from db import SqlConnection


def get_users_game_count_by_boardgame_id(
    boardgame_id: int,
    user_id: int,
) -> tuple[int, int]:
    conn = SqlConnection(os.getenv("DATABASE_NAME"))
    result = conn.read("""
        SELECT user_games, reserved_user_games
        FROM users_boardgames
        WHERE boardgame_id = ? AND user_id = ?
    """, (boardgame_id, user_id))
    return result[0] if result else (1, 0)


def user_has_boardgame(user_id: int, boardgame_id: int) -> bool:
    conn = SqlConnection(os.getenv("DATABASE_NAME"))
    result = conn.read("""
        SELECT 1
        FROM users_boardgames
        WHERE user_id = ? AND boardgame_id = ?
        LIMIT 1
    """, (user_id, boardgame_id))
    return bool(result)
