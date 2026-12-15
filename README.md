# Enterprise Integration Platform

Enterprise Integration Platform is an industry-neutral integration platform for routing data, managing delivery retries, preserving idempotency, and producing audit trails.

## Features

- Register REST, webhook, and file integrations
- Route delivery payloads to configured destinations
- Prevent duplicate processing with idempotency keys
- Track queued, successful, failed, and dead-letter deliveries
- Record delivery attempts and configurable retry limits
- Produce immutable-style audit events for operational actions
- Authenticate users with JWT and role-based responder permissions
- Generate optional AI-assisted delivery diagnostics with OpenAI

## Tech Stack

- Python
- FastAPI
- Streamlit
- SQLite
- Pydantic
- JWT
- OpenAI API
- Docker
- uv

## How It Works
The Streamlit interface provides an operational view while FastAPI exposes the REST API and SQLite persists data in `enterprise_integration_platform.db`. The architecture separates API models, persistence, delivery state, analytics, audit logging, and optional AI reporting.

## Getting Started
### Prerequisites

- [uv](https://docs.astral.sh/uv/)

### Installation

1. Clone the repository and install the dependencies:

```bash
git clone https://github.com/mohamedaradaib/Team-Workflow-Platform.git
cd Team-Workflow-Platform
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

The demo login uses `ENTERPRISE_INTEGRATION_PLATFORM_ADMIN_EMAIL` and `ENTERPRISE_INTEGRATION_PLATFORM_ADMIN_PASSWORD`.

Keep both terminals running while you use the app.

The database is stored in `enterprise_integration_hub.db`. Configure these environment variables:

- `ENTERPRISE_INTEGRATION_PLATFORM_DB_PATH` - database location
- `ENTERPRISE_INTEGRATION_PLATFORM_JWT_SECRET` - secret used to sign login tokens
- `ENTERPRISE_INTEGRATION_PLATFORM_ADMIN_EMAIL` - initial admin email
- `ENTERPRISE_INTEGRATION_PLATFORM_ADMIN_PASSWORD` - initial admin password
- `OPENAI_API_KEY` - optional AI delivery diagnostics

For local development:

```bash
export ENTERPRISE_INTEGRATION_PLATFORM_JWT_SECRET="replace-with-a-long-random-secret"
export ENTERPRISE_INTEGRATION_PLATFORM_ADMIN_PASSWORD="replace-with-a-strong-local-password"
```

## License

Distributed under the MIT License. See [LICENSE](LICENSE) for more information.