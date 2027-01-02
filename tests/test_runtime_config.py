import pytest

from frontend.runtime_config import (
    RuntimeConfigurationError,
    initialize_runtime,
)


@pytest.fixture
def production_environment(monkeypatch):
    values = {
        "APP_ENV": "production",
        "DATABASE_URL": "postgresql://shared-db.example/supportai",
        "OLLAMA_BASE_URL": "https://ollama.example",
        "OLLAMA_API_KEY": "test-only-ollama-key",
        "AUTH_TOKEN_SECRET": "runtime-test-secret-with-more-than-32-characters",
    }
    for key, value in values.items():
        monkeypatch.setenv(key, value)
    return values


def test_production_direct_mode_accepts_remote_database_and_inference(
    production_environment,
):
    initialize_runtime()


def test_production_direct_mode_rejects_local_sqlite(
    monkeypatch,
    production_environment,
):
    monkeypatch.setenv("DATABASE_URL", "sqlite:///./data/support.db")

    with pytest.raises(RuntimeConfigurationError, match="non-SQLite"):
        initialize_runtime()


def test_production_direct_mode_rejects_local_ollama(
    monkeypatch,
    production_environment,
):
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://localhost:11434")

    with pytest.raises(RuntimeConfigurationError, match="HTTPS endpoint"):
        initialize_runtime()
