# HTTP API Reference

## Table of Contents

- [Overview](#overview)
- [Authentication](#authentication)
- [Rate Limiting](#rate-limiting)
- [Upload Limits](#upload-limits)
- [Security Headers](#security-headers)
- [Error Format](#error-format)
- [Endpoint Summary](#endpoint-summary)
- [Endpoints](#endpoints)
- [Example Session](#example-session)

---

## Overview

The dashboard exposes a small JSON API alongside a single HTML page.

| Property | Value |
|----------|-------|
| Base URL | `http://127.0.0.1:8000` (default bind address) |
| Default port | `8000`, override with `--port` or `AEGIS_PORT` |
| Content type | `application/json` for the API, `multipart/form-data` for uploads |
| OpenAPI schema | Disabled. The routes are not exposed as a browsable schema. |
| Static assets | `GET /static/app.css`, `GET /static/app.js` |
| API versioning | Paths are unversioned today. `GET /api/version` returns the build version so clients can detect changes. |

Start the server with:

```bash
aegis --serve
```

Bind it to a specific interface only when you understand the exposure:

```bash
aegis --serve --host 0.0.0.0 --port 8000
```

The server refuses to start on a non-loopback address unless
`AEGIS_API_TOKEN` is set, because an unauthenticated dashboard reachable
from the network would expose the command execution surface to anyone who
can reach the port.

The server has no transport security of its own. Put it behind a TLS
terminating reverse proxy before exposing it beyond localhost. See
[DEPLOYMENT.md](DEPLOYMENT.md).

## Authentication

Authentication is **optional and disabled by default**, because the dashboard
is designed to bind to `127.0.0.1` where only the local user can reach it.

Set `AEGIS_API_TOKEN` to require a bearer token on every `/api/*` route:

```bash
export AEGIS_API_TOKEN="$(openssl rand -hex 32)"
aegis --serve
```

Clients then send:

```
Authorization: Bearer <token>
```

| Condition | Status | Body |
|-----------|--------|------|
| No `Authorization` header, or a scheme other than `Bearer` | `401` | `{"detail":"missing bearer token"}` |
| Token does not match | `403` | `{"detail":"invalid bearer token"}` |
| Token matches | `200` | normal response |

The `401` response includes a `WWW-Authenticate: Bearer` header.

Repeated failures are throttled independently of the general rate limit:
after 5 failed attempts from the same client the address is blocked for 5
minutes and further attempts return `403`. A successful authentication
clears the counter.

The dashboard page itself is always served without authentication so the
browser can load it; the token is entered in the UI and stored in
`sessionStorage` for that tab only. `GET /health`, `GET /ready` and
`GET /api/version` are also unauthenticated so orchestrators can probe the
service without holding a credential.

## Rate Limiting

Every authenticated route is limited per client address.

| Setting | Environment variable | Default |
|---------|----------------------|---------|
| Requests per minute per client | `AEGIS_RATE_LIMIT_PER_MINUTE` | `60` |
| `0` disables the limit | | |

Exceeding the limit returns `429` with `{"detail":"rate limit exceeded"}`.
The limiter is in-process and resets when the service restarts.

## Upload Limits

| Setting | Environment variable | Default |
|---------|----------------------|---------|
| Maximum upload size | `AEGIS_MAX_UPLOAD_BYTES` | `5242880` (5 MiB) |

Uploads larger than the limit return `413` with
`{"detail":"upload exceeds <limit> bytes"}`. An upload that contains only
whitespace returns `400`.

## Security Headers

Every response carries the following headers:

| Header | Value |
|--------|-------|
| `X-Content-Type-Options` | `nosniff` |
| `X-Frame-Options` | `DENY` |
| `Referrer-Policy` | `no-referrer` |
| `Cross-Origin-Opener-Policy` | `same-origin` |
| `Cross-Origin-Resource-Policy` | `same-origin` |
| `Permissions-Policy` | `geolocation=(), microphone=(), camera=()` |
| `Content-Security-Policy` | `default-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'; object-src 'none'; img-src 'self' data:` |
| `X-Request-ID` | Echo of the inbound `X-Request-ID`, or a generated identifier |

Responses under `/api` also carry `Cache-Control: no-store`.

Cross-origin requests are refused by default. Setting `AEGIS_CORS_ORIGINS` to a
comma-separated allowlist enables CORS for exactly those origins.

## Error Format

Errors use FastAPI's standard envelope:

```json
{"detail": "message is required"}
```

Unhandled exceptions are converted into a generic response so that stack
traces and internal paths are never returned to a client:

```json
{"detail": "internal server error", "request_id": "9f2c1ab34de5f601"}
```

The same identifier appears in the structured server log, which lets an
operator correlate a client error with a log entry.

## Endpoint Summary

| Method | Path | Auth | Purpose |
|--------|------|------|---------|
| `GET` | `/` | no | Dashboard page |
| `GET` | `/health` | no | Liveness probe |
| `GET` | `/ready` | no | Readiness probe |
| `GET` | `/api/version` | no | Build and runtime information |
| `GET` | `/api/tools` | yes | List registered tools |
| `POST` | `/api/chat` | yes | Send a natural-language message |
| `POST` | `/api/analyze-log` | yes | Analyse an uploaded log file |
| `POST` | `/api/review-code` | yes | Review an uploaded source file |
| `POST` | `/api/cve` | yes | Explain a CVE or vulnerability |
| `GET` | `/api/reports` | yes | List stored reports (paginated) |
| `GET` | `/api/reports/{id}` | yes | Fetch one stored report with its content |
| `GET` | `/api/stats` | yes | Agent and memory statistics |
| `POST` | `/api/export` | yes | Export the most recent report |

## Endpoints

### `GET /`

Returns the dashboard HTML page. The page loads its CSS and JavaScript from
`/static`, so the dashboard works with no external network access.

```bash
curl -s http://127.0.0.1:8000/ | head -5
```

### `GET /health`

Liveness probe. Always returns `200` when the process is able to serve
requests, whether or not Ollama is reachable.

```json
{
  "status": "ok",
  "model": "llama3",
  "memory": true
}
```

### `GET /ready`

Readiness probe for orchestrators. Returns `200` when the agent is configured
and `503` otherwise.

```json
{
  "status": "ready",
  "model": "llama3",
  "uptime_seconds": 128.42,
  "auth_required": true
}
```

### `GET /api/version`

```json
{
  "name": "aegisstack",
  "version": "1.2.0",
  "auth_required": false
}
```

The endpoint deliberately does not disclose the configured model or the Ollama
host, because it is reachable without authentication.

### `GET /api/tools`

```bash
curl -s -H "Authorization: Bearer $AEGIS_API_TOKEN" \
  http://127.0.0.1:8000/api/tools
```

```json
{
  "tools": [
    "log_analyzer",
    "nmap_parser",
    "pcap_parser",
    "vulnerability_explainer",
    "password_checker",
    "code_reviewer",
    "code_generator",
    "test_generator",
    "project_scaffold",
    "dependency_scanner",
    "sast_scanner",
    "refactor_advisor",
    "report_exporter",
    "log_monitor",
    "file_reader",
    "command_runner",
    "vector_search",
    "knowledge_index",
    "knowledge_search"
  ]
}
```

### `POST /api/chat`

Request:

```json
{"message": "explain CVE-2021-44228"}
```

Response:

```json
{"response": "Log4Shell is a remote code execution vulnerability ..."}
```

An empty or missing `message` returns `400`.

```bash
curl -s -X POST http://127.0.0.1:8000/api/chat \
  -H "Authorization: Bearer $AEGIS_API_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"message": "what does the SSH brute force finding mean?"}'
```

### `POST /api/analyze-log`

Accepts a multipart upload with a single `file` field. The file is analysed as
text; it is never executed.

```bash
curl -s -X POST http://127.0.0.1:8000/api/analyze-log \
  -H "Authorization: Bearer $AEGIS_API_TOKEN" \
  -F "file=@/var/log/auth.log"
```

```json
{"report": "SECURITY LOG ANALYSIS REPORT\n..."}
```

### `POST /api/review-code`

Same multipart contract as `/api/analyze-log`.

```bash
curl -s -X POST http://127.0.0.1:8000/api/review-code \
  -H "Authorization: Bearer $AEGIS_API_TOKEN" \
  -F "file=@app.py"
```

```json
{"report": "CODE REVIEW REPORT\n..."}
```

### `POST /api/cve`

Request:

```json
{"cve": "CVE-2021-44228", "live": true}
```

`live` is optional and defaults to `false`. When it is `true`, the agent
queries the NVD and CIRCL APIs in addition to the local knowledge base. This is
the only route that can cause an outbound request to a third party.

```bash
curl -s -X POST http://127.0.0.1:8000/api/cve \
  -H "Authorization: Bearer $AEGIS_API_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"cve": "CVE-2021-44228", "live": false}'
```

### `GET /api/reports`

| Query parameter | Default | Values |
|-----------------|---------|--------|
| `limit` | `20` | `1` to `100` |
| `offset` | `0` | any non-negative integer |
| `include_content` | `false` | `true` to include the report bodies |

```json
{
  "reports": [
    {
      "id": 1,
      "type": "log_analysis",
      "title": "Security Log Analysis Report",
      "created_at": "2026-11-30T10:15:00"
    }
  ],
  "total": 3,
  "limit": 20,
  "offset": 0
}
```

The report bodies are omitted by default so a single request cannot return the
entire history. Use `include_content=true`, or fetch one report with
`GET /api/reports/{id}`, to read the content of a specific report.

Returns an empty list when memory is disabled.

### `GET /api/reports/{id}`

Returns one stored report including its `content`. Responds with `404` when
memory is disabled or the report does not exist.

### `GET /api/stats`

```json
{
  "model": "llama3",
  "memory_enabled": true,
  "conversation_messages": 12,
  "memory": {
    "messages": 48,
    "reports": 3,
    "notes": 1,
    "actions": 17,
    "summaries": 2,
    "db_path": "/app/data/memory.db"
  }
}
```

### `POST /api/export`

Exports the most recent stored report.

| Body field | Default | Values |
|------------|---------|--------|
| `format` | `md` | `md`, `html`, `pdf` |
| `title` | `Security Report` | any string |

```bash
curl -s -X POST "http://127.0.0.1:8000/api/export" \
  -H "Authorization: Bearer $AEGIS_API_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"format": "pdf", "title": "Weekly Report"}'
```

```json
{"path": "/app/reports/report_20261130_101500.pdf", "format": "pdf"}
```

The export parameters are supplied in a JSON body rather than the query
string, so they do not end up in proxy access logs.

Returns `400` when memory is disabled and `404` when no report has been
stored yet.

## Example Session

```bash
export BASE=http://127.0.0.1:8000
export TOKEN="$(openssl rand -hex 32)"
AEGIS_API_TOKEN="$TOKEN" aegis --serve &

# Wait for the service
until curl -fsS "$BASE/health" > /dev/null; do sleep 1; done

# 1. Check the build
curl -s "$BASE/api/version"; echo

# 2. List the tools
curl -s -H "Authorization: Bearer $TOKEN" "$BASE/api/tools"; echo

# 3. Ask a question
curl -s -X POST "$BASE/api/chat" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"message": "summarise the latest security findings"}'; echo

# 4. Analyse a log file
curl -s -X POST "$BASE/api/analyze-log" \
  -H "Authorization: Bearer $TOKEN" \
  -F "file=@/var/log/auth.log"; echo

# 5. Export the newest report
curl -s -X POST "$BASE/api/export" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"format": "html"}'; echo
```
