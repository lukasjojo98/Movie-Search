from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import os
import sqlite3
from os import path

from dotenv import load_dotenv
from flask import Flask, flash, jsonify, redirect, render_template, request, session
from flask_session import Session
from werkzeug.security import check_password_hash, generate_password_hash

from api import (
    find_poster_by_imdb_id,
    find_poster_by_imdb_id_backdrop,
    get_actor_image,
    run_search,
)
from helpers import apology, login_required

app = Flask(__name__)

ROOT = path.dirname(path.realpath(__file__))
load_dotenv(path.join(ROOT, ".env"))
movie_db_filepath = os.environ.get("MOVIE_DB") or "movies.db"

app.config["TEMPLATES_AUTO_RELOAD"] = True
app.config["SESSION_PERMANENT"] = False
app.config["SESSION_TYPE"] = "filesystem"
app.config["SESSION_FILE_DIR"] = path.join(ROOT, "flask_session")
Session(app)


def get_db(db_name):
    conn = sqlite3.connect(path.join(ROOT, db_name))
    return conn


def fetch_posters_parallel(imdb_ids):
    if not imdb_ids:
        return []
    with ThreadPoolExecutor(max_workers=6) as executor:
        return list(executor.map(find_poster_by_imdb_id, imdb_ids))


@app.after_request
def after_request(response):
    """Ensure responses aren't cached"""
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    response.headers["Expires"] = 0
    response.headers["Pragma"] = "no-cache"
    return response


@app.route("/login", methods=["GET", "POST"])
def login():
    """Log user in"""
    session.clear()

    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        password = request.form.get("password") or ""

        if not username:
            return apology("Please provide a username.", 403)
        if not password:
            return apology("Please provide a password.", 403)

        with get_db("users.db") as conn:
            rows = conn.execute(
                "SELECT * FROM userInfo WHERE username = ?", [username]
            ).fetchall()

        if len(rows) != 1 or not check_password_hash(rows[0][2], password):
            return apology("Invalid username or password.", 403)

        session["user_id"] = rows[0][0]
        return redirect("/")

    return render_template("login.html")


@app.route("/logout", methods=["GET", "POST"])
def logout():
    session.pop("user_id", None)
    return redirect("/")


@app.route("/register", methods=["GET", "POST"])
def register():
    """Register user"""
    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        password = request.form.get("password") or ""
        confirmation = request.form.get("confirmation") or ""

        if not username:
            return apology("Username cannot be blank.", 400)
        if not password or not confirmation:
            return apology("Password fields cannot be empty.", 400)
        if password != confirmation:
            return apology("Passwords do not match.", 400)

        with get_db("users.db") as conn:
            existing = conn.execute(
                "SELECT username FROM userInfo WHERE username = ?", [username]
            ).fetchall()
            if existing:
                return apology("Username already taken.", 400)

            cur = conn.cursor()
            cur.execute(
                "INSERT INTO userInfo (username, hash, loggedfilms) VALUES (?, ?, 0)",
                [username, generate_password_hash(password)],
            )
            user_id = cur.lastrowid
            conn.commit()

        session["user_id"] = user_id
        return redirect("/")

    return render_template("register.html")


@app.route("/", methods=["GET", "POST"])
def index():
    username = ""
    user_id = session.get("user_id")
    if user_id:
        with get_db("users.db") as uconn:
            row = uconn.execute(
                "SELECT username FROM userInfo WHERE id = ?", [user_id]
            ).fetchone()
            if row:
                username = row[0]

    with get_db(movie_db_filepath) as mconn:
        movies = mconn.execute(
            """
            SELECT m.id, m.title, m.year, r.rating,
                   COALESCE(GROUP_CONCAT(DISTINCT p.name), '') AS director
            FROM ratings r
            JOIN movies m ON m.id = r.movie_id
            LEFT JOIN directors d ON d.movie_id = m.id
            LEFT JOIN people p ON p.id = d.person_id
            WHERE r.votes > 40000
            GROUP BY m.id
            ORDER BY r.rating DESC, r.votes DESC
            LIMIT 10
            """
        ).fetchall()

        decades_years = mconn.execute(
            """
            SELECT DISTINCT m.year
            FROM movies m
            JOIN ratings r ON r.movie_id = m.id
            WHERE r.votes > 50000 AND m.year IS NOT NULL
            ORDER BY m.year DESC
            LIMIT 45
            """
        ).fetchall()

    posters = fetch_posters_parallel([m[0] for m in movies])
    movies_with_posters = []
    for movie, poster_url in zip(movies, posters):
        movies_with_posters.append(
            {
                "id": movie[0],
                "title": movie[1],
                "year": movie[2],
                "rating": movie[3],
                "director": movie[4],
                "poster": poster_url,
            }
        )

    featured_backdrop = (
        find_poster_by_imdb_id_backdrop(movies[0][0]) if movies else None
    )
    years_list = [y[0] for y in decades_years]

    return render_template(
        "index.html",
        username=username,
        movies=movies_with_posters,
        featured_backdrop=featured_backdrop,
        years_list=years_list,
    )


