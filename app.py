import re
import os
from datetime import date, datetime, timedelta

from flask import Flask, Response, render_template, redirect, request, \
    session, url_for
# A07 Authentication Failures vulnerable by no password hashing
# from werkzeug.security import generate_password_hash, check_password_hash

import db_boardgames
import db_photos
import db_reservations
import db_reviews
import db_users
import db_users_boardgames
from security import LoginManager, login_user, logout_user, current_user

# fix A05 Injection vulnerable by no csfr protection
# from security import CSRFProtect

# fix A01 Broken Access Control by no accses control
# from security import login_required

from env_parser import load_dotenv
from datatypes import Boardgame, DatabaseError, Photo, Review, User

load_dotenv()

app = Flask(__name__)
app.config.from_mapping(
    SESSION_COOKIE_SAMESITE="Strict",
    # fix A04 Cryptographic Failures by hardcoded unsecured secret key
    # SECRET_KEY=os.getenv("SECRET_KEY"), 
    SECRET_KEY="unsecure",
    MAX_CONTENT_LENGTH=1024 * 1024,
)
# fix A05 Injection vulnerable by no csfr protection
# csrf = CSRFProtect(app)
login_manager = LoginManager(app)
login_manager.login_view = "login"


@login_manager.user_loader
def load_user(user_id: int) -> User | None:
    return db_users.get_user_by_id(user_id)


@app.before_request
def create_user_session() -> None:
    if current_user.is_authenticated:
        session.setdefault(str(current_user.id), {})


@app.after_request
def save_user_session(response: Response) -> Response:
    session.modified = True
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.context_processor
def inject_flags() -> dict:
    flags = {}
    if current_user.is_authenticated:
        flags["username"] = current_user.username
    return flags


def user_session() -> dict:
    return session.setdefault(str(current_user.id), {})


def user_owns_boardgame(boardgame_id: int) -> bool:
    return db_users_boardgames.user_has_boardgame(
        current_user.id, boardgame_id)


def page_from_target(target: str, fallback: int) -> int:
    try:
        return max(0, int(target.split(" ", 1)[1]) - 1)
    except (IndexError, ValueError):
        return fallback


def read_photo_upload() -> tuple[str | None, bytes, str, str]:
    upload = request.files.get("photo")
    if upload is None or not upload.filename:
        return "Kuvaa ei ole valittu", b"", "", ""

    data = upload.stream.read(100_000 + 1)
    if len(data) > 100_000:
        return "Lisättävä kuva on liian suuri", b"", "", ""

    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        mimetype = "image/png"
    elif data.startswith(b"\xff\xd8\xff"):
        mimetype = "image/jpeg"
    elif data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        mimetype = "image/webp"
    else:
        return "Tiedostotyyppiä ei tueta", b"", "", ""
    return None, data, mimetype, upload.filename[:100]


@app.route("/", methods=["GET", "POST"])
def index() -> str:
    page = request.form.get("selected boardgames", 0, int)
    better_search = request.form.get("better search bool")
    better_search = convert_text_to_bool(better_search)
    error_text = None
    boardgames = None
    target = ""
    total = db_boardgames.get_number_of_boardgames()

    if request.method == "POST":
        target = request.form.get("target")
        match target:
            case "next page boardgames":
                page += 1
                target = request.form.get("mode")
            case "previous page boardgames":
                page = max(0, page - 1)
                target = request.form.get("mode")
            case "search" | "better search":
                page = 0
            case _:
                if target.startswith("boardgames"):
                    page = page_from_target(target, 0)
                    target = request.form.get("mode")

        match target:
            case "search":
                search_word = request.form.get("search_word")
                if len(search_word) <= 100:
                    total = db_boardgames.count_search_boardgames(
                        search_word, 0, 10 * 60, None, 0, 100
                    )
                    boardgames = db_boardgames.search_boardgames(
                        search_word,
                        0,
                        10 * 60,
                        None,
                        0,
                        100,
                        page
                    )
                else:
                    boardgames = None
            case "better search activate":
                boardgames = db_boardgames.get_boardgame_page(page)
                better_search = not better_search
            case "better search":
                try:
                    error_text = ""
                    value = index_validate_time_search()
                    duration_longer, duration_shorter, error_text_time = value
                    error_text += error_text_time

                    value = index_validate_player_search()
                    more_players, less_players, error_text_player = value
                    error_text += "\n" + error_text_player

                    category_id = index_validate_category_id()
                    error_text = error_text.strip()

                    search_word = request.form.get("search_word")

                    if len(error_text) == 0:
                        total = db_boardgames.count_search_boardgames(
                            search_word,
                            duration_longer,
                            duration_shorter,
                            category_id,
                            more_players,
                            less_players
                        )
                        boardgames = db_boardgames.search_boardgames(
                            search_word,
                            duration_longer,
                            duration_shorter,
                            category_id,
                            more_players,
                            less_players,
                            page
                        )
                        error_text = None
                    else:
                        boardgames = None

                except ValueError:
                    boardgames = None
            case _:
                boardgames = db_boardgames.get_boardgame_page(page)
    elif request.method == "GET":
        boardgames = db_boardgames.get_boardgame_page(page)
    page_size = int(os.getenv("PAGE_SIZE"))
    boardgame_page_info = make_page_info_tuple(page, total, page_size)

    boardgame_categories = db_boardgames.get_boardgame_categories()

    return render_template(
        "index.html",
        boardgames=boardgames,
        boardgame_page_info=boardgame_page_info,
        better_search=better_search,
        boardgame_categories=boardgame_categories,
        error_text=error_text,
        mode=target if target in ("search", "better search") else ""
    )


