"""A provider key in the configured URL must never leave the application."""

import io
import logging

import httpx
import pytest
from pydantic import ValidationError

from app.config import Settings
from app.logging_config import JsonFormatter, RedactSecrets, secret_parts
from tests.conftest import HTML_ERROR, search_body

KEY = "test-key-0123456789-abcdefghijklmnop"
URL = f"https://overpass.test/v1/{KEY}/interpreter"


@pytest.fixture
def written(monkeypatch):
    """Everything the application's log handler writes."""
    stream = io.StringIO()
    for handler in logging.getLogger("localleaf").handlers:
        if isinstance(handler.formatter, JsonFormatter):
            monkeypatch.setattr(handler, "stream", stream)
    return stream


@pytest.mark.parametrize(
    "reply",
    [
        RuntimeError(f"unexpected failure for {URL}"),
        httpx.InvalidURL(f"bad address {URL}"),
        httpx.ConnectError(f"cannot connect to {URL}"),
        httpx.ReadTimeout(f"timed out: {URL}"),
        httpx.Response(401, json={"error": f"key {KEY} is not valid"}),
        httpx.Response(429, text=f"quota used for {KEY}"),
        httpx.Response(503, text=HTML_ERROR + KEY),
        httpx.Response(200, text=f"<html>{KEY}</html>"),
        httpx.Response(200, json={"elements": [], "remark": f"runtime error: {KEY}"}),
    ],
)
def test_key_is_absent_from_logs_and_responses(client_for, settings, providers, written, reply):
    providers.overpass = [reply]
    secret = Settings(_env_file=None, overpass_url=URL).overpass_url
    with client_for(settings.model_copy(update={"overpass_url": secret})) as client:
        response = client.post("/api/search", json=search_body())
    assert str(providers.requests[0].url) == URL
    assert response.status_code >= 429
    assert KEY not in response.text + str(response.headers)
    assert "provider request" in written.getvalue() or response.status_code == 500
    assert KEY not in written.getvalue()


def test_unexpected_errors_keep_a_useful_redacted_traceback(
    client_for, settings, providers, written
):
    providers.overpass = [RuntimeError(f"failed for {URL}")]
    secret = Settings(_env_file=None, overpass_url=URL).overpass_url
    with client_for(settings.model_copy(update={"overpass_url": secret})) as client:
        client.post("/api/search", json=search_body())
    assert "/v1/[redacted]/interpreter" in written.getvalue()
    assert "Traceback" in written.getvalue()


def test_key_is_absent_from_printed_settings_and_startup_errors():
    settings = Settings(_env_file=None, overpass_url=URL)
    assert KEY not in repr(settings) + str(settings) + settings.model_dump_json()
    with pytest.raises(ValidationError) as caught:
        Settings(_env_file=None, overpass_url=URL, overpass_max_concurrency=0)
    assert KEY not in str(caught.value)


def test_server_messages_are_redacted():
    record = logging.LogRecord("uvicorn.error", 40, "", 0, "calling %s", (URL,), None)
    RedactSecrets(secret_parts(URL)).filter(record)
    assert record.getMessage() == "calling https://overpass.test/v1/[redacted]/interpreter"


def test_finds_keys_wherever_a_provider_expects_them():
    assert secret_parts(f"https://host.test/api?key={KEY}") == {KEY}
    assert secret_parts(f"https://user:{KEY}@host.test/api") == {KEY}
    assert secret_parts("https://overpass.private.coffee/api/interpreter") == set()
