##

import os
import re
import sqlite3
import statistics
import time
from pathlib import Path

from env_parser import load_dotenv

REPEATS = 5


def read_index_statements() -> dict[str, str]:
    sql = Path("schema.sql").read_text(encoding="utf-8")
    statements = re.findall(
        r"CREATE INDEX IF NOT EXISTS (\w+)[^;]*;", sql, re.DOTALL
    )
    full = re.findall(r"CREATE INDEX IF NOT EXISTS \w+[^;]*;", sql, re.DOTALL)
    return dict(zip(statements, full))


def set_indexes(indexes: dict[str, str], enabled: bool) -> None:
    conn = sqlite3.connect(os.getenv("DATABASE_NAME"))
    for name, statement in indexes.items():
        conn.execute(statement if enabled else f"DROP INDEX IF EXISTS {name};")
    conn.commit()
    conn.execute("ANALYZE;")
    conn.close()


def median_ms(function) -> float:
    times = []
    for _ in range(REPEATS):
        start = time.perf_counter()
        function()
        times.append((time.perf_counter() - start) * 1000)
    return statistics.median(times)


def main() -> None:
    load_dotenv()
    import db_boardgames as boardgames
    import db_reservations as reservations
    import db_reviews as reviews
    from datetime import datetime, timedelta

    first_page = boardgames.get_boardgame_page(0)
    if not first_page:
        raise SystemExit("No boardgames found. Run seed.py first.")
    boardgame_id = first_page[0].id
    start = datetime.now() + timedelta(days=1)
    end = start + timedelta(days=3)

    cases = {
        "Front page (page + count)": lambda: (
            boardgames.get_boardgame_page(0),
            boardgames.get_number_of_boardgames(),
        ),
        "Search by name": lambda: (
            boardgames.search_boardgames(
                "Boardgame 1", 0, 1440, None, 0, 100, 0),
            boardgames.count_search_boardgames(
                "Boardgame 1", 0, 1440, None, 0, 100),
        ),
        "Search by category": lambda: (
            boardgames.search_boardgames("", 0, 1440, 2, 0, 100, 0),
            boardgames.count_search_boardgames("", 0, 1440, 2, 0, 100),
        ),
        "Boardgame page (game + reviews)": lambda: (
            boardgames.get_boardgame_by_id(boardgame_id),
            reviews.get_reviews_by_boardgame_id(boardgame_id, 0),
            reservations.can_be_reserved(boardgame_id, start, end),
        ),
        "User page": lambda: (
            boardgames.get_user_boardgames(1, 0),
            reviews.get_user_review_stats(1),
            reservations.get_boardgame_names_with_user_has_active_reservation(
                1, 0),
        ),
    }

    indexes = read_index_statements()
    results = {}
    for label, enabled in (("without", False), ("with", True)):
        set_indexes(indexes, enabled)
        results[label] = {
            name: median_ms(function) for name, function in cases.items()
        }

    print("| Page | Without indexes (ms) | With indexes (ms) |")
    print("|---|---|---|")
    for name in cases:
        print(
            f"| {name} | {results['without'][name]:.1f} "
            f"| {results['with'][name]:.1f} |"
        )


if __name__ == "__main__":
    main()
