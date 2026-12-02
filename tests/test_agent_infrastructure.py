"""
Tests for the agent infrastructure: reporter, vector memory, knowledge base,
alerts, monitor and the brain's tool-call parsing.
"""

import os

import pytest

from aegisstack.agent.alerts import CompositeNotifier, FileNotifier, build_notifiers
from aegisstack.agent.brain import AgentBrain
from aegisstack.agent.knowledge_base import ProjectKnowledgeBase
from aegisstack.agent.memory import MemoryManager
from aegisstack.agent.monitor import LogMonitor
from aegisstack.agent.reporter import ReportExporter
from aegisstack.agent.vector_memory import VectorMemory


@pytest.fixture
def exporter(tmp_path):
    return ReportExporter(output_dir=str(tmp_path / "reports"))


def test_export_creates_all_formats(exporter):
    results = exporter.export("SECURITY REPORT\nSSH Brute Force", title="Test", formats=["md", "html", "pdf"])
    assert len(results) == 3
    for result in results:
        assert "error" not in result
        assert os.path.isfile(result["path"])


def test_markdown_export_content(exporter):
    results = exporter.export("Threat detected", title="My Report", report_type="log", formats=["md"])
    with open(results[0]["path"], encoding="utf-8") as f:
        content = f.read()
    assert "# My Report" in content
    assert "Threat detected" in content


def test_html_export_is_self_contained(exporter):
    results = exporter.export("<script>alert(1)</script>", title="XSS", formats=["html"])
    with open(results[0]["path"], encoding="utf-8") as f:
        content = f.read()
    escaped = "&lt;script&gt;"
    assert "<script>alert(1)</script>" not in content
    assert escaped in content
    assert "https://" not in content


def test_pdf_export_is_valid(exporter):
    results = exporter.export("PDF body", title="PDF Report", formats=["pdf"])
    with open(results[0]["path"], "rb") as f:
        data = f.read()
    assert data.startswith(b"%PDF-")
    assert data.rstrip().endswith(b"%%EOF")
    assert b"PDF Report" in data


def test_pdf_handles_long_lines(exporter):
    results = exporter.export("x" * 500, title="Long", formats=["pdf"])
    with open(results[0]["path"], "rb") as f:
        data = f.read()
    assert data.startswith(b"%PDF-")


def test_export_rejects_unknown_format(exporter):
    results = exporter.export("body", formats=["docx"])
    assert "error" in results[0]


def test_export_empty_content(exporter):
    results = exporter.export("")
    assert "error" in results[0]


def test_export_basename_cannot_escape_the_report_directory(exporter, tmp_path):
    outside = tmp_path / "escaped.md"
    results = exporter.export("body", basename="../../escaped", formats=["md"])

    assert "error" in results[0]
    assert not outside.exists()
    assert not list(tmp_path.glob("escaped.md"))


def test_export_basename_stays_inside_the_report_directory(exporter):
    results = exporter.export("body", basename="incident-42", formats=["md"])

    assert "error" not in results[0]
    assert os.path.dirname(results[0]["path"]) == exporter.output_dir
    assert os.path.basename(results[0]["path"]) == "incident-42.md"


def test_list_reports(exporter):
    exporter.export("one", title="A", formats=["md"])
    exporter.export("two", title="B", formats=["md"])
    reports = exporter.list_reports()
    assert len(reports) == 2


@pytest.fixture
def vector_memory(tmp_path):
    return VectorMemory(index_path=str(tmp_path / "vector_index.json"))


def test_vector_memory_add_and_search(vector_memory):
    vector_memory.add("SSH brute force detection from the authentication log", {"source": "note"})
    vector_memory.add("Flask REST API template with rate limiting", {"source": "note"})
    results = vector_memory.search("ssh brute force")
    assert results
    assert "brute force" in results[0]["text"].lower()


def test_vector_memory_persists(tmp_path):
    path = str(tmp_path / "vector_index.json")
    first = VectorMemory(index_path=path)
    first.add("remember the firewall rule", {"source": "note"})
    first.save()

    second = VectorMemory(index_path=path)
    assert second.stats()["documents"] == 1
    assert second.search("firewall")


