"""
Alerting - Deliver security notifications to the console, files or webhooks.
"""

import os
from datetime import datetime
from typing import Dict, List, Optional


class BaseNotifier:
    """Base class for alert delivery backends."""

    name = "base"

    def send(self, title: str, message: str, severity: str = "MEDIUM", metadata: Optional[Dict] = None) -> bool:
        """Deliver an alert. Returns True when the alert was sent."""
        raise NotImplementedError

    def _format(self, title: str, message: str, severity: str, metadata: Optional[Dict]) -> str:
        """Render an alert as plain text."""
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        lines = [f"[{stamp}] [{severity}] {title}", message]
        if metadata:
            lines.append("Context: " + ", ".join(f"{k}={v}" for k, v in metadata.items()))
        return "\n".join(lines)


class ConsoleNotifier(BaseNotifier):
    """Print alerts to stdout."""

    name = "console"

    def send(self, title: str, message: str, severity: str = "MEDIUM", metadata: Optional[Dict] = None) -> bool:
        print(self._format(title, message, severity, metadata))
        return True


class FileNotifier(BaseNotifier):
    """Append alerts to a log file."""

    name = "file"

    def __init__(self, path: str = "logs/alerts.log"):
        self.path = os.path.abspath(os.path.expanduser(path))

    def send(self, title: str, message: str, severity: str = "MEDIUM", metadata: Optional[Dict] = None) -> bool:
        try:
            parent = os.path.dirname(self.path)
            if parent:
                os.makedirs(parent, exist_ok=True)
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(self._format(title, message, severity, metadata) + "\n")
            return True
        except OSError:
            return False


class WebhookNotifier(BaseNotifier):
    """POST alerts as JSON to an HTTP endpoint."""

    name = "webhook"

    def __init__(self, url: str, timeout: int = 10, headers: Optional[Dict] = None):
        self.url = url
        self.timeout = timeout
        self.headers = headers or {}

    def send(self, title: str, message: str, severity: str = "MEDIUM", metadata: Optional[Dict] = None) -> bool:
        try:
            import requests
        except ImportError:
            return False

        payload = {
            "title": title,
            "message": message,
            "severity": severity,
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "metadata": metadata or {},
        }

        try:
            resp = requests.post(self.url, json=payload, headers=self.headers, timeout=self.timeout)
            return 200 <= resp.status_code < 300
        except Exception:
            return False


class CompositeNotifier(BaseNotifier):
    """Fan an alert out to several notifiers."""

    name = "composite"

    def __init__(self, notifiers: List[BaseNotifier]):
        self.notifiers = notifiers

    def send(self, title: str, message: str, severity: str = "MEDIUM", metadata: Optional[Dict] = None) -> bool:
        results = [notifier.send(title, message, severity, metadata) for notifier in self.notifiers]
        return any(results)


def build_notifiers(spec: str) -> CompositeNotifier:
    """Build notifiers from a comma separated specification.

    Examples:
        console
        file:logs/alerts.log
        webhook:https://example.invalid/hook
    """
    notifiers: List[BaseNotifier] = []

    for raw in (spec or "console").split(","):
        item = raw.strip()
        if not item:
            continue
        if ":" in item:
            kind, _, target = item.partition(":")
        else:
            kind, target = item, ""
        kind = kind.lower()

        if kind == "console":
            notifiers.append(ConsoleNotifier())
        elif kind == "file":
            notifiers.append(FileNotifier(target or "logs/alerts.log"))
        elif kind == "webhook" and target:
            notifiers.append(WebhookNotifier(target))
        else:
            continue

    if not notifiers:
        notifiers.append(ConsoleNotifier())

    return CompositeNotifier(notifiers)