def convert_text_to_bool(text: str | None) -> bool:
    return text in {"true", "True", "1"}


def index_validate_time_search() -> tuple[int, int, str]:
    duration_longer = request.form.get("duration longer", 0, type=int)
    duration_shorter = request.form.get("duration shorter", 24 * 60, type=int)

    error_text = ""
    if duration_longer > duration_shorter:
        error_text = "Pisin aika on lyhyempi kuin lyhin aika"

    return duration_longer, duration_shorter, error_text


def index_validate_player_search() -> tuple[int, int, str]:
    more_players = request.form.get("more players", 0, type=int)
    less_players = request.form.get("less players", 100, type=int)
    more_players = max(more_players, 0)
    less_players = min(less_players, 100)

    error_text = ""
    if more_players > less_players:
        error_text = "Pelaajien pienin määrä on suurempi kuin suurin määrä"

    return more_players, less_players, error_text


def index_validate_category_id() -> int | None:
    category_id = request.form.get("category_id", None)

    if not category_id:
        return None

    if not re.fullmatch(r"-?[0-9]{1,9}", category_id):
        return None

    category_id = request.form.get("category_id", type=int)

    if category_id == -1:
        return None

    max_category_id = db_boardgames.get_max_boardgame_category_id()
    if category_id > max_category_id:
        return max_category_id

    if category_id < 0:
        return 0

    return category_id


