# Team Workflow Platform

Team Workflow Platform helps teams keep tasks organized. You can create work, assign it to people, set priorities and due dates, and move tasks from to do to done.

## Features

- Create, edit, and delete team tasks
- Assign tasks and set priorities and due dates
- Track task status and filter the task list
- View basic completion, overdue, and workload analytics

## Tech Stack

- Python
- FastAPI
- Streamlit
- SQLite
- uv

## How It Works
The Streamlit interface is where you manage tasks, while FastAPI handles the task operations in the background and SQLite saves everything in `workflow.db`. The app also shows basic analytics for completed, overdue, and assigned work.

## Getting Started
### Prerequisites

- [uv](https://docs.astral.sh/uv/)

### Installation

1. Clone the repository and install the dependencies:

```bash
git clone https://github.com/mohamedaradaib/Team-Workflow-Tracker.git
cd Team-Workflow-Tracker
uv sync
```

### Run the Application

Open two terminals from the project root.

#### Terminal 1: Start the API

```bash
uv run uvicorn main:app --reload --port 8000
```

#### Terminal 2: Start the app

```bash
uv run streamlit run streamlit_app.py
```

Open the Streamlit address shown in the terminal, usually http://localhost:8501.

Keep both terminals running while you use the app.

The database is stored in `workflow.db`. To use a different location, set `TRACKER_DB_PATH` before starting the API.

## Screenshots
![Team Workflow Tracker](image.png)

## License

Distributed under the MIT License. See [LICENSE](LICENSE) for more information.