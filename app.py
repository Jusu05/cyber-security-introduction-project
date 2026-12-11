import re
import os
import sys
from datetime import datetime, timedelta

from flask import Flask, Response, render_template, redirect, request, \
    session, url_for
from werkzeug.security import generate_password_hash, check_password_hash

import db_boardgames
import db_photos
import db_reservations
import db_reviews
import db_users
import db_users_boardgames
from security import CSRFProtect, LoginManager, login_user, login_required, \
    logout_user, current_user
from env_parser import load_dotenv
from datatypes import Boardgame, DatabaseError, Photo, Review, User

load_dotenv()

app = Flask(__name__)
app.config.from_mapping(
    SESSION_COOKIE_SAMESITE="Strict",
    SECRET_KEY=os.getenv("SECRET_KEY"),
    MAX_CONTENT_LENGTH=1024*1024,
)
csrf = CSRFProtect(app)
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


def page_from_target(target: str, fallback: int) -> int:
    try:
        return max(0, int(target.split(" ", 1)[1]) - 1)
    except (IndexError, ValueError):
        return fallback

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
                if len(search_word) < 100:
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

        if user and password and check_password_hash(user.password, password):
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
            password = generate_password_hash(password_1)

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

@app.route("/logout")
@login_required
def logout() -> Response:
    session.pop(str(current_user.id), None)
    logout_user()
    return redirect(url_for("index"))

@app.route("/user", methods=["GET", "POST"])
@login_required
def user_page() -> str:
    page_size = int(os.getenv("PAGE_SIZE"))

    boardgame_page_num = request.form.get("selected boardgames", 0, int)
    reservation_page_num = request.form.get("selected ratings", 0, int)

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
            case _:
                if target.startswith("boardgames"):
                    boardgame_page_num = page_from_target(target, 0)
                elif target.startswith("reservation"):
                    reservation_page_num = int(target.split(" ", 1)[1]) - 1


    boardgames = db_boardgames.get_user_boardgames(current_user.id, boardgame_page_num)
    review_stats = db_reviews.get_user_review_stats(current_user.id)

    if request.method == "POST":
        boardgame = db_boardgames.get_boardgame_by_name(request.form.get("return"))
        if boardgame:
            db_reservations.set_boardgame_returned(boardgame, current_user.id)

    total_reservations = db_reservations.get_number_of_user_reservations(
        current_user.id
    )
    reservation_page_info = make_page_info_tuple(
        reservation_page_num,
        total_reservations,
        page_size
    )
    reservations = db_reservations.get_boardgame_names_with_user_has_active_reservation(
        current_user.id,
        reservation_page_info[0]
    )

    total_boardgames = db_boardgames.get_number_of_user_boardgames(current_user.id)
    boardgames_page = make_page_info_tuple(
        boardgame_page_num,
        total_boardgames,
        page_size
    )

    return render_template(
        "user.html",
        user=current_user,
        boardgames=boardgames,
        review_stats=review_stats,
        reservations=reservations,
        reservation_page_info=reservation_page_info,
        boardgames_page=boardgames_page
    )

