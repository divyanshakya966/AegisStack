"""
SAST Scanner - Run third-party static analysis tools and normalise their output.

Supported engines:
  • Bandit  (`bandit -f json -r <target>`) — Python security linting
  • Semgrep (`semgrep --config auto --json <target>`) — multi-language SAST

When no engine is installed the scanner falls back to the built-in pattern
based reviewer so the tool always returns actionable output.
"""

import json
import logging
import os
import shutil
import subprocess
from datetime import datetime

from aegisstack.dev.code_review import CodeReviewer

LOG = logging.getLogger("aegis.sast")


class SastScanner:
    """Run Bandit/Semgrep when available, otherwise fall back to built-in checks."""

    def __init__(self, timeout: int = 300):
        self.timeout = timeout

    def scan(self, path: str = ".", engine: str = "auto") -> str:
        """Scan a file or directory for security issues."""
        result = self.scan_findings(path, engine)
        if result.get("error"):
            return f"❌ {result['error']}"
        return self._build_report(
            result["target"],
            result["findings"],
            result["engines"],
            result["notes"],
        )

    def scan_findings(self, path: str = ".", engine: str = "auto") -> dict:
        """Scan a target and return the findings as structured data.

        This is the machine-readable entry point used by the JSON and SARIF
        output. `scan` renders the same findings as a text report.
        """
        target = os.path.abspath(os.path.expanduser(path))

        if not os.path.exists(target):
            return {
                "target": target,
                "error": f"Path not found: {target}",
                "findings": [],
                "engines": [],
                "notes": [],
            }

        engine = (engine or "auto").lower()
        findings: list[dict] = []
        engines_used: list[str] = []
        notes: list[str] = []

        if engine in ("auto", "bandit") and self._is_python_target(target):
            bandit_findings = self._run_bandit(target)
            if bandit_findings is not None:
                findings.extend(bandit_findings)
                engines_used.append("bandit")
            else:
                notes.append("bandit is not installed — skipping the Bandit engine.")

        if engine in ("auto", "semgrep"):
            semgrep_findings = self._run_semgrep(target)
            if semgrep_findings is not None:
                findings.extend(semgrep_findings)
                engines_used.append("semgrep")
            elif engine == "semgrep":
                notes.append("semgrep is not installed — install it with: pip install semgrep")
            else:
                notes.append("semgrep is not installed — skipping the Semgrep engine.")

        if not engines_used:
            findings.extend(self._builtin_scan(target))
            engines_used.append("builtin-patterns")

        return {
            "target": target,
            "findings": findings,
            "engines": engines_used,
            "notes": notes,
        }

    def available_engines(self) -> dict[str, bool]:
        """Report which SAST engines are installed."""
        return {
            "bandit": shutil.which("bandit") is not None,
            "semgrep": shutil.which("semgrep") is not None,
        }

    def _is_python_target(self, target: str) -> bool:
        """Return True when the target looks like Python code."""
        if os.path.isfile(target):
            return target.endswith(".py")
        for _root, dirs, files in os.walk(target):
            dirs[:] = [d for d in dirs if d not in {".git", "venv", ".venv", "__pycache__", "node_modules"}]
            if any(f.endswith(".py") for f in files):
                return True
        return False

    def _run_bandit(self, target: str) -> list[dict] | None:
        """Run Bandit and normalise its JSON report."""
        if not shutil.which("bandit"):
            return None

        cmd = ["bandit", "-f", "json", "-r", target, "-q"]
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=self.timeout)
        except (subprocess.TimeoutExpired, FileNotFoundError):
            return None

        if not result.stdout.strip():
            return None

        try:
            payload = json.loads(result.stdout)
        except json.JSONDecodeError as e:
            LOG.warning("Bandit produced invalid JSON: %s", e)
            return None

        findings = []
        for issue in payload.get("results", []):
            findings.append(
                {
                    "engine": "bandit",
                    "severity": (issue.get("issue_severity") or "MEDIUM").upper(),
                    "confidence": (issue.get("issue_confidence") or "MEDIUM").upper(),
                    "file": issue.get("filename", target),
                    "line": issue.get("line_number", 0),
                    "rule": issue.get("test_id", ""),
                    "message": issue.get("issue_text", ""),
                }
            )

        metrics = payload.get("metrics", {})
        _ = metrics
        return findings

    def _run_semgrep(self, target: str) -> list[dict] | None:
        """Run Semgrep and normalise its JSON report."""
        if not shutil.which("semgrep"):
            return None

        cmd = ["semgrep", "--config", "auto", "--json", "--quiet", target]
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=self.timeout)
        except (subprocess.TimeoutExpired, FileNotFoundError):
            return None

        if not result.stdout.strip():
            return None

        try:
            payload = json.loads(result.stdout)
        except json.JSONDecodeError as e:
            LOG.warning("Semgrep produced invalid JSON: %s", e)
            return None

        findings = []
        for issue in payload.get("results", []):
            extra = issue.get("extra", {}) or {}
            metadata = extra.get("metadata", {}) or {}
            findings.append(
                {
                    "engine": "semgrep",
                    "severity": (extra.get("severity") or metadata.get("severity") or "MEDIUM").upper(),
                    "confidence": "HIGH",
                    "file": issue.get("path", target),
                    "line": issue.get("start", {}).get("line", 0),
                    "rule": issue.get("check_id", ""),
                    "message": extra.get("message", ""),
                }
            )
        return findings

    def _builtin_scan(self, target: str) -> list[dict]:
        """Use the built-in pattern reviewer as a fallback engine."""
        reviewer = CodeReviewer()
        findings = []

        files = []
        if os.path.isfile(target):
            files = [target]
        else:
            for root, dirs, names in os.walk(target):
                dirs[:] = [d for d in dirs if d not in {".git", "venv", ".venv", "__pycache__", "node_modules"}]
                for name in names:
                    if name.endswith((".py", ".js", ".c", ".sql")):
                        files.append(os.path.join(root, name))

        for file_path in files:
            try:
                with open(file_path, errors="replace") as f:
                    code = f.read()
            except Exception:
                continue
            for finding in reviewer.scan(code, file_path):
                findings.append(
                    {
                        "engine": "builtin-patterns",
                        "severity": finding["severity"],
                        "confidence": "MEDIUM",
                        "file": file_path,
                        "line": finding["line"],
                        "rule": finding["category"],
                        "message": finding["message"],
                    }
                )

        return findings

    def _build_report(self, target: str, findings: list[dict], engines: list[str], notes: list[str]) -> str:
        order = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3, "INFO": 4, "UNKNOWN": 5}
        findings.sort(key=lambda f: order.get(f.get("severity", "UNKNOWN"), 6))

        counts = {"CRITICAL": 0, "HIGH": 0, "MEDIUM": 0, "LOW": 0}

        report = [
            "=" * 60,
            "STATIC APPLICATION SECURITY TESTING REPORT",
            "=" * 60,
            f"Target    : {target}",
            f"Engines   : {', '.join(engines) if engines else 'none'}",
            f"Scanned   : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            f"Findings  : {len(findings)}",
            "",
        ]

        if findings:
            report.append("🚨 ISSUES FOUND:")
            report.append("-" * 55)
            for finding in findings:
                severity = finding.get("severity", "UNKNOWN")
                counts[severity] = counts.get(severity, 0) + 1
                icon = {"CRITICAL": "🔴", "HIGH": "🟠", "MEDIUM": "🟡", "LOW": "🔵"}.get(severity, "⚪")
                location = f"{finding['file']}:{finding['line']}"
                report.append(f"\n{icon} [{severity}] {location}")
                report.append(f"   Rule    : {finding.get('rule', 'n/a')}")
                report.append(f"   Message : {finding.get('message', '')}")
                if finding.get("confidence"):
                    report.append(f"   Confidence: {finding['confidence']}")
        else:
            report.append("✅ No issues reported by the available engines.")

        if notes:
            report.append("\n\nℹ NOTES:")
            report.append("-" * 55)
            for note in notes:
                report.append(f"  • {note}")

        report.append("\n\nSEVERITY BREAKDOWN:")
        report.append("-" * 55)
        for severity in ("CRITICAL", "HIGH", "MEDIUM", "LOW"):
            report.append(f"  {severity:<10} {counts.get(severity, 0)}")

        report.append("\n\nRECOMMENDATIONS:")
        report.append("-" * 55)
        report.append("• Fix CRITICAL and HIGH findings before releasing.")
        report.append("• Install bandit and semgrep for deeper analysis coverage.")
        report.append("• Run the SAST scan on every pull request.")

        report.append("\n" + "=" * 60)
        return "\n".join(report)
