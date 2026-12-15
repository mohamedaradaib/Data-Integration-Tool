FROM python:3.14-slim

WORKDIR /app

COPY pyproject.toml uv.lock ./
COPY . .

RUN pip install --no-cache-dir uv && uv sync --frozen

EXPOSE 8000

CMD ["uv", "run", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
