# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).

---

## [Unreleased]

### Added
- Planned features for next release

### Changed
- Improvements and refactoring

### Fixed
- Bug fixes

---

## [2.0.0] — 2026-12-02

### Added
- The project is packaged and installs the `aegis` command, the same shape as
  the security tools shipped with Kali Linux
- Debian package under `packaging/debian/` with a build script, a separate
  `aegisstack-web` package for the dashboard dependencies and a systemd unit
- RPM package under `packaging/rpm/` for Fedora, RHEL and openSUSE, with the
  same package split (`aegisstack`, `aegisstack-web`, `python3-aegisstack`)
  and the same systemd unit as the Debian package
- `make rpm` and `make packages` targets, and RPM builds in CI and in the
  release workflow, so the Fedora archive is published next to the Debian one
- Bash and Zsh completion scripts under `packaging/completions/`
- Machine-readable output for the one-shot modes: `--json`, `--sarif`,
  `--output` and `--fail-on`, with documented exit codes (`0` success, `1`
  error, `2` findings above the threshold, `130` interrupted)
- `src/aegisstack/agent/findings.py`, which normalises scanner output into
  JSON and SARIF 2.1.0 documents
- Structured findings on the SAST scanner, the dependency scanner and the
  code reviewer, including a stable rule identifier for every finding
- A reusable composite GitHub Action under `action/` that runs a scan, fails
  the job at the configured threshold and uploads the SARIF and JSON reports
- `ApprovalAuthority`, which mints HMAC-signed approval tokens bound to the
  exact action and target
- `make lock` builds a hash-pinned `requirements.lock`, verified for
  reproducibility and audited with `pip-audit` in CI
- A `Makefile` covering installation, development, testing, packaging and
  the common analysis commands
- Security fixes for CVE-001 (command injection), CVE-003 (TOCTOU), CVE-004 (regex DoS)

### Fixed
- **Approval bypass.** Sensitive commands and paths were gated on a boolean
  that a caller could set directly. The gate now requires a signed token that
  matches the action and target, so an approval cannot be reused or forged.
- **Prompt injection through indexed content.** Knowledge-base context was
  concatenated into the system prompt. It is now fenced, marked untrusted,
  sent as a user message and stripped of angle brackets.
- **Model self-approval.** Privileged parameters such as `confirmed` and
  `force` are removed from every model-issued tool call.
- **Sensitive file disclosure.** `file_reader` can no longer read credential
  paths without an approval.
- **Configuration type confusion.** Configuration values of the wrong type
  are now rejected and replaced by their defaults instead of propagating a
  string or `None` into the runtime.
- **`AEGIS_REPORTS_DIR` was ignored.** Exported reports now honour the
  configured directory in both the CLI and the dashboard.
- **Audit trail recorded the confirmation flag as a tool parameter.** The
  trail now stores the redacted parameters and a dedicated `approved` column.
- **Report listings were unbounded.** `GET /api/reports` is paginated and
  omits the report bodies unless they are explicitly requested.
- **CVE-001: Command injection** via `command.split()` in `system_tools.py`
- **CVE-003: TOCTOU race** in `memory.py` makedirs + chmod
- **CVE-004: Regex DoS** in `dependency_scanner.py` requirements parser
- **BUG-011 to BUG-025:** 15 bugs fixed (audit params, conversation history, regex issues, etc.)
- **QL-001 to QL-010:** 10 code quality improvements (imports, type hints, error handling)

### Changed
- The source tree moved to `src/aegisstack/`, so the package no longer
  installs top-level `agent`, `security`, `dev`, `ui` and `web` modules into
  `site-packages`. `main.py` remains as a compatibility shim.
- `pyproject.toml` is the single source of dependency truth. The separate
  `requirements.txt`, `requirements-web.txt` and `requirements-dev.txt` files
  were removed in favour of extras.
- The version is single-sourced in `src/aegisstack/__init__.py`.
- `GET /api/export` became `POST /api/export` with a JSON body, so the export
  parameters do not land in proxy access logs.
- The interactive API documentation is disabled and the unauthenticated
  endpoints no longer disclose the model or the Ollama host.
- The dashboard refuses to bind to a non-loopback address without a token,
  and throttles repeated authentication failures.
- The password prompt reads from the terminal instead of the process
  arguments, and the screen clear no longer shells out.
- The data directory is created with mode `0700` and the database and report
  files with mode `0600`.
- Linting moved from flake8 to Ruff, and the CI matrix now covers Python
  3.10 to 3.15.

### Security
- Unhandled dashboard errors return a generic message and a request identifier
  instead of a traceback
- API responses are marked `Cache-Control: no-store`
- Command execution remains restricted to the whitelist, and destructive or
  sensitive paths still require explicit confirmation

---

## [1.2.0] — 2026-12-01

### Added
- Per-task model routing with roles for default, code, security, fast,
  summarize and vision, resolved from a local configuration file
- Local configuration file support through `config.local.json`,
  `~/.config/aegisstack/config.json` or `AEGIS_CONFIG_FILE`, excluded from
  version control so personal model choices and tokens stay private
- `config.example.json` template and a `models` CLI command that shows the
  routing together with the models installed locally
- `model <name>` CLI command to switch the default model for a session
- `--list-models` and `--show-config` entry point flags, the latter masking
  secrets
- `AEGIS_MODEL_ROLE` environment variable accepting `role=model` pairs
- Ollama model discovery helper reporting parameter size, context length and
  capabilities
- Documentation for model evaluation and assignment in `docs/MODELS.md`
- Environment-driven configuration in `agent/config.py` covering the model,
  Ollama host, data and report directories, API token, upload limit, rate
  limit and logging