@app.route("/boardgame/<int:boardgame_id>", methods=["GET", "POST"])
def boardgame_page(boardgame_id: int) -> Response | str:
    boardgame = db_boardgames.get_boardgame_by_id(boardgame_id)
    photo = db_photos.get_photo_by_boardgame_id_and_photo_id(
        boardgame_id, request.form.get("photo_id", 0, int)
    )

    if not boardgame:
        return redirect(url_for("index"))

    review_page_num = request.form.get("selected review", 0, int)

    if request.method == "POST":
        target = request.form.get("target")
        match target:
            case "next page review":
                review_page_num += 1
            case "previous page review":
                review_page_num = max(0, review_page_num - 1)
            case _:
                if target.startswith("review "):
                    review_page_num = int(target.split(" ", 1)[1]) - 1
    
    reviews = db_reviews.get_reviews_by_boardgame_id(boardgame.id, review_page_num)
    total_reviews = db_reviews.get_number_of_boardgame_reviews(boardgame.id)

    page_size = int(os.getenv("PAGE_SIZE"))
    review_page_info = make_page_info_tuple(
        review_page_num,
        total_reviews,
        page_size
    )

    if request.method == "POST":
        match request.form.get("target"):
            case "confirm":
                return boardgame_page_update(boardgame.id, reviews, photo, review_page_info)
            case "review":
                return boardgame_page_review(
                    boardgame,
                    reviews,
                    photo,
                    review_page_info
                )
            case "edit":
                return boardgame_page_edit(
                    boardgame,
                    reviews,
                    photo,
                    review_page_info
                )
            case "delete":
                return boardgame_page_delete(
                    boardgame,
                    reviews,
                    photo,
                    review_page_info
                )
            case "confirm delete":
                return boardgame_page_delete_confirm(boardgame_id)
            case "next photo":
                can_update_form = request.form.get("number_of_players")
                if can_update_form:
                    boardgame.update(request.form)
                if photo.id + 1 < boardgame.number_of_photos:
                    photo = db_photos.get_photo_by_boardgame_id_and_photo_id(
                        boardgame.id,
                        photo.id + 1
                    )
            case "previous photo":
                can_update_form = request.form.get("number_of_players")
                if can_update_form:
                    boardgame.update(request.form)
                if photo.id - 1 >= 0:
                    photo = db_photos.get_photo_by_boardgame_id_and_photo_id(
                        boardgame.id,
                        photo.id - 1
                    )
            case "delete photo":
                return boardgame_page_delete_photo(
                    boardgame,
                    reviews,
                    review_page_info
                )
            case "photo":
                return boardgame_page_add_photo(
                    boardgame,
                    reviews,
                    review_page_info
                )
            case "minus":
                return boardgame_page_minus(
                    boardgame,
                    reviews,
                    photo,
                    review_page_info
                )
            case "plus":
                return boardgame_page_plus(
                    boardgame,
                    reviews,
                    photo,
                    review_page_info
                )
            case "reserve":
                return boardgame_page_reserve(
                    boardgame,
                    reviews,
                    photo,
                    review_page_info
                )
            case "return":
                if current_user.is_authenticated:
                    db_reservations.set_boardgame_returned(boardgame, current_user.id)

    if current_user.is_authenticated:
        users_boardgames = db_users_boardgames.get_user_boardgame_ids(current_user.id)
        users_has_boardgames = boardgame.id in users_boardgames
        today, next_day, next_month = get_dates()
        user_reserved_game = db_reservations.has_user_reserved_boardgame(
                                current_user.id,
                                boardgame.id
                            )
    else:
        user_reserved_game = users_has_boardgames = False
        today = next_day = next_month = None

    return render_template(
        "boardgame.html",
        boardgame=boardgame,
        reviews=reviews,
        users_has_boardgames=users_has_boardgames,
        photo=photo,
        today=today,
        next_day=next_day,
        next_month=next_month,
        user_reserved_game=user_reserved_game,
        review_page_info=review_page_info,
    )

@login_required
def boardgame_page_edit(
    boardgame: Boardgame,
    reviews: list[Review],
    photo: Photo,
    review_page_info: tuple
) -> str:
    boardgame_categories = db_boardgames.get_boardgame_categories()
    value = db_users_boardgames.get_users_game_count_by_boardgame_id(boardgame.id, current_user.id)
    user_boardgames, reserved_user_boardgames = value
    session[str(current_user.id)]["boardgame_id"] = boardgame.id
    return render_template(
        "boardgame.html",
        boardgame=boardgame,
        reviews=reviews,
        boardgame_categories=boardgame_categories,
        n=user_boardgames+reserved_user_boardgames,
        photo=photo,
        edit_photos=True,
        review_page_info=review_page_info
    )

@login_required
def boardgame_page_delete(
    boardgame: Boardgame,
    reviews: list[Review],
    photo: Photo,
    review_page_info: tuple
) -> str:
    count = db_users_boardgames.get_users_game_count_by_boardgame_id(boardgame.id, current_user.id)
    user_boardgames, reserved_user_boardgames = count
    return render_template(
        "boardgame.html",
        boardgame=boardgame,
        reviews=reviews,
        n=user_boardgames,
        delete=True,
        reserved_user_boardgames=reserved_user_boardgames,
        photo=photo,
        review_page_info=review_page_info
    )

