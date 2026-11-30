"""
Central configuration for the Hybrid AI Agent.

Every runtime setting is resolved from environment variables so the agent can
be deployed in containers, CI jobs and managed workstations without code
changes. The resolved values are cached, but `reload_config()` exists for
tests and for long-running processes that need to pick up changes.

Precedence is: explicit keyword argument > environment variable > built-in
default.
"""

import json
import logging
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent

DEFAULT_OLLAMA_HOST = "http://localhost:11434"
DEFAULT_MODEL = "llama3"
DEFAULT_MAX_UPLOAD_BYTES = 5 * 1024 * 1024
DEFAULT_RATE_LIMIT_PER_MINUTE = 60
DEFAULT_LOG_LEVEL = "INFO"

LOG = logging.getLogger("aegis.config")


def _env(name: str, default: Optional[str] = None) -> Optional[str]:
    """Read an environment variable, treating empty strings as unset."""
    value = os.environ.get(name)
    if value is None:
        return default
    value = value.strip()
    return value or default


def _env_int(name: str, default: int, minimum: int = 0) -> int:
    """Read an integer environment variable, falling back on invalid input."""
    raw = _env(name)
    if raw is None:
        return default
    try:
        value = int(raw)
    except ValueError:
        LOG.warning("invalid integer for %s: %r, using %s", name, raw, default)
        return default
    if value < minimum:
        LOG.warning("%s must be >= %s, got %s, using %s", name, minimum, value, default)
        return default
    return value


def _env_bool(name: str, default: bool = False) -> bool:
    """Read a boolean environment variable."""
    raw = _env(name)
    if raw is None:
        return default
    return raw.lower() in ("1", "true", "yes", "on")


def _env_list(name: str) -> List[str]:
    """Read a comma-separated environment variable into a list."""
    raw = _env(name, "")
    return [item.strip() for item in raw.split(",") if item.strip()]


@dataclass
class Config:
    """Resolved runtime configuration."""

    model: str = DEFAULT_MODEL
    ollama_host: str = DEFAULT_OLLAMA_HOST
    data_dir: Path = field(default_factory=lambda: PROJECT_ROOT / "data")
    reports_dir: Path = field(default_factory=lambda: Path.cwd() / "reports")
    api_token: Optional[str] = None
    cors_origins: List[str] = field(default_factory=list)
    max_upload_bytes: int = DEFAULT_MAX_UPLOAD_BYTES
    rate_limit_per_minute: int = DEFAULT_RATE_LIMIT_PER_MINUTE
    log_level: str = DEFAULT_LOG_LEVEL
    log_format: str = "json"
    log_file: Optional[Path] = None
    host: str = "127.0.0.1"
    port: int = 8000
    version: str = "1.1.0"

    @property
    def auth_required(self) -> bool:
        """Return True when API authentication is enabled."""
        return bool(self.api_token)

    @property
    def memory_db_path(self) -> Path:
        """Path of the SQLite memory database."""
        return self.data_dir / "memory.db"

    @property
    def vector_index_path(self) -> Path:
        """Path of the vector memory index."""
        return self.data_dir / "vector_index.json"

    def redacted(self) -> Dict[str, Any]:
        """Return a loggable view of the configuration with secrets masked."""
        return {
            "model": self.model,
            "ollama_host": self.ollama_host,
            "data_dir": str(self.data_dir),
            "reports_dir": str(self.reports_dir),
            "api_token": "set" if self.api_token else None,
            "cors_origins": self.cors_origins,
            "max_upload_bytes": self.max_upload_bytes,
            "rate_limit_per_minute": self.rate_limit_per_minute,
            "log_level": self.log_level,
            "log_format": self.log_format,
            "log_file": str(self.log_file) if self.log_file else None,
            "host": self.host,
            "port": self.port,
        }


