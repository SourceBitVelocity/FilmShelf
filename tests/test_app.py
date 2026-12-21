import sqlite3
import sys
from pathlib import Path

import pytest
from werkzeug.security import check_password_hash

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import app as filmshelf


class SqliteCompatConnection:
    """Минимальный адаптер psycopg-подобного API для тестов без PostgreSQL."""

    def __init__(self):
        self._connection = sqlite3.connect(":memory:", check_same_thread=False)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        if exc_type is None:
            self._connection.commit()
        else:
            self._connection.rollback()
        return False

    def execute(self, query, params=()):
        sqlite_query = query.replace("SERIAL PRIMARY KEY", "INTEGER PRIMARY KEY AUTOINCREMENT")
        sqlite_query = sqlite_query.replace("%s", "?")
        return self._connection.execute(sqlite_query, params)


@pytest.fixture
def storage(monkeypatch):
    connection = SqliteCompatConnection()
    monkeypatch.setattr(filmshelf, "db", lambda: connection)
    filmshelf.init_db()
    yield connection


@pytest.fixture
def client(storage):
    filmshelf.app.config.update(TESTING=True, SECRET_KEY="test-secret-key")
    with filmshelf.app.test_client() as test_client:
        yield test_client


def register(client, username="alice", password="secret1"):
    return client.post(
        "/register",
        data={"username": username, "password": password},
    )


def login(client, username="alice", password="secret1"):
    return client.post(
        "/login",
        data={"username": username, "password": password},
    )


def add_movie(client, **overrides):
    data = {
        "title": "Интерстеллар",
        "year": "2014",
        "genre": "Фантастика",
        "rating": "10",
    }
    data.update(overrides)
    return client.post("/movie/add", data=data)


def fetchall(storage, query, params=()):
    return storage.execute(query, params).fetchall()


def test_anonymous_user_is_redirected_to_login(client):
    response = client.get("/")

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")


@pytest.mark.parametrize(
    ("username", "password"),
    [
        ("", "secret1"),
        ("a" * 81, "secret1"),
        ("alice", "12345"),
    ],
)
def test_registration_rejects_invalid_credentials(client, storage, username, password):
    response = register(client, username=username, password=password)

    assert response.status_code == 200
    assert "Введите имя и пароль от 6 символов." in response.get_data(as_text=True)
    assert fetchall(storage, "SELECT id FROM users") == []


def test_registration_stores_password_hash_and_redirects(client, storage):
    response = register(client, password="secret1")

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")
    user = storage.execute("SELECT username, password FROM users").fetchone()
    assert user[0] == "alice"
    assert user[1] != "secret1"
    assert check_password_hash(user[1], "secret1")


def test_registration_rejects_duplicate_username(client, storage):
    register(client, password="first-secret")

    response = register(client, password="second-secret")

    assert response.status_code == 200
    assert "Такое имя уже занято." in response.get_data(as_text=True)
    users = fetchall(storage, "SELECT username, password FROM users")
    assert len(users) == 1
    assert check_password_hash(users[0][1], "first-secret")


def test_login_rejects_wrong_or_unknown_credentials(client):
    register(client)

    wrong_password = login(client, password="wrong-password")
    unknown_user = login(client, username="nobody")

    assert wrong_password.status_code == 200
    assert "Неверное имя или пароль." in wrong_password.get_data(as_text=True)
    assert unknown_user.status_code == 200
    assert "Неверное имя или пароль." in unknown_user.get_data(as_text=True)
    with client.session_transaction() as session:
        assert "user_id" not in session


def test_login_and_logout_manage_session(client, storage):
    register(client)
    user_id = storage.execute("SELECT id FROM users WHERE username = 'alice'").fetchone()[0]

    response = login(client)

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/")
    with client.session_transaction() as session:
        assert session["user_id"] == user_id
        assert session["username"] == "alice"

    response = client.post("/logout")
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")
    with client.session_transaction() as session:
        assert "user_id" not in session
        assert "username" not in session


