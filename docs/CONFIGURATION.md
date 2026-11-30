# Configuration

## Table of Contents

- [Precedence](#precedence)
- [Environment Variables](#environment-variables)
- [Command-line Overrides](#command-line-overrides)
- [Directory Layout](#directory-layout)
- [Persistent Data](#persistent-data)
- [Logging](#logging)
- [Ollama](#ollama)
- [Container Configuration](#container-configuration)
- [Examples](#examples)

---

## Precedence

Settings are resolved in this order, highest priority first:

1. Explicit command-line flag (`--model`, `--host`, `--port`)
2. Environment variable (`AEGIS_MODEL`, `AEGIS_HOST`, `AEGIS_PORT`)
3. Built-in default

Invalid values are rejected safely: an unparsable integer or an out-of-range
value logs a warning and falls back to the default instead of failing the
process. The only exception is an unknown option name passed programmatically,
which raises `AttributeError`.

## Environment Variables

### Model and inference

| Variable | Default | Purpose |
|----------|---------|---------|
| `AEGIS_MODEL` | `llama3` | Model passed to Ollama |
| `OLLAMA_MODEL` | unset | Fallback for `AEGIS_MODEL`, for compatibility with existing setups |
| `OLLAMA_HOST` | `http://localhost:11434` | Base URL of the Ollama server. A trailing slash is stripped. |

### Storage

| Variable | Default | Purpose |
|----------|---------|---------|
| `AEGIS_DATA_DIR` | `<project>/data` | Directory holding `memory.db` and `vector_index.json` |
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
| `--version` | none | Prints the version and exits |

## Directory Layout

```text
<project root>/
├── agent/            LLM orchestration, tools, memory, reporting
├── security/         Log, nmap, pcap, vulnerability and password analysis
├── dev/              Code review, generation, scaffolding, dependency and SAST scanning
├── ui/               Interactive CLI and optional voice interface
├── web/              FastAPI dashboard, templates and static assets
├── data/             Persistent state (git-ignored contents)
├── reports/          Exported reports (git-ignored contents)
└── main.py           Entry point
```

## Persistent Data

Two files are created under `AEGIS_DATA_DIR`:

| File | Contents | Backup notes |
|------|----------|--------------|
| `memory.db` | SQLite database with messages, reports, notes, actions and summaries | Copy the file while the agent is stopped, or use `sqlite3 memory.db ".backup out.db"` while it runs |
| `vector_index.json` | Vector memory index | Regenerable; the knowledge base can be rebuilt with `python main.py --index <dir>` |

Both are excluded from version control. They contain conversation content and
may contain sensitive material, so treat them as confidential.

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
python main.py --analyze-log /var/log/auth.log
```

Hardened dashboard behind a reverse proxy:

```bash
export AEGIS_HOST=127.0.0.1
export AEGIS_PORT=8000
export AEGIS_API_TOKEN="$(openssl rand -hex 32)"
export AEGIS_LOG_FORMAT=json
export AEGIS_LOG_FILE=/var/log/aegis/aegis.log
export AEGIS_RATE_LIMIT_PER_MINUTE=30
python main.py --serve
```

Verbose local debugging:

```bash
export AEGIS_LOG_FORMAT=text
export LOG_LEVEL=DEBUG
python main.py --verbose
```
