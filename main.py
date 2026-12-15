from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
import hashlib
import os
from pathlib import Path
import secrets
import sqlite3

import jwt
from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field
from ai_insights import (
    AIInsightsNotConfigured,
    AIInsightsProviderError,
    generate_delivery_insights,
)

from relay_store import RelayStore


JWT_ALGORITHM = "HS256"
bearer = HTTPBearer(auto_error=False)


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=8, max_length=200)


class IntegrationCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    source: str = Field(min_length=1, max_length=200)
    destination: str = Field(min_length=1, max_length=200)
    protocol: str = Field(pattern="^(rest|webhook|file)$")
    status: str = Field(default="active", pattern="^(active|paused|disabled)$")


class IntegrationUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, min_length=1, max_length=200)
    source: str | None = Field(default=None, min_length=1, max_length=200)
    destination: str | None = Field(default=None, min_length=1, max_length=200)
    protocol: str | None = Field(default=None, pattern="^(rest|webhook|file)$")
    status: str | None = Field(default=None, pattern="^(active|paused|disabled)$")


class DeliveryCreate(BaseModel):
    integration_id: int = Field(gt=0)
    external_id: str = Field(min_length=1, max_length=200)
    payload: dict
    idempotency_key: str = Field(min_length=1, max_length=200)
    max_attempts: int = Field(default=5, ge=1, le=20)


class DeliveryAttempt(BaseModel):
    succeeded: bool
    error: str | None = Field(default=None, max_length=5000)


def password_hash(password: str) -> str:
    salt = secrets.token_hex(16)
    derived = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 120_000)
    return f"pbkdf2_sha256${salt}${derived.hex()}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        algorithm, salt, expected = encoded.split("$", 2)
        if algorithm != "pbkdf2_sha256":
            return False
        derived = hashlib.pbkdf2_hmac(
            "sha256", password.encode(), salt.encode(), 120_000
        ).hex()
        return secrets.compare_digest(derived, expected)
    except ValueError:
        return False


@asynccontextmanager
async def lifespan(app: FastAPI):
    database_path = Path(
        os.getenv(
            "ENTERPRISE_INTEGRATION_PLATFORM_DB_PATH",
            "enterprise_integration_hub.db",
        )
    )
    app.state.store = RelayStore(database_path)
    admin_email = os.getenv(
        "ENTERPRISE_INTEGRATION_PLATFORM_ADMIN_EMAIL",
        "admin@integration.local",
    ).lower()
    admin_password = os.getenv(
        "ENTERPRISE_INTEGRATION_PLATFORM_ADMIN_PASSWORD",
        "change-me-now",
    )
    if app.state.store.get_user_by_email(admin_email) is None:
        app.state.store.create_user(admin_email, password_hash(admin_password), "admin")
    yield


app = FastAPI(
    title="Enterprise Integration Platform",
    description="Enterprise integration hub for data routing, retries, and auditability",
    version="1.0.0",
    lifespan=lifespan,
)
bearer = HTTPBearer(auto_error=False)


def get_store(request: Request) -> RelayStore:
    return request.app.state.store


def jwt_secret() -> str:
    secret = os.getenv("ENTERPRISE_INTEGRATION_PLATFORM_JWT_SECRET")
    if not secret:
        raise RuntimeError(
            "ENTERPRISE_INTEGRATION_PLATFORM_JWT_SECRET must be configured"
        )
    return secret


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
) -> dict:
    if credentials is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Authentication required")
    try:
        payload = jwt.decode(credentials.credentials, jwt_secret(), algorithms=[JWT_ALGORITHM])
    except jwt.PyJWTError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid token") from exc
    return {"email": payload["sub"], "role": payload["role"]}