@login_required
def boardgame_page_delete_confirm(boardgame_id: int) -> Response:
    boardgame = db_boardgames.get_boardgame_by_id(boardgame_id)
    values = db_users_boardgames.get_users_game_count_by_boardgame_id(boardgame.id, current_user.id)
    user_boardgames, reserved_user_boardgames = values

    if reserved_user_boardgames > 0:
        db_users_boardgames.set_negative_user_boardgames_to_zero(current_user.id)
        return redirect(url_for("boardgame_page", boardgame_id=boardgame.id))
    db_users_boardgames.delete_users_boardgames_by_boardgame_id(current_user.id, boardgame.id)
    if boardgame.free + boardgame.reserved - \
            user_boardgames - reserved_user_boardgames > 0:
        return redirect(url_for("boardgame_page", boardgame_id=boardgame.id))
    return redirect(url_for("index"))

@login_required
def boardgame_page_update(
    boardgame_id: int,
    reviews: list[Review],
    photo: Photo,
    review_page_info: tuple
) -> Response | str:
    boardgame, error_text = Boardgame.from_form(request.form)
    if not error_text:
        boardgame.id = session[str(current_user.id)].pop("boardgame_id")
        game_session = session[str(current_user.id)].setdefault(str(boardgame.id), {})
        if "users_games" in game_session:
            db_boardgames.update_boardgame(
                boardgame,
                current_user.id,
                game_session["users_games"]
            )
            del game_session["users_games"]
        else:
            db_boardgames.update_boardgame(boardgame, current_user.id)
        return redirect(url_for("boardgame_page", boardgame_id=boardgame.id))

    boardgame = db_boardgames.get_boardgame_by_id(boardgame_id)
    boardgame.update(request.form)
    photo = db_photos.get_photo_by_boardgame_id_and_photo_id(
        boardgame.id,
        request.form.get("photo_id", 0, int)
    )
    boardgame_categories = db_boardgames.get_boardgame_categories()
    value = db_users_boardgames.get_users_game_count_by_boardgame_id(boardgame.id)
    user_boardgames, reserved_user_boardgames = value
    return render_template(
        "boardgame.html",
        boardgame=boardgame,
        reviews=reviews,
        boardgame_categories=boardgame_categories,
        n=user_boardgames+reserved_user_boardgames,
        photo=photo,
        edit_photos=True,
        review_page_info=review_page_info,
        error_text_boardgame=error_text
    )

@login_required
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

    users_boardgames = db_users_boardgames.get_user_boardgame_ids(current_user.id)
    users_has_boardgames = boardgame.id in users_boardgames
    today, next_day, next_month = get_dates()
    user_reserved_game = db_reservations.has_user_reserved_boardgame(
                            current_user.id,
                            boardgame.id
                        )

    return render_template(
        "boardgame.html",
        boardgame=boardgame,
        reviews=reviews,
        users_has_boardgames=users_has_boardgames,
        photo=photo,
        today=today,
        next_day=next_day,
        next_month=next_month,
        user_reserved_game=user_reserved_game,
        review_page_info=review_page_info,
    )

@login_required
def boardgame_page_plus(
    boardgame: Boardgame,
    reviews: list[Review],
    photo: Photo,
    review_page_info: tuple
) -> str:
    boardgame_categories = db_boardgames.get_boardgame_categories()
    boardgame.update(request.form)
    user_games, _ = db_users_boardgames.get_users_game_count_by_boardgame_id(boardgame.id, current_user.id)
    game_session = session[str(current_user.id)].setdefault(str(boardgame.id), {})
    game_session["users_games"] = game_session.get("users_games", user_games) + 1
    return render_template(
        "boardgame.html",
        boardgame=boardgame,
        reviews=reviews,
        boardgame_categories=boardgame_categories,
        n=game_session["users_games"],
        photo=photo,
        edit_photos=True,
        review_page_info=review_page_info
    )

@login_required
def boardgame_page_minus(boardgame: Boardgame,
        reviews: list[Review], photo: Photo, review_page_info: tuple
    ) -> str:
    boardgame_categories = db_boardgames.get_boardgame_categories()
    user_games, reserved = db_users_boardgames.get_users_game_count_by_boardgame_id(
        boardgame.id
    )
    boardgame.update(request.form)
    game_session = session[str(current_user.id)].setdefault(str(boardgame.id), {})
    current = game_session.get("users_games", user_games)
    if current - 1 > reserved:
        game_session["users_games"] = current - 1
    else:
        game_session["users_games"] = current
    return render_template(
        "boardgame.html",
        boardgame=boardgame,
        reviews=reviews,
        boardgame_categories=boardgame_categories,
        n=game_session["users_games"],
        photo=photo,
        edit_photos=True,
        review_page_info=review_page_info
    )