- Optional bearer-token authentication for the web dashboard API, compared in
  constant time
- Per-client rate limiting and upload size enforcement on the dashboard
- Security headers on every dashboard response, including a strict
  Content-Security-Policy, enabled by moving the dashboard CSS and JavaScript
  out of the template into locally served static assets
- Structured JSON logging with request identifiers, plus optional file output
- `GET /ready` readiness probe and `GET /api/version` endpoint
- Opt-in CORS allowlist via `AEGIS_CORS_ORIGINS`
- Container image with a non-root user, a health check and a hardened compose
  profile
- CI workflows for CodeQL, secret scanning, dependency review and audit,
  filesystem scanning, SBOM generation, Semgrep, OpenSSF Scorecard,
  multi-architecture image publishing with cosign signing, and releases with
  attestation
- Pre-commit configuration, Dependabot configuration and CODEOWNERS
- Documentation set under `docs/`: architecture, HTTP API, configuration,
  deployment, operations, testing, threat model and production readiness
- `SUPPORT.md`, `VERSIONING.md` and `CODE_OF_CONDUCT.md`

### Changed
- The agent routes tool results to the model that matches the task: security
  tools are explained by the security model, code tools by the code model
- The system prompt now forbids stating vulnerability details from memory and
  requires the model to base security answers on tool output only
- Reasoning models that return an empty answer are retried with a larger
  output budget, and the reasoning text is used as a last resort
- The dashboard DOM no longer builds markup with `innerHTML`, removing the
  injection path in the statistics and tool listings
- The dashboard page now prompts for the API token when authentication is
  enabled and keeps it in `sessionStorage`
- `AgentBrain` and `ToolController` take their model, Ollama host and data
  paths from the resolved configuration
- `main.py` accepts `--version` and honours the configured bind address
- The container image publishes only the release version, the series version
  and the moving branch and `latest` tags; the per-commit tag is dropped and
  the source revision stays available in the image labels
- The container workflow prunes the package versions that no published tag
  points to, so superseded builds do not pile up in the registry

### Removed
- The optional voice interface (`ui/voice.py`, the `voice` CLI command and the
  sounddevice/faster-whisper/pyttsx3 extras)

### Fixed
- The release workflow verifies the tag against the version declared in
  `agent/config.py`, which the previous pattern never matched, and it now
  builds the release notes from the changelog section of the released version
- The version is declared once in `agent/config.py` and imported by the entry
  point, so `--version` and `GET /api/version` cannot drift apart
- The release tag is signed with a cosign bundle over the tag object, because
  cosign 3 no longer accepts a `git+file://` reference
- The package retention keeps the platform and attestation manifests that the
  published images reference, together with the signatures and the referrer
  index attached to them, so pruning never leaves a published tag pointing at
  an incomplete or unsigned image

### Security
- Unhandled dashboard errors return a generic message and a request identifier
  instead of a traceback
- API responses are marked `Cache-Control: no-store`
- Command execution remains restricted to the whitelist, and destructive or
  sensitive paths still require explicit confirmation

---

## [1.1.0] — 2026-11-30

### Added
- Live CVE lookups against the NVD and CIRCL APIs (optional, offline fallback kept)
- PCAP/Wireshark text export parser with flow, DNS and plaintext-traffic analysis
- Report export to Markdown, HTML and PDF (dependency-free PDF writer)
- Dependency vulnerability scanner (`pip-audit`, `npm audit`, bundled advisory DB)
- SAST integration for Bandit and Semgrep with a built-in pattern fallback
- Refactoring advisor with heuristics and an optional AI review pass
- Vector memory with FAISS/ChromaDB backends and a dependency-free fallback
- Project knowledge base indexing and semantic search over your codebase
- Automatic summarisation of long conversations
- Scheduled log monitoring with console, file and webhook alerting
- Local web dashboard (FastAPI) with chat, log upload and code review
- Optional voice interface (Whisper STT + TTS)

### Changed
- Sensitive commands now require an explicit confirmation before execution
- Every tool action is logged to SQLite and can be inspected with `memory`
- Brain tool-call parsing now handles fenced JSON and nested parameters
- Fixed project scaffolding for `python-api`, `security-tool` and `node-api`
  templates (literal braces previously broke file generation)
- Fixed empty-log handling in the log analyzer
- `flake8` now passes on the whole repository (was failing before)

---

## [1.0.0] — 2025-01-01

### Added
- Log analyzer with threat pattern detection (SSH brute force, SQLi, XSS, privilege escalation)
- Nmap output parser with port risk assessment
- CVE and vulnerability explainer knowledge base
- Password strength checker with entropy calculation
- Code reviewer with multi-language static security analysis (Python, JS, C, SQL)
- Code generator with templates (CLI, Flask API, Express API, C tool, scanner)
- Unit test generator for Python and JavaScript
- Project scaffold creator (python-cli, python-api, security-tool, node-api)
- Agent brain with LLM routing and tool dispatch
- Persistent memory (SQLite — messages, reports, notes)
- System tools (safe file reading, whitelisted commands)
- Interactive CLI with rich terminal formatting
- GitHub documentation (README, CONTRIBUTING, SECURITY)
- CI/CD pipeline with GitHub Actions
- One-shot mode (--analyze-log, --review-code flags)

---

## Planned

- Multi-agent coordination
- Threat intelligence feed integration (Shodan, VirusTotal)
- Git repository security scanning
- Kubernetes/cloud security checks
- Real-time log tailing with streaming analysis
