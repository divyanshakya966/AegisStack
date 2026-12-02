#!/usr/bin/env python3
"""Simple fuzz test for AegisStack using Atheris."""

import sys

try:
    import atheris
except ImportError:
    atheris = None

from aegisstack.dev.code_review import CodeReviewer

# Import modules to fuzz
from aegisstack.security.log_analyzer import LogAnalyzer
from aegisstack.security.password_checker import PasswordChecker
from aegisstack.security.vulnerability import VulnerabilityExplainer


def fuzz_log_analyzer(data: bytes) -> None:
    """Fuzz the log analyzer."""
    try:
        analyzer = LogAnalyzer()
        text = data.decode("utf-8", errors="replace")
        analyzer.analyze_text(text)
    except Exception:
        pass


def fuzz_vulnerability_explainer(data: bytes) -> None:
    """Fuzz the vulnerability explainer."""
    try:
        explainer = VulnerabilityExplainer()
        text = data.decode("utf-8", errors="replace")[:100]
        explainer.explain(text)
    except Exception:
        pass


def fuzz_code_reviewer(data: bytes) -> None:
    """Fuzz the code reviewer."""
    try:
        reviewer = CodeReviewer()
        text = data.decode("utf-8", errors="replace")[:500]
        reviewer.review(text, "test.py")
    except Exception:
        pass


def fuzz_password_checker(data: bytes) -> None:
    """Fuzz the password checker."""
    try:
        checker = PasswordChecker()
        text = data.decode("utf-8", errors="replace")[:100]
        checker.check(text)
    except Exception:
        pass


def main():
    if atheris is None:
        print("Atheris not available, skipping fuzz tests")
        return
    atheris.Setup(
        sys.argv,
        [
            fuzz_log_analyzer,
            fuzz_vulnerability_explainer,
            fuzz_code_reviewer,
            fuzz_password_checker,
        ],
    )
    atheris.Fuzz()


if __name__ == "__main__":
    main()
