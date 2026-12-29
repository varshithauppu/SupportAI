import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import Settings, settings
from app.database.db import get_db
from app.database.models import Base, StaffUser
from app.services.auth_service import (
    bootstrap_admin,
    create_access_token,
    hash_password,
    read_access_token,
    validate_production_auth_config,
    verify_password,
)


class StubRagService:
    def retrieve(self, query):
        return []


@pytest.fixture
def auth_client(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    test_session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = test_session()
    session.add_all(
        [
            StaffUser(
                id="admin-id",
                username="test-admin",
                password_hash=hash_password("secure-admin-password"),
                role="administrator",
                is_active=True,
            ),
            StaffUser(
                id="agent-id",
                username="test-agent",
                password_hash=hash_password("secure-agent-password"),
                role="support_agent",
                is_active=True,
            ),
            StaffUser(
                id="inactive-id",
                username="inactive-staff",
                password_hash=hash_password("secure-inactive-password"),
                role="support_agent",
                is_active=False,
            ),
            StaffUser(
                id="inactive-admin-id",
                username="inactive-admin",
                password_hash=hash_password("secure-inactive-admin-password"),
                role="administrator",
                is_active=False,
            ),
        ]
    )
    session.commit()
    session.close()

    def override_get_db():
        db = test_session()
        try:
            yield db
        finally:
            db.close()

    app = FastAPI()
    import app.services.chat_service as chat_service_module
    import app.services.rag_service as rag_service_module

    monkeypatch.setattr(chat_service_module, "RagService", StubRagService)
    monkeypatch.setattr(rag_service_module, "RagService", StubRagService)
    from app.api.routes import router

    app.include_router(router)
    app.dependency_overrides[get_db] = override_get_db
    monkeypatch.setattr(settings, "auth_token_secret", "test-token-secret-with-at-least-32-characters")
    client = TestClient(app)
    yield client
    client.close()
    engine.dispose()


def login(client: TestClient, username: str, password: str) -> str:
    response = client.post(
        "/admin/login",
        json={"username": username, "password": password},
    )
    assert response.status_code == 200
    return response.json()["access_token"]


def test_passwords_are_salted_and_verified():
    first = hash_password("a-long-password-value")
    second = hash_password("a-long-password-value")

    assert first != second
    assert verify_password("a-long-password-value", first)
    assert not verify_password("wrong-password", first)
    assert not verify_password("a-long-password-value", "invalid-hash")
    with pytest.raises(ValueError, match="at least 12"):
        hash_password("short")


def test_bootstrap_creates_only_configured_hashed_admin():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    config = Settings(
        app_env="development",
        admin_username="bootstrap-admin",
        admin_password="secure-bootstrap-password",
        auth_token_secret="test-token-secret-with-at-least-32-characters",
    )

    created = bootstrap_admin(session, config)
    repeated = bootstrap_admin(session, config)
    skipped = bootstrap_admin(
        session,
        Settings(
            app_env="development",
            admin_username="admin",
            admin_password="change-me-before-production",
            auth_token_secret="test-token-secret-with-at-least-32-characters",
        ),
    )

    assert created is not None
    assert created.role == "administrator"
    assert created.password_hash != config.admin_password
    assert verify_password(config.admin_password, created.password_hash)
    assert repeated.id == created.id
    assert skipped is None
    session.close()
    engine.dispose()


def test_login_returns_bearer_token_and_rejects_bad_password(auth_client):
    response = auth_client.post(
        "/admin/login",
        json={"username": "test-admin", "password": "secure-admin-password"},
    )
    assert response.status_code == 200
    assert response.json()["token_type"] == "bearer"
    assert response.json()["role"] == "administrator"
    assert "password" not in response.json()

    invalid = auth_client.post(
        "/admin/login",
        json={"username": "test-admin", "password": "incorrect-password"},
    )
    assert invalid.status_code == 401


def test_login_rejects_missing_credentials(auth_client):
    response = auth_client.post("/admin/login", json={})

    assert response.status_code == 422


def test_login_rejects_inactive_administrator(auth_client):
    response = auth_client.post(
        "/admin/login",
        json={
            "username": "inactive-admin",
            "password": "secure-inactive-admin-password",
        },
    )

    assert response.status_code == 401


def test_openapi_documents_endpoint_uses_http_bearer_security(auth_client):
    spec = auth_client.get("/openapi.json").json()

    assert spec["components"]["securitySchemes"]["HTTPBearer"] == {
        "type": "http",
        "scheme": "bearer",
    }
    assert {"HTTPBearer": []} in spec["paths"]["/admin/documents"]["get"]["security"]


def test_invalid_bearer_token_cannot_access_admin_documents(auth_client):
    response = auth_client.get(
        "/admin/documents",
        headers={"Authorization": "Bearer not-a-valid-token"},
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid or expired authentication"


def test_expired_bearer_token_cannot_access_admin_documents(auth_client):
    token = create_access_token(
        "admin-id",
        "test-token-secret-with-at-least-32-characters",
        now=0,
    )
    response = auth_client.get(
        "/admin/documents",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid or expired authentication"


def test_access_tokens_reject_tampering_and_expiration():
    secret = "test-token-secret-with-at-least-32-characters"
    valid = create_access_token("staff-id", secret, now=100)

    assert read_access_token(valid, secret, now=101) == "staff-id"
    assert read_access_token(valid + "x", secret, now=101) is None

    expired = create_access_token("staff-id", secret, now=100)
    assert read_access_token(expired, secret, now=100 + 60 * 60) is None


@pytest.mark.parametrize(
    ("method", "path", "kwargs"),
    [
        ("get", "/admin/overview", {}),
        ("get", "/admin/conversations", {}),
        ("get", "/admin/tickets", {}),
        ("get", "/admin/documents", {}),
        ("get", "/admin/users", {}),
        ("patch", "/admin/tickets/unknown", {"json": {"status": "Resolved"}}),
        (
            "post",
            "/admin/documents/upload",
            {"files": {"file": ("faq.txt", b"sample FAQ", "text/plain")}},
        ),
        ("post", "/admin/users", {"json": {
            "username": "new-agent",
            "password": "a-secure-password",
            "role": "support_agent",
        }}),
        ("delete", "/admin/documents/unknown", {}),
    ],
)
def test_every_admin_endpoint_requires_authentication(auth_client, method, path, kwargs):
    response = getattr(auth_client, method)(path, **kwargs)
    assert response.status_code == 401


def test_support_agent_can_handle_support_but_not_admin_functions(auth_client):
    token = login(auth_client, "test-agent", "secure-agent-password")
    headers = {"Authorization": f"Bearer {token}"}

    assert auth_client.get("/admin/overview", headers=headers).status_code == 200
    assert auth_client.get("/admin/tickets", headers=headers).status_code == 200
    assert auth_client.get("/admin/documents", headers=headers).status_code == 403
    assert auth_client.get("/admin/users", headers=headers).status_code == 403
    assert auth_client.post(
        "/admin/users",
        headers=headers,
        json={
            "username": "another-agent",
            "password": "another-secure-password",
            "role": "support_agent",
        },
    ).status_code == 403


def test_administrator_can_access_admin_functions_and_create_staff(auth_client):
    token = login(auth_client, "test-admin", "secure-admin-password")
    headers = {"Authorization": f"Bearer {token}"}

    created = auth_client.post(
        "/admin/users",
        headers=headers,
        json={
            "username": "new-agent",
            "password": "another-secure-password",
            "role": "support_agent",
        },
    )
    assert created.status_code == 201
    assert created.json()["role"] == "support_agent"
    assert "password_hash" not in created.json()
    created_login = auth_client.post(
        "/admin/login",
        json={"username": "new-agent", "password": "another-secure-password"},
    )
    assert created_login.status_code == 200
    assert created_login.json()["role"] == "support_agent"

    assert auth_client.get("/admin/users", headers=headers).status_code == 200
    assert auth_client.get("/admin/documents", headers=headers).status_code == 200


def test_disabled_staff_user_cannot_use_an_existing_token(auth_client):
    token = create_access_token(
        "inactive-id",
        "test-token-secret-with-at-least-32-characters",
    )
    response = auth_client.get(
        "/admin/overview",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 401


@pytest.mark.parametrize(
    "values",
    [
        {
            "admin_username": "admin",
            "admin_password": "replace-with-a-unique-password-of-at-least-12-characters",
            "auth_token_secret": "replace-with-at-least-32-random-characters",
        },
        {
            "admin_username": "service-owner",
            "admin_password": "short",
            "auth_token_secret": "a-strong-signing-secret-with-enough-length",
        },
        {
            "admin_username": "service-owner",
            "admin_password": "a-unique-password-that-is-long-enough",
            "auth_token_secret": "short",
        },
    ],
)
def test_production_rejects_placeholder_or_weak_credentials(values):
    config = Settings(app_env="production", **values)

    with pytest.raises(RuntimeError):
        validate_production_auth_config(config)


def test_production_accepts_configured_credentials():
    config = Settings(
        app_env="production",
        admin_username="service-owner",
        admin_password="a-unique-password-that-is-long-enough",
        auth_token_secret="a-strong-signing-secret-with-enough-length",
    )

    validate_production_auth_config(config)
