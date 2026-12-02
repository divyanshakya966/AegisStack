# Operations

## Table of Contents

- [Running the Agent](#running-the-agent)
- [Observability](#observability)
- [Log Format](#log-format)
- [Health and Readiness](#health-and-readiness)
- [Backup and Restore](#backup-and-restore)
- [Audit Trail](#audit-trail)
- [Scheduled Monitoring](#scheduled-monitoring)
- [Alerting](#alerting)
- [Log Rotation](#log-rotation)
- [Troubleshooting](#troubleshooting)
- [Performance Notes](#performance-notes)

---

## Running the Agent

### Interactive session

```bash
aegis
```

Type `help` for the command list. `exit` ends the session.

### One-shot analysis

One-shot modes do not involve the LLM. They are deterministic, fast and
suitable for scripting:

```bash
aegis --analyze-log /var/log/auth.log
aegis --review-code app.py
aegis --refactor app.py
aegis --cve CVE-2021-44228
aegis --cve CVE-2021-44228 --live
aegis --pcap capture.txt
aegis --deps .
aegis --sast src/
aegis --index .
aegis --export latest --formats md,html,pdf
```

### Dashboard

```bash
aegis --serve --host 127.0.0.1 --port 8000
```

### Exit behaviour

| Situation | Exit code |
|-----------|-----------|
| One-shot action completed, no findings above the threshold | `0` |
| Interactive session ended normally | `0` |
| Findings detected at or above `--fail-on` | `2` |
| Optional dependency missing for `--serve` | `1` |
| Unhandled error | `1` |
| The request was not handled by any tool | `-1` |
| Interrupted with `Ctrl-C` | `130` |

The exit codes are stable, so a pipeline can distinguish a clean scan from a
failed one:

```bash
aegis --sast src/ --json --fail-on high
case $? in
  0) echo "clean" ;;
  2) echo "findings above the threshold" ;;
  *) echo "scan failed" ;;
esac
```

## Observability

The agent emits structured logs to stderr and, when `AEGIS_LOG_FILE` is set, to
a file as well. In JSON mode each line is a self-contained object, which means
a container runtime, `journald` or a log collector can ingest the output
without a parser.

### Log events

| `event` | Emitted by | Meaning |
|---------|------------|---------|
| `startup` | `main.py` | The agent process started |
| `request` | `src/aegisstack/web/app.py` | One HTTP request was served |
| `request_error` | `src/aegisstack/web/app.py` | An unhandled error occurred while serving a request |

### Request fields

| Field | Meaning |
|-------|---------|
| `request_id` | Correlates the log entry with the `X-Request-ID` response header |
| `path` | Request path |
| `method` | HTTP method |
| `status_code` | Response status code |
| `duration_ms` | Wall-clock handling time |
| `client` | Client address used for rate limiting |

### Example

```json
{"timestamp": "2026-11-30T10:15:00+0000", "level": "INFO", "logger": "aegis.web", "message": "request", "event": "request", "request_id": "9f2c1ab34de5f601", "path": "/api/analyze-log", "method": "POST", "status_code": 200, "duration_ms": 41.77, "client": "127.0.0.1"}
```

## Log Format

JSON is the default because it is machine-readable without configuration.

```bash
export AEGIS_LOG_FORMAT=json
```

Human-readable output for interactive debugging:

```bash
export AEGIS_LOG_FORMAT=text
export LOG_LEVEL=DEBUG
```

```text
2026-11-30 10:15:00 INFO    aegis.web: request | event=request request_id=9f2c1ab34de5f601 path=/api/chat status_code=200 duration_ms=812.44
```

The `uvicorn.access` logger is disabled so that requests appear exactly once,
in the agent's own format.

## Health and Readiness

| Probe | Endpoint | Meaning |
|-------|----------|---------|
| Liveness | `GET /health` | The process is up and able to serve requests |
| Readiness | `GET /ready` | The agent is configured and ready for traffic |

Both are unauthenticated so that orchestrators and load balancers can use them
without holding a credential.

```bash
curl -fsS http://127.0.0.1:8000/health
curl -fsS http://127.0.0.1:8000/ready
```

A readiness failure returns `503`. The readiness response includes
`uptime_seconds`, which is useful for detecting silent restarts.

Neither probe discloses the configured model or the Ollama host, because both
are reachable without authentication.

## Backup and Restore

### What to back up

| Path | Contents | Required |
|------|----------|----------|
| `data/memory.db` | Conversations, reports, notes, action audit trail | yes |
| `data/vector_index.json` | Vector memory index | optional, regenerable |
| `reports/` | Exported reports | optional |

### Backup

Stop the agent, or use the SQLite backup command while it runs:

```bash
sqlite3 /var/lib/aegis/memory.db ".backup '/backup/aegis-memory-$(date +%F).db'"
tar czf /backup/aegis-reports-$(date +%F).tar.gz /var/lib/aegis/reports
```

### Restore

```bash
sudo systemctl stop aegis
sudo cp /backup/aegis-memory-2026-11-30.db /var/lib/aegis/memory.db
sudo chown aegis:aegis /var/lib/aegis/memory.db
sudo systemctl start aegis
```

Backups contain conversation content. Encrypt them and restrict access in the
same way as the live data.

## Audit Trail

Every tool invocation is recorded in the `actions` table with its redacted
parameters, its result and whether it was approved. This is the record to use
when you need to prove what the agent did.

```sql
sqlite3 -header -column /var/lib/aegis/memory.db \
  "SELECT id, tool_name, created_at FROM actions ORDER BY id DESC LIMIT 20;"
```

```sql
sqlite3 -header -column /var/lib/aegis/memory.db \
  "SELECT tool_name, parameters, approved FROM actions WHERE tool_name = 'command_runner';"
```

Secret-looking parameters are redacted before they are written, so the trail
records that a token was supplied without recording the token.

The CLI exposes the same information at a high level:

```bash
aegis --no-memory   # memory statistics are shown by the `memory` command
```

In an interactive session, `memory` prints the counts per table and `reports`
lists the stored reports.

## Scheduled Monitoring

`LogMonitor` watches one or more log files and reports only the findings that
are new since the previous poll, so an operator is not re-reading the same
findings on every cycle.

```bash
aegis --monitor /var/log/auth.log --interval 10
```

For a system-wide deployment, run it under systemd with a timer, or as a
supervised container service. The monitor is intentionally simple: it is not a
replacement for a SIEM collector.

## Alerting

`src/aegisstack/agent/alerts.py` supports console, file and webhook channels. The webhook
channel posts a JSON payload and is suitable for a chat webhook or an
automation platform.

```python
from agent.alerts import AlertManager

manager = AlertManager()
manager.notify("auth.log", {"severity": "HIGH", "summary": "SSH brute force"}, channels=["console", "file"])
```

Channel configuration is environmental. Keep webhook URLs out of the
repository; provide them through the process environment and rotate them.

## Log Rotation

When `AEGIS_LOG_FILE` is used, rotate with `logrotate`:

```text
# /etc/logrotate.d/aegis
/var/log/aegis/*.log {
    daily
    rotate 14
    compress
    delaycompress
    missingok
    notifempty
    copytruncate
    su aegis aegis
}
```

`copytruncate` is used because the agent holds the file open.

## Troubleshooting

| Symptom | Cause | Action |
|---------|-------|--------|
| `Ollama not reachable` at startup | The Ollama server is not running or `OLLAMA_HOST` is wrong | Start Ollama, or check `OLLAMA_HOST` |
| `Model 'llama3' not found` | The model is not pulled | `ollama pull llama3` |
| Chat replies with text instead of using a tool | The model produced prose rather than a tool call | Use a one-shot command, or a model with better tool-use ability |
| Dashboard returns `429` | The client exceeded `AEGIS_RATE_LIMIT_PER_MINUTE` | Wait, or raise the limit |
| Dashboard returns `401` | `AEGIS_API_TOKEN` is set and the token was not sent | Send `Authorization: Bearer <token>` |
| Dashboard returns `403` | The token does not match | Check the token value on the server |
| Upload returns `413` | The file is larger than `AEGIS_MAX_UPLOAD_BYTES` | Split the file or raise the limit |
| Export returns `404` | No report has been stored yet | Run an analysis first |
| Export returns `400` | Memory is disabled (`--no-memory`) | Enable memory |
| `pip install fastapi uvicorn python-multipart` message | Optional dependencies are missing | Install them |
| Reports are missing after a restart | `AEGIS_DATA_DIR` changed between runs | Keep the data directory stable |

## Performance Notes

| Operation | Typical cost |
|-----------|--------------|
| Log analysis of a 10 MB file | Under a second |
| Code review of a single file | Under a second |
| Dependency audit without `pip-audit` | Uses the bundled advisory database, no network call |
| Knowledge base indexing | Depends on project size; dominated by file reads |
| Natural-language routing | Dominated by inference latency, typically seconds |
| Report export to PDF | Under a second, no external dependency |

The SQLite database is accessed through a short-lived connection per
operation, so a long-running process does not hold a lock between requests.
Do not run multiple dashboard workers against the same database file.
