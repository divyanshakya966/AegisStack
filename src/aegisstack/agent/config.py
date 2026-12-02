"""
Central configuration for AegisStack.

Every runtime setting is resolved from environment variables so the agent can
be deployed in containers, CI jobs and managed workstations without code
changes. The resolved values are cached, but `reload_config()` exists for
tests and for long-running processes that need to pick up changes.

Three sources are merged, in increasing priority:

1. built-in defaults
2. a local configuration file (see `CONFIG_FILE_CANDIDATES`)
3. environment variables

Explicit keyword arguments passed to `load_config()` override everything.

The local configuration file is how an operator assigns different models to
different tasks, for example a code model for review and a security model for
log analysis. It is excluded from version control so personal choices and
secrets are never committed.
"""

import json
import logging
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from aegisstack import IS_SOURCE_CHECKOUT, PACKAGE_ROOT, REPO_ROOT, __version__

#: Root of the source checkout when running from a repository, otherwise the
#: installed package directory. Use `REPO_ROOT` to detect a checkout.
PROJECT_ROOT = REPO_ROOT if REPO_ROOT else PACKAGE_ROOT

DEFAULT_OLLAMA_HOST = "http://localhost:11434"
DEFAULT_MODEL = "llama3"
DEFAULT_MAX_UPLOAD_BYTES = 5 * 1024 * 1024
DEFAULT_RATE_LIMIT_PER_MINUTE = 60
DEFAULT_LOG_LEVEL = "INFO"

VERSION = __version__

CONFIG_FILE_NAME = "config.local.json"
GLOBAL_CONFIG_PATH = Path.home() / ".config" / "aegisstack" / "config.json"
HOME_CONFIG_PATH = Path.home() / ".aegisstack" / "config.json"


def _default_data_dir() -> Path:
    """Return the default directory for persistent agent data.

    A source checkout keeps its data inside the repository so a developer
    never mixes it with an installed copy. An installed tool uses the XDG
    data directory, because writing into `site-packages` is neither
    permitted nor reversible.
    """
    # Check for source checkout first (most reliable indicator)
    if IS_SOURCE_CHECKOUT and REPO_ROOT and REPO_ROOT.exists():
        return REPO_ROOT / "data"

    # XDG base directory specification
    xdg_data_home = os.environ.get("XDG_DATA_HOME")
    if xdg_data_home:
        base = Path(xdg_data_home).expanduser()
    else:
        base = Path.home() / ".local" / "share"

    return base / "aegisstack"


def _config_file_candidates() -> tuple:
    """Return the configuration files searched when none is named explicitly.

    The search order is the checkout (when running from source), the current
    working directory, then the per-user file under `~/.config`.
    """
    candidates = []
    if IS_SOURCE_CHECKOUT and REPO_ROOT:
        candidates.append(REPO_ROOT / CONFIG_FILE_NAME)
    cwd_config = Path.cwd() / CONFIG_FILE_NAME
    if cwd_config not in candidates:
        candidates.append(cwd_config)
    candidates.append(GLOBAL_CONFIG_PATH)
    if HOME_CONFIG_PATH not in candidates:
        candidates.append(HOME_CONFIG_PATH)
    return tuple(candidates)


CONFIG_FILE_CANDIDATES = _config_file_candidates()

MODEL_ROLES = ("default", "code", "security", "fast", "summarize", "vision")

LOG = logging.getLogger("aegis.config")


def _env(name: str, default: str | None = None) -> str | None:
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


def _env_list(name: str) -> list[str]:
    """Read a comma-separated environment variable into a list."""
    raw = _env(name, "") or ""
    return [item.strip() for item in raw.split(",") if item.strip()]