@login_required
def boardgame_page_reserve(
        boardgame: Boardgame,
        reviews: list[Review],
        photo,
        review_page_info: tuple
    ) -> str:
    users_boardgames = db_users_boardgames.get_user_boardgame_ids(current_user.id)
    users_has_boardgames = boardgame.id in users_boardgames
    today, next_day, next_month = get_dates()

    booking_error_text = None
    start_str = request.form.get("booking-start")
    end_str =  request.form.get("booking-end")

    if start_str and end_str:
        try:
            start = datetime.fromisoformat(start_str)
            end = datetime.fromisoformat(end_str)
        except:
            booking_error_text = "Ei annettu päivämäärä"    
    else:
        booking_error_text = "Toinen kentissä on tyhjä"    

    if booking_error_text:
        return render_template(
            "boardgame.html",
            boardgame=boardgame,
            reviews=reviews,
            users_has_boardgames=users_has_boardgames,
            photo=photo,
            today=today,
            next_day=next_day,
            next_month=next_month,
            review_page_info=review_page_info,
            booking_error_text=booking_error_text 
        )

    if db_reservations.can_be_reserved(boardgame.id, start, end):
        db_reservations.insert_reservation(current_user.id, boardgame.id, start, end)
    else:
        return render_template(
            "boardgame.html",
            boardgame=boardgame,
            reviews=reviews,
            users_has_boardgames=users_has_boardgames,
            photo=photo,
            today=today,
            next_day=next_day,
            next_month=next_month,
            cannot_reserve=True,
            review_page_info=review_page_info
        )

    return render_template("boardgame.html",
        boardgame=boardgame,
        reviews=reviews,
        users_has_boardgames=users_has_boardgames,
        photo=photo,
        today=today,
        next_day=next_day,
        next_month=next_month,
        user_reserved_game=True,
        review_page_info=review_page_info
    )

def get_dates():
    today = datetime.today().isoformat()
    next_day = (datetime.today() + timedelta(days=1)).isoformat()
    next_month = (datetime.today() + timedelta(days=30)).isoformat()
    return today, next_day, next_month

@login_required
def boardgame_page_add_photo(
    boardgame: Boardgame,
    reviews: list[Review],
    review_page_info: tuple
) -> str:
    photo = request.files["photo"]
    photo_id = request.form.get("photo_id", 0, type=int)
    error_text = None

    if photo.mimetype not in {
        "image/png",
        "image/jpeg",
        "image/tiff",
        "image/webp"
    }:
        error_text = "Tiedosto tyyppiä ei tueta"

    photo_bytes = photo.stream.read()
    if not error_text and sys.getsizeof(photo_bytes, 0) > 100000:
        error_text = "Lisättävä kuva on liian suuri"

    boardgame = db_boardgames.get_boardgame_by_id(boardgame.id)

    if not error_text:
        if boardgame.number_of_photos:
            boardgame.number_of_photos += 1
        else:
            boardgame.number_of_photos = 1

        db_photos.add_boardgame_photo_by_boardgame_id(
            boardgame.id,
            photo.filename,
            photo_bytes,
            photo.mimetype
        )

        photo = db_photos.get_photo_by_boardgame_id_and_photo_id(
            boardgame.id,
            boardgame.number_of_photos - 1
        )
    else:
        photo = Photo(None, photo_id, None, None)

    boardgame_categories = db_boardgames.get_boardgame_categories()
    value = db_users_boardgames.get_users_game_count_by_boardgame_id(boardgame.id, current_user.id)
    user_boardgames, reserved_user_boardgames = value
    return render_template(
        "boardgame.html",
        boardgame=boardgame,
        reviews=reviews,
        boardgame_categories=boardgame_categories,
        n=user_boardgames+reserved_user_boardgames,
        photo=photo,
        edit_photos=True,
        review_page_info=review_page_info,
        error_text_photo=error_text
    )

