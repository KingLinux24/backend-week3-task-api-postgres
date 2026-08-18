# Task API — containerized on Postgres with AI Classification

**FLYRANK INTERNSHIP · BACKEND TRACK · WEEK 1 · ASSIGNMENT A3**
**FLYRANK INTERNSHIP · BACKEND AI TRACK · WEEK 6 · ASSIGNMENT BE-07**

Containerize your stack — Run your task API against a real Postgres database in Docker, then start your whole app and its database with one command.

A CRUD API for tasks, built with **FastAPI**, now backed by **PostgreSQL**
running in Docker. App and database both start with one command:
`docker compose up`.

**NEW:** AI-powered task classification endpoint with LLM integration.

## What this is

- **Stack:** FastAPI + `psycopg` (Postgres driver) + OpenAI SDK
- **Database:** PostgreSQL 16, running in its own container
- **AI Integration:** LLM-powered task classification with schema validation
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

<img width="988" height="532" alt="Screenshot 2026-07-30 171324" src="https://github.com/user-attachments/assets/5bbf3d33-6b5c-4875-98e6-752720f90aa6" />


Swagger UI is still available at **http://localhost:8000/docs**.

## Environment variables

Set in `.env` (copied from `.env.example`, git-ignored):

| Variable         | Meaning                              | Example                                            |
|------------------|--------------------------------------|-----------------------------------------------------|
| `DATABASE_URL`   | Postgres connection string           | `postgresql://postgres:dev@localhost:5432/tasks`    |
| `AI_PROVIDER`    | AI model provider (openrouter/ollama) | `openrouter`                                        |
| `AI_MODEL_ID`    | Model identifier                     | `openrouter/free`                                  |
| `AI_API_KEY`     | API key for the provider             | `your_api_key_here`                                 |
| `AI_TIMEOUT`     | Request timeout in seconds           | `30`                                                |
| `AI_STUB_MODE`   | Return fake responses without calling AI | `false`                                            |
| `AI_KILL_SWITCH` | Disable AI calls entirely            | `false`                                            |

Inside `docker compose`, the app reaches Postgres by the **service name**
`db`, not `localhost` — see `compose.yaml`.

## Endpoints

| Method | Path              | Body                                   | Success            | Errors                            |
|--------|-------------------|------------------------------------------|----------------------|-------------------------------------|
| GET    | `/`               | —                                       | `200`                | —                                    |
| GET    | `/health`         | —                                       | `200 {"status":"ok"}`| `503` if DB unreachable             |
| GET    | `/tasks`          | —                                       | `200` + array         | —                                    |
| GET    | `/tasks/{id}`     | —                                       | `200` + task           | `404 {"error":"Task not found"}`    |
| POST   | `/tasks`          | `{ "title": str }`                      | `201` + task           | `400` if title missing/empty         |
| PUT    | `/tasks/{id}`     | `{ "title"?: str, "done"?: bool }`       | `200` + task           | `400` empty title, `404` not found   |
| DELETE | `/tasks/{id}`     | —                                       | `204` no body          | `404` if not found                   |
| POST   | `/ai/classify`    | `{ "text": str }`                        | `200` + classification | `422` validation, `504` timeout     |
| GET    | `/ai/quarantine`  | —                                       | `200` + quarantine log | —                                    |

All ids are passed as **parameterized query placeholders** (`%s`, psycopg
style) — never string-concatenated into SQL.

## AI Classification Endpoint

The `/ai/classify` endpoint integrates an LLM to classify tasks into categories:
- **billing** - Payment and subscription issues
- **bug** - Software defects and errors
- **feature** - New feature requests
- **other** - Everything else

### Features

- **Schema Validation**: Pydantic ensures AI responses match expected structure
- **Automatic Retry**: Exponential backoff with jitter for rate limits and server errors
- **Response Caching**: Hash-based cache keys prevent redundant AI calls
- **Kill Switch**: Set `AI_KILL_SWITCH=true` to disable AI calls instantly
- **Stub Mode**: Set `AI_STUB_MODE=true` for development without API calls
- **Repair Retry**: One extra attempt to fix schema validation failures
- **Quarantine**: Failed responses logged separately for debugging

### Example Usage