def load_config(overrides: Optional[Dict[str, Any]] = None) -> Config:
    """Build a configuration from the environment, applying optional overrides."""
    data_dir = Path(_env("AEGIS_DATA_DIR", str(PROJECT_ROOT / "data"))).expanduser()
    reports_dir = Path(_env("AEGIS_REPORTS_DIR", str(Path.cwd() / "reports"))).expanduser()
    log_file_raw = _env("AEGIS_LOG_FILE")

    config = Config(
        model=_env("AEGIS_MODEL", _env("OLLAMA_MODEL", DEFAULT_MODEL)),
        ollama_host=_env("OLLAMA_HOST", DEFAULT_OLLAMA_HOST),
        data_dir=data_dir,
        reports_dir=reports_dir,
        api_token=_env("AEGIS_API_TOKEN"),
        cors_origins=_env_list("AEGIS_CORS_ORIGINS"),
        max_upload_bytes=_env_int("AEGIS_MAX_UPLOAD_BYTES", DEFAULT_MAX_UPLOAD_BYTES, minimum=1024),
        rate_limit_per_minute=_env_int("AEGIS_RATE_LIMIT_PER_MINUTE", DEFAULT_RATE_LIMIT_PER_MINUTE),
        log_level=(_env("LOG_LEVEL", DEFAULT_LOG_LEVEL) or DEFAULT_LOG_LEVEL).upper(),
        log_format=(_env("AEGIS_LOG_FORMAT", "json") or "json").lower(),
        log_file=Path(log_file_raw).expanduser() if log_file_raw else None,
        host=_env("AEGIS_HOST", "127.0.0.1"),
        port=_env_int("AEGIS_PORT", 8000, minimum=1),
    )

    for key, value in (overrides or {}).items():
        if value is None:
            continue
        if not hasattr(config, key):
            raise AttributeError(f"unknown configuration option: {key}")
        setattr(config, key, value)

    if config.log_format not in ("json", "text"):
        config.log_format = "json"
    return config


_CONFIG: Optional[Config] = None


def get_config() -> Config:
    """Return the cached configuration, loading it on first use."""
    global _CONFIG
    if _CONFIG is None:
        _CONFIG = load_config()
    return _CONFIG


def reload_config(overrides: Optional[Dict[str, Any]] = None) -> Config:
    """Rebuild the cached configuration, discarding any previous values."""
    global _CONFIG
    _CONFIG = load_config(overrides)
    return _CONFIG


class JsonFormatter(logging.Formatter):
    """Render log records as one JSON object per line."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for key in ("event", "request_id", "path", "method", "status_code", "duration_ms", "client"):
            value = getattr(record, key, None)
            if value is not None:
                payload[key] = value
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


class TextFormatter(logging.Formatter):
    """Render log records as human-readable key/value pairs."""

    def format(self, record: logging.LogRecord) -> str:
        base = super().format(record)
        extras = {
            key: getattr(record, key)
            for key in ("event", "request_id", "path", "method", "status_code", "duration_ms", "client")
            if getattr(record, key, None) is not None
        }
        if not extras:
            return base
        rendered = " ".join(f"{key}={value}" for key, value in extras.items())
        return f"{base} | {rendered}"


def configure_logging(config: Optional[Config] = None, force: bool = False) -> logging.Logger:
    """Configure the root logger from the resolved configuration.

    Logs go to stderr in JSON format by default so they can be shipped by a
    container runtime without additional parsing. Set AEGIS_LOG_FORMAT=text
    for human-readable output.
    """
    config = config or get_config()
    root = logging.getLogger()
    if root.handlers and not force:
        return root

    level = getattr(logging, config.log_level, logging.INFO)
    root.setLevel(level)

    formatter: logging.Formatter
    if config.log_format == "text":
        formatter = TextFormatter("%(asctime)s %(levelname)-7s %(name)s: %(message)s")
    else:
        formatter = JsonFormatter()

    stream_handler = logging.StreamHandler(sys.stderr)
    stream_handler.setFormatter(formatter)
    root.addHandler(stream_handler)

    if config.log_file:
        config.log_file.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(config.log_file, encoding="utf-8")
        file_handler.setFormatter(formatter)
        root.addHandler(file_handler)

    logging.getLogger("uvicorn.access").disabled = True
    return root
