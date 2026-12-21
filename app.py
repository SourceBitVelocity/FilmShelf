import os
import psycopg
from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "local-dev-key-change-before-deploy")


def db():
    return psycopg.connect(os.environ["DATABASE_URL"])


def init_db():
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id SERIAL PRIMARY KEY,
                username VARCHAR(80) UNIQUE NOT NULL,
                password TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS movies (
                id SERIAL PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                title VARCHAR(200) NOT NULL,
                year INTEGER NOT NULL,
                genre VARCHAR(80) NOT NULL,
                rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 10)
            )
        """)


@app.route("/")
def index():
    if "user_id" not in session:
        return redirect(url_for("login"))
    with db() as conn:
        movies = conn.execute(
            "SELECT id, title, year, genre, rating FROM movies WHERE user_id = %s ORDER BY id DESC",
            (session["user_id"],)
        ).fetchall()
    return render_template("index.html", movies=movies)


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form["username"].strip()
        password = request.form["password"]
        if not username or len(username) > 80 or len(password) < 6:
            flash("Введите имя и пароль от 6 символов.")
        else:
            with db() as conn:
                existing = conn.execute("SELECT id FROM users WHERE username = %s", (username,)).fetchone()
                if not existing:
                    conn.execute("INSERT INTO users (username, password) VALUES (%s, %s)",
                                 (username, generate_password_hash(password)))
            if existing:
                flash("Такое имя уже занято.")
            else:
                flash("Аккаунт создан. Войдите в систему.")
                return redirect(url_for("login"))
    return render_template("auth.html", register=True)


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        with db() as conn:
            user = conn.execute("SELECT id, password FROM users WHERE username = %s",
                                (request.form["username"].strip(),)).fetchone()
        if user and check_password_hash(user[1], request.form["password"]):
            session.clear()
            session["user_id"] = user[0]
            session["username"] = request.form["username"].strip()
            return redirect(url_for("index"))
        flash("Неверное имя или пароль.")
    return render_template("auth.html", register=False)


@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/movie/add", methods=["GET", "POST"])
@app.route("/movie/<int:movie_id>/edit", methods=["GET", "POST"])
def movie_form(movie_id=None):
    if "user_id" not in session:
        return redirect(url_for("login"))
    movie = None
    if movie_id is not None:
        with db() as conn:
            movie = conn.execute(
                "SELECT id, title, year, genre, rating FROM movies WHERE id = %s AND user_id = %s",
                (movie_id, session["user_id"])
            ).fetchone()
        if not movie:
            flash("Фильм не найден.")
            return redirect(url_for("index"))
    if request.method == "POST":
        title = request.form["title"].strip()
        genre = request.form["genre"].strip()
        try:
            year = int(request.form["year"])
            rating = int(request.form["rating"])
        except ValueError:
            flash("Год и оценка должны быть числами.")
            return render_template("movie.html", movie=movie)
        if not title or len(title) > 200 or not genre or len(genre) > 80 or not 1888 <= year <= 2100 or not 1 <= rating <= 10:
            flash("Проверьте введённые данные.")
            return render_template("movie.html", movie=movie)
        with db() as conn:
            if movie_id is None:
                conn.execute("INSERT INTO movies (user_id, title, year, genre, rating) VALUES (%s, %s, %s, %s, %s)",
                             (session["user_id"], title, year, genre, rating))
            else:
                conn.execute("UPDATE movies SET title = %s, year = %s, genre = %s, rating = %s WHERE id = %s AND user_id = %s",
                             (title, year, genre, rating, movie_id, session["user_id"]))
        return redirect(url_for("index"))
    return render_template("movie.html", movie=movie)


@app.post("/movie/<int:movie_id>/delete")
def delete_movie(movie_id):
    if "user_id" not in session:
        return redirect(url_for("login"))
    with db() as conn:
        conn.execute("DELETE FROM movies WHERE id = %s AND user_id = %s", (movie_id, session["user_id"]))
    return redirect(url_for("index"))


if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=5000)