```bash
# Classify a task (requires AI_API_KEY in .env)
curl -X POST http://localhost:8000/ai/classify \
  -H "Content-Type: application/json" \
  -d '{"text": "Fix the crash when users click the billing button"}'

# Response:
{
  "category": "bug",
  "confidence": 0.95,
  "reasoning": "Describes a software crash related to billing functionality"
}

# View quarantined responses
curl http://localhost:8000/ai/quarantine
```

### Testing

Run the 8 test cases for the AI endpoint:

```bash
pytest test_ai_endpoint.py -v
```

Tests cover:
1. Stub mode functionality
2. Kill switch functionality  
3. Cache hit scenarios
4. Cache miss scenarios
5. Valid classification responses
6. Timeout error handling (504)
7. Validation error handling (422)
8. Quarantine functionality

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

### My Prompt to the AI

"I need you to containerize a task CRUD API onto PostgreSQL using Docker. Here are the specifications:

**Language & Stack:**
- Python 3.10+ with FastAPI
- Use psycopg library as the PostgreSQL driver
- Keep the database logic in a separate module (database.py)

**Database Schema:**
- Create a `tasks` table with columns: id (serial primary key), title (text), done (boolean)
- Implement seed-once logic: insert exactly 3 example tasks only when the table is empty on first run

**API Endpoints (must maintain identical behavior):**
- GET /tasks - Return all tasks
- GET /tasks/{id} - Return single task by id, 404 if not found
- POST /tasks - Create new task with { "title": str }, validate title present/non-empty, return 201 with created task
- PUT /tasks/{id} - Update task with { "title"?: str, "done"?: bool }, validate title if provided, return 200 with updated task
- DELETE /tasks/{id} - Delete task, return 204 on success, 404 if not found

**Security Requirements:**
- Database password must come from .env file (never hardcoded)
- Use parameterized queries for all SQL operations (%s placeholders for psycopg)
- .env file must be git-ignored
- Commit .env.example with placeholder values

**Docker Requirements:**
- Create a Dockerfile for the FastAPI application
- Create docker-compose.yaml with two services: api (your app) and db (postgres)
- Use official postgres image with environment variables for password and database name
- Configure a named volume for PostgreSQL data persistence
- App must connect to database using service name 'db' within the docker network
- Single command startup: docker compose up

**Additional Requirements:**
- All database operations must use parameterized queries
- Proper error handling with appropriate HTTP status codes
- Data must persist across docker compose down/up cycles due to the volume"

### What the AI Did Better

The AI implemented:
1. **Health checks in docker-compose**: Added healthcheck for both the database (pg_isready) and the API service, ensuring proper startup sequencing
2. **Enhanced health endpoint**: The /health endpoint actually tests database connectivity rather than just returning a static response
3. **Better depends_on conditions**: Used `condition: service_healthy` to ensure the database is actually ready before the app starts
4. **More robust Dockerfile**: Used `python:3.10-slim` for a smaller image base and included `--no-cache-dir` for cleaner builds

### What the AI Got Wrong

The AI made these mistakes:
1. **Hardcoded credentials**: In ai-compose.yaml, the DATABASE_URL is hardcoded as `postgresql://postgres:dev@db:5432/tasks` instead of reading from environment variables
2. **Module naming**: Used `ai_database` and `ai_main` instead of the standard `database` and `main` module names
3. **Dockerfile entrypoint**: Used `ai_main:app` which would fail since the actual module should be `main:app`
4. **Missing .env integration**: The AI didn't show how to integrate .env file reading in the docker-compose setup

### What My Prompt Forgot to Specify

My prompt missed several critical details:
1. **Specific module naming**: I didn't specify that the modules should be named `database.py` and `main.py` (not ai_*)
2. **Docker-compose environment variable usage**: I didn't explicitly state that docker-compose should read from .env file using `${VARIABLE}` syntax
3. **Health check specifics**: I didn't specify that health checks should be implemented in docker-compose
4. **Dockerfile naming**: I didn't specify the exact entrypoint command and module naming conventions

### Improved Prompt (Second Attempt)

"Additionally to the previous requirements: Use standard module names (database.py, main.py). In docker-compose.yaml, use environment variable substitution like `${POSTGRES_PASSWORD}` to read from .env file. Add health checks to both services using pg_isready for the database and curl for the API. Ensure the Dockerfile uses the correct module name in the CMD instruction (main:app, not ai_main:app)."
