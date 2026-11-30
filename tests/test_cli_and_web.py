"""
Tests for the CLI layer and the optional web dashboard helpers.
"""


import os


import pytest


from agent.brain import AgentBrain
from ui.cli import CLI
from ui.voice import VoiceInterface


class FakeBrain(AgentBrain):
    """Brain stub that records tool calls instead of contacting Ollama."""

    def __init__(self):
        self.model = "test-model"
        self.memory = None
        self.conversation_history = []
        self.confirm_callback = None
        self.tools = _FakeTools()
        self.calls = []

    def run_tool(self, tool_name, **params):
        self.calls.append((tool_name, params))
        return f"ran {tool_name}"

    def chat(self, message):
        self.calls.append(("chat", {"message": message}))
        return "answer"


class _FakeTools:
    def __init__(self):
        self.tools = {
            "project_scaffold": _FakeScaffold(),
            "system": _FakeSystem(),
            "log_monitor": _FakeMonitor(),
            "vector_memory": _FakeVectorMemory(),
            "knowledge_base": _FakeKnowledgeBase(),
        }

    def list_tools(self):
        return "tools"


class _FakeScaffold:
    def list_types(self):
        return "types"


class _FakeSystem:
    def requires_confirmation(self, command):
        return command.startswith("cat")


class _FakeMonitor:
    def watch(self, paths, interval=5, iterations=None):
        return None


class _FakeVectorMemory:
    def __init__(self):
        self.saved = False

    def add(self, text, metadata=None):
        return 0

    def save(self):
        self.saved = True


class _FakeKnowledgeBase:
    def ask(self, question):
        return f"answer for {question}"


@pytest.fixture
def cli():
    brain = FakeBrain()
    return CLI(brain), brain


def test_help_lists_new_commands(cli, capsys):
    interface, _ = cli
    assert interface._handle_builtin("help") is True
    output = capsys.readouterr().out
    assert "cve" in output
    assert "monitor" in output
    assert "export" in output


def test_analyze_command(cli):
    interface, brain = cli
    assert interface._handle_builtin("analyze /var/log/auth.log") is True
    assert brain.calls[0][0] == "log_analyzer"


def test_cve_command(cli):
    interface, brain = cli
    assert interface._handle_builtin("cve CVE-2021-44228 --live") is True
    name, params = brain.calls[0]
    assert name == "vulnerability_explainer"
    assert params["live"] is True


def test_pcap_command(cli):
    interface, brain = cli
    assert interface._handle_builtin("pcap capture.txt") is True
    assert brain.calls[0][0] == "pcap_parser"


def test_deps_command(cli):
    interface, brain = cli
    assert interface._handle_builtin("deps .") is True
    assert brain.calls[0][0] == "dependency_scanner"


def test_sast_command(cli):
    interface, brain = cli
    assert interface._handle_builtin("sast src bandit") is True
    name, params = brain.calls[0]
    assert name == "sast_scanner"
    assert params["engine"] == "bandit"


def test_refactor_command(cli, tmp_path):
    interface, brain = cli
    source = tmp_path / "a.py"
    source.write_text("print('x')\n")
    assert interface._handle_builtin(f"refactor {source}") is True
    assert brain.calls[0][0] == "refactor_advisor"


def test_remember_command_saves_vector_index(cli):
    interface, brain = cli
    assert interface._handle_builtin("remember firewall rules") is True
    assert brain.tools.tools["vector_memory"].saved is True


def test_ask_command(cli):
    interface, brain = cli
    assert interface._handle_builtin("ask where is auth handled") is True


def test_unknown_command_is_not_handled(cli):
    interface, _ = cli
    assert interface._handle_builtin("what is log4shell") is False


def test_read_command(cli):
    interface, brain = cli
    assert interface._handle_builtin("read /etc/hostname") is True
    assert brain.calls[0][0] == "file_reader"


def test_generate_command(cli):
    interface, brain = cli
    assert interface._handle_builtin("generate python a tool") is True
    name, params = brain.calls[0]
    assert name == "code_generator"
    assert params["language"] == "python"


def test_tests_command(cli, tmp_path):
    interface, brain = cli
    source = tmp_path / "mod.py"
    source.write_text("def f():\n    return 1\n")
    assert interface._handle_builtin(f"tests {source}") is True
    assert brain.calls[0][0] == "test_generator"


def test_nmap_command_with_paste(cli):
    interface, brain = cli
    assert interface._handle_builtin("nmap Nmap scan report for 10.0.0.1") is True
    name, params = brain.calls[0]
    assert name == "nmap_parser"
    assert "raw_output" in params


