import logging

import httpx
import pytest

from app.services.ai_service import AiService, UNAVAILABLE_MESSAGE


PROMPT = "private customer message that must not appear in logs"


def create_service() -> AiService:
    service = AiService.__new__(AiService)
    service.base_url = "http://localhost:11434"
    service.model = "test-model"
    service.timeout = 60.0
    return service


@pytest.mark.parametrize(
    ("exception", "expected_category", "expected_status"),
    [
        (httpx.ReadTimeout("request timed out"), "category=timeout", None),
        (httpx.ConnectError("connection refused"), "category=connection_error", None),
        (
            httpx.HTTPStatusError(
                "service unavailable",
                request=httpx.Request("POST", "http://localhost:11434/api/generate"),
                response=httpx.Response(
                    503,
                    request=httpx.Request(
                        "POST",
                        "http://localhost:11434/api/generate",
                    ),
                ),
            ),
            "category=http_error",
            "status_code=503",
        ),
        (httpx.NetworkError("network failure"), "category=http_error", None),
    ],
)
def test_http_failures_are_logged_without_prompt_or_error_details(
    monkeypatch,
    caplog,
    exception,
    expected_category,
    expected_status,
):
    attempts = []

    def fail_request(*args, **kwargs):
        attempts.append(1)
        raise exception

    monkeypatch.setattr("app.services.ai_service.httpx.post", fail_request)
    monkeypatch.setattr("app.services.ai_service.time.sleep", lambda delay: None)
    caplog.set_level(logging.WARNING, logger="app.services.ai_service")

    with pytest.raises(RuntimeError, match="AI assistant is currently unavailable"):
        create_service().generate(PROMPT)

    assert expected_category in caplog.text
    if expected_status:
        assert expected_status in caplog.text
    retryable_failure = (
        expected_category == "category=connection_error"
        or expected_status == "status_code=503"
    )
    assert len(attempts) == (2 if retryable_failure else 1)
    assert PROMPT not in caplog.text
    assert str(exception) not in caplog.text


def test_retryable_connection_failure_retries_once_then_succeeds(monkeypatch, caplog):
    attempts = []

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"response": "Recovered response"}

    def request(*args, **kwargs):
        attempts.append(1)
        if len(attempts) == 1:
            raise httpx.ConnectError("temporary connection failure")
        return FakeResponse()

    monkeypatch.setattr("app.services.ai_service.httpx.post", request)
    monkeypatch.setattr("app.services.ai_service.time.sleep", lambda delay: None)

    assert create_service().generate(PROMPT) == "Recovered response"
    assert len(attempts) == 2
    assert PROMPT not in caplog.text


@pytest.mark.parametrize(
    ("json_result", "expected_category"),
    [
        (ValueError("invalid JSON"), "category=invalid_response"),
        (["not", "an", "object"], "category=invalid_response"),
        ({"response": None}, "category=invalid_response"),
        ({"response": "  "}, "category=empty_response"),
    ],
)
def test_invalid_or_empty_ollama_responses_are_logged_safely(
    monkeypatch,
    caplog,
    json_result,
    expected_category,
):
    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            if isinstance(json_result, Exception):
                raise json_result
            return json_result

    monkeypatch.setattr(
        "app.services.ai_service.httpx.post",
        lambda *args, **kwargs: FakeResponse(),
    )
    caplog.set_level(logging.WARNING, logger="app.services.ai_service")

    with pytest.raises(RuntimeError, match="AI assistant is currently unavailable"):
        create_service().generate(PROMPT)

    assert expected_category in caplog.text
    assert PROMPT not in caplog.text


def test_successful_ollama_response_is_returned(monkeypatch, caplog):
    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"response": "  The answer  "}

    monkeypatch.setattr(
        "app.services.ai_service.httpx.post",
        lambda *args, **kwargs: FakeResponse(),
    )

    assert create_service().generate(PROMPT) == "The answer"
    assert "Ollama generation failed" not in caplog.text


def test_remote_ollama_api_key_is_sent_without_being_logged(monkeypatch, caplog):
    captured = {}

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"response": "The answer"}

    def request(*args, **kwargs):
        captured.update(kwargs)
        return FakeResponse()

    monkeypatch.setattr("app.services.ai_service.httpx.post", request)
    service = create_service()
    service.api_key = "test-only-api-key-value"

    assert service.generate(PROMPT) == "The answer"
    assert captured["headers"] == {
        "Authorization": "Bearer test-only-api-key-value"
    }
    assert "test-only-api-key-value" not in caplog.text
