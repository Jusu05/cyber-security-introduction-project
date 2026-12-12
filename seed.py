import os
import random
import sqlite3
import struct
import sys
import zlib
from datetime import datetime, timedelta
from string import ascii_letters, punctuation, digits, whitespace

from werkzeug.security import generate_password_hash
from env_parser import load_dotenv

LETTERS: str = ascii_letters + punctuation + digits + whitespace
PASSWORD_CHARS: str = ascii_letters + punctuation + digits
TIME_FORMAT: str = "%Y-%m-%d %H:%M:%S"

CATEGORIES: list[tuple[int, str]] = [
    (0, "Muu"),
    (1, "Lasten peli"),
    (2, "Korttipeli"),
    (3, "Pakohuonepeli"),
    (4, "Yhteistyöpeli"),
    (5, "Sotapeli"),
    (6, "Partypeli"),
    (7, "Tietopeli"),
    (8, "Perhepeli"),
]


def delete_all(conn: sqlite3.Connection) -> None:
    conn.execute("PRAGMA foreign_keys = ON")
    for table in (
        "reservation", "ratings", "photos", "avatars",
        "users_boardgames", "boardgame_categories", "boardgames", "users",
        "categories"
    ):
        conn.execute(f"DELETE FROM {table}")

    conn.execute("""
        DELETE FROM sqlite_sequence
        WHERE name IN (
            'users', 'boardgames', 'categories',
            'users_boardgames', 'reservation'
        )
    """)
    conn.commit()


def random_pairs(
    count: int,
    first_ids: list[int],
    second_ids: list[int]
) -> list[tuple[int, int]]:
    total = len(first_ids) * len(second_ids)
    if count > total:
        raise ValueError("Not enough unique pairs.")

    if count * 2 > total:
        return random.sample(
            [(a, b) for a in first_ids for b in second_ids], count
        )

    pairs: set[tuple[int, int]] = set()
    while len(pairs) < count:
        pairs.add((random.choice(first_ids), random.choice(second_ids)))
    return list(pairs)


def random_png_bytes(width: int, height: int) -> bytes:
    def make_chunk(chunk_type: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
        return (
            struct.pack(">I", len(data)) + chunk_type + data
            + struct.pack(">I", crc)
        )

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    rows = bytearray()
    for _ in range(height):
        rows.append(0)
        rows.extend(random.randbytes(width * 3))

    return (
        b"\x89PNG\r\n\x1a\n"
        + make_chunk(b"IHDR", ihdr)
        + make_chunk(b"IDAT", zlib.compress(bytes(rows), level=9))
        + make_chunk(b"IEND", b"")
    )


def seed_categories(conn: sqlite3.Connection) -> None:
    conn.executemany(
        "INSERT INTO categories (id, category) VALUES (?, ?)", CATEGORIES
    )


def seed_users(conn: sqlite3.Connection, count: int) -> list[int]:
    password_hash = generate_password_hash(
        "".join(random.choices(PASSWORD_CHARS, k=24))
    )
    conn.executemany(
        "INSERT INTO users (username, password) VALUES (?, ?)",
        [(f"user {i + 1}", password_hash) for i in range(count)],
    )
    return [row[0] for row in conn.execute("SELECT id FROM users")]


def seed_boardgames(
    conn: sqlite3.Connection,
    count: int,
    photo: bytes
) -> list[int]:
    conn.executemany("""
        INSERT INTO boardgames
            (name, description, number_of_players, duration)
        VALUES (?, ?, ?, ?)
    """, [
        (
            f"Boardgame {i + 1}",
            "".join(random.choices(LETTERS, k=100)),
            random.randint(2, 10),
            random.randint(30, 120),
        )
        for i in range(count)
    ])
    boardgame_ids: list[int] = [
        row[0] for row in conn.execute("SELECT id FROM boardgames")
    ]

    category_ids = [category_id for category_id, _ in CATEGORIES]
    conn.executemany("""
        INSERT INTO boardgame_categories (boardgame_id, category_id)
        VALUES (?, ?)
    """, [
        (boardgame_id, category_id)
        for boardgame_id in boardgame_ids
        for category_id in random.sample(category_ids, random.randint(1, 3))
    ])

    conn.executemany("""
        INSERT INTO photos (boardgame_id, id, name, file_format, photo)
        VALUES (?, ?, ?, ?, ?)
    """, [
        (
            boardgame_id,
            photo_id,
            f"boardgame_{boardgame_id}_{photo_id}.png",
            "image/png",
            photo,
        )
        for boardgame_id in boardgame_ids
        if random.random() < 0.9
        for photo_id in range(random.randint(1, 5))
    ])
    return boardgame_ids


def seed_user_boardgames(
    conn: sqlite3.Connection,
    count: int,
    user_ids: list[int],
    boardgame_ids: list[int]
) -> None:
    rows: list[tuple[int, int, int, int]] = []
    for user_id, boardgame_id in random_pairs(count, user_ids, boardgame_ids):
        user_games = random.randint(1, 5)
        rows.append(
            (user_id, boardgame_id, user_games, random.randint(0, user_games))
        )
    conn.executemany("""
        INSERT INTO users_boardgames
            (user_id, boardgame_id, user_games, reserved_user_games)
        VALUES (?, ?, ?, ?)
    """, rows)


def seed_ratings(
    conn: sqlite3.Connection,
    count: int,
    user_ids: list[int],
    boardgame_ids: list[int]
) -> None:
    rows: list[tuple[int, int, float, str | None]] = [
        (
            boardgame_id,
            user_id,
            random.randint(1, 10) / 2,
            "".join(random.choices(LETTERS, k=500))
            if random.random() < 0.7 else None,
        )
        for boardgame_id, user_id
        in random_pairs(count, boardgame_ids, user_ids)
    ]
    conn.executemany("""
        INSERT INTO ratings (boardgame_id, user_id, rating, review)
        VALUES (?, ?, ?, ?)
    """, rows)


def seed_reservations(
    conn: sqlite3.Connection,
    count: int,
    user_ids: list[int],
    boardgame_ids: list[int]
) -> None:
    rows: list[tuple[str, str, int, int, int]] = []
    for _ in range(count):
        start = datetime.now() + timedelta(days=random.randint(-30, 30))
        end = start + timedelta(days=random.randint(1, 14))
        rows.append((
            start.strftime(TIME_FORMAT),
            end.strftime(TIME_FORMAT),
            random.choice(user_ids),
            random.choice(user_ids),
            random.choice(boardgame_ids),
        ))
    conn.executemany("""
        INSERT INTO reservation
            (start_time, end_time, reserver, game_owner, boardgame_id)
        VALUES (?, ?, ?, ?, ?)
    """, rows)


def main() -> None:
    load_dotenv()

    database_name = os.getenv("DATABASE_NAME")
    if not database_name:
        raise RuntimeError("DATABASE_NAME is missing from the environment.")

    size = int(sys.argv[1]) if len(sys.argv) > 1 else 1000

    conn = sqlite3.connect(database_name)
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        delete_all(conn)

        seed_categories(conn)
        user_ids = seed_users(conn, size)
        boardgame_ids = seed_boardgames(conn, size, random_png_bytes(20, 20))
        seed_user_boardgames(conn, size, user_ids, boardgame_ids)
        seed_ratings(conn, size, user_ids, boardgame_ids)
        seed_reservations(conn, size, user_ids, boardgame_ids)

        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    main()
