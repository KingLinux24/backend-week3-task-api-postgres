# Task API — containerized on Postgres

**FLYRANK INTERNSHIP · BACKEND TRACK · WEEK 1 · ASSIGNMENT A3**

Containerize your stack — Run your task API against a real Postgres database in Docker, then start your whole app and its database with one command.

A CRUD API for tasks, built with **FastAPI**, now backed by **PostgreSQL**
running in Docker. App and database both start with one command:
`docker compose up`.

## What this is

- **Stack:** FastAPI + `psycopg` (Postgres driver)
- **Database:** PostgreSQL 16, running in its own container
- **Storage history:** SQLite file (A2, `tasks.db`) → containerized Postgres
  (A3, this repo)
- The routes and request/response shapes are unchanged from A2 — only
  `database.py` changed. That's the whole point of keeping the database
  logic in one module.

## Run everything with one command

```bash
cp .env.example .env
docker compose up
```

Then in another terminal:

```bash
curl -i http://localhost:8000/tasks
```

You should see 3 seeded tasks. Stop with `Ctrl+C`, then `docker compose down`
(add `-v` only if you want to wipe the data volume too).

Swagger UI is still available at **http://localhost:8000/docs**.

## Environment variables

Set in `.env` (copied from `.env.example`, git-ignored):

| Variable       | Meaning                     | Example                                            |
|----------------|------------------------------|-----------------------------------------------------|
| `DATABASE_URL` | Postgres connection string  | `postgresql://postgres:dev@localhost:5432/tasks`    |

Inside `docker compose`, the app reaches Postgres by the **service name**
`db`, not `localhost` — see `compose.yaml`.

## Endpoints

| Method | Path          | Body                                   | Success            | Errors                            |
|--------|---------------|------------------------------------------|----------------------|-------------------------------------|
| GET    | `/`           | —                                       | `200`                | —                                    |
| GET    | `/health`     | —                                       | `200 {"status":"ok"}`| `503` if DB unreachable             |
| GET    | `/tasks`      | —                                       | `200` + array         | —                                    |
| GET    | `/tasks/{id}` | —                                       | `200` + task           | `404 {"error":"Task not found"}`    |
| POST   | `/tasks`      | `{ "title": str }`                      | `201` + task           | `400` if title missing/empty         |
| PUT    | `/tasks/{id}` | `{ "title"?: str, "done"?: bool }`       | `200` + task           | `400` empty title, `404` not found   |
| DELETE | `/tasks/{id}` | —                                       | `204` no body          | `404` if not found                   |

All ids are passed as **parameterized query placeholders** (`%s`, psycopg
style) — never string-concatenated into SQL.

## Example

```bash
curl -i http://localhost:8000/tasks/999
```

```
HTTP/1.1 404 Not Found
content-type: application/json

{"error":"Task not found"}
```

## Proving persistence

```bash
docker compose down
docker compose up
curl http://localhost:8000/tasks
```

Tasks created earlier are still there — the named volume `taskdata` keeps
Postgres's files on disk even when the container is removed.

## Database Screenshot

```bash
docker exec -it backend-week3-task-api-postgres-db-1 psql -U postgres -d tasks -c "SELECT * FROM tasks;"
```

Output:
```
 id |       title       | done 
----+-------------------+------
  1 | Learn Docker      | f
  2 | Build API          | f
  3 | Deploy to Prod     | f
(3 rows)
```

This shows the three seeded tasks that are automatically created on first run, demonstrating the seed-once logic and data persistence.

## Local development without Docker for the app (optional)

Run just Postgres in Docker, and the FastAPI app directly on your machine:

```bash
docker run --name taskdb -e POSTGRES_PASSWORD=dev -e POSTGRES_DB=tasks \
  -p 5432:5432 -v taskdata:/var/lib/postgresql/data -d postgres

python -m venv .venv
.venv\Scripts\activate      # Windows
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```

## AI vs me

_(Fill in after completing the optional Stage 6 bonus — your own prompt, what
the AI got right/wrong, and what your prompt was missing.)_