def test_vector_memory_empty_query(vector_memory):
    assert vector_memory.search("") == []


def test_vector_memory_backend_info(vector_memory):
    assert vector_memory.backend_info()
    assert vector_memory.stats()["backend"] in ("builtin", "faiss", "chroma")


def test_vector_memory_get_and_remove(vector_memory):
    doc_id = vector_memory.add("firewall rule for ssh", {"source": "note"})
    assert vector_memory.get(doc_id)["text"] == "firewall rule for ssh"
    removed = vector_memory.remove(doc_id)
    assert removed is True
    assert vector_memory.get(doc_id) is None
    removed_again = vector_memory.remove(doc_id)
    assert removed_again is False


def test_vector_memory_clear(vector_memory):
    vector_memory.add("something")
    vector_memory.clear()
    assert vector_memory.stats()["documents"] == 0
    assert vector_memory.search("something") == []


def test_vector_memory_rejects_empty_text(vector_memory):
    assert vector_memory.add("") == -1


def test_vector_memory_hash_vector_is_deterministic(vector_memory):
    first = vector_memory._hash_vector("firewall rule")
    second = vector_memory._hash_vector("firewall rule")
    assert first == second
    assert len(first) == vector_memory.dim
    assert round(sum(value * value for value in first), 4) == 1.0


def test_vector_memory_summary(vector_memory):
    vector_memory.add("note")
    assert "Vector Memory" in vector_memory.summary()


