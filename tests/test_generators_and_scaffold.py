"""
Tests for dev/code_generator.py, dev/test_generator.py, dev/project_scaffold.py
and the main entry point.
"""

import json
import os
import sys

import pytest

from aegisstack.dev.code_generator import CodeGenerator
from aegisstack.dev.project_scaffold import ProjectScaffold
from aegisstack.dev.test_generator import TestGenerator, extract_js_functions, extract_python_functions


@pytest.fixture
def generator():
    return CodeGenerator()


def test_generates_python_template(generator):
    result = generator.generate("python", "A demo tool")
    assert "```python" in result
    assert "A demo tool" in result


def test_generates_flask_template(generator):
    result = generator.generate("python", "API", template_type="flask_api")
    assert "from flask import Flask" in result


def test_generates_express_template(generator):
    result = generator.generate("javascript", "API", template_type="express_api")
    assert "express" in result
    assert "helmet" in result


def test_generates_c_template(generator):
    result = generator.generate("c", "tool")
    assert "```c" in result
    assert "strncpy" in result


def test_unsupported_language(generator):
    result = generator.generate("cobol", "x")
    assert "not supported" in result


def test_unknown_template_falls_back(generator):
    result = generator.generate("python", "x", template_type="does-not-exist")
    assert "```python" in result


def test_list_templates(generator):
    listing = generator.list_templates()
    assert "Python" in listing
    assert "flask_api" in listing


@pytest.fixture
def test_gen():
    return TestGenerator()


def test_generates_python_tests(test_gen):
    code = "def add(a, b):\n    return a + b\n\ndef subtract(a, b):\n    return a - b\n"
    result = test_gen.generate(code, filename="calc.py")
    assert "```python" in result
    assert "test_add_basic" in result
    assert "test_subtract_basic" in result


def test_generates_jest_tests(test_gen):
    code = "function add(a, b) { return a + b; }\nconst mul = (a, b) => a * b;\n"
    result = test_gen.generate(code, filename="calc.js")
    assert "```javascript" in result
    assert "describe(" in result


def test_unsupported_language_test_gen(test_gen):
    result = test_gen.generate("int main() { return 0; }", filename="main.c")
    assert "not yet supported" in result


def test_empty_code_test_gen(test_gen):
    assert "❌" in test_gen.generate("")


def test_extract_python_functions():
    assert extract_python_functions("def a():\n    pass\n") == ["a"]


def test_extract_js_functions():
    names = extract_js_functions("function a() {}\nconst b = () => 1;")
    assert "a" in names
    assert "b" in names


@pytest.fixture
def scaffold():
    return ProjectScaffold()


def test_creates_python_cli_project(scaffold, tmp_path):
    result = scaffold.create("demo", "python-cli", str(tmp_path))
    assert "created at" in result
    assert (tmp_path / "demo" / "src" / "main.py").exists()
    assert (tmp_path / "demo" / "README.md").exists()


def test_creates_node_api_project_with_valid_json(scaffold, tmp_path):
    result = scaffold.create("demo-node", "node-api", str(tmp_path))
    assert "created at" in result
    package = tmp_path / "demo-node" / "package.json"
    assert package.exists()
    data = json.loads(package.read_text())
    assert data["name"] == "demo-node"
    assert "express" in data["dependencies"]


def test_creates_python_api_project(scaffold, tmp_path):
    result = scaffold.create("demo-api", "python-api", str(tmp_path))
    assert "created at" in result
    routes = (tmp_path / "demo-api" / "app" / "routes.py").read_text()
    assert "jsonify" in routes


def test_creates_security_tool_project(scaffold, tmp_path):
    result = scaffold.create("demo-sec", "security-tool", str(tmp_path))
    assert "created at" in result
    utils = (tmp_path / "demo-sec" / "src" / "utils.py").read_text()
    assert "validate_ip" in utils


def test_generated_python_files_compile(scaffold, tmp_path):
    scaffold.create("demo-compile", "security-tool", str(tmp_path))
    import py_compile

    for root, _dirs, files in os.walk(tmp_path / "demo-compile"):
        for name in files:
            if name.endswith(".py"):
                py_compile.compile(os.path.join(root, name), doraise=True)


def test_unknown_project_type(scaffold, tmp_path):
    result = scaffold.create("demo", "not-a-type", str(tmp_path))
    assert "Unknown project type" in result


def test_missing_name(scaffold, tmp_path):
    assert "required" in scaffold.create("", "python-cli", str(tmp_path))


def test_existing_directory(scaffold, tmp_path):
    (tmp_path / "demo").mkdir()
    result = scaffold.create("demo", "python-cli", str(tmp_path))
    assert "already exists" in result


def test_list_types(scaffold):
    listing = scaffold.list_types()
    assert "python-cli" in listing
    assert "node-api" in listing


def test_main_argument_parsing(monkeypatch):
    import aegisstack.cli as main_module

    monkeypatch.setattr(sys, "argv", ["aegis", "--model", "codellama", "--no-memory", "--verbose"])
    args = main_module.parse_args()
    assert args.model == "codellama"
    assert args.no_memory is True
    assert args.verbose is True


def test_main_one_shot_flags(monkeypatch):
    import aegisstack.cli as main_module

    monkeypatch.setattr(sys, "argv", ["aegis", "--analyze-log", "/tmp/x.log"])
    args = main_module.parse_args()
    assert args.analyze_log == "/tmp/x.log"
    assert args.live is False
    assert args.serve is False


def test_main_runs_analyze_log(capsys, monkeypatch, tmp_path):
    import aegisstack.cli as main_module

    log_file = tmp_path / "a.log"
    log_file.write_text("Jan 15 sshd: Failed password for root from 10.0.0.1 port 22 ssh2\n")

    class FakeBrain:
        def __init__(self, **kwargs):
            self.tools = type("T", (), {"tools": {}})()

        def run_tool(self, name, **params):
            return f"{name}:{params.get('file_path')}"

    monkeypatch.setattr(main_module, "AgentBrain", FakeBrain)
    monkeypatch.setattr(sys, "argv", ["aegis", "--analyze-log", str(log_file)])

    assert main_module.main() == 0

    output = capsys.readouterr().out
    assert "log_analyzer" in output
