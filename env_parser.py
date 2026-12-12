import os
import re
from pathlib import Path


def find_dotenv_path() -> Path:
    cwd = Path().cwd()
    for item in cwd.iterdir():
        if item.is_file() and item.name == ".env":
            return item

    raise FileNotFoundError(".env tiedostoa ei löytynyt")


def load_dotenv() -> None:
    env_file = find_dotenv_path()
    with open(env_file, "r", encoding="utf-8") as file:
        lines: list[str] = file.readlines()

    correct_key = re.compile(r"[a-zA-Z_][a-zA-Z0-9_]*")
    seen = set()
    for i, line in enumerate(lines):
        if i in seen:
            continue

        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue

        key, value = (part.strip() for part in line.split("=", 1))
        if not correct_key.fullmatch(key):
            continue

        if value[:1] in ('"', "'") and value.count(value[0]) >= 2:
            parsed = parse_singleline_quotes(value[0], value[1:])
            if parsed is not None:
                os.environ[key] = parsed
                continue

        if value.startswith("`"):
            os.environ[key] = parse_multiline_quotes(value, i, lines, seen)
            continue

        os.environ[key] = value.split("#")[0].strip()


def parse_singleline_quotes(quote_char: str, line: str) -> str | None:
    value = ""
    skip_next = False
    for i, char in enumerate(line):
        if skip_next:
            skip_next = False
            continue
        if char == "\\" and line[i + 1:i + 2] == quote_char:
            value += quote_char
            skip_next = True
            continue
        if char == quote_char:
            return value
        value += char
    return None


def parse_multiline_quotes(
    value: str, i: int, lines: list[str], seen: set[int]
) -> str:
    result = value[1:] + "\n"
    for j in range(i + 1, len(lines)):
        seen.add(j)
        end = lines[j].find("`")
        if end == -1:
            result += lines[j]
            continue
        result += lines[j][:end]
        break
    return result