def require_mutation(user: dict = Depends(get_current_user)) -> dict:
    if user["role"] not in {"admin", "operator"}:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Mutation permission required")
    return user


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/auth/login")
def login(payload: LoginRequest, store: RelayStore = Depends(get_store)) -> dict:
    user = store.get_user_by_email(payload.email)
    if user is None or not verify_password(payload.password, user["password_hash"]):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")
    expires = datetime.now(timezone.utc) + timedelta(hours=8)
    token = jwt.encode(
        {"sub": user["email"], "role": user["role"], "exp": expires},
        jwt_secret(),
        algorithm=JWT_ALGORITHM,
    )
    return {"access_token": token, "token_type": "bearer", "role": user["role"], "email": user["email"]}


@app.get("/integrations")
def list_integrations(store: RelayStore = Depends(get_store)) -> list[dict]:
    return store.list_integrations()


@app.post("/integrations", status_code=201)
def create_integration(
    payload: IntegrationCreate,
    store: RelayStore = Depends(get_store),
    user: dict = Depends(require_mutation),
) -> dict:
    try:
        integration = store.create_integration(payload.model_dump())
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, "Integration name already exists") from exc
    store.add_audit(user["email"], "integration.created", "integration", integration["id"], payload.model_dump())
    return integration


@app.patch("/integrations/{integration_id}")
def update_integration(
    integration_id: int,
    payload: IntegrationUpdate,
    store: RelayStore = Depends(get_store),
    user: dict = Depends(require_mutation),
) -> dict:
    try:
        updated = store.update_integration(integration_id, payload.model_dump(exclude_unset=True))
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, "Integration name already exists") from exc
    if updated is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Integration not found")
    store.add_audit(user["email"], "integration.updated", "integration", integration_id, payload.model_dump(exclude_unset=True))
    return updated


@app.post("/deliveries", status_code=202)
def create_delivery(
    payload: DeliveryCreate,
    store: RelayStore = Depends(get_store),
    _: dict = Depends(require_mutation),
) -> dict:
    if store.get_integration(payload.integration_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Integration not found")
    values = payload.model_dump()
    values["payload"] = __import__("json").dumps(values["payload"])
    delivery, duplicate = store.create_delivery(values)
    return {**delivery, "duplicate": duplicate}


@app.get("/deliveries")
def list_deliveries(
    delivery_status: str | None = None,
    store: RelayStore = Depends(get_store),
) -> list[dict]:
    allowed = {"queued", "processing", "succeeded", "failed", "dead_letter"}
    if delivery_status is not None and delivery_status not in allowed:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Invalid delivery status")
    return store.list_deliveries(delivery_status)


@app.post("/deliveries/{delivery_id}/attempt")
def record_attempt(
    delivery_id: int,
    payload: DeliveryAttempt,
    store: RelayStore = Depends(get_store),
    user: dict = Depends(require_mutation),
) -> dict:
    updated = store.record_attempt(delivery_id, payload.succeeded, payload.error)
    if updated is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Delivery not found")
    store.add_audit(user["email"], "delivery.attempted", "delivery", delivery_id, payload.model_dump())
    return updated


@app.post("/deliveries/{delivery_id}/retry")
def retry_delivery(
    delivery_id: int,
    store: RelayStore = Depends(get_store),
    user: dict = Depends(require_mutation),
) -> dict:
    updated = store.retry_delivery(delivery_id)
    if updated is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Delivery not found")
    store.add_audit(user["email"], "delivery.retried", "delivery", delivery_id, {})
    return updated


@app.get("/audit")
def list_audit(store: RelayStore = Depends(get_store), _: dict = Depends(get_current_user)) -> list[dict]:
    return store.list_audit()


@app.get("/analytics")
def analytics(store: RelayStore = Depends(get_store)) -> dict:
    return store.analytics()


@app.post("/analytics/insights")
def delivery_insights(
    store: RelayStore = Depends(get_store),
    _: dict = Depends(get_current_user),
) -> dict:
    deliveries = store.list_deliveries()
    if not deliveries:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Create at least one delivery first")
    try:
        insights = generate_delivery_insights(deliveries)
    except AIInsightsNotConfigured as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc
    except AIInsightsProviderError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc)) from exc
    return {
        "insights": insights,
        "generated_at": datetime.now(timezone.utc),
        "delivery_count": len(deliveries),
    }
