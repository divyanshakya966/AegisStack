"""
Machine-readable findings - JSON and SARIF output for the scanners.

The scanners in this project render a human-readable report. That report is
useful for an analyst but useless for a pipeline: a CI job cannot parse it,
a code-scanning platform cannot ingest it and a dashboard cannot chart it.

This module converts the structured findings the scanners already produce
into the two formats an industrial pipeline needs:

* JSON, for a pipeline that wants to make its own decisions
* SARIF 2.1.0, for GitHub code scanning and every other SARIF consumer

Both formats carry the same information, so a finding never disappears in
the translation.
"""

import json
from collections.abc import Iterable
from datetime import datetime, timezone
from typing import Any

SARIF_VERSION = "2.1.0"
SARIF_SCHEMA = "https://raw.githubusercontent.com/oasis-tcs/sarif-spec/master/Schemata/sarif-schema-2.1.0.json"

#: Severity names mapped to the SARIF levels.
SARIF_LEVELS = {
    "CRITICAL": "error",
    "HIGH": "error",
    "MEDIUM": "warning",
    "LOW": "note",
    "INFO": "note",
    "UNKNOWN": "note",
}

#: Severity names ordered from most to least severe.
SEVERITY_ORDER = ("CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO", "UNKNOWN")


def normalize_severity(severity: str | None) -> str:
    """Return a severity name in the canonical upper-case form."""
    value = str(severity or "UNKNOWN").strip().upper()
    return value if value in SEVERITY_ORDER else "UNKNOWN"


def severity_rank(severity: str | None) -> int:
    """Return the rank of a severity, where a lower rank is more severe."""
    try:
        return SEVERITY_ORDER.index(normalize_severity(severity))
    except ValueError:
        return len(SEVERITY_ORDER) - 1


def max_severity(findings: Iterable[dict[str, Any]]) -> str:
    """Return the most severe severity in a list of findings."""
    worst = "UNKNOWN"
    for finding in findings:
        if severity_rank(finding.get("severity")) < severity_rank(worst):
            worst = normalize_severity(finding.get("severity"))
    return worst


def meets_threshold(findings: Iterable[dict[str, Any]], threshold: str | None) -> bool:
    """Return True when a finding is at least as severe as the threshold."""
    if not threshold:
        return False
    limit = severity_rank(threshold)
    for finding in findings:
        if severity_rank(finding.get("severity")) <= limit:
            return True
    return False


def build_json(
    tool: str,
    findings: list[dict[str, Any]],
    target: str = "",
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a JSON document describing a set of findings."""
    normalized = [dict(finding) for finding in findings]
    payload = {
        "tool": tool,
        "version": _version(),
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "target": target,
        "summary": {
            "total": len(normalized),
            "max_severity": max_severity(normalized),
            "by_severity": _counts(normalized),
        },
        "findings": normalized,
    }
    if extra:
        payload.update(extra)
    return payload


def build_sarif(
    tool: str,
    findings: list[dict[str, Any]],
    target: str = "",
    rule_descriptions: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Build a SARIF 2.1.0 document describing a set of findings.

    Every distinct rule becomes a SARIF rule so that the code-scanning
    platform can group the findings and track the rule as it is fixed.
    """
    rule_descriptions = rule_descriptions or {}
    normalized = [dict(finding) for finding in findings]

    rules: dict[str, dict[str, Any]] = {}
    results: list[dict[str, Any]] = []

    for finding in normalized:
        rule_id = str(finding.get("rule") or finding.get("category") or "finding")
        if rule_id not in rules:
            rules[rule_id] = {
                "id": rule_id,
                "name": rule_id,
                "shortDescription": {"text": rule_descriptions.get(rule_id, rule_id)},
                "defaultConfiguration": {
                    "level": SARIF_LEVELS.get(normalize_severity(finding.get("severity")), "note")
                },
                "properties": {"tags": ["security", normalize_severity(finding.get("severity"))]},
            }

        severity = normalize_severity(finding.get("severity"))
        message = str(finding.get("message") or finding.get("description") or rule_id)
        location = _location(finding)

        result: dict[str, Any] = {
            "ruleId": rule_id,
            "level": SARIF_LEVELS.get(severity, "note"),
            "message": {"text": message},
            "properties": {"severity": severity, "confidence": finding.get("confidence", "MEDIUM")},
        }
        if location:
            result["locations"] = [location]
        if finding.get("fix"):
            result["properties"]["fix"] = finding["fix"]

        results.append(result)

    return {
        "$schema": SARIF_SCHEMA,
        "version": SARIF_VERSION,
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": tool,
                        "version": _version(),
                        "informationUri": "https://github.com/divyanshakya966/AegisStack",
                        "rules": list(rules.values()),
                    }
                },
                "results": results,
                "properties": {
                    "target": target,
                    "summary": {
                        "total": len(normalized),
                        "max_severity": max_severity(normalized),
                        "by_severity": _counts(normalized),
                    },
                },
            }
        ],
    }


def write_json(payload: dict[str, Any], path: str | None = None) -> str:
    """Write a JSON document to a file and return the path."""
    text = json.dumps(payload, indent=2, default=str)
    if not path:
        return text
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    return path


def write_sarif(payload: dict[str, Any], path: str | None = None) -> str:
    """Write a SARIF document to a file and return the path."""
    return write_json(payload, path)


def _counts(findings: Iterable[dict[str, Any]]) -> dict[str, int]:
    """Count the findings per severity."""
    counts = dict.fromkeys(SEVERITY_ORDER, 0)
    for finding in findings:
        counts[normalize_severity(finding.get("severity"))] += 1
    return counts


def _location(finding: dict[str, Any]) -> dict[str, Any] | None:
    """Build a SARIF location from a finding."""
    path = finding.get("file") or finding.get("path")
    if not path:
        return None

    region: dict[str, Any] = {}
    line = finding.get("line")
    if isinstance(line, int) and line > 0:
        region["startLine"] = line

    location: dict[str, Any] = {
        "physicalLocation": {
            "artifactLocation": {"uri": str(path)},
        }
    }
    if region:
        location["physicalLocation"]["region"] = region
    return location


def _version() -> str:
    """Return the package version."""
    try:
        from aegisstack import __version__

        return __version__
    except Exception:  # pragma: no cover
        return "unknown"
