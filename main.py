from contextlib import asynccontextmanager
from datetime import date, datetime, timezone
from enum import StrEnum
import os
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator

from ai_insights import (
    MAX_TASK_SAMPLE,
    AIInsightsNotConfigured,
    AIInsightsProviderError,
    generate_workload_insights,
)
from task_store import TaskStore


class TaskStatus(StrEnum):
    TODO = "todo"
    IN_PROGRESS = "in_progress"
    DONE = "done"


class TaskPriority(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=5000)
    assignee: str | None = Field(default=None, max_length=200)
    status: TaskStatus = TaskStatus.TODO
    priority: TaskPriority = TaskPriority.MEDIUM
    due_date: date | None = None

    @field_validator("title")
    @classmethod
    def title_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("title must not be blank")
        return value

    @field_validator("assignee")
    @classmethod
    def normalize_assignee(cls, value: str | None) -> str | None:
        return value.strip() or None if value is not None else None


class TaskUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    assignee: str | None = Field(default=None, max_length=200)
    status: TaskStatus | None = None
    priority: TaskPriority | None = None
    due_date: date | None = None

    @field_validator("title")
    @classmethod
    def title_must_not_be_blank(cls, value: str | None) -> str | None:
        if value is None:
            raise ValueError("title must not be null")
        value = value.strip()
        if not value:
            raise ValueError("title must not be blank")
        return value

    @field_validator("description")
    @classmethod
    def description_must_not_be_null(cls, value: str | None) -> str:
        if value is None:
            raise ValueError("description must not be null")
        return value

    @field_validator("status", "priority")
    @classmethod
    def enum_fields_must_not_be_null(
        cls, value: TaskStatus | TaskPriority | None
    ) -> TaskStatus | TaskPriority:
        if value is None:
            raise ValueError("status and priority must not be null")
        return value

    @field_validator("assignee")
    @classmethod
    def normalize_assignee(cls, value: str | None) -> str | None:
        return value.strip() or None if value is not None else None


class TaskRead(BaseModel):
    id: int
    title: str
    description: str
    assignee: str | None
    status: TaskStatus
    priority: TaskPriority
    due_date: date | None
    created_at: datetime
    updated_at: datetime


class AIInsightsRead(BaseModel):
    insights: str
    generated_at: datetime
    task_count: int
    sampled_task_count: int


@asynccontextmanager
async def lifespan(app: FastAPI):
    database_path = Path(os.getenv("TRACKER_DB_PATH", "workflow.db"))
    app.state.task_store = TaskStore(database_path)
    yield


app = FastAPI(title="Team Workflow Tracker", version="1.0.0", lifespan=lifespan)


def get_task_store(request: Request) -> TaskStore:
    return request.app.state.task_store


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/tasks", response_model=list[TaskRead])
def list_tasks(
    status: TaskStatus | None = None,
    assignee: str | None = Query(default=None, max_length=200),
    store: TaskStore = Depends(get_task_store),
) -> list[dict]:
    return store.list_tasks(status=status.value if status else None, assignee=assignee)


@app.post("/tasks", response_model=TaskRead, status_code=201)
def create_task(task: TaskCreate, store: TaskStore = Depends(get_task_store)) -> dict:
    values = task.model_dump()
    values["status"] = task.status.value
    values["priority"] = task.priority.value
    values["due_date"] = task.due_date.isoformat() if task.due_date else None
    return store.create_task(values)


@app.patch("/tasks/{task_id}", response_model=TaskRead)
def update_task(
    task_id: int,
    task: TaskUpdate,
    store: TaskStore = Depends(get_task_store),
) -> dict:
    updates = task.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(status_code=400, detail="At least one task field must be provided")
    for field in ("status", "priority"):
        if updates.get(field) is not None:
            updates[field] = updates[field].value
    if "due_date" in updates:
        updates["due_date"] = updates["due_date"].isoformat() if updates["due_date"] else None

    updated = store.update_task(task_id, updates)
    if updated is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return updated


@app.delete("/tasks/{task_id}", status_code=204)
def delete_task(task_id: int, store: TaskStore = Depends(get_task_store)) -> Response:
    if not store.delete_task(task_id):
        raise HTTPException(status_code=404, detail="Task not found")
    return Response(status_code=204)


@app.post("/analytics/insights", response_model=AIInsightsRead)
def create_ai_insights(store: TaskStore = Depends(get_task_store)) -> dict:
    tasks = store.list_tasks()
    if not tasks:
        raise HTTPException(status_code=400, detail="Create at least one task first")
    try:
        insights = generate_workload_insights(tasks)
    except AIInsightsNotConfigured as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except AIInsightsProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return {
        "insights": insights,
        "generated_at": datetime.now(timezone.utc),
        "task_count": len(tasks),
        "sampled_task_count": min(len(tasks), MAX_TASK_SAMPLE),
    }
