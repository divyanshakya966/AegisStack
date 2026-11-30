"""
Web Dashboard - Optional FastAPI interface for the Hybrid AI Agent.

The dashboard is entirely local. It serves its own HTML, CSS and JavaScript
(no CDN assets) so that using it never sends data to a third party.

Run it with:
    python main.py --serve
"""

import os

TEMPLATE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "templates")


def load_template(name: str = "index.html") -> str:
    """Read an HTML template from the template directory."""
    path = os.path.join(TEMPLATE_DIR, name)
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def create_app(brain=None, host: str = "127.0.0.1", port: int = 8000):
    """Create the FastAPI application.

    Raises a RuntimeError with installation instructions when FastAPI or
    python-multipart are not installed.
    """
    try:
        from fastapi import FastAPI, File, HTTPException, UploadFile
        from fastapi.responses import HTMLResponse
    except ImportError as e:
        raise RuntimeError(
            "The web dashboard needs extra dependencies. Install them with:\n"
            "    pip install fastapi uvicorn python-multipart"
        ) from e

    if brain is None:
        from agent.brain import AgentBrain

        brain = AgentBrain()

    app = FastAPI(title="Hybrid AI Agent", version="1.1.0", docs_url="/api/docs")
    app.state.brain = brain

    @app.get("/", response_class=HTMLResponse)
    def index():
        """Serve the dashboard page."""
        return load_template()

    @app.get("/health")
    def health():
        """Liveness probe."""
        return {"status": "ok", "model": brain.model, "memory": brain.memory is not None}

    @app.get("/api/tools")
    def tools():
        """List the available tools."""
        return {"tools": list(brain.tools._dispatch.keys())}

    @app.post("/api/chat")
    def chat(payload: dict):
        """Send a message to the agent."""
        message = (payload or {}).get("message", "").strip()
        if not message:
            raise HTTPException(status_code=400, detail="message is required")
        return {"response": brain.chat(message)}

    @app.post("/api/analyze-log")
    async def analyze_log(file: UploadFile = File(...)):
        """Analyse an uploaded log file."""
        content = await file.read()
        text = content.decode("utf-8", errors="replace")
        if not text.strip():
            raise HTTPException(status_code=400, detail="uploaded file is empty")
        return {"report": brain.run_tool("log_analyzer", log_text=text)}

    @app.post("/api/review-code")
    async def review_code(file: UploadFile = File(...)):
        """Review an uploaded source file."""
        content = await file.read()
        text = content.decode("utf-8", errors="replace")
        if not text.strip():
            raise HTTPException(status_code=400, detail="uploaded file is empty")
        return {"report": brain.run_tool("code_reviewer", code=text, filename=file.filename or "uploaded")}

    @app.post("/api/cve")
    def cve(payload: dict):
        """Look up a CVE."""
        query = (payload or {}).get("cve", "").strip()
        if not query:
            raise HTTPException(status_code=400, detail="cve is required")
        live = bool((payload or {}).get("live"))
        return {"report": brain.run_tool("vulnerability_explainer", cve_or_name=query, live=live)}

    @app.get("/api/reports")
    def reports():
        """List reports stored in the agent memory."""
        if not brain.memory:
            return {"reports": []}
        return {"reports": brain.memory.get_reports()}

    @app.get("/api/stats")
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

    @app.get("/api/export")
    def export(format: str = "md", title: str = "Security Report"):
        """Export the most recent report in the requested format."""
        if not brain.memory:
            raise HTTPException(status_code=400, detail="memory is disabled")
        reports = brain.memory.get_reports()
        if not reports:
            raise HTTPException(status_code=404, detail="no reports stored yet")
        latest = reports[0]
        from agent.reporter import ReportExporter

        exporter = ReportExporter()
        results = exporter.export(
            latest["content"],
            title=title,
            report_type=latest.get("type", "report"),
            formats=[format],
        )
        if results and "error" in results[0]:
            raise HTTPException(status_code=400, detail=results[0]["error"])
        return {"path": results[0]["path"], "format": format}

    return app


def serve(brain=None, host: str = "127.0.0.1", port: int = 8000):
    """Run the dashboard with uvicorn."""
    try:
        import uvicorn
    except ImportError as e:
        raise RuntimeError(
            "The web dashboard needs extra dependencies. Install them with:\n"
            "    pip install fastapi uvicorn python-multipart"
        ) from e

    app = create_app(brain=brain)
    uvicorn.run(app, host=host, port=port, log_level="info")


def is_available() -> bool:
    """Return True when the web dependencies are installed."""
    try:
        import fastapi  # noqa: F401
        import uvicorn  # noqa: F401
        return True
    except ImportError:
        return False
