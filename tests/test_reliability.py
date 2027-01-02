import logging
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from app.config import Settings
from app.database.db import build_engine, get_db


def test_configured_sqlite_url_resolves_from_project_root(tmp_path: Path):
    engine = build_engine("sqlite:///./data/support.db", tmp_path)

    assert Path(engine.url.database) == tmp_path / "data" / "support.db"
    engine.dispose()


def test_demo_seeding_defaults_off_only_in_production():
    assert Settings(app_env="development").should_seed_demo_data is True
    assert Settings(app_env="production").should_seed_demo_data is False
    assert Settings(app_env="production", seed_demo_data=True).should_seed_demo_data is True


def test_database_dependency_rolls_back_and_closes_after_failure(monkeypatch):
    class FakeSession:
        rolled_back = False
        closed = False

        def rollback(self):
            self.rolled_back = True

        def close(self):
            self.closed = True

    session = FakeSession()
    monkeypatch.setattr("app.database.db.SessionLocal", lambda: session)
    dependency = get_db()

    assert next(dependency) is session
    with pytest.raises(RuntimeError, match="request failed"):
        dependency.throw(RuntimeError("request failed"))

    assert session.rolled_back
    assert session.closed


def _health_test_client(db_session, monkeypatch):
    import app.services.chat_service as chat_service_module
    import app.services.rag_service as rag_service_module

    class StubRagService:
        def retrieve(self, query):
            return []

    monkeypatch.setattr(chat_service_module, "RagService", StubRagService)
    monkeypatch.setattr(rag_service_module, "RagService", StubRagService)
    from app.api.routes import health, install_exception_handlers

    app = FastAPI()
    install_exception_handlers(app)
    app.add_api_route("/health", health)

    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app)


def test_health_endpoint_reports_database_failure_safely(caplog, monkeypatch):
    class FailingSession:
        def execute(self, statement):
            raise SQLAlchemyError("private database connection detail")

    caplog.set_level(logging.ERROR, logger="app.api.routes")
    client = _health_test_client(FailingSession(), monkeypatch)
    response = client.get("/health")
    client.close()

    assert response.status_code == 503
    assert response.json() == {
        "detail": "The database is temporarily unavailable."
    }
    assert "category=database_error" in caplog.text
    assert "private database connection detail" not in caplog.text


def test_health_endpoint_reports_database_connected(monkeypatch):
    class WorkingSession:
        def execute(self, statement):
            return None

    client = _health_test_client(WorkingSession(), monkeypatch)
    response = client.get("/health")
    client.close()

    assert response.status_code == 200
    assert response.json()["database"] == "connected"


def test_rag_query_failure_is_logged_and_degrades_without_sensitive_text(
    caplog,
):
    from app.services.rag_service import RagService

    class BrokenCollection:
        def query(self, **kwargs):
            raise RuntimeError("private retrieval detail")

    service = RagService.__new__(RagService)
    service.collection = BrokenCollection()
    caplog.set_level(logging.WARNING, logger="app.services.rag_service")

    assert service.retrieve("private customer query") == []
    assert "category=query_error" in caplog.text
    assert "private retrieval detail" not in caplog.text
    assert "private customer query" not in caplog.text


def test_customer_session_survives_a_streamlit_rerun(monkeypatch):
    from pathlib import Path
    from streamlit.testing.v1 import AppTest

    from frontend import direct_services as direct_services_module

    class NoopDirectServices:
        pass

    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setattr(
        direct_services_module,
        "get_direct_services",
        lambda: NoopDirectServices(),
    )
    app_path = (
        Path(__file__).resolve().parent.parent
        / "frontend"
        / "customer_chat.py"
    )
    monkeypatch.syspath_prepend(str(app_path.parent))
    app = AppTest.from_file(str(app_path), default_timeout=10).run()
    assert not app.exception

    app.session_state["conversation_id"] = "conversation-retained"
    app.session_state["messages"] = [
        {"role": "assistant", "content": "Welcome"},
        {"role": "user", "content": "Previous message"},
    ]
    app.run()

    assert not app.exception
    assert app.session_state["conversation_id"] == "conversation-retained"
    assert app.session_state["messages"][-1]["content"] == "Previous message"


def test_admin_login_page_loads_without_fastapi(monkeypatch):
    from pathlib import Path

    from streamlit.testing.v1 import AppTest

    from frontend import direct_services as direct_services_module

    class NoopDirectServices:
        pass

    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setattr(
        direct_services_module,
        "get_direct_services",
        lambda: NoopDirectServices(),
    )
    app_path = (
        Path(__file__).resolve().parent.parent
        / "frontend"
        / "admin_dashboard.py"
    )
    monkeypatch.syspath_prepend(str(app_path.parent))
    app = AppTest.from_file(str(app_path), default_timeout=10).run()

    assert not app.exception
    assert any(button.label == "Sign in" for button in app.button)


def test_customer_chat_reports_direct_service_unavailable_without_resubmitting(
    monkeypatch,
):
    from pathlib import Path
    from streamlit.testing.v1 import AppTest

    from frontend import direct_services as direct_services_module
    from frontend.direct_services import ServiceUnavailable

    monkeypatch.setenv("APP_ENV", "development")
    attempts = []

    class FailingDirectServices:
        def send_message(self, **_kwargs):
            attempts.append(1)
            raise ServiceUnavailable("database unavailable")

    monkeypatch.setattr(
        direct_services_module,
        "get_direct_services",
        lambda: FailingDirectServices(),
    )
    app_path = (
        Path(__file__).resolve().parent.parent
        / "frontend"
        / "customer_chat.py"
    )
    monkeypatch.syspath_prepend(str(app_path.parent))
    app = AppTest.from_file(str(app_path), default_timeout=10).run()
    app.chat_input[0].set_value("Hello").run()

    assert not app.exception
    assert len(attempts) == 1
    assert "unavailable" in app.error[0].value.casefold()