@dataclass
class Config:
    """Resolved runtime configuration."""

    model: str = DEFAULT_MODEL
    models: dict[str, str] = field(default_factory=dict)
    ollama_host: str = DEFAULT_OLLAMA_HOST
    data_dir: Path = field(default_factory=_default_data_dir)
    reports_dir: Path = field(default_factory=lambda: Path.cwd() / "reports")
    api_token: str | None = None
    cors_origins: list[str] = field(default_factory=list)
    max_upload_bytes: int = DEFAULT_MAX_UPLOAD_BYTES
    rate_limit_per_minute: int = DEFAULT_RATE_LIMIT_PER_MINUTE
    log_level: str = DEFAULT_LOG_LEVEL
    log_format: str = "json"
    log_file: Path | None = None
    host: str = "127.0.0.1"
    port: int = 8000
    version: str = VERSION
    config_file: Path | None = None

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

    def model_for(self, role: str = "default") -> str:
        """Return the model assigned to a task role.

        Falls back to the default role and then to the primary model, so a
        partial mapping in the configuration file always resolves.
        """
        models = self.models or {}
        if role in models:
            return models[role]
        if "default" in models:
            return models["default"]
        return self.model

    def model_roles(self) -> dict[str, str]:
        """Return the effective model for every known role."""
        return {role: self.model_for(role) for role in MODEL_ROLES}

    def redacted(self) -> dict[str, Any]:
        """Return a loggable view of the configuration with secrets masked."""
        return {
            "model": self.model,
            "models": self.model_roles(),
            "ollama_host": self.ollama_host,
            "config_file": str(self.config_file) if self.config_file else None,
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


def find_config_file(explicit: str | None = None) -> Path | None:
    """Locate the local configuration file.

    The search order is the explicit path, then `AEGIS_CONFIG_FILE`, then
    `config.local.json` in the project directory, then the per-user file in
    `~/.config/aegisstack/config.json`.
    """
    candidates: list[Path] = []
    if explicit:
        candidates.append(Path(explicit).expanduser())
    env_path = _env("AEGIS_CONFIG_FILE")
    if env_path:
        candidates.append(Path(env_path).expanduser())
    candidates.extend(CONFIG_FILE_CANDIDATES)

    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def load_config_file(path: Path | None = None) -> dict[str, Any]:
    """Read and validate a local configuration file.

    Unknown keys are reported and ignored so a typo never stops the agent
    from starting.
    """
    if path is None:
        return {}

    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        LOG.warning("could not read the configuration file %s: %s", path, error)
        return {}

    if not isinstance(raw, dict):
        LOG.warning("the configuration file %s must contain a JSON object", path)
        return {}

    valid = {
        "model",
        "models",
        "ollama_host",
        "data_dir",
        "reports_dir",
        "api_token",
        "cors_origins",
        "max_upload_bytes",
        "rate_limit_per_minute",
        "log_level",
        "log_format",
        "log_file",
        "host",
        "port",
    }
    settings: dict[str, Any] = {}
    for key, value in raw.items():
        if key.startswith("_"):
            continue
        if key not in valid:
            LOG.warning("ignoring unknown configuration key %r in %s", key, path)
            continue
        settings[key] = value

    models = settings.get("models")
    if models is not None:
        if not isinstance(models, dict):
            LOG.warning("the 'models' entry in %s must be an object", path)
            settings.pop("models")
        else:
            cleaned = {}
            for role, model_name in models.items():
                if not isinstance(model_name, str) or not model_name.strip():
                    LOG.warning("ignoring invalid model for role %r in %s", role, path)
                    continue
                cleaned[role.strip().lower()] = model_name.strip()
            settings["models"] = cleaned

    settings = _validate_types(settings, path)
    return settings


def _validate_types(settings: dict[str, Any], path: Path | None) -> dict[str, Any]:
    """Drop settings whose type does not match what the agent expects.

    A configuration file is operator input, so a typo must never crash the
    agent or silently change the meaning of a setting. Every value that has
    a required type is checked here and an invalid one is reported and
    ignored.
    """
    where = f" in {path}" if path else ""

    def drop(key: str, expected: str, value: Any) -> None:
        LOG.warning(
            "ignoring the %r setting%s: expected %s, got %s",
            key,
            where,
            expected,
            type(value).__name__,
        )
        settings.pop(key, None)

    for key in ("model", "ollama_host", "api_token", "log_level", "log_format", "host"):
        value = settings.get(key)
        if value is not None and not isinstance(value, str):
            drop(key, "a string", value)

    for key in ("data_dir", "reports_dir", "log_file"):
        value = settings.get(key)
        if value is not None and not isinstance(value, str):
            drop(key, "a path string", value)

    for key in ("max_upload_bytes", "rate_limit_per_minute", "port"):
        value = settings.get(key)
        if value is None:
            continue
        if isinstance(value, bool) or not isinstance(value, int):
            drop(key, "a whole number", value)

    origins = settings.get("cors_origins")
    if origins is not None:
        if isinstance(origins, str):
            origins = [item.strip() for item in origins.split(",") if item.strip()]
            settings["cors_origins"] = origins
        elif not isinstance(origins, list):
            drop("cors_origins", "a list of origins", origins)
        else:
            cleaned = []
            for origin in origins:
                if not isinstance(origin, str):
                    LOG.warning("ignoring the invalid CORS origin %r%s", origin, where)
                    continue
                cleaned.append(origin.strip())
            settings["cors_origins"] = cleaned

    return settings


def _safe_int(value: Any, default: int, name: str, minimum: int = 0) -> int:
    """Return an integer setting, falling back to the default when invalid.

    The value can come from a file, the environment or a command-line
    override, so it is never trusted to be well formed.

    Boolean values are explicitly rejected (even though bool is a subclass
    of int in Python) because they usually indicate a configuration error.
    """
    if isinstance(value, bool):
        LOG.warning("boolean value for %s is not allowed, using %s", name, default)
        return default
    if not isinstance(value, int):
        try:
            value = int(str(value).strip())
        except (TypeError, ValueError):
            LOG.warning("invalid integer for %s: %r, using %s", name, value, default)
            return default
    if value < minimum:
        LOG.warning("%s must be >= %s, got %s, using %s", name, minimum, value, default)
        return default
    return value


def _safe_str(value: Any, default: str, name: str) -> str:
    """Return a string setting, falling back to the default when invalid."""
    if value is None:
        return default
    if not isinstance(value, str):
        LOG.warning("invalid value for %s: expected a string, using %s", name, default)
        return default
    value = value.strip()
    return value or default


def load_config(overrides: dict[str, Any] | None = None) -> Config:
    """Build a configuration from defaults, the local file and the environment."""
    config_file = find_config_file()
    file_settings = load_config_file(config_file)

    data_dir = Path(
        _env("AEGIS_DATA_DIR", str(file_settings.get("data_dir") or _default_data_dir())) or ""
    ).expanduser()
    reports_dir = Path(
        _env("AEGIS_REPORTS_DIR", str(file_settings.get("reports_dir") or Path.cwd() / "reports")) or ""
    ).expanduser()
    log_file_raw = _env("AEGIS_LOG_FILE", file_settings.get("log_file"))

    file_models = file_settings.get("models") or {}
    env_models = dict(_parse_env_models().items())

    file_origins = file_settings.get("cors_origins") or []
    if not isinstance(file_origins, list):
        file_origins = []

    config = Config(
        model=_safe_str(
            _env(
                "AEGIS_MODEL",
                _env("OLLAMA_MODEL", file_settings.get("model") or DEFAULT_MODEL),
            ),
            DEFAULT_MODEL,
            "model",
        ),
        models={**file_models, **env_models},
        ollama_host=_safe_str(
            _env("OLLAMA_HOST", file_settings.get("ollama_host") or DEFAULT_OLLAMA_HOST),
            DEFAULT_OLLAMA_HOST,
            "ollama_host",
        ),
        data_dir=data_dir,
        reports_dir=reports_dir,
        api_token=_safe_str(_env("AEGIS_API_TOKEN", file_settings.get("api_token")), "", "api_token") or None,
        cors_origins=_env_list("AEGIS_CORS_ORIGINS") or list(file_origins),
        max_upload_bytes=_safe_int(
            _env(
                "AEGIS_MAX_UPLOAD_BYTES",
                file_settings.get("max_upload_bytes", DEFAULT_MAX_UPLOAD_BYTES),
            ),
            DEFAULT_MAX_UPLOAD_BYTES,
            "max_upload_bytes",
            minimum=1024,
        ),
        rate_limit_per_minute=_safe_int(
            _env(
                "AEGIS_RATE_LIMIT_PER_MINUTE",
                file_settings.get("rate_limit_per_minute", DEFAULT_RATE_LIMIT_PER_MINUTE),
            ),
            DEFAULT_RATE_LIMIT_PER_MINUTE,
            "rate_limit_per_minute",
        ),
        log_level=_safe_str(
            _env("LOG_LEVEL", file_settings.get("log_level") or DEFAULT_LOG_LEVEL),
            DEFAULT_LOG_LEVEL,
            "log_level",
        ).upper(),
        log_format=_safe_str(
            _env("AEGIS_LOG_FORMAT", file_settings.get("log_format") or "json"),
            "json",
            "log_format",
        ).lower(),
        log_file=Path(log_file_raw).expanduser() if log_file_raw else None,
        host=_safe_str(
            _env("AEGIS_HOST", file_settings.get("host") or "127.0.0.1"),
            "127.0.0.1",
            "host",
        ),
        port=_safe_int(
            _env("AEGIS_PORT", file_settings.get("port", 8000)),
            8000,
            "port",
            minimum=1,
        ),
        config_file=config_file,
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


def _parse_env_models() -> dict[str, str]:
    """Read per-role model overrides from the environment.

    `AEGIS_MODEL_ROLE` accepts a comma-separated list of `role=model` pairs,
    for example `AEGIS_MODEL_ROLE=code=qwen2.5-coder:7b,security=qwen3:4b`.
    """
    raw = _env("AEGIS_MODEL_ROLE", "")
    if not raw:
        return {}
    models: dict[str, str] = {}
    for item in raw.split(","):
        role, separator, model_name = item.partition("=")
        if not separator or not role.strip() or not model_name.strip():
            LOG.warning("ignoring invalid model role entry %r", item)
            continue
        models[role.strip().lower()] = model_name.strip()
    return models


def discover_models(ollama_host: str | None = None, timeout: int = 5) -> list[dict[str, Any]]:
    """List the models available on the Ollama server.

    Returns an empty list when the server is unreachable. Each entry contains
    the name, parameter size, context length and capabilities.
    """
    host = (ollama_host or get_config().ollama_host).rstrip("/")
    try:
        import requests

        response = requests.get(f"{host}/api/tags", timeout=timeout)
        response.raise_for_status()
        payload = response.json()
    except Exception:
        return []

    models: list[dict[str, Any]] = []
    for entry in payload.get("models", []):
        details = entry.get("details", {}) or {}
        models.append(
            {
                "name": entry.get("name", "unknown"),
                "parameters": details.get("parameter_size", "?"),
                "context_length": details.get("context_length", 0),
                "capabilities": entry.get("capabilities", []) or [],
                "size_gb": round(entry.get("size", 0) / (1024**3), 2),
            }
        )
    return sorted(models, key=lambda item: item["name"].lower())


_CONFIG: Config | None = None


def get_config() -> Config:
    """Return the cached configuration, loading it on first use."""
    global _CONFIG
    if _CONFIG is None:
        _CONFIG = load_config()
    return _CONFIG


def reload_config(overrides: dict[str, Any] | None = None) -> Config:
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


def configure_logging(config: Config | None = None, force: bool = False) -> logging.Logger:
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
