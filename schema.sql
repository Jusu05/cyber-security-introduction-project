CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    password TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS avatars (
    user_id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    file_format TEXT NOT NULL,
    photo BLOB NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    category VARCHAR(200) UNIQUE NOT NULL
);

CREATE TABLE IF NOT EXISTS boardgames (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    description TEXT,
    number_of_players INTEGER,
    duration INTEGER
);

CREATE TABLE IF NOT EXISTS boardgame_categories (
    boardgame_id INTEGER NOT NULL,
    category_id INTEGER NOT NULL,
    PRIMARY KEY (boardgame_id, category_id),
    FOREIGN KEY (boardgame_id) REFERENCES boardgames(id),
    FOREIGN KEY (category_id) REFERENCES categories(id)
);

CREATE TABLE IF NOT EXISTS users_boardgames (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    boardgame_id INTEGER NOT NULL,
    user_games INTEGER NOT NULL DEFAULT 1 CHECK (user_games >= 0),
    reserved_user_games INTEGER NOT NULL DEFAULT 0
        CHECK (reserved_user_games >= 0),
    UNIQUE (user_id, boardgame_id),
    FOREIGN KEY (boardgame_id) REFERENCES boardgames(id),
    FOREIGN KEY (user_id) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS photos (
    boardgame_id INTEGER NOT NULL,
    id INTEGER NOT NULL,
    name TEXT NOT NULL,
    file_format TEXT NOT NULL,
    photo BLOB NOT NULL,
    PRIMARY KEY (boardgame_id, id),
    FOREIGN KEY (boardgame_id) REFERENCES boardgames(id)
);

CREATE TABLE IF NOT EXISTS ratings (
    boardgame_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    rating REAL NOT NULL CHECK (rating >= 0.5 AND rating <= 5),
    review TEXT,
    PRIMARY KEY (boardgame_id, user_id),
    FOREIGN KEY (boardgame_id) REFERENCES boardgames(id),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS reservations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    start_time TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    end_time TEXT NOT NULL,
    reserver INTEGER NOT NULL,
    game_owner INTEGER NOT NULL,
    boardgame_id INTEGER NOT NULL,
    CHECK (end_time >= start_time),
    FOREIGN KEY (boardgame_id) REFERENCES boardgames(id),
    FOREIGN KEY (reserver) REFERENCES users(id),
    FOREIGN KEY (game_owner) REFERENCES users(id)
);

CREATE INDEX IF NOT EXISTS idx_users_boardgames_boardgame
    ON users_boardgames(boardgame_id, user_games, reserved_user_games);
CREATE INDEX IF NOT EXISTS idx_ratings_boardgame
    ON ratings(boardgame_id, rating);
CREATE INDEX IF NOT EXISTS idx_ratings_user
    ON ratings(user_id);
CREATE INDEX IF NOT EXISTS idx_boardgame_categories_category
    ON boardgame_categories(category_id, boardgame_id);
CREATE INDEX IF NOT EXISTS idx_reservations_boardgame
    ON reservations(boardgame_id, start_time, end_time);
CREATE INDEX IF NOT EXISTS idx_reservations_reserver
    ON reservations(reserver, boardgame_id);
