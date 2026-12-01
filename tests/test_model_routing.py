"""
Tests for local configuration files and task-based model routing.

These cover the personal configuration file, the per-role model mapping, the
model discovery helper and the routing rules in the agent brain.
"""

import json

import pytest

from agent.brain import AgentBrain
from agent.config import (
    MODEL_ROLES,
    Config,
    discover_models,
    find_config_file,
    load_config,
    load_config_file,
)


@pytest.fixture
def clean_env(monkeypatch):
    """Remove every configuration variable and point at an empty directory."""
    for name in (
        "AEGIS_CONFIG_FILE",
        "AEGIS_MODEL",
        "OLLAMA_MODEL",
        "OLLAMA_HOST",
        "AEGIS_MODEL_ROLE",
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


def _write_config(tmp_path, payload):
    path = tmp_path / "config.local.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_config_file_is_loaded(clean_env, tmp_path):
    path = _write_config(
        tmp_path,
        {
            "model": "qwen3:4b",
            "models": {"code": "qwen2.5-coder:7b"},
            "ollama_host": "http://ollama.internal:11434",
            "log_format": "text",
        },
    )
    clean_env.setenv("AEGIS_CONFIG_FILE", str(path))

    config = load_config()
    assert config.model == "qwen3:4b"
    assert config.models["code"] == "qwen2.5-coder:7b"
    assert config.ollama_host == "http://ollama.internal:11434"
    assert config.log_format == "text"
    assert config.config_file == path


def test_config_file_is_overridden_by_environment(clean_env, tmp_path):
    path = _write_config(tmp_path, {"model": "from-file", "ollama_host": "http://file:11434"})
    clean_env.setenv("AEGIS_CONFIG_FILE", str(path))
    clean_env.setenv("AEGIS_MODEL", "from-env")
    clean_env.setenv("OLLAMA_HOST", "http://env:11434")

    config = load_config()
    assert config.model == "from-env"
    assert config.ollama_host == "http://env:11434"


def test_config_file_can_set_the_api_token(clean_env, tmp_path):
    path = _write_config(tmp_path, {"api_token": "file-token"})
    clean_env.setenv("AEGIS_CONFIG_FILE", str(path))
    assert load_config().auth_required is True


def test_model_roles_from_environment_override_the_file(clean_env, tmp_path):
    path = _write_config(tmp_path, {"models": {"code": "file-model"}})
    clean_env.setenv("AEGIS_CONFIG_FILE", str(path))
    clean_env.setenv("AEGIS_MODEL_ROLE", "code=env-model,security=sec-model")

    config = load_config()
    assert config.models["code"] == "env-model"
    assert config.models["security"] == "sec-model"


def test_invalid_model_role_entries_are_ignored(clean_env):
    clean_env.setenv("AEGIS_MODEL_ROLE", "broken,code=ok-model")
    assert load_config().models == {"code": "ok-model"}


def test_comment_keys_are_ignored(clean_env, tmp_path):
    path = _write_config(tmp_path, {"_comment": "personal notes", "model": "m"})
    assert load_config_file(path) == {"model": "m"}


def test_unknown_keys_are_ignored(clean_env, tmp_path):
    path = _write_config(tmp_path, {"model": "m", "not_a_setting": 1})
    assert load_config_file(path) == {"model": "m"}


def test_invalid_models_section_is_ignored(clean_env, tmp_path):
    path = _write_config(tmp_path, {"models": "not-an-object"})
    assert load_config_file(path) == {}


def test_invalid_model_entries_are_dropped(clean_env, tmp_path):
    path = _write_config(tmp_path, {"models": {"code": "", "security": "ok", "bad": 5}})
    assert load_config_file(path)["models"] == {"security": "ok"}


def test_broken_config_file_does_not_crash(clean_env, tmp_path):
    path = tmp_path / "config.local.json"
    path.write_text("{not valid json", encoding="utf-8")
    assert load_config_file(path) == {}


def test_find_config_file_returns_none_when_absent(clean_env, tmp_path):
    clean_env.setenv("AEGIS_CONFIG_FILE", str(tmp_path / "missing.json"))
    assert find_config_file() is None


def test_model_for_falls_back_to_default(clean_env):
    config = Config(model="primary", models={"default": "fallback-model"})
    assert config.model_for("code") == "fallback-model"


def test_model_for_uses_the_primary_model(clean_env):
    config = Config(model="primary")
    assert config.model_for("code") == "primary"


def test_model_roles_covers_every_role(clean_env):
    config = Config(model="primary", models={"code": "code-model"})
    roles = config.model_roles()
    assert set(roles) == set(MODEL_ROLES)
    assert roles["code"] == "code-model"
    assert roles["security"] == "primary"


def test_redacted_masks_the_token_and_lists_models(clean_env):
    config = Config(model="m", models={"code": "c"}, api_token="secret-value")
    redacted = config.redacted()
    assert redacted["api_token"] == "set"
    assert "secret-value" not in json.dumps(redacted)
    assert redacted["models"]["code"] == "c"


def test_discover_models_handles_an_unreachable_server(clean_env):
    clean_env.setenv("OLLAMA_HOST", "http://127.0.0.1:1")
    assert discover_models("http://127.0.0.1:1", timeout=1) == []


def test_discover_models_parses_the_ollama_response(clean_env, monkeypatch):
    class _Response:
        @staticmethod
        def raise_for_status():
            return None

        @staticmethod
        def json():
            return {
                "models": [
                    {
                        "name": "qwen3:4b",
                        "size": 2 * 1024**3,
                        "capabilities": ["completion", "tools"],
                        "details": {"parameter_size": "4.0B", "context_length": 262144},
                    }
                ]
            }

    import requests

    monkeypatch.setattr(requests, "get", lambda *args, **kwargs: _Response())
    models = discover_models("http://localhost:11434")
    assert models[0]["name"] == "qwen3:4b"
    assert models[0]["parameters"] == "4.0B"
    assert models[0]["context_length"] == 262144
    assert "tools" in models[0]["capabilities"]
    assert models[0]["size_gb"] == 2.0


class _FakeTools:
    _dispatch = {}

    def set_llm(self, callback, role_callbacks=None):
        self.callback = callback
        self.role_callbacks = role_callbacks or {}


class _RoutingBrain(AgentBrain):
    """Brain stub that records which model each role resolves to."""

    def __init__(self, config):
        super().__init__(config=config, use_memory=False)
        self.tools = _FakeTools()

    def _check_ollama(self):
        return None


def test_brain_resolves_roles_from_the_configuration(clean_env):
    config = Config(model="primary", models={"code": "code-model", "security": "sec-model"})
    brain = _RoutingBrain(config)
    assert brain.model_for("code") == "code-model"
    assert brain.model_for("security") == "sec-model"
    assert brain.model_for("fast") == "primary"


def test_tool_results_route_to_the_matching_role():
    assert AgentBrain.role_for_tool("log_analyzer") == "security"
    assert AgentBrain.role_for_tool("vulnerability_explainer") == "security"
    assert AgentBrain.role_for_tool("dependency_scanner") == "security"
    assert AgentBrain.role_for_tool("code_reviewer") == "code"
    assert AgentBrain.role_for_tool("refactor_advisor") == "code"
    assert AgentBrain.role_for_tool("file_reader") == "default"
    assert AgentBrain.role_for_tool("command_runner") == "default"


def test_llm_for_returns_a_bound_callable(clean_env):
    config = Config(model="primary", models={"code": "code-model"})
    brain = _RoutingBrain(config)
    calls = []
    brain._call_llm = lambda message, role="default": calls.append(role) or "answer"
    assert brain.llm_for("code")("do something") == "answer"
    assert calls == ["code"]


def test_code_tools_use_the_code_model(clean_env):
    from agent.tools import ToolController

    config = Config(model="primary", models={"code": "code-model"})
    controller = ToolController(config=config)

    def code_llm(message):
        return "code answer"

    controller.set_llm(lambda message: "default answer", {"code": code_llm})

    advisor = controller.tools["refactor_advisor"]
    assert advisor.llm is code_llm


def test_empty_model_content_falls_back_to_the_reasoning_text(clean_env, monkeypatch):
    config = Config(model="qwen3:4b")
    brain = _RoutingBrain(config)

    class _Response:
        def __init__(self, payload):
            self._payload = payload

        def raise_for_status(self):
            return None

        def json(self):
            return self._payload

    responses = [
        _Response({"message": {"content": "", "thinking": "reasoning about the task"}}),
        _Response({"message": {"content": "", "thinking": "reasoning about the task"}}),
    ]
    calls = []

    import requests

    def _post(url, json=None, timeout=None):
        calls.append(json)
        return responses[min(len(calls) - 1, len(responses) - 1)]

    monkeypatch.setattr(requests, "post", _post)
    answer = brain._call_llm("hello")
    assert "reasoning about the task" in answer
    assert len(calls) == 2
    assert calls[1]["options"]["num_predict"] == 2048


def test_empty_response_is_reported(clean_env, monkeypatch):
    config = Config(model="qwen3:4b")
    brain = _RoutingBrain(config)

    class _Response:
        @staticmethod
        def raise_for_status():
            return None

        @staticmethod
        def json():
            return {"message": {"content": "   ", "thinking": ""}}

    import requests

    monkeypatch.setattr(requests, "post", lambda *args, **kwargs: _Response())
    assert "empty response" in brain._call_llm("hello")
