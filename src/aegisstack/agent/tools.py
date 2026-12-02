"""
Tool Controller - Routes tool calls to the appropriate modules.
"""

import logging
from collections.abc import Callable
from typing import Any

from aegisstack.agent.knowledge_base import ProjectKnowledgeBase
from aegisstack.agent.monitor import LogMonitor
from aegisstack.agent.reporter import ReportExporter
from aegisstack.agent.system_tools import SystemTools
from aegisstack.agent.vector_memory import VectorMemory
from aegisstack.dev.code_generator import CodeGenerator
from aegisstack.dev.code_review import CodeReviewer
from aegisstack.dev.dependency_scanner import DependencyScanner
from aegisstack.dev.project_scaffold import ProjectScaffold
from aegisstack.dev.refactor import RefactorAdvisor
from aegisstack.dev.sast_scanner import SastScanner
from aegisstack.dev.test_generator import TestGenerator
from aegisstack.security.log_analyzer import LogAnalyzer
from aegisstack.security.nmap_parser import NmapParser
from aegisstack.security.password_checker import PasswordChecker
from aegisstack.security.pcap_parser import PcapParser
from aegisstack.security.vulnerability import VulnerabilityExplainer

LOG = logging.getLogger("aegis.tools")


class ToolController:
    def __init__(
        self,
        vector_memory: VectorMemory | None = None,
        knowledge_base: ProjectKnowledgeBase | None = None,
        config=None,
        authority=None,
    ):
        self.config = config
        self.role_callbacks: dict = {}
        if vector_memory is None and config is not None:
            vector_memory = VectorMemory(index_path=str(config.vector_index_path))
        self.vector_memory = vector_memory or VectorMemory()
        self.knowledge_base = knowledge_base or ProjectKnowledgeBase(vector_memory=self.vector_memory)

        self.tools: dict[str, Any] = {
            "log_analyzer": LogAnalyzer(),
            "nmap_parser": NmapParser(),
            "pcap_parser": PcapParser(),
            "vulnerability_explainer": VulnerabilityExplainer(),
            "password_checker": PasswordChecker(),
            "code_reviewer": CodeReviewer(),
            "code_generator": CodeGenerator(),
            "test_generator": TestGenerator(),
            "project_scaffold": ProjectScaffold(),
            "dependency_scanner": DependencyScanner(),
            "sast_scanner": SastScanner(),
            "refactor_advisor": RefactorAdvisor(),
            "report_exporter": ReportExporter(
                output_dir=str(config.reports_dir) if config is not None else ReportExporter().output_dir
            ),
            "log_monitor": LogMonitor(),
            "system": SystemTools(authority=authority),
            "vector_memory": self.vector_memory,
            "knowledge_base": self.knowledge_base,
        }

        self._dispatch = {
            "log_analyzer": ("log_analyzer", "analyze"),
            "nmap_parser": ("nmap_parser", "parse"),
            "pcap_parser": ("pcap_parser", "analyze"),
            "vulnerability_explainer": ("vulnerability_explainer", "explain"),
            "password_checker": ("password_checker", "check"),
            "code_reviewer": ("code_reviewer", "review"),
            "code_generator": ("code_generator", "generate"),
            "test_generator": ("test_generator", "generate"),
            "project_scaffold": ("project_scaffold", "create"),
            "dependency_scanner": ("dependency_scanner", "scan"),
            "sast_scanner": ("sast_scanner", "scan"),
            "refactor_advisor": ("refactor_advisor", "analyze"),
            "report_exporter": ("report_exporter", "export_report"),
            "log_monitor": ("log_monitor", "check_once"),
            "file_reader": ("system", "read_file"),
            "command_runner": ("system", "run_command"),
            "vector_search": ("vector_memory", "search"),
            "knowledge_index": ("knowledge_base", "index_project"),
            "knowledge_search": ("knowledge_base", "search"),
        }

    def set_llm(self, callback: Callable[[str], str], role_callbacks: dict | None = None):
        """Give tools access to the LLM.

        `callback` is the default entry point. `role_callbacks` maps a task
        role such as `code` to a callback bound to the model configured for
        that role, so a specialised model can be used without changing the
        tool itself.
        """
        if role_callbacks:
            self.role_callbacks = dict(role_callbacks)

        advisor = self.tools.get("refactor_advisor")
        if advisor is not None:
            advisor.llm = self.role_callbacks.get("code", callback)

    def run(self, tool_name: str, **params: Any) -> str:
        """Execute a tool by name with given parameters."""
        if tool_name not in self._dispatch:
            return f"❌ Unknown tool: '{tool_name}'. Available: {list(self._dispatch.keys())}"

        obj_key, method_name = self._dispatch[tool_name]
        obj = self.tools[obj_key]
        method = getattr(obj, method_name, None)

        if not method:
            return f"❌ Tool '{tool_name}' has no method '{method_name}'."

        try:
            result = method(**params)
        except TypeError:
            LOG.exception("tool '%s' rejected invalid parameters", tool_name)
            return f"❌ Tool '{tool_name}' received invalid parameters."
        except Exception:
            LOG.exception("tool '%s' failed", tool_name)
            return f"❌ Tool '{tool_name}' failed. See the log output for details."

        if isinstance(result, list):
            return self._format_result(tool_name, result)
        if isinstance(result, dict):
            return self._format_result(tool_name, result)
        return result

    def _format_result(self, tool_name: str, result) -> str:
        """Render structured tool output as readable text."""
        import json

        if tool_name == "report_exporter":
            exporter = self.tools.get("report_exporter") or ReportExporter()
            return exporter.describe(result)

        if tool_name == "vector_search":
            if not result:
                return "ℹ No matching memories found."
            lines = ["Vector memory matches:"]
            for item in result:
                source = item.get("metadata", {}).get("source", "memory")
                snippet = item["text"].strip().replace("\n", " ")[:160]
                lines.append(f"  • [{source}] score={item['score']} {snippet}")
            return "\n".join(lines)

        if tool_name in ("knowledge_index", "knowledge_search"):
            return json.dumps(result, indent=2, default=str)

        return json.dumps(result, indent=2, default=str)

    def list_tools(self) -> str:
        """Return a human-readable list of available tools."""
        lines = ["Available Tools:\n"]
        for name in self._dispatch:
            lines.append(f"  • {name}")
        return "\n".join(lines)
