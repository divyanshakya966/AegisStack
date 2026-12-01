# Testing

## Table of Contents

- [Running the Tests](#running-the-tests)
- [Test Layout](#test-layout)
- [Test Strategy](#test-strategy)
- [Coverage](#coverage)
- [Writing Tests](#writing-tests)
- [Pre-commit Hooks](#pre-commit-hooks)
- [Continuous Integration](#continuous-integration)
- [Manual Verification](#manual-verification)
- [Known Gaps](#known-gaps)

---

## Running the Tests

```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
pip install fastapi uvicorn python-multipart

pytest tests/ -v
```

With coverage:

```bash
pytest tests/ --cov=. --cov-report=term-missing
pytest tests/ --cov=. --cov-report=html   # open htmlcov/index.html
```

Enforce the coverage gate used in CI:

```bash
pytest tests/ --cov=. --cov-fail-under=70
```

Run a single file or test:

```bash
pytest tests/test_security.py -v
pytest tests/test_security.py::test_log_analyzer_detects_brute_force -v
```

Lint before pushing:

```bash
flake8 . --max-line-length=120 --extend-ignore=E203,W503
```

## Test Layout

| File | Area under test |
|------|-----------------|
| `tests/test_log_analyzer.py` | Threat detection in log files |
| `tests/test_security.py` | Nmap parsing, vulnerability explanation, password strength |
| `tests/test_system_and_nmap.py` | File reading, command whitelist, confirmation gates |
| `tests/test_pcap_and_cve.py` | PCAP text export parsing and live CVE lookups |
| `tests/test_code_reviewer.py` | Static code review across languages |
| `tests/test_dev_tools.py` | Dependency scanning, SAST scanning, refactoring advice |
| `tests/test_generators_and_scaffold.py` | Code generation, test generation, scaffolding |
| `tests/test_agent_infrastructure.py` | Memory, vector memory, knowledge base, reporting, monitoring, alerts |
| `tests/test_cli_and_web.py` | CLI command routing and the dashboard API |
| `tests/test_config_and_hardening.py` | Configuration, authentication, headers, rate limiting, upload limits |
| `tests/test_model_routing.py` | Local configuration files, role routing, model discovery |

## Test Strategy

The suite is deliberately dependency-light. No test requires a running Ollama
server, a network connection or a privileged account.

| Principle | How it is applied |
|-----------|-------------------|
| No network in unit tests | Ollama and the CVE APIs are stubbed; live lookups are tested against a monkeypatched HTTP client |
| No filesystem outside `tmp_path` | Tests that write files use pytest's temporary directory fixture |
| No timing dependencies | The monitor is tested with an injected iteration count instead of a sleep |
| Deterministic outputs | Scanner results are asserted on stable fields, not on whole-document equality |
| Tests exercise the public API | Assertions go through the same entry points a user calls |

The web tests use FastAPI's `TestClient`. They are skipped automatically when
`fastapi` and `httpx` are not installed, so the core suite still runs in a
minimal environment.

## Coverage

Current coverage is 72 percent, and CI fails the build below 70 percent.

| Module | Coverage | Notes |
|--------|----------|-------|
| `agent/memory.py` | 96% | Near-complete; the remainder is defensive error handling |
| `security/log_analyzer.py` | 94% | |
| `security/password_checker.py` | 94% | |
| `security/nmap_parser.py` | 93% | |
| `dev/project_scaffold.py` | 96% | |
| `agent/reporter.py` | 89% | PDF edge cases are the main gap |
| `dev/refactor.py` | 87% | |
| `dev/code_review.py` | 84% | |
| `agent/tools.py` | 81% | Dispatch coverage is complete; formatting branches are not |
| `security/pcap_parser.py` | 80% | |
| `web/app.py` | 77% | The hardened paths are covered by `test_config_and_hardening.py` |
| `agent/knowledge_base.py` | 65% | |
| `agent/monitor.py` | 70% | |
| `agent/vector_memory.py` | 68% | FAISS and ChromaDB backends are not exercised without those packages |
| `dev/dependency_scanner.py` | 61% | The `pip-audit` and `npm audit` paths need those tools installed |
| `dev/sast_scanner.py` | 61% | The Bandit and Semgrep paths need those tools installed |
| `security/vulnerability.py` | 58% | The live lookup path needs network access |
| `ui/cli.py` | 63% | Interactive rendering paths are covered indirectly |
| `ui/voice.py` | 41% | Requires the optional audio stack |
| `main.py` | 37% | The entry point is covered by the CI smoke test |

Coverage is reported per module so that a regression in a specific area is
visible. The gate is a floor, not a target.

## Writing Tests

1. Place the test in the file that matches the area, or create a new file
   named `test_<area>.py`.
2. Name the test after the behaviour, not the implementation:
   `test_upload_larger_than_limit_is_rejected`, not `test_post_2`.
3. Use `tmp_path` for any file the test writes.
4. Use `pytest.importorskip` for optional dependencies.
5. Use `monkeypatch` to isolate environment variables. The configuration tests
   remove every configuration variable before each case.

Example:

```python
def test_upload_larger_than_limit_is_rejected():
    client = _build_client({"max_upload_bytes": 1024})
    response = client.post(
        "/api/analyze-log",
        files={"file": ("big.log", b"a" * 4096, "text/plain")},
    )
    assert response.status_code == 413
```

Keep each test independent. Tests must pass in any order and in isolation.

## Pre-commit Hooks

```bash
pip install pre-commit
pre-commit install
pre-commit run --all-files
```

The hooks enforce trailing-whitespace and end-of-file fixes, YAML, TOML and
JSON validation, merge-conflict detection, private-key detection, consistent
line endings, file size limits, `flake8`, `black` in check mode, secret
detection with `gitleaks` and spell checking with `typos`.

## Continuous Integration

| Workflow | Trigger | Purpose |
|----------|---------|---------|
| `ci.yml` | Push, pull request, manual | Lint, tests across Python 3.10 to 3.13 on Linux, macOS and Windows, end-to-end CLI and dashboard smoke test, container build and Trivy scan |
| `codeql.yml` | Push, pull request, weekly schedule | CodeQL analysis for Python |
| `security.yml` | Push, pull request, weekly schedule | Secret scan, dependency review, dependency audit, filesystem scan, SBOM, Semgrep, OpenSSF Scorecard |
| `container.yml` | Push, pull request, manual | Multi-architecture image build, scan, push to GHCR, cosign signing |
| `release.yml` | Tag `v*`, manual | Version verification, tests, SBOM, GitHub release, cosign attestation |

Branch protection should require the `CI`, `Security` and `CodeQL` workflows
to pass before a pull request can be merged.

## Manual Verification

The smoke test performed in CI can be reproduced locally:

```bash
mkdir -p .tmp
printf 'Jan 15 14:01:22 server sshd[1]: Failed password for root from 10.0.0.1 port 22 ssh2\n' > .tmp/auth.log
python main.py --analyze-log .tmp/auth.log | grep -q "SSH Brute Force"

python -m uvicorn web.app:create_app --factory --host 127.0.0.1 --port 8099 &
sleep 3
curl -fsS http://127.0.0.1:8099/health
curl -fsS -D - -o /dev/null http://127.0.0.1:8099/ | grep -i content-security-policy
kill %1
```

## Known Gaps

- No property-based testing for the parsers.
- No load or soak testing of the dashboard.
- No fuzzing of the log and PCAP parsers with malformed input.
- The optional backends (FAISS, ChromaDB, Bandit, Semgrep, pip-audit, Whisper)
  are not exercised in CI because the packages are not installed there.
- No end-to-end test against a live Ollama instance; the inference contract is
  stubbed instead.
