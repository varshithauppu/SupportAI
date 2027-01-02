import os
from collections.abc import Mapping
from ipaddress import ip_address
from urllib.parse import urlsplit

import streamlit as st
from streamlit.errors import StreamlitSecretNotFoundError


class APIConfigurationError(ValueError):
    pass


def resolve_api_url(
    environ: Mapping[str, str],
    secrets: Mapping[str, str],
) -> str:
    api_url = environ.get("API_URL") or secrets.get("API_URL")
    if not isinstance(api_url, str) or not api_url.strip():
        raise APIConfigurationError(
            "API_URL is not configured. Set it in the environment or Streamlit secrets."
        )
    api_url = api_url.strip()

    try:
        parsed = urlsplit(api_url)
        hostname = parsed.hostname
    except (TypeError, ValueError):
        raise APIConfigurationError("API_URL must be a valid HTTP(S) URL.") from None

    if (
        parsed.scheme not in {"http", "https"}
        or not hostname
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
    ):
        raise APIConfigurationError("API_URL must be a valid HTTP(S) URL.")

    app_env = str(
        environ.get("APP_ENV") or secrets.get("APP_ENV") or "production"
    ).casefold()
    try:
        is_loopback = ip_address(hostname).is_loopback
    except ValueError:
        is_loopback = hostname.casefold() == "localhost"
    allow_local = str(
        environ.get("ALLOW_LOCAL_API") or secrets.get("ALLOW_LOCAL_API") or ""
    ).casefold() == "true"
    if (is_loopback or parsed.scheme != "https") and not (
        app_env == "development" and allow_local and is_loopback
    ):
        raise APIConfigurationError(
            "API_URL must use HTTPS; loopback is allowed only in explicitly enabled development."
        )

    return api_url.rstrip("/")


def configured_api_url() -> str:
    try:
        secrets = st.secrets
    except StreamlitSecretNotFoundError:
        secrets = {}
    return resolve_api_url(os.environ, secrets)
