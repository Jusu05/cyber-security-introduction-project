from dataclasses import dataclass
from security import UserMixin


@dataclass
class User(UserMixin):
    id: int
    username: str
    password: str


class Photo:
    def __init__(
        self,
        name: str | None,
        id: int | None,
        file_type: str | None,
        bytes: bytes | None
    ) -> None:
        self.name = name
        self.id = id
        self.file_type = file_type
        self.bytes = bytes


def _parse_int(value) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _parse_category_ids(form) -> list[int]:
    raw_ids = form.getlist("category_id") if hasattr(
        form, "getlist") else [form.get("category_id")]
    parsed = (_parse_int(raw_id) for raw_id in raw_ids)
    return sorted({category_id for category_id in parsed
                   if category_id is not None})


class Boardgame:
    def __init__(
        self,
        name: str,
        number_of_players: int,
        duration: int,
        id: int | None = None,
        description: str | None = None,
        free_games: int | None = None,
        reserved_games: int | None = None,
        category: str | None = None,
        category_ids: list[int] | None = None,
        stars: int | None = None,
        half_star: bool | None = None,
        number_of_photos: int | None = None
    ) -> None:
        self.name = name
        self.description = description
        self.number_of_players = number_of_players
        self.duration = duration
        self.id = id
        self.free = free_games
        self.reserved = reserved_games
        self.category = category
        self.category_ids = category_ids or []
        self.stars = stars
        self.half_star = half_star
        self.number_of_photos = number_of_photos

    def update(self, form: dict) -> None:
        players = form.get("number_of_players", type=int)
        duration = form.get("duration", type=int)

        if players:
            self.number_of_players = players

        if duration:
            self.duration = duration

        if "number_of_players" in form:
            self.category_ids = _parse_category_ids(form)

        self.description = form.get(
            "description",
            self.description or "")[
            :1000]

    @staticmethod
    def from_form(
        form: dict,
        max_category_id: int
    ) -> tuple["Boardgame", str | None]:
        errors = []

        name = form.get("boardgame_name", "").strip()
        description = form.get("description", "").strip()
        players = form.get("number_of_players", type=int)
        duration = form.get("duration", type=int)
        category_ids = _parse_category_ids(form)

        if not name:
            errors.append("lautapelin nimi on tyhjä")

        if name and len(name) > 100:
            errors.append("lautapelin nimi pitää olla alle 100 merkkiä")

        if players is None or not 1 <= players <= 100:
            errors.append("pelaajamäärän pitää olla luku väliltä 1-100")

        if duration is None or not 1 <= duration <= 60 * 24:
            errors.append("pelin keston pitää olla 1-1440 minuuttia")

        if len(description) > 1000:
            errors.append("pelin kuvaus on pitää olla alle 1000 merkkiä")

        if not category_ids:
            errors.append("valitse vähintään yksi luokka")

        if category_ids and not all(
                0 <= i <= max_category_id for i in category_ids):
            errors.append("Virheelinen pelin luokka")

        error_text = None
        if errors:
            error_text = "Virhe lautapelin lisäämisessä:" + "\n".join(errors)

        return Boardgame(
            name,
            players or 0,
            duration or 0,
            description=description,
            category_ids=category_ids,
        ), error_text


class Review:
    def __init__(
        self,
        user: User,
        text: str | None,
        rating: float,
        stars: int | None = None,
        half_star: bool | None = None
    ):
        self.user = user
        self.text = text
        self.rating = rating
        self.stars = stars
        self.half_star = half_star

    @staticmethod
    def from_form(form: dict, user: User) -> tuple["Review", str | None]:
        errors = []
        text = form.get("text", "").strip()

        if len(text) > 500:
            errors.append("arvostelun teksti on liian pitkä")

        rating = 0.0

        try:
            rating = float(form["rating"])
        except (KeyError, ValueError):
            errors.append("arvosteluun ei ole lisätty tähtiä")

        if not 0.5 <= rating <= 5 or rating * 2 != int(rating * 2):
            errors.append("tähti arvostelu on virheellinen")

        error_text = None
        if errors:
            error_text = "Virhe arvostelua lisätessä:" + "\n".join(errors)

        return Review(user, text, rating), error_text

    def __add__(self, other) -> float:
        if isinstance(other, Review):
            return self.rating + other.rating
        if isinstance(other, (int, float)):
            return self.rating + other

        raise ValueError(f"Can't add Review and {type(other)}")

    __radd__ = __add__


class DatabaseError(Exception):
    pass
