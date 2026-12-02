"""
Tests for dev/dependency_scanner.py, dev/sast_scanner.py, dev/refactor.py and
the tool controller dispatch.
"""

import json

import pytest

from aegisstack.agent.tools import ToolController
from aegisstack.dev.dependency_scanner import DependencyScanner
from aegisstack.dev.refactor import RefactorAdvisor
from aegisstack.dev.sast_scanner import SastScanner


@pytest.fixture
def scanner():
    return DependencyScanner()


def test_scans_requirements_file(scanner, tmp_path):
    requirements = tmp_path / "requirements.txt"
    requirements.write_text("requests==2.19.1\nflask==2.0.1\n")
    result = scanner.scan(str(tmp_path))
    assert "DEPENDENCY VULNERABILITY REPORT" in result
    assert "requests" in result
    assert "CVE-2018-18074" in result


def test_reports_clean_requirements(scanner, tmp_path):
    requirements = tmp_path / "requirements.txt"
    requirements.write_text("requests==2.32.3\nrich==13.7.1\n")
    result = scanner.scan(str(tmp_path))
    assert "No known vulnerable dependencies" in result


def test_scans_package_json(scanner, tmp_path):
    package = tmp_path / "package.json"
    package.write_text(json.dumps({"dependencies": {"lodash": "^4.17.20", "express": "^4.18.0"}}))
    result = scanner.scan(str(tmp_path))
    assert "lodash" in result
    assert "CVE-2021-23337" in result


def test_missing_manifest(scanner, tmp_path):
    result = scanner.scan(str(tmp_path))
    assert "No dependency manifest" in result


def test_missing_path(scanner):
    result = scanner.scan("/nonexistent/project")
    assert "❌" in result


def test_version_comparison(scanner):
    assert scanner._version_lt("2.19.1", "2.20.0") is True
    assert scanner._version_lt("2.31.0", "2.20.0") is False
    assert scanner._version_lt("1.0", "1.0.0") is False


def test_parse_requirements_ignores_comments(scanner, tmp_path):
    requirements = tmp_path / "requirements.txt"
    requirements.write_text("# comment\nrequests==2.19.1\n-r other.txt\n")
    packages = scanner._parse_requirements(str(requirements))
    assert "requests" in packages
    assert len(packages) == 1


@pytest.fixture
def sast():
    return SastScanner()


def test_sast_fallback_finds_issues(sast, tmp_path):
    source = tmp_path / "unsafe.py"
    source.write_text("import os\nos.system(user_input)\n")
    result = sast.scan(str(tmp_path), engine="semgrep")
    assert "STATIC APPLICATION SECURITY TESTING REPORT" in result
    assert "os.system" in result


def test_sast_reports_missing_path(sast):
    result = sast.scan("/nonexistent/path")
    assert "❌" in result


def test_sast_capabilities(sast):
    capabilities = sast.available_engines()
    assert "bandit" in capabilities
    assert "semgrep" in capabilities


@pytest.fixture
def advisor():
    return RefactorAdvisor()


def test_detects_long_function(advisor):
    body = "\n".join(f"    value_{i} = {i}" for i in range(60))
    code = f"def process():\n{body}\n    return value_0\n"
    result = advisor.analyze(code, "long.py")
    assert "REFACTORING REPORT" in result
    assert "process" in result


def test_detects_bare_except(advisor):
    code = "def risky():\n    try:\n        pass\n    except:\n        pass\n"
    result = advisor.analyze(code, "risky.py")
    assert "Bare except" in result


def test_detects_missing_docstring(advisor):
    code = "def public_function():\n    return 1\n"
    result = advisor.analyze(code, "public.py")
    assert "docstring" in result


def test_detects_long_parameter_list(advisor):
    code = "def many(a, b, c, d, e, f, g):\n    return a\n"
    result = advisor.analyze(code, "many.py")
    assert "parameters" in result


def test_clean_code_reports_no_issues(advisor):
    code = "def greet(name: str) -> str:\n" '    """Return a greeting."""\n' "    return f'Hello {name}'\n"
    result = advisor.analyze(code, "greet.py")
    assert "maintainable" in result or "No refactoring issues" in result


def test_empty_code(advisor):
    result = advisor.analyze("", "empty.py")
    assert "❌" in result


def test_llm_pass_appended(advisor):
    advisor.llm = lambda prompt: "1. Split the function.\n2. Add tests."
    code = "def process():\n    try:\n        pass\n    except:\n        pass\n"
    result = advisor.analyze(code, "x.py", use_llm=True)
    assert "AI REVIEW" in result
    assert "Split the function" in result


@pytest.fixture
def tools():
    return ToolController()


def test_all_documented_tools_registered(tools):
    expected = {
        "log_analyzer",
        "nmap_parser",
        "pcap_parser",
        "vulnerability_explainer",
        "password_checker",
        "code_reviewer",
        "code_generator",
        "test_generator",
        "project_scaffold",
        "dependency_scanner",
        "sast_scanner",
        "refactor_advisor",
        "report_exporter",
        "file_reader",
        "command_runner",
    }
    assert expected.issubset(set(tools._dispatch.keys()))


def test_unknown_tool_returns_error(tools):
    result = tools.run("does_not_exist")
    assert "Unknown tool" in result


def test_run_tool_dispatches(tools):
    result = tools.run("password_checker", password="password")
    assert "PASSWORD STRENGTH REPORT" in result


def test_run_tool_reports_parameter_errors(tools):
    result = tools.run("password_checker", unexpected_argument="x")
    assert "invalid parameters" in result
    assert "unexpected_argument" not in result


def test_run_tool_hides_internal_failures(tools, monkeypatch):
    class _Exploding:
        def explode(self, **params):
            raise RuntimeError("secret detail /etc/shadow")

    monkeypatch.setitem(tools.tools, "password_checker", _Exploding())
    monkeypatch.setitem(tools._dispatch, "password_checker", ("password_checker", "explode"))

    result = tools.run("password_checker", password="x")

    assert "failed" in result
    assert "secret detail" not in result
    assert "/etc/shadow" not in result


def test_list_tools_mentions_new_tools(tools):
    listing = tools.list_tools()
    assert "pcap_parser" in listing
    assert "dependency_scanner" in listing


def test_vector_search_output_is_readable(tools):
    tools.tools["vector_memory"].add("SSH brute force pattern", {"source": "note"})
    result = tools.run("vector_search", query="brute force")
    assert "Vector memory matches" in result
