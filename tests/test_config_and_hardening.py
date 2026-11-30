"""
Tests for configuration handling and the hardened web dashboard.

These tests cover the production controls added to the dashboard:
authentication, security headers, rate limiting, upload limits, health
probes and structured logging.
"""

import json
import logging

import pytest

from agent.config import (
    JsonFormatter,
    TextFormatter,
    configure_logging,
    get_config,
    load_config,
    reload_config,
)


@pytest.fixture(autouse=True)
def reset_config_cache():
    """Ensure each test starts with a clean configuration cache."""
    reload_config()
    yield
    reload_config()


@pytest.fixture
def clean_env(monkeypatch):
    """Remove every configuration variable from the environment."""
    for name in (
        "AEGIS_MODEL",
        "OLLAMA_MODEL",
        "OLLAMA_HOST",
        "AEGIS_DATA_DIR",
        "AEGIS_REPORTS_DIR",
        "AEGIS_API_TOKEN",
        "AEGIS_CORS_ORIGINS",
        "AEGIS_MAX_UPLOAD_BYTES",
        "AEGIS_RATE_LIMIT_PER_MINUTE",
        "LOG_LEVEL",
        "AEGIS_LOG_FORMAT",
        "AEGIS_LOG_FILE",
        "AEGIS_HOST",
        "AEGIS_PORT",
    ):
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def test_defaults_are_safe(clean_env):
    config = load_config()
    assert config.model == "llama3"
    assert config.ollama_host == "http://localhost:11434"
    assert config.host == "127.0.0.1"
    assert config.api_token is None
    assert config.auth_required is False


def test_environment_overrides(clean_env, tmp_path):
    clean_env.setenv("AEGIS_MODEL", "codellama")
    clean_env.setenv("OLLAMA_HOST", "http://ollama.internal:11434")
    clean_env.setenv("AEGIS_API_TOKEN", "s3cret")
    clean_env.setenv("AEGIS_MAX_UPLOAD_BYTES", "2048")
    clean_env.setenv("AEGIS_RATE_LIMIT_PER_MINUTE", "5")
    clean_env.setenv("AEGIS_CORS_ORIGINS", "https://a.example, https://b.example")

    config = load_config()
    assert config.model == "codellama"
    assert config.ollama_host == "http://ollama.internal:11434"
    assert config.auth_required is True
    assert config.max_upload_bytes == 2048
    assert config.rate_limit_per_minute == 5
    assert config.cors_origins == ["https://a.example", "https://b.example"]


def test_invalid_integer_falls_back(clean_env):
    clean_env.setenv("AEGIS_MAX_UPLOAD_BYTES", "not-a-number")
    assert load_config().max_upload_bytes == 5 * 1024 * 1024


def test_upload_limit_has_a_floor(clean_env):
    clean_env.setenv("AEGIS_MAX_UPLOAD_BYTES", "10")
    assert load_config().max_upload_bytes == 5 * 1024 * 1024


def test_overrides_take_precedence(clean_env):
    config = load_config({"model": "llama3.1", "port": 9000})
    assert config.model == "llama3.1"
    assert config.port == 9000


def test_unknown_override_is_rejected(clean_env):
    with pytest.raises(AttributeError):
        load_config({"not_a_real_option": 1})


def test_token_is_redacted(clean_env):
    clean_env.setenv("AEGIS_API_TOKEN", "topsecret")
    redacted = load_config().redacted()
    assert redacted["api_token"] == "set"
    assert "topsecret" not in json.dumps(redacted)


def test_config_paths(clean_env, tmp_path):
    clean_env.setenv("AEGIS_DATA_DIR", str(tmp_path / "state"))
    config = load_config()
    assert config.memory_db_path == tmp_path / "state" / "memory.db"
    assert config.vector_index_path == tmp_path / "state" / "vector_index.json"


def test_get_config_is_cached(clean_env):
    assert get_config() is get_config()


def test_json_formatter_emits_one_object(caplog):
    record = logging.LogRecord("aegis", logging.INFO, __file__, 1, "hello", None, None)
    record.request_id = "abc123"
    record.event = "request"
    payload = json.loads(JsonFormatter().format(record))
    assert payload["message"] == "hello"
    assert payload["level"] == "INFO"
    assert payload["request_id"] == "abc123"


def test_text_formatter_includes_extras():
    record = logging.LogRecord("aegis", logging.INFO, __file__, 1, "hello", None, None)
    record.event = "request"
    record.status_code = 200
    output = TextFormatter("%(message)s").format(record)
    assert "hello" in output
    assert "status_code=200" in output