def test_scaffold_command_without_name(cli, capsys):
    interface, _ = cli
    assert interface._handle_builtin("scaffold") is True
    assert "Usage" in capsys.readouterr().out


def test_export_command_with_missing_file(cli, capsys):
    interface, _ = cli
    assert interface._handle_builtin("export /nonexistent/file.md") is True
    assert "not found" in capsys.readouterr().out.lower()


def test_export_command_with_file(cli, tmp_path):
    interface, brain = cli
    report = tmp_path / "report.md"
    report.write_text("threat summary")
    assert interface._handle_builtin(f"export {report}") is True
    name, params = brain.calls[0]
    assert name == "report_exporter"
    assert params["content"] == "threat summary"
    assert "md" in params["formats"]


def test_memory_command_without_memory(cli, capsys):
    interface, _ = cli
    assert interface._handle_builtin("memory") is True
    assert "disabled" in capsys.readouterr().out.lower()


def test_reports_command_without_memory(cli, capsys):
    interface, _ = cli
    assert interface._handle_builtin("reports") is True
    assert "disabled" in capsys.readouterr().out.lower()


def test_clear_command(cli):
    interface, _ = cli
    assert interface._handle_builtin("clear") is True


def test_reset_command(cli):
    interface, _ = cli
    assert interface._handle_builtin("reset") is True


def test_run_command_cancelled_by_user(cli, monkeypatch):
    interface, brain = cli
    monkeypatch.setattr(interface, "_confirm_action", lambda command: False)
    assert interface._handle_builtin("run cat /etc/shadow") is True
    assert brain.calls == []


def test_run_command_approved_by_user(cli, monkeypatch):
    interface, brain = cli
    monkeypatch.setattr(interface, "_confirm_action", lambda command: True)
    assert interface._handle_builtin("run cat /etc/hostname") is True
    name, params = brain.calls[0]
    assert name == "command_runner"
    assert params["confirmed"] is True


def test_exit_command_stops_loop(cli):
    interface, _ = cli
    interface.running = True
    assert interface._handle_builtin("exit") is True
    assert interface.running is False


def test_cli_sets_confirmation_callback(cli):
    interface, brain = cli
    assert callable(brain.confirm_callback)


def test_voice_summary_mentions_install():
    summary = VoiceInterface().summary()
    assert "Voice Interface" in summary
    assert "pip install" in summary


def test_web_dashboard_reports_missing_dependencies():
    from web import app as web_app

    if web_app.is_available():
        pytest.skip("web dependencies installed")
    with pytest.raises(RuntimeError) as error:
        web_app.create_app()
    assert "pip install fastapi" in str(error.value)


def test_web_template_is_local():
    from web.app import load_template

    template = load_template()
    assert "<!DOCTYPE html>" in template
    assert "https://" not in template
    assert os.path.exists(os.path.join("web", "templates", "index.html"))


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
        if name == "log_analyzer":
            return "LOG REPORT\nSSH Brute Force [HIGH]"
        if name == "code_reviewer":
            return "CODE REVIEW REPORT\nCRITICAL: eval() usage"
        return "OK"


@pytest.fixture
def client():
    pytest.importorskip("fastapi")

    from fastapi.testclient import TestClient
    from web.app import create_app

    try:
        return TestClient(create_app(brain=_ApiBrain()))
    except (ImportError, RuntimeError) as error:
        pytest.skip(f"starlette test client unavailable: {error}")


def test_web_index_page(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Hybrid AI Agent" in response.text


def test_web_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_web_chat(client):
    response = client.post("/api/chat", json={"message": "hello"})
    assert response.status_code == 200
    assert response.json()["response"] == "echo: hello"


def test_web_chat_requires_message(client):
    assert client.post("/api/chat", json={}).status_code == 400


def test_web_log_upload(client):
    response = client.post(
        "/api/analyze-log",
        files={"file": ("auth.log", b"Jan 15 sshd: Failed password for root from 1.2.3.4", "text/plain")},
    )
    assert response.status_code == 200
    assert "SSH Brute Force" in response.json()["report"]


def test_web_code_upload(client):
    response = client.post(
        "/api/review-code",
        files={"file": ("app.py", b"eval(user_input)\n", "text/plain")},
    )
    assert response.status_code == 200
    assert "REPORT" in response.json()["report"]


def test_web_tools_and_stats(client):
    assert client.get("/api/tools").json()["tools"]
    stats = client.get("/api/stats").json()
    assert stats["model"] == "test-model"
