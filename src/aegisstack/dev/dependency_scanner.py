"""
Dependency Scanner - Audit project dependencies for known vulnerabilities.

Uses `pip-audit` and `npm audit` when they are installed on the system and
falls back to a bundled advisory database so the tool stays useful offline.
"""

import json
import os
import re
import shutil
import subprocess
from datetime import datetime

# Bundled advisory database used when no live scanner is available.
# Each entry maps a package name to (vulnerable ranges, fixed version, advisory id).
PIP_ADVISORIES: dict[str, list[tuple[str, str, str]]] = {
    "requests": [
        ("<2.20.0", "2.20.0", "CVE-2018-18074"),
        ("<2.31.0", "2.31.0", "CVE-2023-32681"),
    ],
    "urllib3": [
        ("<1.24.3", "1.24.3", "CVE-2019-11324"),
        ("<1.26.17", "1.26.17", "CVE-2023-43804"),
        ("<2.2.2", "2.2.2", "CVE-2024-37891"),
    ],
    "pyyaml": [
        ("<5.4", "5.4", "CVE-2020-14343"),
        ("<6.0.1", "6.0.1", "CVE-2022-1471"),
    ],
    "jinja2": [
        ("<2.11.3", "2.11.3", "CVE-2020-28493"),
        ("<3.1.3", "3.1.3", "CVE-2024-22195"),
    ],
    "flask": [
        ("<2.0.2", "2.0.2", "CVE-2023-30861"),
    ],
    "werkzeug": [
        ("<2.2.3", "2.2.3", "CVE-2023-46136"),
        ("<3.0.3", "3.0.3", "CVE-2024-49766"),
    ],
    "django": [
        ("<3.2.5", "3.2.5", "CVE-2021-33203"),
        ("<4.2.15", "4.2.15", "CVE-2024-27351"),
    ],
    "cryptography": [
        ("<3.4.8", "3.4.8", "CVE-2023-49083"),
        ("<41.0.4", "41.0.4", "CVE-2023-50782"),
    ],
    "pillow": [
        ("<9.5.0", "9.5.0", "CVE-2023-50447"),
        ("<10.3.0", "10.3.0", "CVE-2024-28219"),
    ],
    "lxml": [
        ("<4.9.1", "4.9.1", "CVE-2022-2309"),
    ],
    "numpy": [
        ("<1.24.2", "1.24.2", "CVE-2021-34141"),
    ],
    "pip": [
        ("<21.3.1", "21.3.1", "CVE-2022-40897"),
        ("<23.0.1", "23.0.1", "CVE-2023-5752"),
    ],
    "setuptools": [
        ("<65.5.1", "65.5.1", "CVE-2022-40897"),
        ("<70.0.0", "70.0.0", "CVE-2024-6345"),
    ],
    "tornado": [
        ("<6.2", "6.2", "CVE-2023-28370"),
    ],
    "idna": [
        ("<2.10", "2.10", "CVE-2024-3651"),
    ],
    "sqlalchemy": [
        ("<2.0.0", "2.0.0", "CVE-2023-30512"),
    ],
    "gitpython": [
        ("<3.1.30", "3.1.30", "CVE-2023-40590"),
    ],
}

NPM_ADVISORIES: dict[str, list[tuple[str, str, str]]] = {
    "lodash": [
        ("<4.17.21", "4.17.21", "CVE-2021-23337"),
    ],
    "minimist": [
        ("<1.2.6", "1.2.6", "CVE-2021-44906"),
    ],
    "axios": [
        ("<1.6.0", "1.6.0", "CVE-2023-45857"),
    ],
    "node-fetch": [
        ("<2.6.7", "2.6.7", "CVE-2022-0235"),
    ],
    "express": [
        ("<4.17.3", "4.17.3", "CVE-2022-24999"),
    ],
    "jsonwebtoken": [
        ("<9.0.0", "9.0.0", "CVE-2022-23529"),
    ],
    "moment": [
        ("<2.29.4", "2.29.4", "CVE-2022-31129"),
    ],
    "semver": [
        ("<7.5.2", "7.5.2", "CVE-2022-25883"),
    ],
    "follow-redirects": [
        ("<1.15.4", "1.15.4", "CVE-2023-26159"),
    ],
    "ws": [
        ("<8.17.1", "8.17.1", "CVE-2024-37890"),
    ],
    "tar": [
        ("<6.2.1", "6.2.1", "CVE-2024-28863"),
    ],
    "braces": [
        ("<3.0.3", "3.0.3", "CVE-2024-4068"),
    ],
    "tough-cookie": [
        ("<4.1.3", "4.1.3", "CVE-2023-26136"),
    ],
    "micromatch": [
        ("<4.0.8", "4.0.8", "CVE-2024-4067"),
    ],
    "dompurify": [
        ("<3.1.3", "3.1.3", "CVE-2024-45801"),
    ],
    "cross-spawn": [
        ("<7.0.5", "7.0.5", "CVE-2024-21538"),
    ],
    "decode-uri-component": [
        ("<0.2.2", "0.2.2", "CVE-2022-38900"),
    ],
    "browserify-sign": [
        ("<4.2.2", "4.2.2", "CVE-2023-46234"),
    ],
}