def test_configure_logging_writes_json_to_file(clean_env, tmp_path):
    log_file = tmp_path / "logs" / "aegis.log"
    clean_env.setenv("AEGIS_LOG_FILE", str(log_file))
    config = load_config()
    root = configure_logging(config, force=True)
    try:
        logging.getLogger("aegis.test").info("hello", extra={"event": "test"})
    finally:
        for handler in list(root.handlers):
            handler.close()
            root.removeHandler(handler)
    payload = json.loads(log_file.read_text().splitlines()[0])
    assert payload["message"] == "hello"


def test_log_format_falls_back_to_json(clean_env):
    clean_env.setenv("AEGIS_LOG_FORMAT", "xml")
    assert load_config().log_format == "json"


class _ApiBrain:
    """Minimal brain stub for exercising the HTTP API."""

    model = "test-model"
    memory = None
    conversation_history = []

    class _Tools:
        _dispatch = {"log_analyzer": 1}

    tools = _Tools()

    def chat(self, message):
        return f"echo: {message}"

    def run_tool(self, name, **params):
        return "OK"


def _build_client(config_overrides=None):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient
    from web.app import create_app

    config = load_config(config_overrides or {})
    try:
        return TestClient(create_app(brain=_ApiBrain(), config=config))
    except (ImportError, RuntimeError) as error:  # pragma: no cover
        pytest.skip(f"starlette test client unavailable: {error}")


@pytest.fixture
def client():
    return _build_client()


@pytest.fixture
def auth_client():
    return _build_client({"api_token": "test-token"})


def test_security_headers_are_present(client):
    response = client.get("/")
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "no-referrer"
    assert "default-src 'self'" in response.headers["Content-Security-Policy"]
    assert "frame-ancestors 'none'" in response.headers["Content-Security-Policy"]


def test_request_id_is_returned(client):
    response = client.get("/health")
    assert response.headers.get("X-Request-ID")


def test_api_responses_are_not_cached(client):
    response = client.get("/api/tools")
    assert response.headers["Cache-Control"] == "no-store"


def test_ready_probe(client):
    response = client.get("/ready")
    assert response.status_code == 200
    assert response.json()["status"] == "ready"


def test_version_endpoint(client):
    payload = client.get("/api/version").json()
    assert payload["name"] == "hybrid-ai-agent"
    assert payload["auth_required"] is False


def test_static_assets_are_served_locally(client):
    css = client.get("/static/app.css")
    js = client.get("/static/app.js")
    assert css.status_code == 200
    assert js.status_code == 200


def test_authentication_required_when_token_configured(auth_client):
    assert auth_client.get("/api/tools").status_code == 401


def test_missing_token_is_rejected(auth_client):
    response = auth_client.get("/api/tools", headers={"Authorization": "Basic abc"})
    assert response.status_code == 401


def test_invalid_token_is_rejected(auth_client):
    response = auth_client.get("/api/tools", headers={"Authorization": "Bearer wrong"})
    assert response.status_code == 403


def test_valid_token_is_accepted(auth_client):
    response = auth_client.get("/api/tools", headers={"Authorization": "Bearer test-token"})
    assert response.status_code == 200


def test_upload_larger_than_limit_is_rejected():
    client = _build_client({"max_upload_bytes": 1024})
    payload = b"a" * 4096
    response = client.post(
        "/api/analyze-log",
        files={"file": ("big.log", payload, "text/plain")},
    )
    assert response.status_code == 413


def test_rate_limit_returns_429():
    client = _build_client({"rate_limit_per_minute": 2})
    assert client.get("/api/tools").status_code == 200
    assert client.get("/api/tools").status_code == 200
    assert client.get("/api/tools").status_code == 429


def test_rate_limiter_can_be_disabled():
    client = _build_client({"rate_limit_per_minute": 0})
    for _ in range(5):
        assert client.get("/api/tools").status_code == 200


def test_rate_limiter_resets():
    from web.app import RateLimiter

    limiter = RateLimiter(limit_per_minute=1)
    assert limiter.allow("client") is True
    assert limiter.allow("client") is False
    limiter.reset()
    assert limiter.allow("client") is True


def test_rate_limiter_allows_when_limit_is_zero():
    from web.app import RateLimiter

    limiter = RateLimiter(limit_per_minute=0)
    assert limiter.allow("client") is True
    assert limiter.allow("client") is True


def test_cors_headers_are_absent_by_default(client):
    response = client.get("/api/tools", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in response.headers


def test_cors_is_enabled_for_configured_origins():
    client = _build_client({"cors_origins": ["https://trusted.example"]})
    response = client.get("/api/tools", headers={"Origin": "https://trusted.example"})
    assert response.headers.get("access-control-allow-origin") == "https://trusted.example"


def test_probes_support_head_requests(client):
    assert client.head("/health").status_code == 200
    assert client.head("/ready").status_code == 200
    assert client.head("/").status_code == 200
