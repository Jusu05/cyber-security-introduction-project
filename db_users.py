import os
import sqlite3
from datatypes import DatabaseError, Photo, User
from db import SqlConnection


def get_user_by_id(user_id: int) -> User | None:
    conn = SqlConnection(os.getenv("DATABASE_NAME"))
    user = conn.read(
        "SELECT username, password FROM users WHERE id = ? ",
        (user_id,)
    )

    if len(user) > 0:
        return User(user_id, user[0][0], user[0][1])
    return None


def get_user_by_username(username: str) -> User | None:
    conn = SqlConnection(os.getenv("DATABASE_NAME"))
    user = conn.read(
        "SELECT id, password FROM users WHERE username = ? ",
        (username,)
    )

    if len(user) > 0:
        return User(user[0][0], username, user[0][1])
    return None


def insert_user(username: str, password: str) -> None:
    conn = SqlConnection(os.getenv("DATABASE_NAME"))
    if len(username) > 100:
        raise ValueError("username is longer than 100 character")
    try:
        conn.write(
            "INSERT INTO users (username, password) VALUES (?,?) ",
            (username, password)
        )
    except sqlite3.IntegrityError as e:
        raise DatabaseError from e


def get_default_avatar(username: str) -> Photo:
    b = bytes.fromhex("""
        89 50 4e 47 0d 0a 1a 0a 00 00 00 0d 49 48 44 52 00 00 01 f4 00 00 01 f4
        08 06 00 00 00 cb d6 df 8a 00 00 00 01 73 52 47 42 01 d9 c9 2c 7f 00 00
        00 04 67 41 4d 41 00 00 b1 8f 0b fc 61 05 00 00 00 20 63 48 52 4d 00 00
        7a 26 00 00 80 84 00 00 fa 00 00 00 80 e8 00 00 75 30 00 00 ea 60 00 00
        3a 98 00 00 17 70 9c ba 51 3c 00 00 09 a2 49 44 41 54 78 da ed dc 51 6a
        03 c9 12 44 d1 96 56 5c 4b a9 1d cb 1f 6d 81 c1 02 5b 26 1b 57 45 9e b3
        80 f7 a1 e1 cd 25 b2 7a 7c 1c 00 00 00 00 00 00 00 00 00 00 00 00 00 00
        00 00 00 00 00 ac e5 e6 27 80 35 cd 39 1f 55 ff 5b 63 0c ff 5f 07 41 07
        56 8e b5 e8 03 82 0e 0d c3 2d f4 20 e8 40 78 bc 45 1e 04 1d 04 bc 31 81
        07 41 07 11 17 77 40 d0 41 c0 05 1e 10 74 10 71 71 07 41 07 21 47 d8 41
        d0 41 c4 11 77 10 74 10 72 61 07 04 1d 11 47 dc 41 d0 41 c8 11 76 10 74
        10 72 84 1d 04 1d 84 5c d8 01 41 47 c8 11 76 10 74 10 73 44 1d 04 1d 84
        1c 61 07 41 07 21 47 d8 41 d0 11 72 84 1d 04 1d c4 1c 51 07 41 07 21 47
        d8 41 d0 11 73 10 75 10 74 84 1c 61 17 76 04 1d c4 1c 51 07 41 07 31 47
        d4 41 d0 11 72 10 76 10 74 c4 1c 44 1d 41 07 31 47 d4 41 d0 41 c8 11 76
        10 74 c4 1c 44 1d 04 1d 31 07 51 47 d0 41 cc 11 75 10 74 10 73 44 1d 04
        1d 31 07 51 07 41 47 cc 41 d4 11 74 10 73 10 75 04 1d c4 1c 51 07 41 47
        cc 41 d4 41 d0 11 73 10 75 04 1d c4 1c 44 1d 41 47 cc 41 d4 41 d0 11 73
        10 75 10 74 c4 1c 44 1d 41 07 31 07 51 47 d0 11 73 10 75 51 47 d0 11 73
        10 75 10 74 c4 1c 44 1d 8e bb 9f 00 00 2c 74 ac 73 c0 4a 47 d0 11 73 10
        75 10 74 c4 1c 44 1d 8e e3 f0 86 0e 00 16 3a d6 39 60 a5 23 e8 88 39 88
        3a 08 3a 62 0e a2 0e 4f de d0 01 c0 42 c7 3a 07 ac 74 04 1d 31 07 51 87
        12 4e ee 00 60 a1 63 9d 03 56 3a 82 8e 98 83 a8 43 09 27 77 00 b0 d0 b1
        ce 01 2b 1d 0b 1d 00 b0 d0 b1 ce c1 4a 07 0b 1d 00 2c 74 ac 73 c0 4a 47
        d0 11 73 40 d4 29 e4 e4 0e 00 16 3a d6 39 60 a5 63 a1 03 00 16 3a d6 39
        58 e9 60 a1 03 80 85 8e 75 0e 58 e9 58 e8 00 80 85 8e 75 0e 56 3a 58 e8
        00 20 e8 00 c0 6a 9c 74 1a 70 6e 87 3d 39 bb 63 a1 03 80 85 8e 75 0e 58
        e9 58 e8 00 80 a0 03 00 ef 73 ca 09 e6 dc 0e 19 9c dd b1 d0 01 c0 42 c7
        3a 07 ac 74 2c 74 00 40 d0 01 80 df 73 c2 09 e4 dc 0e 99 9c dd b1 d0 01
        40 d0 01 00 41 07 00 2e e7 3d 26 8c f7 73 c8 e6 1d 1d 0b 1d 00 04 1d 00
        58 99 d3 4d 10 e7 76 e8 c1 d9 1d 0b 1d 00 04 1d 00 10 74 00 e0 32 de 61
        42 78 3f 87 5e bc a3 63 a1 03 80 a0 03 00 82 0e 00 08 3a 00 f0 9a 8f 2a
        02 f8 20 0e 7a f2 61 1c 16 3a 00 08 3a 00 20 e8 00 80 a0 03 00 82 0e 00
        91 7c 21 b9 39 5f b8 43 6f be 74 c7 42 07 00 41 07 00 04 1d 00 10 74 00
        40 d0 01 40 d0 01 00 41 07 00 04 1d 00 78 c5 1f 24 d8 98 3f 2a 03 1c 87
        3f 2e 83 85 0e 00 82 0e 00 08 3a 00 20 e8 00 80 a0 03 80 a0 03 00 82 0e
        00 08 3a 00 20 e8 00 20 e8 00 80 a0 03 00 82 0e 00 08 3a 00 08 3a 00 20
        e8 00 80 a0 03 00 82 0e 00 82 0e 00 ac ef e6 27 d8 db 9c f3 e1 57 80 be
        c6 18 fe 3d 8e 85 0e 00 82 0e 00 08 3a 00 20 e8 00 80 a0 03 80 a0 03 00
        82 0e 00 08 3a 00 f0 8d 3f 48 10 c0 1f 97 81 9e fc 51 19 2c 74 00 10 74
        00 40 d0 01 00 41 07 00 04 1d 00 22 f9 42 32 84 2f dd a1 17 5f b8 63 a1
        03 80 a0 03 00 82 0e 00 08 3a 00 f0 9a 8f 2a 82 f8 30 0e 7a f0 41 1c 16
        3a 00 08 3a 00 20 e8 00 c0 65 bc c3 84 f1 8e 0e d9 bc 9f 63 a1 03 80 a0
        03 00 2b 73 ba 09 e4 ec 0e 99 9c db b1 d0 01 40 d0 01 00 41 07 00 2e e7
        3d 26 94 77 74 c8 e2 fd 1c 0b 1d 00 04 1d 00 d8 81 13 4e 30 67 77 c8 e0
        dc 8e 85 0e 00 16 3a 56 3a 60 9d 63 a1 03 00 82 0e 00 fc 9e 53 4e 03 ce
        ee b0 27 e7 76 2c 74 00 b0 d0 b1 d2 01 eb 1c 0b 1d 00 10 74 00 e0 7d 4e
        3a 8d 38 bb c3 1e 9c db b1 d0 01 c0 42 c7 4a 07 ac 73 2c 74 00 c0 42 c7
        4a 07 eb dc 3a c7 42 07 00 0b 1d 2b 1d b0 ce b1 d0 01 00 0b 1d 2b 1d ac
        73 bf 02 82 8e a8 83 98 83 93 3b 00 58 e8 58 e9 80 75 8e 85 0e 00 58 e8
        58 e9 60 9d 83 85 0e 00 16 3a 56 3a 60 9d 23 e8 88 3a 88 39 54 72 72 07
        00 0b 1d 2b 1d b0 ce 11 74 44 1d c4 1c 4a 38 b9 03 80 85 8e 95 0e 58 e7
        08 3a a2 0e 62 0e 82 8e a8 83 98 c3 c9 1b 3a 00 58 e8 58 e9 80 75 8e a0
        23 ea 20 e6 20 e8 88 3a 88 39 9c bc a1 03 80 85 8e 95 0e 58 e7 08 3a a2
        0e 62 0e 82 8e a8 83 98 83 a0 23 ea 20 e6 08 3a 88 3a 62 2e e6 08 3a a2
        0e 62 0e 82 8e a8 83 98 83 a0 23 ea 20 e6 08 3a 88 3a 62 0e 82 8e a8 83
        98 83 a0 23 ea 20 e6 20 e8 88 3a 88 39 82 0e a2 8e 98 83 a0 23 ea 20 e6
        20 e8 88 3a 88 3b 08 3a a2 0e c2 8e a0 83 a8 83 b0 23 e8 20 e4 08 3b 08
        3a 42 0e c2 0e 82 8e 98 83 a8 23 e8 20 e4 20 ec 08 3a 42 0e c2 0e 82 8e
        90 83 b0 83 a0 23 e6 20 ea 08 3a 08 39 08 3b 82 8e 90 03 c2 8e a0 23 e6
        20 ea 20 e8 08 39 08 3b 82 0e 62 0e a2 8e a0 23 e4 80 b0 23 e8 88 39 88
        3a 08 3a 42 0e c2 8e a0 23 e6 80 a8 23 e8 08 39 20 ec 08 3a 62 0e 88 3a
        82 8e 98 83 a8 23 e8 08 39 20 ec 08 3a 62 0e 88 3a 82 8e 98 03 a2 8e a0
        23 e6 20 ea 08 3a 42 0e 08 3b 82 8e 98 03 a2 8e a0 23 e6 80 a8 23 e8 88
        39 20 ea 08 ba 98 03 a2 8e a0 23 e6 80 a8 23 e8 08 39 20 ec 08 3a 62 0e
        88 3a 82 2e e6 80 a8 23 e8 88 39 20 ea 08 3a 62 0e 88 3a 82 2e e6 00 a2
        8e a0 8b 39 80 a8 0b 3a 62 0e 88 3a 82 8e 98 03 a2 8e a0 8b 39 80 a8 23
        e8 62 0e 20 ea 82 8e 98 03 a2 8e a0 23 e6 80 a8 23 e8 62 0e 20 ea 08 ba
        98 03 88 7a b6 bb 9f 00 00 2c 74 ac 73 c0 4a 47 d0 11 73 40 d4 11 74 31
        07 10 75 04 5d cc 01 44 5d d0 11 73 40 d4 11 74 31 07 10 75 ea f8 cf d6
        00 c0 42 c7 3a 07 ac 74 04 5d cc 01 44 1d 41 17 73 00 51 47 d0 c5 1c 40
        d4 63 f8 28 0e 00 2c 74 ac 73 00 2b 5d d0 c5 1c 40 d4 11 74 31 07 10 75
        4e de d0 01 c0 42 c7 3a 07 b0 d2 05 5d cc 01 44 9d 12 4e ee 00 60 a1 63
        9d 03 58 e9 82 2e e6 00 a2 4e 09 27 77 00 b0 d0 b1 ce 01 ac 74 41 17 73
        00 51 a7 84 93 3b 00 58 e8 d6 b9 5f 01 c0 4a 17 74 31 07 10 75 4a 38 b9
        03 80 85 6e 9d 03 60 a5 5b e8 00 80 85 6e 9d 03 58 e9 08 ba 98 03 88 7a
        0c 27 77 00 b0 d0 ad 73 00 ac 74 0b 1d 00 b0 d0 ad 73 00 2b 1d 0b 1d 00
        2c 74 eb 1c 00 2b 5d d0 c5 1c 00 51 2f e4 e4 0e 00 16 ba 75 0e 80 95 6e
        a1 03 00 16 ba 75 0e 60 a5 63 a1 03 80 85 6e 9d 03 60 a5 5b e8 00 80 85
        6e 9d 03 58 e9 58 e8 00 20 e8 00 c0 6a 9c 33 3e 39 b7 03 ac c7 d9 dd 42
        07 00 0b dd 3a 07 c0 4a b7 d0 01 00 0b dd 3a 07 c0 4a b7 d0 01 c0 42 b7
        ce 01 b0 d2 2d 74 00 40 d0 01 80 bf 69 7b be 70 6e 07 d8 8f b3 bb 85 0e
        00 16 ba 75 0e 80 95 6e a1 03 00 82 0e 00 fc a4 dd d9 c2 b9 1d 60 7f ce
        ee 16 3a 00 08 3a 00 b0 a6 56 27 0b e7 76 80 1c ce ee 16 3a 00 08 3a 00
        b0 9e 36 e7 0a e7 76 80 3c ce ee 16 3a 00 08 3a 00 b0 96 16 a7 0a e7 76
        80 5c ce ee 16 3a 00 08 3a 00 b0 8e f8 33 85 73 3b 40 3e 67 77 0b 1d 00
        04 1d 00 10 74 00 a0 48 f4 9b 83 f7 73 80 3e ba bf a3 5b e8 00 20 e8 00
        80 a0 03 00 25 62 df 1b bc 9f 03 f4 d3 f9 1d dd 42 07 00 41 07 00 04 1d
        00 28 11 f9 d6 e0 fd 1c a0 af ae ef e8 16 3a 00 08 3a 00 20 e8 00 80 a0
        03 00 a7 b8 0f 07 7c 10 07 40 c7 0f e3 2c 74 00 10 74 00 40 d0 8b 39 b7
        03 20 e8 00 c0 b6 62 3e 1a b0 ce 01 f8 aa db 87 71 16 3a 00 08 3a 00 20
        e8 00 80 a0 03 00 82 0e 40 b0 6e 1f 4b df fd 43 03 00 41 07 00 04 1d 00
        10 74 00 40 d0 01 40 d0 01 00 41 07 00 04 1d 00 10 74 00 10 74 00 d8 42
        a7 3f 3c 26 e8 00 20 e8 00 80 a0 03 00 82 0e 00 08 3a 00 08 3a 00 20 e8
        00 80 a0 03 00 82 0e 00 82 0e 00 08 3a 00 20 e8 00 80 a0 03 80 a0 03 00
        82 0e 00 08 3a 00 20 e8 00 20 e8 00 80 a0 03 00 82 0e 00 08 3a 00 08 3a
        00 20 e8 00 80 a0 03 00 82 0e 00 82 0e 00 08 3a 00 20 e8 00 80 a0 03 80
        a0 03 00 82 0e 00 08 3a 00 20 e8 00 20 e8 00 80 a0 03 00 82 0e 00 08 3a
        00 08 3a 00 20 e8 00 80 a0 03 00 82 0e 00 82 0e 00 08 3a 00 20 e8 00 80
        a0 03 00 82 0e 00 82 0e 00 08 3a 00 20 e8 00 80 a0 03 80 a0 03 00 82 0e
        00 08 3a 00 20 e8 00 20 e8 00 80 a0 03 00 82 0e 00 08 3a 00 08 3a 00 20
        e8 00 80 a0 03 00 82 0e 00 82 0e 00 08 3a 00 20 e8 00 80 a0 03 80 a0 03
        00 82 0e 00 08 3a 00 20 e8 00 20 e8 00 80 a0 03 00 82 0e 00 08 3a 00 3c
        cd 39 1f 82 0e 00 08 3a 00 20 e8 00 80 a0 03 80 a0 03 00 82 0e 00 08 3a
        00 20 e8 00 20 e8 00 80 a0 03 00 82 0e 00 08 3a 00 08 3a 00 20 e8 ff 67
        8c 71 f3 8f 12 00 41 07 00 04 1d 00 10 74 00 40 d0 01 00 41 07 00 41 07
        00 04 1d 00 10 74 00 40 d0 01 40 d0 01 00 41 07 00 04 1d 00 10 74 00 10
        74 00 40 d0 01 80 72 1f 73 39 6d e7 9e ac c7 c8 00 00 00 00 49 45 4e 44
        ae 42 60 82""")
    return Photo(f"{username} avatar", None, "image/png", b)


