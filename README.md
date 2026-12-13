# Boardgame booking system

This is a project for Helsinki University Computer Science course TKT20019. 
The project is not an example project. The project uses Python, Flask, and SQLite3.

## Functionally
☑ User can create account and login \
☑ Users can view all board games added to the app \
☑ Users can search board game listings by keyword \

When user is logged in user can \
&emsp;&emsp;☑ create, edit, and delete board game \
&emsp;&emsp;☑ add images of board game to board game \
&emsp;&emsp;☑ add a avatar \
&emsp;&emsp;☑ review board game \
&emsp;&emsp;☑ reserve available board games and manage their reservations (confirmation, cancellation). \
&emsp;&emsp;☑ assign one or more classifications to a boardgame

## Running
### Setup
```bash
sqlite3 data.db < schema.sql
sqlite3 data.db < init.sql
cp .env.example .env
python3 -m venv .venv
.venv/bin/activate
# fix A03 Software Supply Chain Failures by using old Flask version
# pip install Flask
pip install Flask==3.0.0
```
### Launch
```bash
.venv/bin/activate
python3 app.py
```

## Performance

The application was tested with a database generated with `python seed 1000000`. Row counts:

| Table | Rows |
|---|---|
| avatars | 0 |
| boardgame_categories | 2000113 |
| boardgames | 1000000 |
| categories | 9 |
| photos | 2698607 |
| ratings | 1000000 |
| reservations | 1000000 |
| users | 1000000 |
| users_boardgames | 1000000 |

The large amount of data makes the performance difference clearly visible.

### Results

Page loading times with and without indexes:

| Page | Without indexes (s) | With indexes (s) | Speedup |
|---|---|---|---|
| Front page loading | 10.993 | 0.371 | ~30x |
| Front page search by name | 11.633 | 0.261 | ~45x |
| Front page search by category | 11.823 | 0.687 | ~17x |
| Boardgame page | 0.303 | 0.003 | ~90x |
| User page | 0.679 | 0.003 | ~240x |

All key pages of the application were tested. Without indexes, the front page and searches took about 11-12 seconds to load, because fetching boardgames from the database is implemented with a complex query with multiple joins. The boardgame page took 0.30 s and the user page 0.68 s.

After adding the indexes, every page loads in under a second, because the database can locate the required rows directly. The biggest gains were on pages that fetch rows by a foreign key the boardgame page became about 90 times faster and the user page about 240 times faster. The front page and searches also became 17-45 times faster, because indexes made joins faster.

### Added indexes
```SQL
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

```