@app.route("/movie/<movie_name>", methods=["GET", "POST"])
def movie(movie_name):
    user_id = session.get("user_id")
    rating_map = {1: "unchecked", 2: "unchecked", 3: "unchecked", 4: "unchecked", 5: "unchecked"}

    req_movie_id = request.form.get("movie_id") or request.args.get("movie_id")
    req_movie_name = request.form.get("moviename") or request.args.get("moviename")
    selected_rating = request.form.get("rating") or request.args.get("rating")

    with get_db(movie_db_filepath) as mconn:
        if req_movie_id:
            movie_rows = mconn.execute(
                """
                SELECT m.id, m.title, m.year, COALESCE(r.rating, 0), COALESCE(r.votes, 0)
                FROM movies m
                LEFT JOIN ratings r ON r.movie_id = m.id
                WHERE m.id = ?
                """,
                [req_movie_id],
            ).fetchall()
        else:
            lookup_title = (req_movie_name or movie_name.replace("-", " ")).strip()
            movie_rows = mconn.execute(
                """
                SELECT m.id, m.title, m.year, COALESCE(r.rating, 0), COALESCE(r.votes, 0)
                FROM movies m
                LEFT JOIN ratings r ON r.movie_id = m.id
                WHERE LOWER(m.title) = LOWER(?)
                   OR REPLACE(LOWER(m.title), ':', '') = LOWER(?)
                ORDER BY COALESCE(r.votes, 0) DESC
                LIMIT 1
                """,
                [lookup_title, lookup_title],
            ).fetchall()

        if not movie_rows:
            return apology("Film not found.", 404)

        movie_row = movie_rows[0]
        movie_id = movie_row[0]
        actual_title = movie_row[1]

        director_row = mconn.execute(
            """
            SELECT p.name
            FROM people p
            JOIN directors d ON d.person_id = p.id
            WHERE d.movie_id = ?
            LIMIT 1
            """,
            [movie_id],
        ).fetchone()
        director = director_row[0] if director_row else ""

    available_lists = []
    formatted_reviews = []
    in_watchlist = False
    is_watched = False
    current_rating_value = None

    with get_db("users.db") as uconn:
        reviews_rows = uconn.execute(
            """
            SELECT r.review_id, COALESCE(u.username, 'Member'), r.movie_id, r.date, r.text
            FROM reviews r
            LEFT JOIN userInfo u ON u.id = r.user_id
            WHERE r.movie_id = ?
            ORDER BY r.review_id DESC
            """,
            [movie_id],
        ).fetchall()
        formatted_reviews = [list(r) for r in reviews_rows]

        if user_id:
            available_lists = uconn.execute(
                "SELECT * FROM list WHERE user_id = ?", [user_id]
            ).fetchall()

            existing_rating = uconn.execute(
                "SELECT rating FROM ratings WHERE user_id = ? AND movie_id = ?",
                [user_id, movie_id],
            ).fetchone()

            if selected_rating and selected_rating.isdigit():
                rating_int = max(1, min(5, int(selected_rating)))
                if existing_rating is None:
                    uconn.execute(
                        "INSERT INTO ratings (user_id, movie_id, date, rating) VALUES (?, ?, ?, ?)",
                        [user_id, movie_id, datetime.now(), rating_int],
                    )
                else:
                    uconn.execute(
                        "UPDATE ratings SET date = ?, rating = ? WHERE user_id = ? AND movie_id = ?",
                        [datetime.now(), rating_int, user_id, movie_id],
                    )
                uconn.commit()
                current_rating_value = rating_int
                is_watched = True
            elif existing_rating is not None:
                is_watched = True
                if existing_rating[0] is not None:
                    current_rating_value = int(existing_rating[0])

            if current_rating_value and current_rating_value in rating_map:
                rating_map[current_rating_value] = "checked"

            wl = uconn.execute(
                "SELECT 1 FROM watchlist WHERE user_id = ? AND movie_id = ?",
                [user_id, movie_id],
            ).fetchone()
            in_watchlist = wl is not None

    image_url, actor_list, overview_text = run_search(actual_title)
    if image_url == "/static/poster-fallback.svg":
        image_url = find_poster_by_imdb_id(movie_id)
    backdrop_path = find_poster_by_imdb_id_backdrop(movie_id)

    return render_template(
        "movie.html",
        movie=movie_rows,
        rating=rating_map,
        current_rating=current_rating_value,
        reviews=formatted_reviews,
        lists=available_lists,
        director=director,
        actor_list=actor_list,
        image_url=image_url,
        overview_text=overview_text,
        backdrop_path=backdrop_path,
        in_watchlist=in_watchlist,
        is_watched=is_watched,
    )