SEVERITY_BY_CVE = {
    "CVE-2023-45857": "MEDIUM",
    "CVE-2024-37890": "MEDIUM",
    "CVE-2024-28863": "HIGH",
    "CVE-2024-4068": "HIGH",
    "CVE-2024-4067": "HIGH",
    "CVE-2024-45801": "MEDIUM",
    "CVE-2024-21538": "HIGH",
}


class DependencyScanner:
    """Scan Python and Node dependency manifests for vulnerable packages."""

    def __init__(self, timeout: int = 120):
        self.timeout = timeout

    def scan(self, path: str = ".", offline: bool = False) -> str:
        """Scan a project directory (or manifest file) for vulnerable dependencies."""
        result = self.scan_findings(path, offline)
        if result.get("error"):
            return f"❌ {result['error']}"
        return self._build_report(result["root"], result["results"])

    def scan_findings(self, path: str = ".", offline: bool = False) -> dict:
        """Scan a target and return the findings as structured data.

        This is the machine-readable entry point used by the JSON and SARIF
        output. `scan` renders the same findings as a text report.
        """
        target = os.path.abspath(os.path.expanduser(path))

        if not os.path.exists(target):
            return {
                "root": target,
                "error": f"Path not found: {target}",
                "results": [],
                "findings": [],
            }

        if os.path.isfile(target):
            manifests = [target]
            project_root = os.path.dirname(target)
        else:
            project_root = target
            manifests = [
                os.path.join(target, name)
                for name in ("requirements.txt", "package.json", "Pipfile", "pyproject.toml")
                if os.path.exists(os.path.join(target, name))
            ]

        if not manifests:
            return {
                "root": target,
                "error": (
                    f"No dependency manifest found in {target}. "
                    f"Supported: requirements.txt, package.json, Pipfile, pyproject.toml"
                ),
                "results": [],
                "findings": [],
            }

        results = []
        for manifest in manifests:
            filename = os.path.basename(manifest).lower()
            if filename in ("requirements.txt", "pipfile"):
                results.append(self._scan_python_manifest(manifest, offline))
            elif filename == "package.json":
                results.append(self._scan_node_manifest(manifest, offline))
            elif filename == "pyproject.toml":
                results.append(self._scan_pyproject(manifest, offline))

        findings = []
        for result in results:
            for finding in result.get("findings", []):
                entry = dict(finding)
                entry.setdefault("file", result.get("manifest", ""))
                entry.setdefault("line", 0)
                findings.append(entry)

        return {
            "root": project_root,
            "results": results,
            "findings": findings,
        }

    def audit_requirements(self, requirements_file: str, offline: bool = False) -> dict:
        """Audit a requirements.txt file and return the structured result."""
        return self._scan_python_manifest(os.path.abspath(requirements_file), offline)

    def _scan_python_manifest(self, manifest_path: str, offline: bool) -> dict:
        packages = self._parse_requirements(manifest_path)
        result: dict = {
            "ecosystem": "pip",
            "manifest": manifest_path,
            "dependencies": len(packages),
            "findings": [],
            "source": "bundled database",
        }

        if not offline and shutil.which("pip-audit"):
            findings = self._run_pip_audit(manifest_path)
            if findings is not None:
                result["findings"] = findings
                result["source"] = "pip-audit"
                return result

        for name, version in packages.items():
            for constraint, fixed, advisory in PIP_ADVISORIES.get(name.lower(), []):
                if self._version_lt(version, self._parse_constraint(constraint)):
                    result["findings"].append(
                        {
                            "package": name,
                            "version": version,
                            "advisory": advisory,
                            "severity": SEVERITY_BY_CVE.get(advisory, "HIGH"),
                            "fixed_in": fixed,
                            "description": f"{name} {version} is affected by {advisory}. Upgrade to {fixed} or later.",
                        }
                    )

        return result

    def _parse_requirements(self, path: str) -> dict[str, str]:
        """Extract package/version pairs from a requirements file."""
        packages: dict[str, str] = {}
        try:
            with open(path, errors="replace") as f:
                raw_lines = f.readlines()
        except Exception:
            return packages

        _REQ_PATTERN = re.compile(
            r"^([A-Za-z0-9_.\-\[\]]+?)\s*(?:==|>=|~=|===|!=|<=|<|>|~=?)\s*([0-9][A-Za-z0-9.\-]*)"
        )
        _BARE_NAME_PATTERN = re.compile(r"^[A-Za-z0-9_.\-]+$")

        for raw in raw_lines:
            line = raw.split("#")[0].strip()
            if not line or line.startswith("-"):
                continue
            line = line.split(";")[0].strip()
            match = _REQ_PATTERN.match(line)
            if match:
                name = match.group(1).strip("[]")
                packages[name] = match.group(2)
            elif _BARE_NAME_PATTERN.match(line):
                packages[line] = ""
        return packages

    def _run_pip_audit(self, manifest_path: str) -> list[dict] | None:
        """Run pip-audit and normalise its JSON output."""
        cmd = ["pip-audit", "--format=json", "--no-progress", "-r", manifest_path]
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=self.timeout)
        except (subprocess.TimeoutExpired, FileNotFoundError):
            return None

        if result.returncode not in (0, 1) or not result.stdout.strip():
            return None

        try:
            payload = json.loads(result.stdout)
        except json.JSONDecodeError:
            return None

        if not isinstance(payload, dict) or "dependencies" not in payload:
            return None

        findings = []
        for dependency in payload.get("dependencies", []):
            for vuln in dependency.get("vulns", []) or []:
                fix_versions = vuln.get("fix_versions") or []
                findings.append(
                    {
                        "package": dependency.get("name", "?"),
                        "version": dependency.get("version", "?"),
                        "advisory": vuln.get("id", "?"),
                        "severity": self._severity_from_pip_audit(vuln),
                        "fixed_in": ", ".join(fix_versions) if fix_versions else "n/a",
                        "description": (vuln.get("description") or vuln.get("id", "")).strip()[:300],
                    }
                )
        return findings

    @staticmethod
    def _severity_from_pip_audit(vuln: dict) -> str:
        """Derive a severity label from a pip-audit vulnerability entry."""
        aliases = vuln.get("aliases") or []
        for alias in aliases:
            if alias in SEVERITY_BY_CVE:
                return SEVERITY_BY_CVE[alias]
        if vuln.get("id") in SEVERITY_BY_CVE:
            return SEVERITY_BY_CVE[vuln["id"]]
        return "HIGH"

    def _scan_pyproject(self, manifest_path: str, offline: bool) -> dict:
        """Scan PEP 621 project dependencies declared in pyproject.toml."""
        try:
            with open(manifest_path, errors="replace") as f:
                content = f.read()
        except Exception:
            content = ""

        packages = {}
        for match in re.finditer(
            r"^\s*([A-Za-z0-9_.\-]+)\s*(?:\[[^\]]*\])?\s*[>=<~!]*=?\s*([0-9][A-Za-z0-9.\-]*)", content, re.MULTILINE
        ):
            packages[match.group(1)] = match.group(2)

        result: dict = {
            "ecosystem": "pip",
            "manifest": manifest_path,
            "dependencies": len(packages),
            "findings": [],
            "source": "bundled database",
        }

        for name, version in packages.items():
            for constraint, fixed, advisory in PIP_ADVISORIES.get(name.lower(), []):
                if self._version_lt(version, self._parse_constraint(constraint)):
                    result["findings"].append(
                        {
                            "package": name,
                            "version": version,
                            "advisory": advisory,
                            "severity": SEVERITY_BY_CVE.get(advisory, "HIGH"),
                            "fixed_in": fixed,
                            "description": f"{name} {version} is affected by {advisory}. Upgrade to {fixed} or later.",
                        }
                    )
        return result

    def _scan_node_manifest(self, manifest_path: str, offline: bool) -> dict:
        try:
            with open(manifest_path, errors="replace") as f:
                payload = json.load(f)
        except Exception as e:
            return {
                "ecosystem": "npm",
                "manifest": manifest_path,
                "dependencies": 0,
                "findings": [],
                "source": "unreadable",
                "error": str(e),
            }

        dependencies: dict[str, str] = {}
        dependencies.update(payload.get("dependencies") or {})
        dependencies.update(payload.get("devDependencies") or {})

        result: dict = {
            "ecosystem": "npm",
            "manifest": manifest_path,
            "dependencies": len(dependencies),
            "findings": [],
            "source": "bundled database",
        }

        if not offline and shutil.which("npm"):
            findings = self._run_npm_audit(manifest_path)
            if findings is not None:
                result["findings"] = findings
                result["source"] = "npm audit"
                return result

        for name, spec in dependencies.items():
            version = self._extract_npm_version(spec)
            for constraint, fixed, advisory in NPM_ADVISORIES.get(name.lower(), []):
                if self._version_lt(version, self._parse_constraint(constraint)):
                    result["findings"].append(
                        {
                            "package": name,
                            "version": version or str(spec),
                            "advisory": advisory,
                            "severity": SEVERITY_BY_CVE.get(advisory, "HIGH"),
                            "fixed_in": fixed,
                            "description": (
                                f"{name} {version or spec} is affected by {advisory}. " f"Upgrade to {fixed} or later."
                            ),
                        }
                    )

        return result

    @staticmethod
    def _extract_npm_version(spec: str) -> str:
        """Pull a concrete version out of an npm version range."""
        match = re.search(r"(\d+(?:\.\d+)*)", str(spec))
        return match.group(1) if match else ""

    def _run_npm_audit(self, manifest_path: str) -> list[dict] | None:
        """Run npm audit in the manifest's directory and normalise the output."""
        workdir = os.path.dirname(manifest_path)
        cmd = ["npm", "audit", "--json", "--audit-level=low"]
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=self.timeout, cwd=workdir)
        except (subprocess.TimeoutExpired, FileNotFoundError):
            return None

        if not result.stdout.strip():
            return None

        try:
            payload = json.loads(result.stdout)
        except json.JSONDecodeError:
            return None

        if not isinstance(payload, dict) or "vulnerabilities" not in payload:
            return None

        findings = []
        for name, entry in (payload.get("vulnerabilities") or {}).items():
            severity = (entry.get("severity") or "unknown").upper()
            via = entry.get("via") or []
            advisories = []
            for item in via:
                if isinstance(item, dict):
                    advisories.append(item.get("source", "") or item.get("url", "") or item.get("title", ""))
                elif isinstance(item, str):
                    advisories.append(item)

            fix_available = entry.get("fixAvailable")
            fixed_in = "n/a"
            if isinstance(fix_available, dict):
                fixed_in = fix_available.get("version", "n/a")
            elif isinstance(fix_available, bool):
                fixed_in = "available" if fix_available else "n/a"

            findings.append(
                {
                    "package": name,
                    "version": entry.get("range", ""),
                    "advisory": ", ".join(a for a in advisories if a) or name,
                    "severity": severity if severity != "UNKNOWN" else "UNKNOWN",
                    "fixed_in": fixed_in,
                    "description": (
                        f"{name} ({entry.get('range', '')}) — {severity.lower()} severity "
                        "issue reported by npm audit."
                    ),
                }
            )
        return findings

    @staticmethod
    def _parse_constraint(constraint: str) -> str:
        """Turn a constraint such as '<2.20.0' into a plain version string."""
        return re.sub(r"^[<>=!~\s]+", "", constraint.strip())

    @staticmethod
    def _version_parts(version: str) -> list[int]:
        """Split a version into comparable numeric parts."""
        parts = []
        for chunk in re.split(r"[.\-+]", str(version)):
            match = re.match(r"^(\d+)", chunk)
            parts.append(int(match.group(1)) if match else 0)
        return parts

    @classmethod
    def _version_lt(cls, version: str, other: str) -> bool:
        """Return True when `version` is older than `other`."""
        if not version:
            return False
        left = cls._version_parts(version)
        right = cls._version_parts(other)
        length = max(len(left), len(right))
        left += [0] * (length - len(left))
        right += [0] * (length - len(right))
        return left < right

    def _build_report(self, project_root: str, results: list[dict]) -> str:
        total_findings = sum(len(r.get("findings", [])) for r in results)

        report = [
            "=" * 60,
            "DEPENDENCY VULNERABILITY REPORT",
            "=" * 60,
            f"Project   : {project_root}",
            f"Scanned   : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            f"🚨 Findings  : {total_findings}",
            "",
        ]

        if not total_findings:
            report.append("✅ No known vulnerable dependencies detected.")
        else:
            for result in results:
                findings = result.get("findings", [])
                ecosystem = result.get("ecosystem", "?")
                manifest = os.path.basename(result.get("manifest", "?"))
                report.append(f"\n{ecosystem} — {manifest} ({result.get('source', 'bundled database')})")
                report.append("-" * 55)
                if not findings:
                    report.append("   ✅ No issues found.")
                    continue
                for finding in findings:
                    severity = finding.get("severity", "UNKNOWN")
                    icon = {"CRITICAL": "🔴", "HIGH": "🟠", "MEDIUM": "🟡", "LOW": "🔵"}.get(severity, "⚪")
                    report.append(
                        f"\n{icon} {finding['package']} {finding['version']} — " f"{finding['advisory']} [{severity}]"
                    )
                    report.append(f"   {finding['description']}")
                    report.append(f"   Fix: upgrade to {finding.get('fixed_in', 'n/a')}")

        report.append("\n\nRECOMMENDATIONS:")
        report.append("-" * 50)
        report.append("• Update vulnerable packages to the fixed version.")
        report.append("• Pin dependency versions and refresh them regularly.")
        report.append("• Run the audit in CI to catch regressions early.")

        report.append("\n" + "=" * 60)
        return "\n".join(report)
