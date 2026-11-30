"""
Log Monitor - Continuously watch log files and raise alerts on new threats.

The monitor keeps a byte offset per watched file so only newly appended lines
are analysed. It can run in the foreground (`watch`) or be driven step by step
from another process (`check_once`).
"""

import os
import time
from datetime import datetime
from typing import Dict, List, Optional

from agent.alerts import CompositeNotifier, ConsoleNotifier
from security.log_analyzer import LogAnalyzer


DEFAULT_INTERVAL = 5
MAX_LINES_PER_CHECK = 5000


class LogMonitor:
    """Watch log files for newly appearing security threats."""

    def __init__(self, analyzer: Optional[LogAnalyzer] = None, notifier: Optional[CompositeNotifier] = None):
        self.analyzer = analyzer or LogAnalyzer()
        self.notifier = notifier or CompositeNotifier([ConsoleNotifier()])
        self.positions: Dict[str, int] = {}
        self.alerts: List[Dict] = []

    def watch(
        self,
        paths: List[str],
        interval: int = DEFAULT_INTERVAL,
        iterations: Optional[int] = None,
    ) -> Dict:
        """Watch one or more log files until interrupted.

        `iterations` limits the number of polling cycles (useful for tests and
        for scheduled jobs); `None` means run until the user stops the agent.
        """
        expanded = [os.path.abspath(os.path.expanduser(p)) for p in paths]
        missing = [p for p in expanded if not os.path.isfile(p)]
        if missing:
            return {"error": f"❌ Log file(s) not found: {', '.join(missing)}"}

        cycle = 0
        print(f"  Monitoring {len(expanded)} file(s) every {interval}s — press Ctrl+C to stop.")

        try:
            while iterations is None or cycle < iterations:
                cycle += 1
                result = self.check_once(expanded)
                if result["alerts"]:
                    print(f"\n🚨 {len(result['alerts'])} new alert(s) at {result['timestamp']}")
                time.sleep(max(1, interval))
        except KeyboardInterrupt:
            print("\nMonitoring stopped.")

        return {
            "cycles": cycle,
            "alerts": self.alerts,
            "files": expanded,
        }

    def check_once(self, paths) -> Dict:
        """Analyse the lines appended since the previous check."""
        if isinstance(paths, str):
            paths = [paths]

        new_alerts = []
        timestamp = datetime.now().isoformat(timespec="seconds")

        for raw_path in paths:
            path = os.path.abspath(os.path.expanduser(raw_path))
            if not os.path.isfile(path):
                continue

            offset = self.positions.get(path, 0)
            try:
                size = os.path.getsize(path)
            except OSError:
                continue

            if size < offset:
                offset = 0

            if size == offset:
                continue

            try:
                with open(path, "rb") as f:
                    f.seek(offset)
                    raw = f.read()
                    self.positions[path] = f.tell()
            except OSError:
                continue

            content = raw.decode("utf-8", errors="replace")
            lines = content.splitlines()
            if not lines:
                continue
            if len(lines) > MAX_LINES_PER_CHECK:
                lines = lines[-MAX_LINES_PER_CHECK:]

            report = self.analyzer.analyze_text("\n".join(lines))
            threats = self._extract_threats(report)
            if not threats:
                continue

            for threat in threats:
                alert = {
                    "file": path,
                    "threat": threat,
                    "severity": self._severity_for(threat),
                    "timestamp": timestamp,
                    "lines": len(lines),
                }
                new_alerts.append(alert)
                self.alerts.append(alert)

            self.notifier.send(
                title=f"Security threat detected in {os.path.basename(path)}",
                message="\n".join(threats),
                severity=self._severity_for(threats[0]),
                metadata={"file": path, "new_lines": len(lines)},
            )

        return {"alerts": new_alerts, "timestamp": timestamp}

    @staticmethod
    def _extract_threats(report: str) -> List[str]:
        """Pull the threat headline lines out of an analysis report."""
        threats = []
        for line in report.splitlines():
            stripped = line.strip()
            if "—" in stripped and stripped[0] in "🔴🟠🟡🔵" and "occurrence(s)" in stripped:
                threats.append(stripped)
        return threats

    @staticmethod
    def _severity_for(threat: str) -> str:
        """Extract the severity label from a threat headline."""
        for label in ("CRITICAL", "HIGH", "MEDIUM", "LOW"):
            if f"[{label}]" in threat:
                return label
        return "MEDIUM"

    def reset(self):
        """Forget the offsets so the next check re-reads the whole file."""
        self.positions = {}
