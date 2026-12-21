# FilmShelf

Учебное веб-приложение для личной коллекции фильмов.

Репозиторий: [github.com/SourceBitVelocity/FilmShelf](https://github.com/SourceBitVelocity/FilmShelf).
Отчёт о проделанной работе: [REPORT.md](REPORT.md).

## Запуск

Установите Docker с Docker Compose. В терминале откройте папку проекта и выполните:

```bash
docker compose up --build
```

Откройте http://localhost:5000. Зарегистрируйтесь, войдите и добавьте фильм.

Остановка: `docker compose down`. Данные сохраняются в Docker volume.
Команда `docker compose down -v` удалит базу данных.

## Структура

- app.py — маршруты Flask, работа с аккаунтами и PostgreSQL.
- templates/ — HTML-страницы с шаблонами Jinja.
- static/style.css — оформление.
- docker-compose.yml — запуск сервера и базы.
- Dockerfile — сборка образа приложения.
- requirements.txt — зависимости Python.

## База данных

Таблица users: id, username, password (хеш пароля).
Таблица movies: id, user_id, title, year, genre, rating.
user_id связывает фильм с владельцем. Все запросы к фильмам ограничены ID текущего пользователя.

## Для защиты

Flask принимает запросы и возвращает HTML. PostgreSQL хранит пользователей и фильмы.
При регистрации пароль хешируется. После входа ID пользователя хранится в сессии.
SQL-запросы используют параметры, а не склеивание строк.
Создание таблиц происходит при запуске приложения.

## Проверка

```bash
pip install -r requirements.txt -r requirements-dev.txt
python -m pytest -q
```

Тесты используют временную SQLite-совместимую заглушку подключения и не требуют Docker или PostgreSQL.

## Важно

FilmShelf — учебное приложение для демонстрации Flask и PostgreSQL. Для производственной
эксплуатации потребуются отдельные секреты, HTTPS, WSGI-сервер и дополнительная
защита форм и входа. Не используйте демонстрационные значения конфигурации в production.
