# Team Workflow Tracker

A general-purpose team workflow tracker for creating, assigning, prioritizing, and tracking tasks. The app uses FastAPI for its API, Streamlit for the board, and SQLite for persistent local storage.

## Features

- Create, edit, and delete team tasks
- Track task status (to do, in progress, done) and priority
- Add descriptions, assignees, and optional due dates
- Search tasks and filter by status
- Use the REST API directly or through the Streamlit interface
- Persist tasks in a local SQLite database

## Getting Started

Requires Python 3.14+ and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run uvicorn main:app --reload --port 8000
```

In another terminal, launch the Streamlit app:

```bash
uv run streamlit run streamlit_app.py
```

Open the Streamlit URL (usually http://localhost:8501). The API documentation is available at http://localhost:8000/docs.

The database is created as `workflow.db` in the current directory. Set `TRACKER_DB_PATH` to use a different path. Set `TRACKER_API_URL` if the Streamlit app needs to connect to an API at a non-default URL.

## API

- `GET /tasks` — list tasks; accepts optional `status` and `assignee` filters
- `POST /tasks` — create a task
- `PATCH /tasks/{task_id}` — update task fields
- `DELETE /tasks/{task_id}` — delete a task
- `GET /health` — health check

Task statuses are `todo`, `in_progress`, and `done`. Priorities are `low`, `medium`, and `high`.

## Tests

```bash
uv run python -m unittest discover -s tests
```

## License

Distributed under the MIT License. See [LICENSE](LICENSE) for more information.