@app.route("/watchlist", methods=["POST"])
@login_required
def toggle_watchlist():
    movie_id = request.form.get("movie_id") or (request.json or {}).get("movie_id")
    if not movie_id:
        return jsonify({"ok": False}), 400
    user_id = session["user_id"]
    with get_db("users.db") as uconn:
        exists = uconn.execute(
            "SELECT watchlist_id FROM watchlist WHERE user_id = ? AND movie_id = ?",
            [user_id, movie_id],
        ).fetchone()
        if exists:
            uconn.execute(
                "DELETE FROM watchlist WHERE user_id = ? AND movie_id = ?",
                [user_id, movie_id],
            )
            added = False
        else:
            uconn.execute(
                "INSERT INTO watchlist (user_id, movie_id) VALUES (?, ?)",
                [user_id, movie_id],
            )
            added = True
        uconn.commit()
    return jsonify({"ok": True, "in_watchlist": added})


@app.route("/watch", methods=["POST"])
@login_required
def toggle_watch():
    movie_id = request.form.get("movie_id") or (request.json or {}).get("movie_id")
    if not movie_id:
        return jsonify({"ok": False}), 400
    user_id = session["user_id"]
    with get_db("users.db") as uconn:
        exists = uconn.execute(
            "SELECT rating FROM ratings WHERE user_id = ? AND movie_id = ?",
            [user_id, movie_id],
        ).fetchone()
        if exists:
            uconn.execute(
                "DELETE FROM ratings WHERE user_id = ? AND movie_id = ?",
                [user_id, movie_id],
            )
            watched = False
        else:
            uconn.execute(
                "INSERT INTO ratings (user_id, movie_id, date, rating) VALUES (?, ?, ?, NULL)",
                [user_id, movie_id, datetime.now()],
            )
            watched = True
        uconn.commit()
    return jsonify({"ok": True, "watched": watched})


@app.route("/search", methods=["GET", "POST"])
def search():
    query = (request.args.get("moviename") or request.form.get("moviename") or "").strip()
    if not query:
        return render_template("searchresults.html", movies=[], searchquery="")

    with get_db(movie_db_filepath) as mconn:
        movies = mconn.execute(
            """
            SELECT m.id, m.title, m.year,
                   COALESCE(GROUP_CONCAT(DISTINCT p.name), '') AS director,
                   COALESCE(r.rating, 0)
            FROM movies m
            LEFT JOIN ratings r ON r.movie_id = m.id
            LEFT JOIN directors d ON d.movie_id = m.id
            LEFT JOIN people p ON p.id = d.person_id
            WHERE m.title LIKE ?
            GROUP BY m.id
            ORDER BY COALESCE(r.votes, 0) DESC, m.year DESC
            LIMIT 36
            """,
            [f"%{query}%"],
        ).fetchall()

    posters = fetch_posters_parallel([m[0] for m in movies])
    movies_with_image_urls = []
    for movie, poster_url in zip(movies, posters):
        item = list(movie)
        item.append(poster_url)
        movies_with_image_urls.append(item)

    return render_template(
        "searchresults.html",
        movies=movies_with_image_urls,
        searchquery=query,
    )


