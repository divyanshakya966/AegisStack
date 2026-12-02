"""
Web dashboard - optional FastAPI interface for AegisStack.

The dashboard is entirely local. It serves its own HTML, CSS and JavaScript
(no CDN assets) so that using it never sends data to a third party.

Hardening provided by this module:

* optional bearer-token authentication (``AEGIS_API_TOKEN``)
* strict Content-Security-Policy and the usual hardening headers
* per-client rate limiting and upload size limits
* structured access logs with a request identifier
* liveness (``/health``) and readiness (``/ready``) probes

Run it with:
    python main.py --serve
"""

import hmac
import logging
import os
import secrets
import time
from collections import defaultdict, deque

from aegisstack.agent.config import Config, get_config

TEMPLATE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "templates")
STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")

LOG = logging.getLogger("aegis.web")

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Permissions-Policy": "geolocation=(), microphone=(), camera=()",
    "Content-Security-Policy": (
        "default-src 'self'; base-uri 'none'; form-action 'self'; "
        "frame-ancestors 'none'; object-src 'none'; img-src 'self' data:"
    ),
}


def load_template(name: str = "index.html") -> str:
    """Read an HTML template from the template directory."""
    path = os.path.join(TEMPLATE_DIR, name)
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except FileNotFoundError:
        raise RuntimeError(f"Template not found: {name} (searched in {TEMPLATE_DIR})") from None
    except OSError as e:
        raise RuntimeError(f"Error reading template {name}: {e}") from None


class RateLimiter:
    """Fixed-window rate limiter keyed by client address."""

    def __init__(self, limit_per_minute: int = 60, window_seconds: int = 60):
        self.limit = limit_per_minute
        self.window = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._last_sweep = time.monotonic()

    def allow(self, client: str) -> bool:
        """Return True when the client is within its request budget."""
        if self.limit <= 0:
            return True
        now = time.monotonic()
        if now - self._last_sweep > self.window:
            self._sweep(now)
            for key in list(self._hits):
                if not self._hits[key] or now - self._hits[key][-1] > self.window:
                    del self._hits[key]
        bucket = self._hits[client]
        while bucket and now - bucket[0] > self.window:
            bucket.popleft()
        if len(bucket) >= self.limit:
            return False
        bucket.append(now)
        return True

    def reset(self) -> None:
        """Forget all recorded hits."""
        self._hits.clear()


def _token_matches(candidate: str, expected: str) -> bool:
    """Compare two tokens without leaking their length through timing."""
    if not isinstance(candidate, str) or not isinstance(expected, str):
        return False
    return hmac.compare_digest(candidate.encode("utf-8"), expected.encode("utf-8"))


class AuthLimiter:
    """Throttle repeated authentication failures from one client.

    The general rate limiter bounds the request volume but not the guessing
    of a single secret, so a client that keeps presenting an invalid token
    is slowed down and eventually locked out for a cool-down period.
    """

    def __init__(self, max_failures: int = 5, cooldown_seconds: int = 300):
        self.max_failures = max_failures
        self.cooldown = cooldown_seconds
        self._failures: dict[str, list] = defaultdict(list)

    def record_failure(self, client: str) -> None:
        """Record an authentication failure for a client."""
        self._failures[client].append(time.monotonic())

    def record_success(self, client: str) -> None:
        """Clear the failure history of a client that authenticated."""
        self._failures.pop(client, None)

    def allow(self, client: str) -> bool:
        """Return True when the client may attempt another authentication."""
        now = time.monotonic()
        history = self._failures.get(client, [])
        history = [stamp for stamp in history if now - stamp < self.cooldown]
        if history:
            self._failures[client] = history
        return len(history) < self.max_failures

    def reset(self) -> None:
        """Forget every recorded failure."""
        self._failures.clear()


def ensure_safe_bind(config: Config) -> None:
    """Refuse to serve a dashboard that is exposed without authentication.

    Binding to anything other than the loopback interface publishes the
    dashboard to the network. Doing that without an API token would expose
    the stored reports, the uploaded files and the model to anyone who can
    reach the port, so the service refuses to start instead.
    """
    if config.auth_required:
        return

    host = (config.host or "").strip().lower()
    if host in ("", "127.0.0.1", "::1", "localhost"):
        return

    raise RuntimeError(
        f"Refusing to bind the dashboard to '{config.host}' without authentication.\n"
        f"Set AEGIS_API_TOKEN to a long random value, or bind to 127.0.0.1.\n"
        f'Example: AEGIS_API_TOKEN="$(openssl rand -hex 32)" aegis --serve --host 0.0.0.0'
    )


