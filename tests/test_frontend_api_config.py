import pytest

from frontend.api_config import APIConfigurationError, resolve_api_url


def test_api_url_can_come_from_streamlit_secrets():
    assert resolve_api_url(
        {"APP_ENV": "production"},
        {"API_URL": "https://support-api.example.test/"},
    ) == "https://support-api.example.test"


def test_api_url_environment_value_takes_precedence_over_secrets():
    assert resolve_api_url(
        {
            "APP_ENV": "development",
            "API_URL": "http://127.0.0.1:8000/",
            "ALLOW_LOCAL_API": "true",
        },
        {"API_URL": "https://support-api.example.test"},
    ) == "http://127.0.0.1:8000"


@pytest.mark.parametrize(
    "api_url",
    [
        "http://localhost:8000",
        "http://127.0.0.1:8000",
        "http://127.0.0.2:8000",
        "https://localhost:8000",
    ],
)
def test_production_rejects_loopback_api_url(api_url):
    with pytest.raises(APIConfigurationError, match="loopback"):
        resolve_api_url(
            {"APP_ENV": "production", "API_URL": api_url},
            {},
        )


def test_missing_or_invalid_api_url_fails_without_loopback_fallback():
    with pytest.raises(APIConfigurationError, match="API_URL is not configured"):
        resolve_api_url({}, {})

    with pytest.raises(APIConfigurationError, match="valid HTTP"):
        resolve_api_url(
            {"APP_ENV": "development", "API_URL": "not-a-url"},
            {},
        )


def test_development_loopback_requires_explicit_local_opt_in():
    with pytest.raises(APIConfigurationError, match="loopback"):
        resolve_api_url(
            {"APP_ENV": "development", "API_URL": "http://127.0.0.1:8000"},
            {},
        )


def test_production_requires_https_for_remote_api():
    with pytest.raises(APIConfigurationError, match="must use HTTPS"):
        resolve_api_url(
            {"APP_ENV": "production", "API_URL": "http://support-api.example.test"},
            {},
        )
