"""
Refactor Advisor - Suggest concrete refactoring steps for a code file.

The advisor combines deterministic heuristics (always available, no model
required) with an optional LLM pass that explains the proposed changes in
natural language and prioritises them.
"""

import ast
import os
import re
from collections import Counter
from collections.abc import Callable
from datetime import datetime

MAX_FUNCTION_LINES = 40
MAX_PARAMETER_COUNT = 5
MAX_CLASS_LINES = 250
MAX_LINE_LENGTH = 120
MAX_NESTING_DEPTH = 4


class RefactorAdvisor:
    """Analyse source code and propose refactoring actions."""

    def __init__(self, llm: Callable[[str], str] | None = None):
        self.llm = llm

    def analyze(self, code: str, filename: str = "", use_llm: bool = False) -> str:
        """Analyse code and return a refactoring report."""
        if not code or not code.strip():
            return "❌ No code provided for review."

        suggestions = self._collect_suggestions(code, filename)

        report = self._build_report(filename or "code", code, suggestions)

        if use_llm and self.llm and suggestions:
            try:
                narrative = self.llm(self._build_llm_prompt(code, filename, suggestions))
            except Exception as e:
                report += f"\n\n⚠ LLM review unavailable: {e}"
            else:
                report += "\n\nAI REVIEW:\n" + "-\n".join(
                    f"{line.strip()}" for line in narrative.splitlines() if line.strip()
                )

        return report

    def suggestions(self, code: str, filename: str = "") -> list[dict]:
        """Return structured refactoring suggestions."""
        return self._collect_suggestions(code, filename)

    def _collect_suggestions(self, code: str, filename: str) -> list[dict]:
        """Run every heuristic and collect the resulting suggestions."""
        suggestions: list[dict] = []
        lines = code.splitlines()

        suggestions.extend(self._long_functions(code))
        suggestions.extend(self._deep_nesting(code))
        suggestions.extend(self._long_lines(lines))
        suggestions.extend(self._magic_numbers(code))
        suggestions.extend(self._missing_docstrings(code))
        suggestions.extend(self._many_parameters(code))
        suggestions.extend(self._large_classes(code))
        suggestions.extend(self._todo_comments(lines))
        suggestions.extend(self._duplicated_lines(lines))
        suggestions.extend(self._bare_except(code))

        severity_rank = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
        suggestions.sort(key=lambda s: severity_rank.get(s["severity"], 3))
        return suggestions

    def _long_functions(self, code: str) -> list[dict]:
        """Flag functions that are longer than the configured threshold."""
        suggestions = []
        for node in self._ast_nodes(code):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            length = (node.end_lineno or node.lineno) - node.lineno + 1
            if length > MAX_FUNCTION_LINES:
                suggestions.append(
                    {
                        "severity": "HIGH" if length > MAX_FUNCTION_LINES * 2 else "MEDIUM",
                        "title": f"Function '{node.name}' is {length} lines long",
                        "detail": f"Extract cohesive sub-steps into helper functions to reduce the "
                        f"{length}-line body (limit: {MAX_FUNCTION_LINES}).",
                        "line": getattr(node, "lineno", 0),
                    }
                )
        return suggestions

    def _deep_nesting(self, code: str) -> list[dict]:
        """Flag deeply nested blocks that hurt readability."""
        suggestions = []
        for node in self._ast_nodes(code):
            depth = self._nesting_depth(node)
            if depth > MAX_NESTING_DEPTH:
                suggestions.append(
                    {
                        "severity": "MEDIUM",
                        "title": f"Nesting depth of {depth} at line {getattr(node, 'lineno', 0)}",
                        "detail": "Use guard clauses or extract the nested block into a dedicated function.",
                        "line": getattr(node, "lineno", 0),
                    }
                )
        return suggestions

    def _long_lines(self, lines: list[str]) -> list[dict]:
        """Flag lines that exceed the maximum line length."""
        offenders = [(i, len(line)) for i, line in enumerate(lines, 1) if len(line) > MAX_LINE_LENGTH]
        if not offenders:
            return []
        worst = max(length for _, length in offenders)
        return [
            {
                "severity": "LOW",
                "title": f"{len(offenders)} line(s) exceed {MAX_LINE_LENGTH} characters (longest: {worst})",
                "detail": "Wrap long expressions, split call arguments, or introduce named constants.",
                "line": offenders[0][0],
            }
        ]

    def _magic_numbers(self, code: str) -> list[dict]:
        """Flag numeric literals used outside of obvious contexts."""
        suggestions = []
        for node in self._ast_nodes(code):
            if not isinstance(node, ast.Constant) or not isinstance(node.value, (int, float)):
                continue
            if isinstance(node.value, bool) or node.value in (0, 1, -1):
                continue
            if node.value in (100, 1000, 60, 3600, 86400):
                continue
            suggestions.append(
                {
                    "severity": "LOW",
                    "title": f"Magic number {node.value} at line {node.lineno}",
                    "detail": "Move the literal into a named constant so its meaning is explicit.",
                    "line": node.lineno,
                }
            )
        return suggestions[:10]

    def _missing_docstrings(self, code: str) -> list[dict]:
        """Flag public functions and classes without docstrings."""
        suggestions = []
        for node in self._ast_nodes(code):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            if node.name.startswith("_"):
                continue
            if ast.get_docstring(node):
                continue
            kind = "class" if isinstance(node, ast.ClassDef) else "function"
            suggestions.append(
                {
                    "severity": "LOW",
                    "title": f"{kind.capitalize()} '{node.name}' has no docstring",
                    "detail": "Document the purpose, arguments and return value for maintainers.",
                    "line": node.lineno,
                }
            )
        return suggestions

    def _many_parameters(self, code: str) -> list[dict]:
        """Flag functions with a long parameter list."""
        suggestions = []
        for node in self._ast_nodes(code):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            count = len(node.args.args) + len(node.args.kwonlyargs)
            if count > MAX_PARAMETER_COUNT:
                suggestions.append(
                    {
                        "severity": "MEDIUM",
                        "title": f"Function '{node.name}' takes {count} parameters",
                        "detail": "Group related parameters into a dataclass or keyword-only configuration object.",
                        "line": node.lineno,
                    }
                )
        return suggestions

    def _large_classes(self, code: str) -> list[dict]:
        """Flag classes that have grown too large."""
        suggestions = []
        for node in self._ast_nodes(code):
            if not isinstance(node, ast.ClassDef):
                continue
            length = (node.end_lineno or node.lineno) - node.lineno + 1
            if length > MAX_CLASS_LINES:
                suggestions.append(
                    {
                        "severity": "MEDIUM",
                        "title": f"Class '{node.name}' spans {length} lines",
                        "detail": "Split responsibilities into collaborating classes or mixins.",
                        "line": node.lineno,
                    }
                )
        return suggestions

    def _todo_comments(self, lines: list[str]) -> list[dict]:
        """Flag leftover TODO/FIXME markers."""
        offenders = [
            (i, line.strip()) for i, line in enumerate(lines, 1) if re.search(r"\b(TODO|FIXME|HACK|XXX)\b", line)
        ]
        if not offenders:
            return []
        return [
            {
                "severity": "LOW",
                "title": f"{len(offenders)} TODO/FIXME marker(s) in the file",
                "detail": "Resolve the markers or convert them into tracked issues: "
                + ", ".join(f"line {i}" for i, _ in offenders[:5]),
                "line": offenders[0][0],
            }
        ]

    def _duplicated_lines(self, lines: list[str]) -> list[dict]:
        """Flag frequently repeated non-trivial lines that hint at duplication."""
        counts: Counter = Counter()
        for line in lines:
            stripped = line.strip()
            if len(stripped) < 25 or stripped.startswith("#"):
                continue
            counts[stripped] += 1

        repeated = [(text, count) for text, count in counts.items() if count >= 3]
        if not repeated:
            return []
        repeated.sort(key=lambda item: item[1], reverse=True)
        return [
            {
                "severity": "MEDIUM",
                "title": f"{len(repeated)} line(s) repeated three or more times",
                "detail": "Extract the repeated logic into a shared helper: "
                + "; ".join(f"'{text[:40]}...' x{count}" for text, count in repeated[:3]),
                "line": 0,
            }
        ]

    def _bare_except(self, code: str) -> list[dict]:
        """Flag bare except clauses that swallow every error."""
        suggestions = []
        for node in self._ast_nodes(code):
            handlers = getattr(node, "handlers", None) or []
            for handler in handlers:
                if handler.type is None:
                    suggestions.append(
                        {
                            "severity": "MEDIUM",
                            "title": f"Bare except clause at line {handler.lineno}",
                            "detail": "Catch the specific exception types you expect to handle.",
                            "line": handler.lineno,
                        }
                    )
        return suggestions

    def _ast_nodes(self, code: str) -> list[ast.AST]:
        """Parse Python source into AST nodes; other languages yield no nodes."""
        try:
            tree = ast.parse(code)
        except SyntaxError:
            return []
        return list(ast.walk(tree))

    @staticmethod
    def _nesting_depth(node: ast.AST) -> int:
        """Compute the deepest nesting level below a node.

        Only control flow statements increase nesting depth. Function/class
        definitions do not count as nesting since they create a new scope.
        """
        depth = 0
        stack = [(node, 0)]
        while stack:
            current, level = stack.pop()
            children = list(ast.iter_child_nodes(current))
            for child in children:
                if isinstance(
                    child,
                    (
                        ast.If,
                        ast.For,
                        ast.AsyncFor,
                        ast.While,
                        ast.With,
                        ast.AsyncWith,
                        ast.Try,
                    ),
                ):
                    depth = max(depth, level + 1)
                    stack.append((child, level + 1))
                else:
                    stack.append((child, level))
        return depth

    def _build_report(self, filename: str, code: str, suggestions: list[dict]) -> str:
        lines = code.splitlines()

        report = [
            "=" * 60,
            "REFACTORING REPORT",
            "=" * 60,
            f"File     : {filename}",
            f"Lines    : {len(lines)}",
            f"Findings : {len(suggestions)}",
            f"Reviewed : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
        ]

        if not suggestions:
            report.append("✅ No refactoring issues detected — the code looks maintainable.")
        else:
            counts = Counter(s["severity"] for s in suggestions)
            report.append(
                f"{counts.get('HIGH', 0)} high, {counts.get('MEDIUM', 0)} medium, "
                f"{counts.get('LOW', 0)} low priority item(s)"
            )
            report.append("")
            report.append("SUGGESTIONS:")
            report.append("-" * 55)
            for suggestion in suggestions:
                icon = {"HIGH": "🔴", "MEDIUM": "🟠", "LOW": "🔵"}.get(suggestion["severity"], "⚪")
                location = f" (line {suggestion['line']})" if suggestion.get("line") else ""
                report.append(f"\n{icon} [{suggestion['severity']}] {suggestion['title']}{location}")
                report.append(f"   {suggestion['detail']}")

        report.append("\n\nREFACTORING CHECKLIST:")
        report.append("-" * 55)
        report.append("• Apply the high priority suggestions first.")
        report.append("• Re-run the test suite after every structural change.")
        report.append("• Keep behaviour identical while restructuring.")

        report.append("\n" + "=" * 60)
        return "\n".join(report)

    def _build_llm_prompt(self, code: str, filename: str, suggestions: list[dict]) -> str:
        """Build the prompt used for the optional LLM pass."""
        summary = "\n".join(f"- [{s['severity']}] {s['title']}: {s['detail']}" for s in suggestions)
        return (
            "You are a senior engineer reviewing a refactoring plan.\n"
            f"File: {filename}\n\n"
            "Automated findings:\n"
            f"{summary}\n\n"
            "Produce a short prioritised refactoring plan (max 8 steps). "
            "For every step state what to change, why it matters and any risk.\n"
            "Do not repeat the findings verbatim.\n\n"
            "Code excerpt:\n"
            f"{code[:4000]}"
        )

    @staticmethod
    def suggest_file(path: str) -> str:
        """Convenience helper used by the CLI shortcut."""
        expanded = os.path.abspath(os.path.expanduser(path))
        if not os.path.isfile(expanded):
            return f"❌ File not found: {expanded}"
        try:
            with open(expanded, errors="replace") as f:
                code = f.read()
        except Exception as e:
            return f"❌ Error reading file: {e}"
        return RefactorAdvisor().analyze(code, filename=expanded)
