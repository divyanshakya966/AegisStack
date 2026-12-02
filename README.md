# AegisStack

![AegisStack — local-first security and engineering](docs/assets/aegisstack-banner.svg)

> A local-first, private toolkit for cybersecurity analysis and software development, powered by Ollama and local models.

[![CI](https://github.com/divyanshakya966/AegisStack/actions/workflows/ci.yml/badge.svg)](https://github.com/divyanshakya966/AegisStack/actions/workflows/ci.yml)
[![CodeQL](https://github.com/divyanshakya966/AegisStack/actions/workflows/codeql.yml/badge.svg)](https://github.com/divyanshakya966/AegisStack/actions/workflows/codeql.yml)
[![Security](https://github.com/divyanshakya966/AegisStack/actions/workflows/security.yml/badge.svg)](https://github.com/divyanshakya966/AegisStack/actions/workflows/security.yml)
[![Python](https://img.shields.io/badge/Python-3.10%2B-blue?logo=python)](https://www.python.org/)
[![License](https://img.shields.io/badge/License-MIT-green)](LICENSE)
[![Ollama](https://img.shields.io/badge/Powered%20by-Ollama-orange)](https://ollama.com)
[![Container](https://img.shields.io/badge/Container-ghcr.io-informational)](https://github.com/divyanshakya966/AegisStack/pkgs/container/aegisstack)

---

## Table of Contents

- [Overview](#overview)
- [Capabilities](#capabilities)
- [Quick Start](#quick-start)
- [Usage](#usage)
- [Container](#container)
- [Security Model](#security-model)
- [Configuration](#configuration)
- [Extending](#extending)
- [Development and CI](#development-and-ci)
- [Documentation](#documentation)
- [Production Readiness](#production-readiness)
- [Contributing](#contributing)
- [License](#license)

---

## Overview

AegisStack routes natural-language requests from a terminal or an HTTP client
to a fixed catalogue of security and development tools, and records every action
it performs so the work can be audited afterwards.

The design constraints are deliberate:

- **Local-first.** Inference runs on Ollama on your host. No cloud model
  provider is contacted.
- **No arbitrary code execution.** The model can request one of a fixed set of
  tools. Its arguments are data, never code.
- **Auditable.** Every tool invocation is written to SQLite with its
  parameters and result.
- **Small dependency surface.** The core agent needs only `requests` and
  `rich`. Every heavier tool is an optional extra with a built-in fallback.

## Capabilities

| Area | Capabilities |
|------|--------------|
| Cybersecurity | Log threat detection, nmap parsing, PCAP text export analysis, offline and live CVE explanation, password strength scoring |
| Software development | Multi-language static code review, code and test generation, project scaffolding, refactoring advice |
| Supply chain | Dependency auditing (`pip-audit`, `npm audit`, bundled advisory database), SAST (Bandit, Semgrep, built-in patterns) |
| Automation | Safe file reading, whitelisted command execution with approval gates, scheduled log monitoring, console/file/webhook alerting |
| Memory | SQLite conversations and audit trail, vector memory with FAISS, ChromaDB or a dependency-free fallback, searchable project knowledge base |
| Interfaces | Interactive CLI, one-shot CLI modes, local FastAPI dashboard |
| Reporting | Markdown, HTML and dependency-free PDF export, plus an OpenAPI-documented HTTP API |

## Quick Start

### Prerequisites

- Python 3.10 or newer
- [Ollama](https://ollama.com) running locally, with at least one model pulled
  (optional: the one-shot modes work without a model)

### Installation

AegisStack installs a single command, `aegis`, the same way the security
tools on Kali Linux are installed.

**From PyPI (recommended)**

```bash
pip install aegisstack            # the core tool
pip install "aegisstack[web]"     # with the dashboard
```

**From a checkout**

```bash
git clone https://github.com/divyanshakya966/AegisStack.git
cd AegisStack

python3 -m venv venv
source venv/bin/activate            # Windows: venv\Scripts\activate
pip install --upgrade pip
pip install -e ".[web]"

ollama pull llama3                  # optional, for natural-language routing
aegis
```

**On Kali Linux, Debian and Ubuntu**

```bash
sudo apt install ./aegisstack_*.deb
aegis --help
```

**On Fedora, RHEL and openSUSE**

```bash
sudo dnf install ./aegisstack-*.noarch.rpm
aegis --help
```

Build the archives yourself with `make packages`, or pull the published
container image:

```bash
make deb       # dist/aegisstack_<version>_all.deb
make rpm       # dist/aegisstack-<version>-1.noarch.rpm
docker pull ghcr.io/divyanshakya966/aegisstack:latest
```

Both package formats install the same `aegis` command, the bash and zsh
completion scripts, a hardened systemd unit and an environment file. The
dashboard runtime is an optional companion package, `aegisstack-web`.

Verify:

```bash
aegis --version
aegis --analyze-log /var/log/auth.log
python -m pytest tests/ -q
```

### Command summary

| Command | Purpose |
|---------|---------|
| `aegis` | Interactive assistant |
| `aegis --sast <path>` | Static analysis (Bandit/Semgrep) |
| `aegis --deps <path>` | Dependency vulnerability audit |
| `aegis --review-code <file>` | Review a source file |
| `aegis --analyze-log <file>` | Analyse a log file for threats |
| `aegis --cve <CVE-ID> [--live]` | Explain a vulnerability |
| `aegis --serve` | Local web dashboard |
| `aegis --show-config` | Print the resolved configuration, secrets masked |
| `aegis --version` | Print the version |

Run `aegis --help` for the full list.

## Usage

### Interactive mode

```bash
aegis                     # default model
aegis --model codellama   # better for code tasks
aegis --no-memory         # disable persistence
aegis --verbose           # debug output
```

Type `help` inside the session for the command list.

| Command | Description |
|---------|-------------|
| `help` | Show all commands |
| `tools` | List available tools |
| `models` | Show the model routing and the models installed locally |
| `model <name>` | Switch the default model for this session |
| `analyze <file>` | Analyse a log file for threats |
| `nmap <file>` | Parse nmap scan output |
| `pcap <file>` | Analyse a tshark/Wireshark text export |
| `vuln <cve/name>` | Explain a CVE or vulnerability |
| `cve <cve> [--live]` | Explain a CVE, optionally via the live API |
| `passcheck <pass>` | Check password strength |
| `monitor <file>` | Watch a log file and alert on new threats |
| `review <file>` | Review code for security issues |
| `refactor <file>` | Suggest refactoring steps |
| `generate <lang>` | Generate a code template |
| `tests <file>` | Generate unit tests |
| `scaffold <name> [type]` | Create a project structure |
| `deps [dir]` | Audit dependencies for known vulnerabilities |
| `sast <dir> [engine]` | Run Bandit or Semgrep static analysis |
| `index [dir]` | Index a project into the knowledge base |
| `ask <question>` | Ask questions about the indexed project |
| `remember <text>` | Store a note in vector memory |
| `recall <query>` | Search vector memory |
| `export <file\|latest>` | Export a report to md, html or pdf |
| `read <file>` | Read a file |
| `run <command>` | Run a whitelisted command |
| `reports` | List stored reports |
| `memory` | Show memory statistics |
| `serve` | Start the local web dashboard |
| `reset` | Clear conversation context |
| `exit` | Exit the agent |

### One-shot modes

These bypass the model entirely, so they are deterministic and suitable for
scripting and CI.

```bash
aegis --analyze-log /var/log/auth.log
aegis --review-code myapp.py
aegis --refactor myapp.py
aegis --cve CVE-2021-44228 --live
aegis --pcap capture.txt
aegis --deps .
aegis --sast src/
aegis --index .
aegis --export latest --formats md,html,pdf
aegis --monitor /var/log/auth.log --interval 10
aegis --serve --port 8000

# Inspect the model setup
aegis --list-models
aegis --show-config
```

### Natural language

```
You: Can you explain what Log4Shell is and how to fix it?
You: Review this Python file for SQL injection vulnerabilities
You: Generate a Flask REST API template
You: What are the risks of leaving port 445 open?
```

### Web dashboard

```bash
pip install fastapi uvicorn python-multipart
export AEGIS_API_TOKEN="$(openssl rand -hex 32)"   # optional on localhost
aegis --serve
```

Open <http://127.0.0.1:8000>. The dashboard provides chat, log upload and
analysis, code upload and review, CVE lookup, live agent statistics and the
tool list. All assets are served locally; there are no CDN requests. The full
API reference is in [docs/API.md](docs/API.md).

## Container

```bash
docker build -t aegisstack:1.2.0 .

docker run --rm -p 127.0.0.1:8000:8000 \
  -e AEGIS_API_TOKEN="$(openssl rand -hex 32)" \
  -v aegis-data:/app/data -v aegis-reports:/app/reports \
  aegisstack:1.2.0
```

The image runs as a non-root user, ships no model weights, exposes a health
check and is scanned and signed in CI. `docker-compose.yml` adds a read-only
root filesystem, dropped capabilities and resource limits. See
[docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## Security Model

Implemented controls:

- Command execution against a fixed whitelist with shell metacharacters blocked.
- Explicit human confirmation for sensitive commands and sensitive paths.
- Approval is enforced by a signed, single-purpose token bound to the exact
  action and target, so a confirmation for one command cannot be replayed for
  another.
- A closed tool vocabulary; unknown tool names from the model are rejected.
- Privileged parameters (`confirmed`, `force`, `bypass`, ...) are stripped
  from every model-issued tool call, so the model cannot approve itself.
- Knowledge-base content is fenced and marked untrusted, so a poisoned
  document cannot turn into an instruction.
- Optional bearer-token authentication on the dashboard API, compared in
  constant time, with throttling after repeated failures.
- The dashboard refuses to bind to a non-loopback address without a token.
- Per-client rate limiting and upload size limits.
- A strict Content-Security-Policy plus the standard hardening headers, with no
  third-party assets.
- Generic error responses; stack traces are logged, never returned.
- The interactive API documentation is disabled in production builds.
- An audit trail of every tool invocation, with redacted parameters, the
  approval state, structured JSON logs and request identifiers.
- Outbound vulnerability lookups are opt-in per request.

The full analysis, including accepted risks, is in
[docs/THREAT_MODEL.md](docs/THREAT_MODEL.md).

```python
ALLOWED_COMMANDS = {
    "ls", "pwd", "whoami", "id", "uname", "uptime", "df", "du",
    "free", "top", "ps", "netstat", "ss", "ifconfig", "ip", "ping",
    "date", "hostname", "env", "echo", "cat", "head", "tail", "wc",
    "find", "grep", "which", "whereis", "file", "stat"
}
```

Commands such as `find`, `grep`, `cat` and `env`, and any command touching a
sensitive path (`/etc/shadow`, `~/.ssh`, `.env`), require approval:

```text
⚠️  Sensitive command requires approval:
   cat ~/.ssh/id_rsa
Proceed? [y/N]
```

## Configuration

Every setting is environment-driven. The full reference is in
[docs/CONFIGURATION.md](docs/CONFIGURATION.md).

| Variable | Default | Purpose |
|----------|---------|---------|
| `AEGIS_MODEL` | `llama3` | Model passed to Ollama |
| `OLLAMA_HOST` | `http://localhost:11434` | Ollama base URL |
| `AEGIS_DATA_DIR` | `<project>/data` | SQLite database and vector index |
| `AEGIS_REPORTS_DIR` | `<cwd>/reports` | Exported reports |
| `AEGIS_API_TOKEN` | unset | Enables bearer-token authentication |
| `AEGIS_HOST` / `AEGIS_PORT` | `127.0.0.1` / `8000` | Dashboard bind address |
| `AEGIS_CORS_ORIGINS` | unset | Comma-separated origin allowlist |
| `AEGIS_MAX_UPLOAD_BYTES` | `5242880` | Upload size limit |
| `AEGIS_RATE_LIMIT_PER_MINUTE` | `60` | Per-client request budget |
| `LOG_LEVEL` | `INFO` | Log level |
| `AEGIS_LOG_FORMAT` | `json` | `json` or `text` |
| `AEGIS_LOG_FILE` | unset | Additional log file |

### Local model routing

Different tasks can use different models. The mapping lives in
`config.local.json`, which is git-ignored, so your choices and any token
stored beside them stay out of the repository.

```bash
cp config.example.json config.local.json
aegis --list-models     # show the installed models and the routing
aegis --show-config     # show the resolved configuration, secrets masked
```

```json
{
  "model": "qwen3:4b",
  "models": {
    "default": "qwen3:4b",
    "code": "qwen2.5-coder:7b",
    "security": "qwen3:4b",
    "fast": "qwen3:1.7b",
    "summarize": "qwen3:1.7b",
    "vision": "Qwen3.5-4B-Qwensploit:latest"
  }
}
```

The roles are `default`, `code`, `security`, `fast`, `summarize` and `vision`.
The role that explains a tool result follows the tool, so security tools are
explained by the security model and code tools by the code model.

Inside an interactive session, `models` shows the routing and the installed
models, and `model <name>` switches the default for that session.

The guide for evaluating your own models and assigning the roles is in
[docs/MODELS.md](docs/MODELS.md).

### Optional extras

```bash
pip install fastapi uvicorn python-multipart httpx   # dashboard (httpx = test client)
pip install bandit semgrep pip-audit                 # SAST and dependency auditing
pip install faiss-cpu chromadb                       # vector memory backends
```

Each extra degrades gracefully: without `faiss` the built-in vector store is
used, without `bandit` or `semgrep` the built-in pattern scanner runs, and
without `pip-audit` a bundled advisory database is used.

### Model selection

| Model | Best for | RAM required |
|-------|----------|--------------|
| `llama3` | General purpose | about 8 GB |
| `codellama` | Code generation and review | about 8 GB |
| `mistral` | Fast, general purpose | about 4 GB |
| `llama3:70b` | Highest quality | about 40 GB |

## Extending

### Add a tool

1. Implement the analysis logic in `src/aegisstack/security/`, `src/aegisstack/dev/` or `src/aegisstack/agent/`.
2. Register the instance in `ToolController.__init__`.
3. Add the dispatch entry in `ToolController._dispatch`:

   ```python
   self._dispatch["my_tool"] = ("my_tool", "analyze")
   ```

4. Add a CLI shortcut in `src/aegisstack/ui/cli.py`, list the tool in `REPORT_TOOLS` in
   `src/aegisstack/agent/brain.py` if it returns a report, and add tests.

The tool list sent to the model is generated from the dispatch table, so no
prompt change is required.

### Vector memory backends

| Backend | Selected when | Notes |
|---------|---------------|-------|
| `faiss` | `faiss-cpu` installed | Dense vectors, fastest |
| `chroma` | `chromadb` installed | Persistent collection |
| `builtin` | always available | Cosine similarity in pure Python, no dependencies |

Force one with `VectorMemory(backend="faiss")`.

## CI and machine-readable output

Every one-shot scan can emit JSON or SARIF on stdout and set a meaningful
exit code, so it can be dropped straight into a pipeline.

```bash
aegis --sast src/ --json --fail-on critical     # exit 2 when criticals are found
aegis --deps . --sarif --output findings.sarif
aegis --review-code app.py --json > review.json
```

| Exit code | Meaning |
|-----------|---------|
| `0` | Success, no findings at or above the threshold |
| `1` | Error, the scan could not complete |
| `2` | Findings were detected at or above `--fail-on` |
| `130` | Interrupted by the user |
| `-1` | The request was not handled |

Human-readable logs always go to stderr, so `--json` output stays parseable
even when a scan emits progress messages.

### Use as a GitHub Action

```yaml
- uses: divyanshakya966/AegisStack/action@v1
  with:
    scan: sast
    path: src/
    fail-on: high
```

The action uploads the SARIF report and the JSON findings as build
artifacts, and fails the job when the threshold is met.

## Development and CI

```bash
pip install -e ".[dev,web]"
pre-commit install

pytest tests/ -v --cov=src/aegisstack --cov-report=term-missing
ruff check .
black --check --line-length 120 src tests main.py
mypy
```

Or use the Makefile targets: `make install-dev`, `make test`, `make lint`,
`make typecheck`, `make check`, `make lock`.

| Workflow | Purpose |
|----------|---------|
| `ci.yml` | Lint, tests on Python 3.10 to 3.15 across Linux, macOS and Windows, end-to-end CLI and dashboard smoke test, container build and Trivy scan |
| `codeql.yml` | CodeQL analysis for Python, weekly |
| `security.yml` | Secret scanning, dependency review and audit of the hash-pinned lockfile, filesystem scan, SBOM, Semgrep, OpenSSF Scorecard |
| `container.yml` | Multi-architecture image build, scan, push to GHCR, cosign signing |
| `release.yml` | Version verification, tests, SBOM, GitHub release, attestation |

The pipeline enforces a coverage floor of 70 percent. Current coverage is 74
percent across 272 passing tests. Details are in [docs/TESTING.md](docs/TESTING.md).

## Documentation

| Document | Contents |
|----------|----------|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Components, data flows, trust boundaries, design decisions, extension points |
| [docs/API.md](docs/API.md) | HTTP API reference with authentication, limits and examples |
| [docs/CONFIGURATION.md](docs/CONFIGURATION.md) | Every environment variable and directory layout |
| [docs/MODELS.md](docs/MODELS.md) | Per-task model routing, how to evaluate and assign your own local models |
| [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) | Local, container, reverse proxy and systemd deployment, hardening checklist |
| [docs/OPERATIONS.md](docs/OPERATIONS.md) | Observability, health probes, backup and restore, audit trail, troubleshooting |
| [docs/TESTING.md](docs/TESTING.md) | Test strategy, coverage, writing tests, CI pipeline |
| [docs/THREAT_MODEL.md](docs/THREAT_MODEL.md) | Assets, boundaries, STRIDE analysis, abuse cases, accepted risks |
| [docs/READINESS.md](docs/READINESS.md) | Honest assessment of what is and is not production ready |
| [SECURITY.md](SECURITY.md) | Vulnerability disclosure policy |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Development workflow, commit conventions, review process |
| [CHANGELOG.md](CHANGELOG.md) | Release history |
| [VERSIONING.md](VERSIONING.md) | Versioning and support policy |
| [SUPPORT.md](SUPPORT.md) | Where to get help and how to report issues |

## Production Readiness

This project is a production-quality engineering tool, not a certified
security product. It is well suited to an analyst workstation, a CI pipeline
and an internal assistant behind a reverse proxy. It is **not** a SIEM
collector, a certified vulnerability scanner or a SOAR platform, and it does
not provide multi-tenancy, high availability or compliance evidence.

The detailed assessment, including what would be required to close each gap,
is in [docs/READINESS.md](docs/READINESS.md).

## Contributing

Contributions are welcome. Please read [CONTRIBUTING.md](CONTRIBUTING.md) and
[CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) first.

```bash
git checkout -b feature/my-feature
# make the change, add tests, update the documentation
pre-commit run --all-files
git commit -m "feat: add my feature"
git push origin feature/my-feature
```

## Legal and ethical notice

This tool is intended for:

- Security professionals performing authorized penetration testing
- Developers reviewing their own code
- System administrators managing their own infrastructure

Never use this tool against systems you do not own or have explicit written
permission to test.

## License

MIT. See [LICENSE](LICENSE).

## Acknowledgments

- [Ollama](https://ollama.com) — local LLM runtime
- [Rich](https://github.com/Textualize/rich) — terminal formatting
- [FastAPI](https://fastapi.tiangolo.com) — dashboard framework
- [NVD](https://nvd.nist.gov) and [CIRCL](https://www.circl.lu) — vulnerability data
