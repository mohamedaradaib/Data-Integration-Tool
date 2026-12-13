# Team Workflow Tracker

A team workflow tracker for creating, assigning, prioritizing, and tracking tasks. The app uses FastAPI for its API, Streamlit for the board and analytics, and SQLite for persistent local storage. Optional AI workload insights are generated only when explicitly requested.

## Features

- Create, edit, and delete team tasks
- Track task status (to do, in progress, done) and priority
- Add descriptions, assignees, and optional due dates
- Search tasks and filter by status
- Review completion rate, overdue work, priority, and assignee workload
- Optionally request AI-generated workload insights and recommendations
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

## Optional AI Insights

Set `OPENAI_API_KEY` in the FastAPI server environment to enable the **Generate AI insights** action in the Analytics tab. Set `OPENAI_MODEL` to override the default `gpt-4o-mini` model. Without an API key, the task tracker and deterministic analytics continue to work normally.

AI requests are never made automatically. When a user explicitly requests insights, the API sends task titles, assignees, statuses, priorities, and due dates to OpenAI; task descriptions are excluded. The response summarizes workload and suggests next steps but does not modify tasks. Up to 100 recent task records are included alongside aggregate metrics for all tasks.

## API

- `GET /tasks` — list tasks; accepts optional `status` and `assignee` filters
- `POST /tasks` — create a task
- `PATCH /tasks/{task_id}` — update task fields
- `DELETE /tasks/{task_id}` — delete a task
- `POST /analytics/insights` — request opt-in AI workload insights (requires `OPENAI_API_KEY`)
- `GET /health` — health check

Task statuses are `todo`, `in_progress`, and `done`. Priorities are `low`, `medium`, and `high`.

## Tests

```bash
uv run python -m unittest discover -s tests
```

## License

Distributed under the MIT License. See [LICENSE](LICENSE) for more information.