import os
from collections.abc import Mapping
from urllib.parse import urlsplit


SECRET_KEYS = frozenset({
    "APP_ENV",
    "DATABASE_URL",
    "SEED_DEMO_DATA",
    "OLLAMA_BASE_URL",
    "OLLAMA_MODEL",
    "OLLAMA_TIMEOUT_SECONDS",
    "OLLAMA_API_KEY",
    "CHROMA_PERSIST_DIRECTORY",
    "KNOWLEDGE_BASE_DIRECTORY",
    "ADMIN_USERNAME",
    "ADMIN_PASSWORD",
    "AUTH_TOKEN_SECRET",
})


class RuntimeConfigurationError(RuntimeError):
    pass


def initialize_runtime(
    secrets: Mapping[str, object] | None = None,
) -> None:
    if secrets is None:
        import streamlit as st
        from streamlit.errors import StreamlitSecretNotFoundError

        try:
            secrets = dict(st.secrets)
        except StreamlitSecretNotFoundError:
            secrets = {}

    for key in SECRET_KEYS:
        value = secrets.get(key)
        if value is not None and key not in os.environ:
            os.environ[key] = str(value)

    from app.config import Settings

    config = Settings()
    if "app_env" not in config.model_fields_set:
        raise RuntimeConfigurationError(
            "Set APP_ENV to development for local use or production for deployment."
        )

    if config.app_env.strip().casefold() != "production":
        return

    missing = {
        "database_url": "DATABASE_URL",
        "ollama_api_key": "OLLAMA_API_KEY",
        "auth_token_secret": "AUTH_TOKEN_SECRET",
    }
    unset = [env_name for field, env_name in missing.items()
             if field not in config.model_fields_set or not getattr(config, field)]
    if unset:
        raise RuntimeConfigurationError(
            "Production direct mode requires configured values for: "
            + ", ".join(unset)
            + "."
        )

    from sqlalchemy.engine import make_url

    database_url = make_url(config.database_url)
    if database_url.get_backend_name() == "sqlite":
        raise RuntimeConfigurationError(
            "Production direct mode requires a shared non-SQLite database; "
            "local SQLite files are not shared between separate app deployments."
        )

    from app.services.auth_service import is_strong_token_secret

    if not is_strong_token_secret(config.auth_token_secret):
        raise RuntimeConfigurationError(
            "AUTH_TOKEN_SECRET must be a non-placeholder random secret of at least 32 characters."
        )

    ollama_url = urlsplit(config.ollama_base_url)
    if (
        ollama_url.scheme != "https"
        or not ollama_url.hostname
        or ollama_url.hostname.casefold() in {"localhost", "127.0.0.1", "::1"}
    ):
        raise RuntimeConfigurationError(
            "Production OLLAMA_BASE_URL must be a reachable HTTPS endpoint, not localhost."
        )
