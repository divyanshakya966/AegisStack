"""
Tests for the machine-readable output and the CI severity gate.

These are the features that make the tool usable in a pipeline: a stable
JSON document, valid SARIF, and a non-zero exit code when a finding is
serious enough to block a build.
"""

import json

from aegisstack.agent.findings import (
    build_json,
    build_sarif,
    max_severity,
    meets_threshold,
    normalize_severity,
    severity_rank,
)
from aegisstack.cli import EXIT_FINDINGS, EXIT_OK


def _finding(severity="HIGH", rule="test-rule", file="app.py", line=10):
    return {
        "severity": severity,
        "rule": rule,
        "file": file,
        "line": line,
        "message": "something to fix",
    }


def test_normalize_severity_handles_unknown_values():
    assert normalize_severity("critical") == "CRITICAL"
    assert normalize_severity("  High ") == "HIGH"
    assert normalize_severity("bogus") == "UNKNOWN"
    assert normalize_severity(None) == "UNKNOWN"


def test_severity_rank_orders_findings():
    assert severity_rank("CRITICAL") < severity_rank("HIGH")
    assert severity_rank("HIGH") < severity_rank("MEDIUM")
    assert severity_rank("MEDIUM") < severity_rank("LOW")


def test_max_severity_picks_the_worst_finding():
    assert max_severity([_finding("LOW"), _finding("CRITICAL"), _finding("MEDIUM")]) == "CRITICAL"
    assert max_severity([]) == "UNKNOWN"


def test_meets_threshold():
    findings = [_finding("MEDIUM"), _finding("LOW")]
    assert meets_threshold(findings, "high") is False
    assert meets_threshold(findings, "medium") is True
    assert meets_threshold(findings, "low") is True
    assert meets_threshold(findings, None) is False


def test_build_json_has_a_stable_shape():
    payload = build_json("test-tool", [_finding(), _finding("LOW")], "app.py")

    assert payload["tool"] == "test-tool"
    assert payload["target"] == "app.py"
    assert payload["summary"]["total"] == 2
    assert payload["summary"]["max_severity"] == "HIGH"
    assert payload["summary"]["by_severity"]["HIGH"] == 1
    assert payload["summary"]["by_severity"]["LOW"] == 1
    assert len(payload["findings"]) == 2
    json.dumps(payload)


def test_build_sarif_is_valid_and_groups_by_rule():
    payload = build_sarif(
        "test-tool",
        [_finding("HIGH", "rule-a", "a.py", 1), _finding("LOW", "rule-b", "b.py", 2)],
        ".",
    )

    assert payload["version"] == "2.1.0"
    run = payload["runs"][0]
    assert run["tool"]["driver"]["name"] == "test-tool"
    assert len(run["tool"]["driver"]["rules"]) == 2
    assert len(run["results"]) == 2

    levels = {result["ruleId"]: result["level"] for result in run["results"]}
    assert levels["rule-a"] == "error"
    assert levels["rule-b"] == "note"

    location = run["results"][0]["locations"][0]["physicalLocation"]
    assert location["artifactLocation"]["uri"] == "a.py"
    assert location["region"]["startLine"] == 1
    json.dumps(payload)


def test_sarif_skips_the_location_when_there_is_no_file():
    payload = build_sarif("test-tool", [{"severity": "LOW", "rule": "r", "message": "m"}])
    assert "locations" not in payload["runs"][0]["results"][0]


def test_cli_emits_json_for_a_review(capsys, tmp_path):
    from aegisstack.cli import main

    source = tmp_path / "app.py"
    source.write_text('password = "hunter2"\n')

    code = main(["--review-code", str(source), "--json", "--no-memory"])

    payload = json.loads(capsys.readouterr().out)
    assert code == EXIT_OK
    assert payload["summary"]["total"] >= 1
    assert payload["summary"]["max_severity"] == "CRITICAL"


def test_cli_sarif_output_file(capsys, tmp_path):
    from aegisstack.cli import main

    source = tmp_path / "app.py"
    source.write_text("import os\nos.system('ls')\n")
    output = tmp_path / "results.sarif"

    code = main(["--review-code", str(source), "--sarif", "--output", str(output), "--no-memory"])

    payload = json.loads(output.read_text())
    assert code == EXIT_OK
    assert payload["version"] == "2.1.0"
    assert len(payload["runs"][0]["results"]) >= 1


def test_cli_fail_on_threshold_can_be_met(capsys, tmp_path):
    from aegisstack.cli import main

    source = tmp_path / "app.py"
    source.write_text('password = "hunter2"\n')

    code = main(
        [
            "--review-code",
            str(source),
            "--json",
            "--fail-on",
            "critical",
            "--no-memory",
        ]
    )

    assert code == EXIT_FINDINGS
    assert json.loads(capsys.readouterr().out)["summary"]["total"] >= 1


def test_cli_without_fail_on_always_succeeds(capsys, tmp_path):
    from aegisstack.cli import main

    source = tmp_path / "app.py"
    source.write_text('password = "hunter2"\n')

    code = main(["--review-code", str(source), "--json", "--no-memory"])

    assert code == EXIT_OK


def test_sast_findings_are_machine_readable(tmp_path):
    from aegisstack.dev.sast_scanner import SastScanner

    source = tmp_path / "app.py"
    source.write_text("import os\nos.system('ls')\neval('1')\n")

    result = SastScanner().scan_findings(str(source))

    assert result["target"]
    assert result["findings"]
    assert all("severity" in finding for finding in result["findings"])
    assert all("rule" in finding for finding in result["findings"])


def test_dependency_findings_are_machine_readable(tmp_path):
    from aegisstack.dev.dependency_scanner import DependencyScanner

    manifest = tmp_path / "requirements.txt"
    manifest.write_text("requests==2.19.0\n")

    result = DependencyScanner().scan_findings(str(tmp_path))

    assert result["findings"]
    assert any(finding["package"] == "requests" for finding in result["findings"])


def test_dependency_scan_of_a_missing_path_reports_an_error(tmp_path):
    from aegisstack.dev.dependency_scanner import DependencyScanner

    result = DependencyScanner().scan_findings(str(tmp_path / "nope"))

    assert result["error"]
    assert result["findings"] == []


def test_json_output_stays_parseable_when_ollama_is_unreachable(monkeypatch, capsys, tmp_path):
    """Diagnostics must not be mixed into the machine-readable document.

    The agent warns when Ollama cannot be reached. That warning belongs on
    stderr, because a pipeline parses stdout as JSON.
    """
    import requests

    def _refused(*args, **kwargs):
        raise OSError("connection refused")

    monkeypatch.setattr(requests, "get", _refused)

    source = tmp_path / "app.py"
    source.write_text('password = "hunter2"\n')

    from aegisstack.cli import main

    code = main(["--review-code", str(source), "--json", "--no-memory"])

    captured = capsys.readouterr()
    assert code == EXIT_OK
    payload = json.loads(captured.out)
    assert payload["summary"]["total"] >= 1
    assert "Ollama" in captured.err