def create_app(
    brain=None,
    host: str = "127.0.0.1",
    port: int = 8000,
    config: Config | None = None,
):
    """Create the FastAPI application.

    Raises a RuntimeError with installation instructions when FastAPI or
    python-multipart are not installed.
    """
    try:
        from fastapi import Depends, FastAPI, File, HTTPException, Request, UploadFile
        from fastapi.middleware.cors import CORSMiddleware
        from fastapi.responses import HTMLResponse, JSONResponse
        from fastapi.staticfiles import StaticFiles
    except ImportError as e:
        raise RuntimeError(
            "The web dashboard needs extra dependencies. Install them with:\n"
            "    pip install fastapi uvicorn python-multipart"
        ) from e

    config = config or get_config()
    config.host = config.host or host
    config.port = port

    if brain is None:
        from aegisstack.agent.brain import AgentBrain

        brain = AgentBrain()

    app = FastAPI(
        title="AegisStack",
        version=config.version,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.state.brain = brain
    app.state.config = config
    app.state.rate_limiter = RateLimiter(config.rate_limit_per_minute)
    app.state.auth_limiter = AuthLimiter()
    app.state.started_at = time.time()

    if os.path.isdir(STATIC_DIR):
        app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    if config.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=config.cors_origins,
            allow_credentials=False,
            allow_methods=["GET", "POST", "OPTIONS"],
            allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
            max_age=600,
        )

    def client_key(request: Request) -> str:
        """Identify the caller for rate limiting and audit logs."""
        return request.client.host if request.client else "unknown"

    def require_auth(request: Request) -> None:
        """Enforce bearer-token authentication when a token is configured."""
        if not config.auth_required:
            return

        client = client_key(request)
        if not request.app.state.auth_limiter.allow(client):
            LOG.warning("authentication throttled for %s", client)
            raise HTTPException(status_code=429, detail="too many authentication failures")

        header = request.headers.get("Authorization", "")
        scheme, _, value = header.partition(" ")
        if scheme.lower() != "bearer" or not value.strip():
            request.app.state.auth_limiter.record_failure(client)
            raise HTTPException(
                status_code=401,
                detail="missing bearer token",
                headers={"WWW-Authenticate": "Bearer"},
            )
        if not _token_matches(value.strip(), config.api_token):
            request.app.state.auth_limiter.record_failure(client)
            LOG.warning("authentication failure from %s", client)
            raise HTTPException(status_code=403, detail="invalid bearer token")

        request.app.state.auth_limiter.record_success(client)

    def enforce_rate_limit(request: Request) -> None:
        """Reject clients that exceed the configured request budget."""
        limiter: RateLimiter = request.app.state.rate_limiter
        if not limiter.allow(client_key(request)):
            LOG.warning("rate limit exceeded for %s", client_key(request))
            raise HTTPException(status_code=429, detail="rate limit exceeded")

    @app.middleware("http")
    async def security_and_audit(request: Request, call_next):
        """Attach security headers, a request id and an access log entry."""
        request_id = request.headers.get("X-Request-ID") or secrets.token_hex(8)
        started = time.monotonic()
        try:
            response = await call_next(request)
        except Exception:
            LOG.exception(
                "unhandled error",
                extra={
                    "event": "request_error",
                    "request_id": request_id,
                    "path": request.url.path,
                    "method": request.method,
                },
            )
            response = JSONResponse(
                status_code=500,
                content={"detail": "internal server error", "request_id": request_id},
            )
        duration_ms = round((time.monotonic() - started) * 1000, 2)
        for header, value in SECURITY_HEADERS.items():
            response.headers.setdefault(header, value)
        response.headers["X-Request-ID"] = request_id
        if request.url.path.startswith("/api"):
            response.headers["Cache-Control"] = "no-store"
        LOG.info(
            "request",
            extra={
                "event": "request",
                "request_id": request_id,
                "path": request.url.path,
                "method": request.method,
                "status_code": response.status_code,
                "duration_ms": duration_ms,
                "client": client_key(request),
            },
        )
        return response

    @app.api_route("/", methods=["GET", "HEAD"], response_class=HTMLResponse)
    def index():
        """Serve the dashboard page."""
        return load_template()

    @app.api_route("/health", methods=["GET", "HEAD"])
    def health():
        """Liveness probe."""
        return {"status": "ok"}

    @app.api_route("/ready", methods=["GET", "HEAD"])
    def ready():
        """Readiness probe reporting whether the agent can serve requests."""
        model = getattr(brain, "model", None)
        ready_state = bool(model)
        return JSONResponse(
            status_code=200 if ready_state else 503,
            content={
                "status": "ready" if ready_state else "not_ready",
                "uptime_seconds": round(time.time() - app.state.started_at, 2),
                "auth_required": config.auth_required,
            },
        )

    @app.get("/api/version")
    def version():
        """Return build information and whether authentication is enabled."""
        return {
            "name": "aegisstack",
            "version": config.version,
            "auth_required": config.auth_required,
        }

    @app.get("/api/tools", dependencies=[Depends(require_auth), Depends(enforce_rate_limit)])
    def tools():
        """List the available tools."""
        return {"tools": list(brain.tools._dispatch.keys())}

    @app.post("/api/chat", dependencies=[Depends(require_auth), Depends(enforce_rate_limit)])
    def chat(payload: dict):
        """Send a message to the agent."""
        message = (payload or {}).get("message", "").strip()
        if not message:
            raise HTTPException(status_code=400, detail="message is required")
        return {"response": brain.chat(message)}

    async def read_upload(file: UploadFile) -> str:
        """Read an uploaded file with a hard size limit."""
        limit = config.max_upload_bytes
        content = await file.read(limit + 1)
        if len(content) > limit:
            raise HTTPException(status_code=413, detail=f"upload exceeds {limit} bytes")
        text = content.decode("utf-8", errors="replace")
        if not text.strip():
            raise HTTPException(status_code=400, detail="uploaded file is empty")
        return text

    @app.post("/api/analyze-log", dependencies=[Depends(require_auth), Depends(enforce_rate_limit)])
    async def analyze_log(file: UploadFile = File(...)):
        """Analyse an uploaded log file."""
        text = await read_upload(file)
        return {"report": brain.run_tool("log_analyzer", log_text=text)}

    @app.post("/api/review-code", dependencies=[Depends(require_auth), Depends(enforce_rate_limit)])
    async def review_code(file: UploadFile = File(...)):
        """Review an uploaded source file."""
        text = await read_upload(file)
        return {"report": brain.run_tool("code_reviewer", code=text, filename=file.filename or "uploaded")}

    @app.post("/api/cve", dependencies=[Depends(require_auth), Depends(enforce_rate_limit)])
    def cve(payload: dict):
        """Look up a CVE."""
        query = (payload or {}).get("cve", "").strip()
        if not query:
            raise HTTPException(status_code=400, detail="cve is required")
        live = bool((payload or {}).get("live"))
        return {"report": brain.run_tool("vulnerability_explainer", cve_or_name=query, live=live)}

    @app.get("/api/reports", dependencies=[Depends(require_auth), Depends(enforce_rate_limit)])
    def reports(limit: int = 20, offset: int = 0, include_content: bool = False):
        """List the reports stored in the agent memory.

        The listing is paginated and the report bodies are omitted by
        default, so one request cannot return the whole history.
        """
        limit = max(1, min(int(limit), 100))
        offset = max(0, int(offset))

        if not brain.memory:
            return {"reports": [], "total": 0, "limit": limit, "offset": offset}

        stored = brain.memory.get_reports()
        page = stored[offset : offset + limit]

        if not include_content:
            for report in page:
                report.pop("content", None)

        return {
            "reports": page,
            "total": len(stored),
            "limit": limit,
            "offset": offset,
        }

    @app.get("/api/reports/{report_id}", dependencies=[Depends(require_auth), Depends(enforce_rate_limit)])
    def report_detail(report_id: int):
        """Return one stored report, including its content."""
        if not brain.memory:
            raise HTTPException(status_code=404, detail="memory is disabled")
        for report in brain.memory.get_reports():
            if report.get("id") == report_id:
                return report
        raise HTTPException(status_code=404, detail="report not found")

    @app.get("/api/stats", dependencies=[Depends(require_auth), Depends(enforce_rate_limit)])
    def stats():
        """Return agent and memory statistics."""
        payload = {
            "model": brain.model,
            "memory_enabled": brain.memory is not None,
            "conversation_messages": len(brain.conversation_history),
        }
        if brain.memory:
            payload["memory"] = brain.memory.stats()
        return payload

    @app.post("/api/export", dependencies=[Depends(require_auth), Depends(enforce_rate_limit)])
    def export(payload: dict = None):
        """Export a stored report in the requested format."""
        if not brain.memory:
            raise HTTPException(status_code=400, detail="memory is disabled")

        requested = payload or {}
        fmt = str(requested.get("format", "md")).strip().lower()
        title = str(requested.get("title", "Security Report"))
        report_id = requested.get("report_id")

        stored = brain.memory.get_reports()
        if not stored:
            raise HTTPException(status_code=404, detail="no reports stored yet")

        if report_id is None:
            latest = stored[0]
        else:
            latest = next((item for item in stored if item.get("id") == report_id), None)
            if latest is None:
                raise HTTPException(status_code=404, detail="report not found")

        from aegisstack.agent.reporter import ReportExporter

        exporter = ReportExporter(output_dir=str(config.reports_dir))
        results = exporter.export(
            latest["content"],
            title=title,
            report_type=latest.get("type", "report"),
            formats=[fmt],
        )
        if results and "error" in results[0]:
            raise HTTPException(status_code=400, detail=results[0]["error"])
        return {"path": results[0]["path"], "format": fmt}

    return app


def serve(brain=None, host: str = "127.0.0.1", port: int = 8000, config: Config | None = None):
    """Run the dashboard with uvicorn."""
    try:
        import uvicorn
    except ImportError as e:
        raise RuntimeError(
            "The web dashboard needs extra dependencies. Install them with:\n" "    pip install aegisstack[web]"
        ) from e

    config = config or get_config()
    config.host = config.host or host
    ensure_safe_bind(config)

    app = create_app(brain=brain, host=host, port=port, config=config)
    uvicorn.run(
        app,
        host=config.host or host,
        port=port,
        log_level=config.log_level.lower(),
        access_log=False,
    )


def is_available() -> bool:
    """Return True when the web dependencies are installed."""
    try:
        import fastapi  # noqa: F401
        import uvicorn  # noqa: F401

        return True
    except ImportError:
        return False
