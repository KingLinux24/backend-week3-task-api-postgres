from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel

import database

app = FastAPI(
    title="Task API",
    description="A simple CRUD API for managing tasks — now backed by "
    "PostgreSQL running in Docker",
    version="3.0",
)

# Create the table (and seed it, first run only) before accepting traffic.
database.init_db()


# ---- Pydantic models (unchanged from A2) ----------------------------------

class TaskCreate(BaseModel):
    title: str


class TaskUpdate(BaseModel):
    title: str | None = None
    done: bool | None = None


class Task(BaseModel):
    id: int
    title: str
    done: bool


# ---- Consistent error shape: {"error": "..."} everywhere ------------------

@app.exception_handler(HTTPException)
async def http_exception_handler(request, exc: HTTPException):
    return JSONResponse(status_code=exc.status_code, content={"error": exc.detail})


# ---- Routes -----------------------------------------------------------------

@app.get("/", summary="API Information")
def read_root():
    return {"name": "Task API", "version": "3.0", "endpoints": ["/tasks"]}


@app.get("/health", summary="Health Check")
def health_check():
    try:
        database.ping()
        return {"status": "ok"}
    except Exception as exc:  # database unreachable
        raise HTTPException(status_code=503, detail=f"database unreachable: {exc}")


@app.get("/tasks", summary="List All Tasks")
def get_tasks():
    return database.get_all_tasks()


@app.get("/tasks/{task_id}", summary="Get Single Task")
def get_task(task_id: int):
    task = database.get_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


@app.post("/tasks", status_code=201, summary="Create Task")
def create_task(task: TaskCreate):
    if not task.title or task.title.strip() == "":
        raise HTTPException(
            status_code=400, detail="Title is required and cannot be empty"
        )
    return database.create_task(task.title, False)


@app.put("/tasks/{task_id}", summary="Update Task")
def update_task(task_id: int, task_update: TaskUpdate):
    if task_update.title is not None and task_update.title.strip() == "":
        raise HTTPException(status_code=400, detail="Title cannot be empty")

    updated = database.update_task(task_id, task_update.title, task_update.done)
    if updated is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return updated


@app.delete("/tasks/{task_id}", status_code=204, summary="Delete Task")
def delete_task(task_id: int):
    deleted = database.delete_task(task_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Task not found")
    return Response(status_code=204)