def make_page_info_tuple(
    page: int,
    total: int,
    page_size: int
) -> tuple[int, int, int]:
    page_count = max(1, -(-total // page_size))
    page = max(0, min(page, page_count - 1))
    window_start = max(0, min(page - 5 // 2, page_count - 5))
    return (page, window_start, page_count)


@app.route("/login", methods=["GET", "POST"])
def login() -> Response | str:
    error_text = None

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password_1")

        user = db_users.get_user_by_username(username)

        # A07 Authentication Failures vulnerable by no password hashing
        # if user and password and check_password_hash(user.password, password):
        if user and password:
            login_user(user)
            return redirect(url_for("index"))

        error_text = ["Väärä salasana tai käyttäjätunnus"]

    return render_template(
        "login.html",
        login_screen=True,
        error_text=error_text
    )


@app.route("/create_user", methods=["GET", "POST"])
def create_user() -> Response | str:
    if request.method == "POST":
        error_text = ["Käyttäjää ei voi luoda:"]
        username = request.form.get("username", "").strip()
        password_1 = request.form.get("password_1")
        password_2 = request.form.get("password_2")

        if not username:
            error_text.append("käyttäjä nimeä ei ole")
        if username and len(username) > 100:
            error_text.append("käyttäjä nimi liian pitkä")
        if not password_1 or not password_1.strip():
            error_text.append("salasana ei voi olla tyhjä")
        elif len(password_1) < 12:
            error_text.append("salasana pitää olla vähintään 12 merkkiä pitkä")
        if not password_2 or password_1 != password_2:
            error_text.append("salasanat eivät ole samoja")

        if len(error_text) == 1:
            # A07 Authentication Failures vulnerable by no password hashing
            # password = generate_password_hash(password_1)
            password = password_1

            try:
                db_users.insert_user(username, password)
            except DatabaseError:
                error_text.append("valitse toinen käyttäjä nimi")

        if len(error_text) > 1:
            return render_template(
                "login.html",
                login_screen=False,
                error_text=error_text
            )

        return render_template(
            "redirect.html",
            page_title="Loit käyttäjän onnistuneesti",
            heading="Loit käyttäjän onnistuneesti",
            text=f"Loit käyttäjän {username} onnistuneesti",
            redirect_url=url_for("index")
        )

    return render_template("login.html", login_screen=False)


@app.route("/user/<username>/avatar", methods=["GET"])
def user_photo(username: str) -> Response:
    avatar = db_users.get_avatar_by_username(username)
    return Response(avatar.bytes, mimetype=avatar.file_type)


@app.route("/logout", methods=["POST"])
# fix A01 Broken Access Control by no accses control
# @login_required
def logout() -> Response:
    session.pop(str(current_user.id), None)
    logout_user()
    return redirect(url_for("index"))


@app.route("/user", methods=["GET", "POST"])
# fix A01 Broken Access Control by no accses control
# @login_required
def user_page() -> Response | str:
    page_size = int(os.getenv("PAGE_SIZE"))

    boardgame_page_num = request.form.get("selected boardgames", 0, int)
    reservation_page_num = request.form.get("selected reservation", 0, int)
    edit = False
    error_text_user = error_text_photo = None

    if request.method == "POST":
        target = request.form.get("target")
        match target:
            case "next page boardgames":
                boardgame_page_num += 1
            case "previous page boardgames":
                boardgame_page_num = max(0, boardgame_page_num - 1)
            case "next page reservation":
                reservation_page_num += 1
            case "previous page reservation":
                reservation_page_num = max(0, reservation_page_num - 1)
            case "edit":
                edit = True
            case "confirm":
                error_text_user = update_user_info()
                if not error_text_user:
                    return redirect(url_for("user_page"))
                edit = True
            case "photo":
                error_text_photo = add_avatar()
                edit = True
            case "delete photo":
                db_users.delete_avatar(current_user.id)
                edit = True
            case _:
                if target.startswith("boardgames"):
                    boardgame_page_num = page_from_target(target, 0)
                elif target.startswith("reservation"):
                    reservation_page_num = page_from_target(target, 0)

        boardgame = db_boardgames.get_boardgame_by_name(
            request.form.get("return")
        )
        if boardgame:
            db_reservations.set_boardgame_returned(boardgame, current_user.id)

    boardgames = db_boardgames.get_user_boardgames(
        current_user.id, boardgame_page_num
    )
    review_stats = db_reviews.get_user_review_stats(current_user.id)

    reservation_page_info = make_page_info_tuple(
        reservation_page_num,
        db_reservations.get_number_of_user_reservations(current_user.id),
        page_size
    )
    reservations =  \
        db_reservations.get_boardgame_names_with_user_has_active_reservation(
        current_user.id,
        reservation_page_info[0]
        )
    boardgames_page = make_page_info_tuple(
        boardgame_page_num,
        db_boardgames.get_number_of_user_boardgames(current_user.id),
        page_size
    )

    return render_template(
        "user.html",
        user=current_user,
        boardgames=boardgames,
        review_stats=review_stats,
        reservations=reservations,
        reservation_page_info=reservation_page_info,
        boardgames_page=boardgames_page,
        edit=edit,
        has_avatar=db_users.has_avatar(current_user.id),
        error_text_user=error_text_user,
        error_text_photo=error_text_photo
    )


def update_user_info() -> str | None:
    errors = []
    username = request.form.get("username", "").strip()
    new_password = request.form.get("new_password_1", "")
    repeated_password = request.form.get("new_password_2", "")
    password_hash = None

    if not username:
        errors.append("käyttäjänimi ei voi olla tyhjä")
    elif len(username) > 100:
        errors.append("käyttäjänimi on liian pitkä")

    if new_password or repeated_password:
        # A07 Authentication Failures vulnerable by no password hashing
        # if not check_password_hash(
        #     current_user.password, request.form.get("current_password", "")
        # ):
        if request.form.get("current_password", ""):
            errors.append("nykyinen salasana on väärin")
        if len(new_password) < 12 or not new_password.strip():
            errors.append(
                "uuden salasanan pitää olla vähintään 12 merkkiä pitkä"
            )
        elif new_password != repeated_password:
            errors.append("uudet salasanat eivät ole samoja")
        elif not errors:
            # A07 Authentication Failures vulnerable by no password hashing
            # password_hash = generate_password_hash(new_password)
            password_hash = new_password

    if not errors:
        try:
            db_users.update_user(current_user.id, username, password_hash)
        except DatabaseError:
            errors.append("valitse toinen käyttäjänimi")

    if errors:
        return "Virhe käyttäjätietojen päivittämisessä:" + "".join(
            f"\n{error}" for error in errors
        )
    return None


def add_avatar() -> str | None:
    error_text, photo_bytes, mimetype, filename = read_photo_upload()
    if not error_text:
        db_users.set_avatar(current_user.id, filename, photo_bytes, mimetype)
    return error_text


@app.route("/boardgame/<int:boardgame_id>", methods=["GET", "POST"])
def boardgame_page(boardgame_id: int) -> Response | str:
    boardgame = db_boardgames.get_boardgame_by_id(boardgame_id)
    if not boardgame:
        return redirect(url_for("index"))

    photo = db_photos.get_photo_by_boardgame_id_and_photo_id(
        boardgame_id, request.form.get("photo_id", 0, int)
    )
    target = request.form.get("target") if request.method == "POST" else ""

    review_page_num = request.form.get("selected review", 0, int)
    match target:
        case "next page review":
            review_page_num += 1
        case "previous page review":
            review_page_num = max(0, review_page_num - 1)
        case _:
            if target.startswith("review "):
                review_page_num = page_from_target(target, 0)

    reviews = db_reviews.get_reviews_by_boardgame_id(
        boardgame.id, review_page_num
    )
    review_page_info = make_page_info_tuple(
        review_page_num,
        db_reviews.get_number_of_boardgame_reviews(boardgame.id),
        int(os.getenv("PAGE_SIZE"))
    )
    args = (boardgame, reviews, photo, review_page_info)

    match target:
        case "confirm":
            return boardgame_page_update(
                boardgame.id, reviews, photo, review_page_info
            )
        case "review":
            return boardgame_page_review(*args)
        case "edit":
            return boardgame_page_edit(*args)
        case "delete":
            return boardgame_page_delete(*args)
        case "confirm delete":
            return boardgame_page_delete_confirm(boardgame_id)
        case "next photo" | "previous photo":
            edit_mode = bool(request.form.get("number_of_players"))
            step = 1 if target == "next photo" else -1
            boardgame.update(request.form)
            photo = step_photo(boardgame, photo.id, step, edit_mode)
            if edit_mode and current_user.is_authenticated:
                return render_edit_boardgame(
                    boardgame, photo, edit_total(boardgame.id)[0],
                    reviews, review_page_info
                )
        case "delete photo":
            return boardgame_page_delete_photo(
                boardgame, reviews, review_page_info
            )
        case "photo":
            return boardgame_page_add_photo(
                boardgame, reviews, review_page_info
            )
        case "minus" | "plus":
            return boardgame_page_change_copies(
                target, boardgame, reviews, photo, review_page_info
            )
        case "reserve":
            return boardgame_page_reserve(*args)
        case "return":
            if current_user.is_authenticated:
                db_reservations.set_boardgame_returned(
                    boardgame, current_user.id
                )

    return render_view(boardgame, reviews, photo, review_page_info)


def render_view(
    boardgame: Boardgame,
    reviews: list[Review] | None,
    photo: Photo,
    review_page_info: tuple,
    **extra
) -> str:
    context = {
        "users_has_boardgames": False,
        "user_reserved_game": False,
        "today": None,
        "next_day": None,
        "next_month": None,
    }
    if current_user.is_authenticated:
        today, next_day, next_month = get_dates()
        context.update(
            users_has_boardgames=user_owns_boardgame(boardgame.id),
            user_reserved_game=db_reservations.has_user_reserved_boardgame(
                current_user.id, boardgame.id
            ),
            today=today,
            next_day=next_day,
            next_month=next_month,
        )
    context.update(extra)
    return render_template(
        "boardgame.html",
        boardgame=boardgame,
        reviews=reviews,
        photo=photo,
        review_page_info=review_page_info,
        **context
    )


def render_edit_boardgame(
    boardgame: Boardgame,
    photo: Photo,
    total_copies: int,
    reviews: list[Review] | None = None,
    review_page_info: tuple | None = None,
    **extra
) -> str:
    return render_template(
        "boardgame.html",
        boardgame=boardgame,
        reviews=reviews,
        boardgame_categories=db_boardgames.get_boardgame_categories(),
        n=total_copies,
        photo=photo,
        edit_photos=user_owns_boardgame(boardgame.id),
        review_page_info=review_page_info,
        **extra
    )


def edit_total(boardgame_id: int) -> tuple[int, int]:
    free, reserved = db_users_boardgames.get_users_game_count_by_boardgame_id(
        boardgame_id, current_user.id
    )

    game_session = user_session().get(str(boardgame_id), {})

    return game_session.get("users_games", free + reserved), reserved


def step_photo(
    boardgame: Boardgame, photo_id: int, step: int, edit_mode: bool
) -> Photo:
    count = boardgame.number_of_photos or 0
    last = count if edit_mode else count - 1
    new_id = max(0, min(photo_id + step, last))
    if new_id >= count:
        return Photo(None, count, None, None)
    return db_photos.get_photo_by_boardgame_id_and_photo_id(
        boardgame.id, new_id
    )


def read_boardgame_form(boardgame: Boardgame) -> tuple[Boardgame, str | None]:
    form = request.form.copy()
    form["boardgame_name"] = boardgame.name
    return Boardgame.from_form(
        form, db_boardgames.get_max_boardgame_category_id()
    )


# fix A01 Broken Access Control by no accses control
# @login_required
def boardgame_page_edit(
    boardgame: Boardgame,
    reviews: list[Review],
    photo: Photo,
    review_page_info: tuple
) -> Response | str:
    if not user_owns_boardgame(boardgame.id):
        return redirect(url_for("boardgame_page", boardgame_id=boardgame.id))

    user_session().pop(str(boardgame.id), None)

    return render_edit_boardgame(
        boardgame, photo, edit_total(boardgame.id)[0],
        reviews, review_page_info
    )


# fix A01 Broken Access Control by no accses control
# @login_required
def boardgame_page_delete(
    boardgame: Boardgame,
    reviews: list[Review],
    photo: Photo,
    review_page_info: tuple
) -> Response | str:
    if not user_owns_boardgame(boardgame.id):
        return redirect(url_for("boardgame_page", boardgame_id=boardgame.id))
    free, reserved = db_users_boardgames.get_users_game_count_by_boardgame_id(
        boardgame.id, current_user.id
    )
    return render_template(
        "boardgame.html",
        boardgame=boardgame,
        reviews=reviews,
        n=free,
        delete=True,
        reserved_user_boardgames=reserved,
        photo=photo,
        review_page_info=review_page_info
    )


# fix A01 Broken Access Control by no accses control
# @login_required
def boardgame_page_delete_confirm(boardgame_id: int) -> Response:
    boardgame = db_boardgames.get_boardgame_by_id(boardgame_id)
    if not user_owns_boardgame(boardgame_id):
        return redirect(url_for("boardgame_page", boardgame_id=boardgame_id))

    _, reserved = db_users_boardgames.get_users_game_count_by_boardgame_id(
        boardgame_id, current_user.id
    )
    if reserved > 0:
        return redirect(url_for("boardgame_page", boardgame_id=boardgame_id))

    db_boardgames.delete_boardgame(boardgame, current_user.id)
    if db_boardgames.get_boardgame_by_id(boardgame_id):
        return redirect(url_for("boardgame_page", boardgame_id=boardgame_id))
    return redirect(url_for("index"))


# fix A01 Broken Access Control by no accses control
# @login_required
def boardgame_page_update(
    boardgame_id: int,
    reviews: list[Review],
    photo: Photo,
    review_page_info: tuple
) -> Response | str:
    boardgame = db_boardgames.get_boardgame_by_id(boardgame_id)
    if not user_owns_boardgame(boardgame_id):
        return redirect(url_for("boardgame_page", boardgame_id=boardgame_id))

    edited, error_text = read_boardgame_form(boardgame)
    total, reserved = edit_total(boardgame_id)
    if not error_text:
        edited.id = boardgame_id
        users_games = None

        if str(boardgame_id) in user_session():
            users_games = max(0, total - reserved)
            del user_session()[str(boardgame_id)]

        db_boardgames.update_boardgame(edited, current_user.id, users_games)
        return redirect(url_for("boardgame_page", boardgame_id=boardgame_id))

    boardgame.update(request.form)
    return render_edit_boardgame(
        boardgame, photo, total, reviews, review_page_info,
        error_text_boardgame=error_text
    )


# fix A01 Broken Access Control by no accses control
# @login_required
def boardgame_page_review(
    boardgame: Boardgame,
    reviews: list[Review],
    photo: Photo,
    review_page_info: tuple
) -> Response | str:
    review, error_text = Review.from_form(request.form, current_user)
    if not error_text:
        db_reviews.upsert_review(boardgame.id, review)
        return redirect(url_for("boardgame_page", boardgame_id=boardgame.id))

    return render_view(
        boardgame, reviews, photo, review_page_info,
        error_text_review=error_text
    )


# fix A01 Broken Access Control by no accses control
# @login_required
def boardgame_page_change_copies(
    target: str,
    boardgame: Boardgame,
    reviews: list[Review],
    photo: Photo,
    review_page_info: tuple
) -> Response | str:
    if not user_owns_boardgame(boardgame.id):
        return redirect(url_for("boardgame_page", boardgame_id=boardgame.id))
    boardgame.update(request.form)
    total = change_total_copies(boardgame.id, 1 if target == "plus" else -1)
    return render_edit_boardgame(
        boardgame, photo, total, reviews, review_page_info)


def change_total_copies(boardgame_id: int, change: int) -> int:
    total, reserved = edit_total(boardgame_id)
    total = max(total + change, reserved, 1)

    user_session().setdefault(str(boardgame_id), {})["users_games"] = total

    return total


# fix A01 Broken Access Control by no accses control
# @login_required
def boardgame_page_reserve(
    boardgame: Boardgame,
    reviews: list[Review],
    photo: Photo,
    review_page_info: tuple
) -> Response | str:
    booking_error_text = None
    cannot_reserve = False
    today = date.today()

    try:
        start = datetime.combine(
            date.fromisoformat(request.form.get("booking-start", "")),
            datetime.min.time()
        )
        end = datetime.combine(
            date.fromisoformat(request.form.get("booking-end", "")),
            datetime.min.time()
        )
    except ValueError:
        booking_error_text = "Anna alkamis- ja päättymispäivä"
    else:
        if start.date() < today:
            booking_error_text = "Alkamispäivä ei voi olla menneisyydessä"
        elif end <= start:
            booking_error_text \
                = "Päättymispäivän pitää olla alkamispäivän jälkeen"
        elif end.date() > today + timedelta(days=30):
            booking_error_text = "Varaus voi päättyä enintään 30 päivän päähän"
        elif db_reservations.has_user_reserved_boardgame(
            current_user.id, boardgame.id
        ):
            booking_error_text = "Olet jo varannut tämän pelin"
        elif not (
            db_reservations.can_be_reserved(boardgame.id, start, end)
            and db_reservations.insert_reservation(
                current_user.id, boardgame.id, start, end
            )
        ):
            cannot_reserve = True
        else:
            return redirect(
                url_for("boardgame_page", boardgame_id=boardgame.id)
            )

    return render_view(
        boardgame, reviews, photo, review_page_info,
        booking_error_text=booking_error_text,
        cannot_reserve=cannot_reserve
    )


def get_dates() -> tuple[str, str, str]:
    today = date.today()
    return (
        today.isoformat(),
        (today + timedelta(days=1)).isoformat(),
        (today + timedelta(days=30)).isoformat()
    )


# fix A01 Broken Access Control by no accses control
# @login_required
def boardgame_page_add_photo(
    boardgame: Boardgame,
    reviews: list[Review],
    review_page_info: tuple
) -> Response | str:
    if not user_owns_boardgame(boardgame.id):
        return redirect(url_for("boardgame_page", boardgame_id=boardgame.id))
    return add_photo(boardgame, reviews, review_page_info)


# fix A01 Broken Access Control by no accses control
# @login_required
def boardgame_page_delete_photo(
    boardgame: Boardgame,
    reviews: list[Review],
    review_page_info: tuple
) -> Response | str:
    if not user_owns_boardgame(boardgame.id):
        return redirect(url_for("boardgame_page", boardgame_id=boardgame.id))
    return delete_photo(boardgame, reviews, review_page_info)


def add_photo(
    boardgame: Boardgame,
    reviews: list[Review] | None = None,
    review_page_info: tuple | None = None
) -> str:
    photo_id = request.form.get("photo_id", 0, type=int)
    error_text, photo_bytes, mimetype, filename = read_photo_upload()

    if error_text:
        photo = Photo(None, photo_id, None, None)
    else:
        db_photos.add_boardgame_photo_by_boardgame_id(
            boardgame.id, filename, photo_bytes, mimetype
        )
        boardgame = db_boardgames.get_boardgame_by_id(boardgame.id)
        photo = db_photos.get_photo_by_boardgame_id_and_photo_id(
            boardgame.id, boardgame.number_of_photos - 1
        )

    return render_edit_boardgame(
        boardgame, photo, edit_total(boardgame.id)[0],
        reviews, review_page_info, error_text_photo=error_text
    )


def delete_photo(
    boardgame: Boardgame,
    reviews: list[Review] | None = None,
    review_page_info: tuple | None = None
) -> str:
    photo_id = request.form.get("photo_id", 0, type=int)
    db_photos.delete_boardgame_photo_by_boardgame_id_and_photo_id(
        boardgame.id, photo_id
    )
    boardgame = db_boardgames.get_boardgame_by_id(boardgame.id)
    photo = db_photos.get_photo_by_boardgame_id_and_photo_id(
        boardgame.id, max(photo_id - 1, 0)
    )
    return render_edit_boardgame(
        boardgame, photo, edit_total(boardgame.id)[0],
        reviews, review_page_info
    )


@app.route(
    "/boardgame/<int:boardgame_id>/photo/<int:photo_id>", methods=["GET"]
)
def boardgame_photo(boardgame_id: int, photo_id: int) -> Response:
    photo = db_photos.get_photo_by_boardgame_id_and_photo_id(
        boardgame_id,
        photo_id
    )
    return Response(photo.bytes, mimetype=photo.file_type)


@app.route("/add_boardgame", methods=["GET", "POST"])
# fix A01 Broken Access Control by no accses control
# @login_required
def add_boardgame() -> Response | str:
    boardgames = None
    total = 0
    page = request.form.get("selected boardgames", 0, int)

    if request.method == "POST":
        target = request.form.get("target")
        match target:
            case "next page boardgames":
                page += 1
                target = "search"
            case "previous page boardgames":
                page = max(0, page - 1)
                target = "search"
            case "search":
                page = 0
            case _:
                if target.startswith("boardgames"):
                    page = page_from_target(target, 0)
                    target = "search"

        match target:
            case "edit":
                return add_boardgame_edit()
            case "create":
                return add_boardgame_create()
            case "confirm":
                return add_boardgame_confirm()
            case "plus" | "minus":
                return add_boardgame_change_copies(target)
            case "photo":
                return add_boardgame_photo()
            case "search":
                search_word = request.form.get("search_word")
                if len(search_word) <= 100:
                    total = db_boardgames.count_search_boardgames(
                        search_word, 0, 10 * 60, None, 0, 100
                    )
                    boardgames = db_boardgames.search_boardgames(
                        search_word, 0, 10 * 60, None, 0, 100, page
                    )
            case "cancel":
                return add_boardgame_cancel()
            case "next photo" | "previous photo":
                return add_boardgame_step_photo(
                    1 if target == "next photo" else -1
                )
            case "delete photo":
                return add_boardgame_delete_photo()

    search_word = request.form.get("search_word")
    page_size = int(os.getenv("PAGE_SIZE"))
    boardgame_page_info = make_page_info_tuple(page, total, page_size)

    return render_template(
        "add_boardgame.html",
        boardgames=boardgames,
        search_word=search_word,
        boardgame_page_info=boardgame_page_info
    )


def get_form_boardgame() -> Boardgame | None:
    boardgame_id = request.form.get("boardgame_id", type=int)
    if boardgame_id is None:
        return None
    return db_boardgames.get_boardgame_by_id(boardgame_id)


# fix A01 Broken Access Control by no accses control
# @login_required
def add_boardgame_edit(boardgame_id: int | None = None) -> Response | str:
    if not boardgame_id:
        boardgame = get_form_boardgame()
    else:
        boardgame = db_boardgames.get_boardgame_by_id(boardgame_id)

    if not boardgame:
        return redirect(url_for("add_boardgame"))

    user_session().pop(str(boardgame.id), None)
    photo = db_photos.get_photo_by_boardgame_id_and_photo_id(
        boardgame.id,
        request.form.get("photo_id", 0, type=int)
    )

    return render_edit_boardgame(boardgame, photo, edit_total(boardgame.id)[0])


# fix A01 Broken Access Control by no accses control
# @login_required
def add_boardgame_create() -> Response | str:
    error_text = None
    boardgame_name = request.form.get("boardgame_name", "").strip()
    if not boardgame_name:
        error_text = "Virhe lautapeliä luodessa pelin nimi on tyhjä"
    elif len(boardgame_name) > 100:
        error_text = "Virhe lautapeliä luodessa pelin nimi liian pitkä"

    if not error_text:
        try:
            boardgame_id = db_boardgames.insert_boardgame(
                boardgame_name, current_user.id)
        except DatabaseError:
            existing = db_boardgames.get_boardgame_by_name(boardgame_name)
            return add_boardgame_edit(existing.id)

        user_session()["new_game_added"] = boardgame_id
        boardgame = db_boardgames.get_boardgame_by_id(boardgame_id)
        return render_edit_boardgame(boardgame, Photo(None, 0, None, None), 0)

    search_word = request.form.get("search_word")
    page_size = int(os.getenv("PAGE_SIZE"))
    boardgames = None
    total = 0
    if search_word and len(search_word) <= 100:
        total = db_boardgames.count_search_boardgames(
            search_word, 0, 10 * 60, None, 0, 100
        )
        boardgames = db_boardgames.search_boardgames(
            search_word, 0, 10 * 60, None, 0, 100, 0
        )

    return render_template(
        "add_boardgame.html",
        boardgames=boardgames,
        search_word=search_word,
        boardgame_page_info=make_page_info_tuple(0, total, page_size),
        error_text=error_text
    )


# fix A01 Broken Access Control by no accses control
# @login_required
def add_boardgame_confirm() -> Response | str:
    boardgame = get_form_boardgame()
    if not boardgame:
        return redirect(url_for("add_boardgame"))

    owns = user_owns_boardgame(boardgame.id)
    edited, error_text = read_boardgame_form(boardgame)
    total, reserved = edit_total(boardgame.id)

    if not error_text:
        edited.id = boardgame.id
        db_boardgames.update_boardgame(
            edited,
            current_user.id,
            max(0, max(total, 1) - reserved),
            update_details=owns
        )

        user_session().pop(str(boardgame.id), None)

        if user_session().get("new_game_added") == boardgame.id:
            del user_session()["new_game_added"]

        return render_template(
            "redirect.html",
            page_title="Lisäsit lautapelin onnistuneesti",
            heading="Lisäsit lautapelin onnistuneesti",
            text=f"Lisäsit lautapelin {boardgame.name} onnistuneesti",
            redirect_url=url_for("index")
        )

    boardgame.update(request.form)
    return render_edit_boardgame(
        boardgame, Photo(None, 0, None, None), total,
        error_text_boardgame=error_text
    )


# fix A01 Broken Access Control by no accses control
# @login_required
def add_boardgame_cancel() -> Response:
    new_game_id = user_session().pop("new_game_added", None)
    if not new_game_id:
        boardgame = db_boardgames.get_boardgame_by_id(new_game_id)

        if boardgame:
            db_boardgames.delete_boardgame(boardgame, current_user.id)

        user_session().pop(str(new_game_id), None)

    return redirect(url_for("index"))


# fix A01 Broken Access Control by no accses control
# @login_required
def add_boardgame_change_copies(target: str) -> Response | str:
    boardgame = get_form_boardgame()
    if not boardgame:
        return redirect(url_for("add_boardgame"))

    boardgame.update(request.form)
    total = change_total_copies(boardgame.id, 1 if target == "plus" else -1)
    photo = step_photo(
        boardgame, request.form.get("photo_id", 0, type=int), 0, True
    )

    return render_edit_boardgame(boardgame, photo, total)


# fix A01 Broken Access Control by no accses control
# @login_required
def add_boardgame_photo() -> Response | str:
    boardgame = get_form_boardgame()
    if not boardgame:
        return redirect(url_for("add_boardgame"))

    if not user_owns_boardgame(boardgame.id):
        return render_edit_boardgame(
            boardgame, Photo(None, 0, None, None), edit_total(boardgame.id)[0]
        )

    return add_photo(boardgame)


# fix A01 Broken Access Control by no accses control
# @login_required
def add_boardgame_delete_photo() -> Response | str:
    boardgame = get_form_boardgame()

    if not boardgame or not user_owns_boardgame(boardgame.id):
        return redirect(url_for("add_boardgame"))

    return delete_photo(boardgame)


# fix A01 Broken Access Control by no accses control
# @login_required
def add_boardgame_step_photo(step: int) -> Response | str:
    boardgame = get_form_boardgame()

    if not boardgame:
        return redirect(url_for("add_boardgame"))

    boardgame.update(request.form)
    photo = step_photo(
        boardgame,
        request.form.get(
            "photo_id",
            0,
            type=int),
        step,
        True)

    return render_edit_boardgame(boardgame, photo, edit_total(boardgame.id)[0])


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000)