def get_avatar_by_username(username: str) -> Photo:
    conn = SqlConnection(os.getenv("DATABASE_NAME"))
    result = conn.read("""
        SELECT a.name, a.file_format, a.photo
        FROM avatars a
        JOIN users u ON u.id = a.user_id
        WHERE u.username = ?
    """, (username,))
    if result:
        return Photo(result[0][0], None, result[0][1], result[0][2])
    return get_default_avatar(username)


def has_avatar(user_id: int) -> bool:
    conn = SqlConnection(os.getenv("DATABASE_NAME"))
    result = conn.read(
        "SELECT 1 FROM avatars WHERE user_id = ? ", (user_id,)
    )
    return bool(result)


def set_avatar(user_id: int, name: str, photo: bytes,
               file_format: str) -> None:
    conn = SqlConnection(os.getenv("DATABASE_NAME"))
    conn.write("""
        INSERT INTO avatars (user_id, name, file_format, photo)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(user_id) DO UPDATE SET
            name = excluded.name,
            file_format = excluded.file_format,
            photo = excluded.photo
    """, (user_id, name, file_format, photo))


def delete_avatar(user_id: int) -> None:
    conn = SqlConnection(os.getenv("DATABASE_NAME"))
    conn.write("DELETE FROM avatars WHERE user_id = ? ", (user_id,))


def update_user(user_id: int, username: str, password: str | None) -> None:
    if len(username) > 100:
        raise ValueError("username is longer than 100 character")
    conn = SqlConnection(os.getenv("DATABASE_NAME"))
    try:
        if password is None:
            conn.write(
                "UPDATE users SET username = ? WHERE id = ? ",
                (username, user_id)
            )
        else:
            conn.write(
                "UPDATE users SET username = ?, password = ? WHERE id = ? ",
                (username, password, user_id)
            )
    except sqlite3.IntegrityError as e:
        raise DatabaseError from e