def test_add_movie_creates_record_for_current_user(client, storage):
    register(client)
    login(client)
    user_id = storage.execute("SELECT id FROM users WHERE username = 'alice'").fetchone()[0]

    response = add_movie(client, rating="9")

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/")
    rows = fetchall(
        storage,
        "SELECT user_id, title, year, genre, rating FROM movies",
    )
    assert rows == [(user_id, "Интерстеллар", 2014, "Фантастика", 9)]
    page = client.get("/").get_data(as_text=True)
    assert "Интерстеллар" in page
    assert "9/10" in page


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"year": "not-a-year"}, "Год и оценка должны быть числами."),
        ({"rating": "ten"}, "Год и оценка должны быть числами."),
        ({"year": "1887"}, "Проверьте введённые данные."),
        ({"year": "2101"}, "Проверьте введённые данные."),
        ({"rating": "0"}, "Проверьте введённые данные."),
        ({"rating": "11"}, "Проверьте введённые данные."),
        ({"title": ""}, "Проверьте введённые данные."),
        ({"title": "x" * 201}, "Проверьте введённые данные."),
        ({"genre": ""}, "Проверьте введённые данные."),
        ({"genre": "g" * 81}, "Проверьте введённые данные."),
    ],
)
def test_add_movie_rejects_invalid_input(client, storage, overrides, message):
    register(client)
    login(client)

    response = add_movie(client, **overrides)

    assert response.status_code == 200
    assert message in response.get_data(as_text=True)
    assert fetchall(storage, "SELECT id FROM movies") == []


def test_collection_is_isolated_by_user(client):
    register(client, username="alice")
    login(client, username="alice")
    add_movie(client, title="Фильм Алисы")
    client.post("/logout")

    register(client, username="bob")
    login(client, username="bob")
    add_movie(client, title="Фильм Боба")

    bob_page = client.get("/").get_data(as_text=True)
    assert "Фильм Боба" in bob_page
    assert "Фильм Алисы" not in bob_page

    client.post("/logout")
    login(client, username="alice")
    alice_page = client.get("/").get_data(as_text=True)
    assert "Фильм Алисы" in alice_page
    assert "Фильм Боба" not in alice_page


def test_edit_movie_updates_only_own_record(client, storage):
    register(client)
    login(client)
    add_movie(client)
    movie_id = storage.execute("SELECT id FROM movies").fetchone()[0]

    response = client.post(
        f"/movie/{movie_id}/edit",
        data={
            "title": "Начало",
            "year": "2010",
            "genre": "Триллер",
            "rating": "8",
        },
    )

    assert response.status_code == 302
    row = storage.execute(
        "SELECT title, year, genre, rating FROM movies WHERE id = %s",
        (movie_id,),
    ).fetchone()
    assert row == ("Начало", 2010, "Триллер", 8)


def test_edit_movie_hides_foreign_record(client, storage):
    register(client, username="alice")
    login(client, username="alice")
    add_movie(client, title="Исходное название")
    movie_id = storage.execute("SELECT id FROM movies").fetchone()[0]
    client.post("/logout")
    register(client, username="bob")
    login(client, username="bob")

    response = client.post(
        f"/movie/{movie_id}/edit",
        data={
            "title": "Чужое изменение",
            "year": "2000",
            "genre": "Драма",
            "rating": "5",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert "Фильм не найден." in response.get_data(as_text=True)
    title = storage.execute(
        "SELECT title FROM movies WHERE id = %s",
        (movie_id,),
    ).fetchone()[0]
    assert title == "Исходное название"


def test_delete_movie_is_scoped_to_owner(client, storage):
    register(client, username="alice")
    login(client, username="alice")
    add_movie(client)
    movie_id = storage.execute("SELECT id FROM movies").fetchone()[0]
    client.post("/logout")
    register(client, username="bob")
    login(client, username="bob")

    foreign_delete = client.post(f"/movie/{movie_id}/delete")
    assert foreign_delete.status_code == 302
    assert len(fetchall(storage, "SELECT id FROM movies")) == 1

    client.post("/logout")
    login(client, username="alice")
    own_delete = client.post(f"/movie/{movie_id}/delete")
    assert own_delete.status_code == 302
    assert own_delete.headers["Location"].endswith("/")
    assert fetchall(storage, "SELECT id FROM movies") == []


def test_movie_mutations_require_authentication(client, storage):
    register(client)
    login(client)
    add_movie(client)
    movie_id = storage.execute("SELECT id FROM movies").fetchone()[0]
    client.post("/logout")

    responses = [
        add_movie(client),
        client.post(f"/movie/{movie_id}/edit", data={"title": "Без входа"}),
        client.post(f"/movie/{movie_id}/delete"),
    ]

    for response in responses:
        assert response.status_code == 302
        assert response.headers["Location"].endswith("/login")
    assert len(fetchall(storage, "SELECT id FROM movies")) == 1
