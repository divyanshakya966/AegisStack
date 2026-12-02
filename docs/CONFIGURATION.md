# Configuration

## Table of Contents

- [Sources and Precedence](#sources-and-precedence)
- [The Local Configuration File](#the-local-configuration-file)
- [Environment Variables](#environment-variables)
- [Command-line Overrides](#command-line-overrides)
- [Directory Layout](#directory-layout)
- [Persistent Data](#persistent-data)
- [Logging](#logging)
- [Ollama](#ollama)
- [Container Configuration](#container-configuration)
- [Examples](#examples)

---

## Sources and Precedence

Settings are resolved in this order, highest priority first:

1. Explicit command-line flag (`--model`, `--host`, `--port`)
2. Environment variable (`AEGIS_MODEL`, `AEGIS_HOST`, `AEGIS_PORT`)
3. The local configuration file (`config.local.json`)
4. Built-in default

Invalid values are rejected safely: an unparsable integer, an out-of-range
value or a value of the wrong type logs a warning and falls back to the
default instead of failing the process. A configuration file whose root is
not a JSON object is ignored entirely. The only exception is an unknown
option name passed programmatically, which raises `AttributeError`.

## The Local Configuration File

`config.local.json` holds personal settings, including the model assigned to
each task role. It is git-ignored, so your choices never reach the repository.

```bash
cp config.example.json config.local.json
```

The file is searched in this order:

| Order | Path |
|-------|------|
| 1 | the path in `AEGIS_CONFIG_FILE` |
| 2 | `<project>/config.local.json` |
| 3 | `~/.config/aegisstack/config.json` |
| 4 | `~/.aegisstack/config.json` |

It accepts the same settings as the environment plus a `models` mapping:

```json
{
  "_comment": "Personal settings, ignored by the loader.",
  "model": "qwen3:4b",
  "models": {
    "default": "qwen3:4b",
    "code": "qwen2.5-coder:7b",
    "security": "qwen3:4b",
    "fast": "qwen3:1.7b",
    "summarize": "qwen3:1.7b",
    "vision": "Qwen3.5-4B-Qwensploit:latest"
  },
  "ollama_host": "http://localhost:11434"
}
```

Keys starting with `_` are treated as comments. Any other unknown key is
reported in the log and skipped.

The file accepts the same settings as the environment, using the key names
below:

| Key | Type | Meaning |
|-----|------|---------|
| `model` | string | Primary model, used when a role has no entry |
| `models` | object | Role to model mapping |
| `ollama_host` | string | Base URL of the Ollama server |
| `api_token` | string | Bearer token for the dashboard API |
| `data_dir` | string | Directory for the database and vector index |
| `reports_dir` | string | Directory for exported reports |
| `cors_origins` | array | Allowed cross-origin list |
| `max_upload_bytes` | integer | Upload size limit in bytes |
| `rate_limit_per_minute` | integer | Per-client request budget |
| `log_level` | string | `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` |
| `log_format` | string | `json` or `text` |
| `log_file` | string | Path of an additional log file |
| `host` | string | Dashboard bind address |
| `port` | integer | Dashboard bind port |

Inspect what was resolved, with secrets masked:

```bash
aegis --show-config
```

The full model routing guide is in [MODELS.md](MODELS.md).

## Environment Variables

### Model and inference

| Variable | Default | Purpose |
|----------|---------|---------|
| `AEGIS_MODEL` | `llama3` | Model passed to Ollama |
| `OLLAMA_MODEL` | unset | Fallback for `AEGIS_MODEL`, for compatibility with existing setups |
| `OLLAMA_HOST` | `http://localhost:11434` | Base URL of the Ollama server. A trailing slash is stripped. |
| `AEGIS_MODEL_ROLE` | unset | Comma-separated `role=model` pairs that override the file, for example `code=qwen2.5-coder:7b,security=qwen3:4b` |

### Storage

| Variable | Default | Purpose |
|----------|---------|---------|
| `AEGIS_DATA_DIR` | `<project>/data` in a checkout, `~/.local/share/aegisstack` once installed | Directory holding `memory.db` and `vector_index.json` |
| `AEGIS_REPORTS_DIR` | `<cwd>/reports` | Directory where exported reports are written |

### Web dashboard

| Variable | Default | Purpose |
|----------|---------|---------|
| `AEGIS_API_TOKEN` | unset | When set, all `/api/*` routes require `Authorization: Bearer <token>` |
| `AEGIS_HOST` | `127.0.0.1` | Bind address for the dashboard |
| `AEGIS_PORT` | `8000` | Bind port for the dashboard |
| `AEGIS_CORS_ORIGINS` | unset | Comma-separated origin allowlist. Unset means cross-origin requests are refused. |
| `AEGIS_MAX_UPLOAD_BYTES` | `5242880` | Maximum upload size in bytes. Values below 1024 are rejected in favour of the default. |
| `AEGIS_RATE_LIMIT_PER_MINUTE` | `60` | Requests per minute per client address. `0` disables the limit. |

### Observability

| Variable | Default | Purpose |
|----------|---------|---------|
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` |
| `AEGIS_LOG_FORMAT` | `json` | `json` for one object per line, `text` for human-readable output |
| `AEGIS_LOG_FILE` | unset | Path of an additional log file. Parent directories are created automatically. |

## Command-line Overrides

| Flag | Overrides | Notes |
|------|-----------|-------|
| `--model` | `AEGIS_MODEL`, `OLLAMA_MODEL` | |
| `--host` | `AEGIS_HOST` | Dashboard bind address |
| `--port` | `AEGIS_PORT` | Dashboard bind port |
| `--formats` | none | Export formats for `--export` |
| `--interval` | none | Poll interval in seconds for `--monitor` |
| `--no-memory` | none | Disables SQLite persistence for the run |
| `--verbose` | none | Enables verbose agent output |
| `--json` | none | Emits findings as JSON on stdout |
| `--sarif` | none | Emits findings as SARIF 2.1.0 on stdout |
| `--output` | none | Writes the report to a file instead of stdout |
| `--fail-on` | none | Exit with code 2 when findings meet the threshold (`critical`, `high`, `medium`, `low`) |
| `--version` | none | Prints the version and exits |

## Directory Layout

```text
<project root>/
├── src/aegisstack/
│   ├── agent/        LLM orchestration, tools, memory, reporting, approvals
│   ├── security/     Log, nmap, pcap, vulnerability and password analysis
│   ├── dev/          Code review, generation, scaffolding, dependency and SAST scanning
│   ├── ui/           Interactive CLI
│   ├── web/          FastAPI dashboard, templates and static assets
│   ├── cli.py        Argument parsing and the `aegis` entry point
│   └── __init__.py   Version and path constants
├── data/             Persistent state (git-ignored contents)
├── reports/          Exported reports (git-ignored contents)
├── main.py           Compatibility shim, calls `aegisstack.cli:main`
└── pyproject.toml    Package metadata, dependencies and tooling configuration
```

Once installed, the package lives under `site-packages/aegisstack` and the
data directory moves to `~/.local/share/aegisstack` unless `AEGIS_DATA_DIR`
says otherwise. The data directory is created with mode `0700`, and the
database and exported reports with mode `0600`.

## Persistent Data

Two files are created under `AEGIS_DATA_DIR`:

| File | Contents | Backup notes |
|------|----------|--------------|
| `memory.db` | SQLite database with messages, reports, notes, actions and summaries | Copy the file while the agent is stopped, or use `sqlite3 memory.db ".backup out.db"` while it runs |
| `vector_index.json` | Vector memory index | Regenerable; the knowledge base can be rebuilt with `aegis --index <dir>` |

Both are excluded from version control. They contain conversation content and
may contain sensitive material, so treat them as confidential. The audit
trail inside `memory.db` stores the redacted parameters of every tool call
and whether it was approved.

## Logging

Logs go to stderr. With the default `json` format each line is a complete JSON
object:

```json
{"timestamp": "2026-11-30T10:15:00+0000", "level": "INFO", "logger": "aegis.web", "message": "request", "event": "request", "request_id": "9f2c1ab34de5f601", "path": "/api/chat", "method": "POST", "status_code": 200, "duration_ms": 812.44, "client": "127.0.0.1"}
```

With `AEGIS_LOG_FORMAT=text` the same records are rendered for humans:

```text
2026-11-30 10:15:00 INFO    aegis.web: request | event=request request_id=9f2c1ab34de5f601 path=/api/chat status_code=200
```

The `request_id` is returned to the client in the `X-Request-ID` header, so a
client-visible error can always be traced to a log line.

## Ollama

The agent talks to Ollama over HTTP:

| Endpoint | Purpose | Timeout |
|----------|---------|---------|
| `GET {OLLAMA_HOST}/api/tags` | Model discovery during startup | 5 seconds |
| `POST {OLLAMA_HOST}/api/chat` | Inference | 120 seconds |

If Ollama is unreachable the agent still starts. The one-shot CLI modes and
every tool that does not need the model keep working; only natural-language
routing is unavailable.

## Container Configuration

The container image reads the same variables. `docker-compose.yml` sets the
following and expects a `.env` file containing `AEGIS_API_TOKEN`:

```bash
cat > .env <<'EOF'
AEGIS_API_TOKEN=replace-with-a-long-random-value
EOF
docker compose up -d
```

Inside a container, `localhost` refers to the container, so `OLLAMA_HOST` must
point at the host or at a sidecar. The supplied compose file uses
`http://host.docker.internal:11434` and adds the matching `extra_hosts` entry.

## Examples

Local analysis with a separate data directory:

```bash
export AEGIS_DATA_DIR=/srv/aegis/state
export AEGIS_MODEL=codellama
aegis --analyze-log /var/log/auth.log
```

Hardened dashboard behind a reverse proxy:

```bash
export AEGIS_HOST=127.0.0.1
export AEGIS_PORT=8000
export AEGIS_API_TOKEN="$(openssl rand -hex 32)"
export AEGIS_LOG_FORMAT=json
export AEGIS_LOG_FILE=/var/log/aegis/aegis.log
export AEGIS_RATE_LIMIT_PER_MINUTE=30
aegis --serve
```

Verbose local debugging:

```bash
export AEGIS_LOG_FORMAT=text
export LOG_LEVEL=DEBUG
aegis --verbose
```