def test_knowledge_base_index_and_search(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    (project / "app.py").write_text(
        "def connect_to_database(host, port):\n"
        "    '''Connect to the postgres database.'''\n"
        "    return (host, port)\n"
    )

    kb = ProjectKnowledgeBase(vector_memory=VectorMemory(index_path=str(tmp_path / "index.json")))
    result = kb.index_project(str(project))
    assert result["indexed_files"] == 1
    assert result["chunks"] >= 1

    matches = kb.search("postgres database connection")
    assert matches
    assert "app.py" in matches[0]["metadata"]["source"]

    answer = kb.ask("postgres")
    assert "app.py" in answer


def test_knowledge_base_missing_directory(tmp_path):
    kb = ProjectKnowledgeBase(vector_memory=VectorMemory(index_path=str(tmp_path / "index.json")))
    result = kb.index_project(str(tmp_path / "missing"))
    assert "error" in result


@pytest.fixture
def memory(tmp_path):
    return MemoryManager(db_path=str(tmp_path / "memory.db"))


def test_memory_logs_actions(memory):
    memory.log_action("command_runner", "whoami", "ok")
    actions = memory.get_actions()
    assert len(actions) == 1
    assert actions[0]["action"] == "command_runner"


def test_memory_saves_summaries(memory):
    memory.save_summary("Earlier discussion about SSH hardening", 12)
    summary = memory.get_latest_summary()
    assert summary["message_count"] == 12
    assert "SSH" in summary["content"]


def test_memory_stats_include_new_tables(memory):
    stats = memory.stats()
    assert "actions" in stats
    assert "summaries" in stats


def test_memory_saves_and_reads_reports(memory):
    memory.save_report("log_analyzer", "report body", title="auth.log")
    reports = memory.get_reports()
    assert reports[0]["type"] == "log_analyzer"
    assert reports[0]["content"] == "report body"

    filtered = memory.get_reports(report_type="log_analyzer")
    assert len(filtered) == 1
    assert memory.get_reports(report_type="other") == []


def test_memory_saves_and_reads_messages(memory):
    memory.save_message("user", "hello")
    memory.save_message("assistant", "hi there")
    messages = memory.get_recent_messages(limit=10)
    assert [m["role"] for m in messages] == ["user", "assistant"]
    assert memory.get_recent_messages(limit=1)[0]["content"] == "hi there"


def test_memory_clears_messages(memory):
    memory.save_message("user", "hello")
    memory.clear_messages()
    assert memory.get_recent_messages() == []


def test_memory_notes(memory):
    memory.set_note("firewall", "allow 22")
    assert memory.get_note("firewall") == "allow 22"
    memory.set_note("firewall", "allow 22 only from VPN")
    assert memory.get_note("firewall") == "allow 22 only from VPN"
    assert memory.get_note("missing") is None


def test_memory_creates_parent_directory(tmp_path):
    nested = tmp_path / "a" / "b" / "memory.db"
    manager = MemoryManager(db_path=str(nested))
    manager.save_message("user", "x")
    assert nested.exists()


def test_file_notifier_writes_alert(tmp_path):
    path = tmp_path / "alerts.log"
    notifier = FileNotifier(str(path))
    assert notifier.send("Threat", "SSH brute force", "HIGH") is True
    assert path.exists()
    assert "SSH brute force" in path.read_text()


def test_build_notifiers_from_spec(tmp_path):
    notifier = build_notifiers(f"file:{tmp_path / 'a.log'},console")
    assert isinstance(notifier, CompositeNotifier)
    assert len(notifier.notifiers) == 2


def test_build_notifiers_defaults_to_console():
    notifier = build_notifiers("")
    assert len(notifier.notifiers) == 1


def test_monitor_detects_new_threat(tmp_path):
    log_file = tmp_path / "auth.log"
    log_file.write_text("Jan 15 14:00:00 server sshd[1]: Accepted publickey for ubuntu from 10.0.0.1 port 22\n")

    monitor = LogMonitor()
    first = monitor.check_once([str(log_file)])
    assert first["alerts"] == []

    with open(log_file, "a") as f:
        f.write("Jan 15 14:01:22 server sshd[1234]: Failed password for root from 192.168.1.100 port 22 ssh2\n")

    second = monitor.check_once([str(log_file)])
    assert second["alerts"]
    assert "SSH Brute Force" in second["alerts"][0]["threat"]


def test_monitor_accepts_single_path(tmp_path):
    log_file = tmp_path / "auth.log"
    log_file.write_text("nothing interesting\n")
    monitor = LogMonitor()
    assert monitor.check_once(str(log_file))["alerts"] == []


def test_monitor_handles_multibyte_content(tmp_path):
    log_file = tmp_path / "auth.log"
    log_file.write_text("système démarré — aucun problème\n", encoding="utf-8")

    monitor = LogMonitor()
    first = monitor.check_once([str(log_file)])
    assert first["alerts"] == []

    with open(log_file, "a", encoding="utf-8") as f:
        f.write("🔴 Failed password for root from 192.168.1.55 port 22 ssh2\n")

    second = monitor.check_once([str(log_file)])
    assert second["alerts"]
    assert "SSH Brute Force" in second["alerts"][0]["threat"]


def test_monitor_reset(tmp_path):
    log_file = tmp_path / "auth.log"
    log_file.write_text("line\n")
    monitor = LogMonitor()
    monitor.check_once([str(log_file)])
    monitor.reset()
    assert monitor.positions == {}


def test_parse_tool_call_plain_json():
    brain = AgentBrain.__new__(AgentBrain)
    call = brain._parse_tool_call('{"tool": "log_analyzer", "params": {"file_path": "a.log"}}')
    assert call["tool"] == "log_analyzer"
    assert call["params"]["file_path"] == "a.log"


def test_parse_tool_call_with_nested_params():
    brain = AgentBrain.__new__(AgentBrain)
    response = 'Sure!\n```json\n{"tool": "code_generator", "params": {"meta": {"a": 1}, "language": "python"}}\n```'
    call = brain._parse_tool_call(response)
    assert call["tool"] == "code_generator"
    assert call["params"]["language"] == "python"


def test_parse_tool_call_ignores_plain_text():
    brain = AgentBrain.__new__(AgentBrain)
    assert brain._parse_tool_call("Just a normal answer with braces {like this}") is None


def test_parse_tool_call_none():
    brain = AgentBrain.__new__(AgentBrain)
    assert brain._parse_tool_call("") is None