@app.route("/year", methods=["GET", "POST"])
def year():
    releaseyear = (
        request.form.get("releaseyear")
        if request.method == "POST"
        else request.args.get("releaseyear")
    )
    if not releaseyear or not str(releaseyear).strip().isdigit():
        return redirect("/")

    year_int = int(str(releaseyear).strip())
    with get_db(movie_db_filepath) as mconn:
        years = mconn.execute(
            """
            SELECT m.id, m.title, m.year,
                   COALESCE(GROUP_CONCAT(DISTINCT p.name), '') AS director,
                   COALESCE(r.rating, 0)
            FROM movies m
            LEFT JOIN ratings r ON r.movie_id = m.id
            LEFT JOIN directors d ON d.movie_id = m.id
            LEFT JOIN people p ON p.id = d.person_id
            WHERE m.year = ?
            GROUP BY m.id
            ORDER BY COALESCE(r.votes, 0) DESC, COALESCE(r.rating, 0) DESC
            LIMIT 40
            """,
            [year_int],
        ).fetchall()

    posters = fetch_posters_parallel([m[0] for m in years])
    movies_with_image_urls = []
    for movie, poster_url in zip(years, posters):
        item = list(movie)
        item.append(poster_url)
        movies_with_image_urls.append(item)

    return render_template("year.html", years=movies_with_image_urls, releaseyear=year_int)


@app.route("/films", methods=["GET", "POST"])
@login_required
def films():
    user_id = session["user_id"]
    with get_db("users.db") as uconn:
        rated_rows = uconn.execute(
            "SELECT movie_id, rating, date FROM ratings WHERE user_id = ? ORDER BY date DESC",
            [user_id],
        ).fetchall()
        watchlist_rows = uconn.execute(
            "SELECT movie_id FROM watchlist WHERE user_id = ? ORDER BY watchlist_id DESC",
            [user_id],
        ).fetchall()

    rated_ids = [r[0] for r in rated_rows]
    user_ratings_by_id = {r[0]: r[1] for r in rated_rows}
    watchlist_ids = [w[0] for w in watchlist_rows]

    def load_movies(ids):
        if not ids:
            return []
        placeholders = ",".join(["?"] * len(ids))
        with get_db(movie_db_filepath) as mconn:
            rows = mconn.execute(
                f"SELECT id, title, year FROM movies WHERE id IN ({placeholders})",
                ids,
            ).fetchall()
        by_id = {r[0]: r for r in rows}
        ordered = [by_id[mid] for mid in ids if mid in by_id]
        posters = fetch_posters_parallel([r[0] for r in ordered])
        result = []
        for row, poster in zip(ordered, posters):
            result.append(
                {
                    "id": row[0],
                    "title": row[1],
                    "year": row[2],
                    "poster": poster,
                    "user_rating": user_ratings_by_id.get(row[0]),
                }
            )
        return result

    movies_data = load_movies(rated_ids)
    watchlist_data = load_movies(watchlist_ids)

    return render_template(
        "films.html",
        movies=movies_data,
        watchlist=watchlist_data,
    )


@app.route("/reviews", methods=["GET", "POST"])
@login_required
def reviews():
    user_id = session["user_id"]
    if request.method == "POST":
        review_text = (request.form.get("reviewText") or "").strip()
        movie_id = request.form.get("movieID")
        if review_text and movie_id:
            with get_db("users.db") as uconn:
                uconn.execute(
                    "INSERT INTO reviews (user_id, movie_id, date, text) VALUES (?, ?, ?, ?)",
                    [user_id, movie_id, datetime.now(), review_text],
                )
                uconn.commit()
            flash("Review saved.")
        return redirect("/reviews")

    with get_db("users.db") as uconn:
        review_rows = uconn.execute(
            "SELECT review_id, user_id, movie_id, date, text FROM reviews WHERE user_id = ? ORDER BY review_id DESC",
            [user_id],
        ).fetchall()

    movie_ids = [r[2] for r in review_rows]
    movies_by_id = {}
    if movie_ids:
        placeholders = ",".join(["?"] * len(movie_ids))
        with get_db(movie_db_filepath) as mconn:
            for row in mconn.execute(
                f"SELECT id, title, year FROM movies WHERE id IN ({placeholders})",
                movie_ids,
            ).fetchall():
                movies_by_id[row[0]] = row

    posters = fetch_posters_parallel(movie_ids)
    tmp_movies = []
    for rev, poster in zip(review_rows, posters):
        m = movies_by_id.get(rev[2])
        if not m:
            continue
        item = list(rev)
        item.append(m[1])  # 5: title
        item.append(m[2])  # 6: year
        item.append(poster)  # 7: poster
        tmp_movies.append(item)

    return render_template("review.html", movies=tmp_movies)