@login_required
def boardgame_page_delete_photo(
    boardgame: Boardgame,
    reviews: list[Review],
    review_page_info: tuple
) -> str:
    photo_id = request.form.get("photo_id", 0, type=int)
    db_photos.delete_boardgame_photo_by_boardgame_id_and_photo_id(boardgame.id, photo_id)

    boardgame.number_of_photos -= 1
    if boardgame.number_of_photos < 1:
        boardgame.number_of_photos = 0

    show_photo_id = photo_id - 1
    if show_photo_id <= 0:
        photo = db_photos.get_photo_by_boardgame_id_and_photo_id(boardgame.id, 0)
    else:
        photo = db_photos.get_photo_by_boardgame_id_and_photo_id(boardgame.id, show_photo_id)

    boardgame_categories = db_boardgames.get_boardgame_categories()
    value = db_users_boardgames.get_users_game_count_by_boardgame_id(boardgame.id, current_user.id)
    user_boardgames, reserved_user_boardgames = value
    return render_template(
        "boardgame.html",
        boardgame=boardgame,
        reviews=reviews,
        boardgame_categories=boardgame_categories,
        n=user_boardgames+reserved_user_boardgames,
        photo=photo,
        edit_photos=True,
        review_page_info=review_page_info
    )

@app.route("/boardgame/<int:boardgame_id>/photo/<int:photo_id>", methods=["GET"])
def boardgame_photo(boardgame_id: int, photo_id: int) -> Response:
    photo = db_photos.get_photo_by_boardgame_id_and_photo_id(
        boardgame_id,
        photo_id
    )
    return Response(photo.bytes, mimetype=photo.file_type)

@app.route("/add_boardgame", methods=["GET", "POST"])
@login_required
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
                    page = int(target.split(" ", 1)[1]) - 1
                    target = "search"

        match target:
            case "edit":
                return add_boardgame_edit()
            case "create":
                return add_boardgame_create()
            case "confirm":
                return add_boardgame_confirm()
            case "plus":
                return add_boardgame_plus()
            case "minus":
                return add_boardgame_minus()
            case "photo":
                return add_boardgame_photo()
            case "search":
                search_word = request.form.get("search_word")
                if len(search_word) < 100:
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
            case "cancel":
                return add_boardgame_cancel()
            case "next photo":
                return add_boardgame_next_photo()
            case "previous photo":
                return add_boardgame_previous_photo()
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

@login_required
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

@login_required
def add_boardgame_create() -> Response | str:
    error_text = None
    boardgame_name = request.form.get("boardgame_name", "").strip()
    if not boardgame_name:
        error_text = "Virhe lautapeliä luodessa pelin nimi on tyhjä"
    elif len(boardgame_name) > 100:
        error_text = "Virhe lautapeliä luodessa pelin nimi liian pitkä"

    if not error_text:
        try:
            boardgame_id = db_boardgames.insert_boardgame(boardgame_name, current_user.id)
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

@login_required
def add_boardgame_confirm() -> Response | str:
    boardgame = get_form_boardgame()
    if not boardgame:
        return redirect(url_for("add_boardgame"))

    owns = user_owns(boardgame.id)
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

@login_required
def add_boardgame_cancel() -> Response:
    new_game_id = user_session().pop("new_game_added", None)
    if not new_game_id:
        boardgame = db_boardgames.get_boardgame_by_id(new_game_id)
        
        if boardgame:
            db_boardgames.delete_boardgame(boardgame, current_user.id)

        user_session().pop(str(new_game_id), None)

    return redirect(url_for("index"))

@login_required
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

@login_required
def add_boardgame_photo() -> Response | str:
    boardgame = get_form_boardgame()
    if not boardgame:
        return redirect(url_for("add_boardgame"))
    
    if not user_owns(boardgame.id):
        return render_edit_boardgame(
            boardgame, Photo(None, 0, None, None), edit_total(boardgame.id)[0]
        )
    
    return add_photo(boardgame)

@login_required
def add_boardgame_delete_photo() -> Response | str:
    boardgame = get_form_boardgame()
   
    if not boardgame  or not user_owns(boardgame.id):
        return redirect(url_for("add_boardgame"))
   
    return delete_photo(boardgame)

@login_required
def add_boardgame_step_photo(step: int) -> Response | str:
    boardgame = get_form_boardgame()

    if not boardgame:
        return redirect(url_for("add_boardgame"))

    boardgame.update(request.form)
    photo = step_photo(boardgame, request.form.get("photo_id", 0, type=int), step, True)

    return render_edit_boardgame(boardgame, photo, edit_total(boardgame.id)[0])

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000)