@app.route("/list", methods=["GET", "POST"])
@login_required
def listRoute():
    user_id = session["user_id"]
    if request.method == "POST":
        movie_id = request.form.get("movieID")
        selected_list_ids = [
            val for key, val in request.form.items() if key.startswith("list") and val
        ]
        if movie_id and selected_list_ids:
            with get_db("users.db") as uconn:
                for lid in selected_list_ids:
                    already = uconn.execute(
                        "SELECT 1 FROM listEntries WHERE list_id = ? AND user_id = ? AND movie_id = ?",
                        [lid, user_id, movie_id],
                    ).fetchone()
                    if not already:
                        uconn.execute(
                            "INSERT INTO listEntries (list_id, user_id, movie_id) VALUES (?, ?, ?)",
                            [lid, user_id, movie_id],
                        )
                    count = uconn.execute(
                        "SELECT COUNT(*) FROM listEntries WHERE list_id = ?", [lid]
                    ).fetchone()[0]
                    uconn.execute(
                        "UPDATE list SET moviecount = ? WHERE id = ?", [count, lid]
                    )
                uconn.commit()
            flash("Added film to selected lists.")
        return redirect("/list")

    with get_db("users.db") as uconn:
        lists_rows = uconn.execute(
            "SELECT id, listname, description, user_id, moviecount FROM list WHERE user_id = ? ORDER BY id DESC",
            [user_id],
        ).fetchall()

        entries_by_list = {}
        all_movie_ids = []
        for lst in lists_rows:
            entries = uconn.execute(
                "SELECT list_id, user_id, movie_id FROM listEntries WHERE list_id = ? LIMIT 4",
                [lst[0]],
            ).fetchall()
            total_count = uconn.execute(
                "SELECT COUNT(*) FROM listEntries WHERE list_id = ?", [lst[0]]
            ).fetchone()[0]
            entries_by_list[lst[0]] = {"entries": entries, "count": total_count}
            all_movie_ids.extend([e[2] for e in entries])

    unique_ids = list(dict.fromkeys(all_movie_ids))
    titles_by_id = {}
    if unique_ids:
        placeholders = ",".join(["?"] * len(unique_ids))
        with get_db(movie_db_filepath) as mconn:
            for row in mconn.execute(
                f"SELECT id, title FROM movies WHERE id IN ({placeholders})",
                unique_ids,
            ).fetchall():
                titles_by_id[row[0]] = row[1]

    posters_list = fetch_posters_parallel(unique_ids)
    posters_by_id = dict(zip(unique_ids, posters_list))

    enriched_lists = []
    for lst in lists_rows:
        info = entries_by_list[lst[0]]
        preview_items = []
        for entry in info["entries"]:
            mid = entry[2]
            preview_items.append(
                {
                    "movie_id": mid,
                    "title": titles_by_id.get(mid, ""),
                    "poster": posters_by_id.get(mid, "/static/poster-fallback.svg"),
                }
            )
        enriched_lists.append(
            {
                "id": lst[0],
                "name": lst[1],
                "description": lst[2],
                "count": info["count"],
                "previews": preview_items,
            }
        )

    return render_template("list.html", lists=enriched_lists)


@app.route("/list/<int:list_id>", methods=["GET", "POST"])
@login_required
def showMoviesinList(list_id):
    user_id = session["user_id"]
    with get_db("users.db") as uconn:
        list_rows = uconn.execute(
            "SELECT * FROM list WHERE user_id = ? AND id = ?",
            [user_id, list_id],
        ).fetchall()
        if not list_rows:
            return apology("List not found.", 404)

        entries = uconn.execute(
            "SELECT list_id, user_id, movie_id FROM listEntries WHERE list_id = ?",
            [list_id],
        ).fetchall()

    movie_ids = [e[2] for e in entries]
    titles_by_id = {}
    years_by_id = {}
    if movie_ids:
        placeholders = ",".join(["?"] * len(movie_ids))
        with get_db(movie_db_filepath) as mconn:
            for row in mconn.execute(
                f"SELECT id, title, year FROM movies WHERE id IN ({placeholders})",
                movie_ids,
            ).fetchall():
                titles_by_id[row[0]] = row[1]
                years_by_id[row[0]] = row[2]

    posters = fetch_posters_parallel(movie_ids)
    final_movies = []
    for entry, poster in zip(entries, posters):
        mid = entry[2]
        final_movies.append(
            {
                "movie_id": mid,
                "title": titles_by_id.get(mid, "Untitled"),
                "year": years_by_id.get(mid, ""),
                "poster": poster,
            }
        )

    return render_template(
        "listOverview.html",
        list_info=list_rows[0],
        movies=final_movies,
    )


@app.route("/list/<int:list_id>/delete", methods=["POST"])
@login_required
def delete_list(list_id):
    user_id = session["user_id"]
    with get_db("users.db") as uconn:
        uconn.execute(
            "DELETE FROM listEntries WHERE list_id = ? AND user_id = ?",
            [list_id, user_id],
        )
        uconn.execute(
            "DELETE FROM list WHERE id = ? AND user_id = ?",
            [list_id, user_id],
        )
        uconn.commit()
    flash("List deleted.")
    return redirect("/list")


@app.route("/list/new", methods=["GET", "POST"])
@login_required
def newlist():
    if request.method == "POST":
        listname = (request.form.get("listname") or "").strip()
        listdescription = (request.form.get("description") or "").strip()
        if not listname:
            return apology("Please provide a list name.", 400)
        with get_db("users.db") as uconn:
            uconn.execute(
                "INSERT INTO list (listname, description, user_id, moviecount) VALUES (?, ?, ?, 0)",
                [listname, listdescription, session["user_id"]],
            )
            uconn.commit()
        flash(f'Created list "{listname}".')
        return redirect("/list")

    return render_template("newList.html")


@app.route("/actor/<actorname>", methods=["GET", "POST"])
def actor(actorname):
    raw_name = request.form.get("actorname") or actorname
    clean_name = str(raw_name).replace("-", " ").strip()

    with get_db(movie_db_filepath) as mconn:
        movies = mconn.execute(
            """
            SELECT m.id, m.title, m.year
            FROM movies m
            LEFT JOIN ratings r ON r.movie_id = m.id
            WHERE m.id IN (
                SELECT movie_id FROM stars WHERE person_id IN (
                    SELECT id FROM people WHERE LOWER(name) LIKE LOWER(?)
                )
            )
            ORDER BY COALESCE(r.votes, 0) DESC
            LIMIT 40
            """,
            [clean_name],
        ).fetchall()

    actor_image_url, bio_text = get_actor_image(clean_name)
    posters = fetch_posters_parallel([m[0] for m in movies])
    movies_with_image_urls = []
    for movie, poster_url in zip(movies, posters):
        item = list(movie)
        item.append(poster_url)
        movies_with_image_urls.append(item)

    return render_template(
        "actor.html",
        actorName=clean_name.title() if clean_name.islower() else clean_name,
        movies=movies_with_image_urls,
        actor_image_url=actor_image_url,
        bio_text=bio_text,
    )


@app.route("/director/<directorname>", methods=["GET", "POST"])
def director(directorname):
    raw_name = request.form.get("directorname") or directorname
    clean_name = str(raw_name).replace("-", " ").strip()

    with get_db(movie_db_filepath) as mconn:
        movies = mconn.execute(
            """
            SELECT m.id, m.title, m.year
            FROM movies m
            LEFT JOIN ratings r ON r.movie_id = m.id
            WHERE m.id IN (
                SELECT movie_id FROM directors WHERE person_id IN (
                    SELECT id FROM people WHERE LOWER(name) LIKE LOWER(?)
                )
            )
            ORDER BY COALESCE(r.votes, 0) DESC
            LIMIT 40
            """,
            [clean_name],
        ).fetchall()

    director_image_url, bio_text = get_actor_image(clean_name)
    posters = fetch_posters_parallel([m[0] for m in movies])
    movies_with_image_urls = []
    for movie, poster_url in zip(movies, posters):
        item = list(movie)
        item.append(poster_url)
        movies_with_image_urls.append(item)

    return render_template(
        "director.html",
        directorName=clean_name.title() if clean_name.islower() else clean_name,
        movies=movies_with_image_urls,
        director_image_url=director_image_url,
        bio_text=bio_text,
    )


if __name__ == "__main__":
    app.run("0.0.0.0", port=int(os.environ.get("PORT", 5000)))
