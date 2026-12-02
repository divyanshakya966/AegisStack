"""
Project Knowledge Base - Index a codebase so the agent can answer questions
about it using semantic search over file chunks.
"""

import os
from datetime import datetime

from aegisstack.agent.system_tools import SystemTools
from aegisstack.agent.vector_memory import VectorMemory

DEFAULT_EXCLUDES = {
    ".git",
    ".hg",
    ".svn",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    "node_modules",
    "venv",
    ".venv",
    "env",
    "dist",
    "build",
    ".idea",
    ".vscode",
    "htmlcov",
    ".tox",
    "site-packages",
    "dist-packages",
}

DEFAULT_EXTENSIONS = {
    ".py",
    ".js",
    ".ts",
    ".tsx",
    ".jsx",
    ".c",
    ".h",
    ".cpp",
    ".hpp",
    ".go",
    ".rs",
    ".java",
    ".rb",
    ".php",
    ".sh",
    ".bash",
    ".sql",
    ".md",
    ".rst",
    ".txt",
    ".yaml",
    ".yml",
    ".toml",
    ".json",
    ".ini",
    ".cfg",
    ".html",
    ".css",
}

MAX_FILE_BYTES = 1_000_000
CHUNK_LINES = 60
CHUNK_OVERLAP = 10


class ProjectKnowledgeBase:
    """Index project files into a vector store and search them."""

    def __init__(self, vector_memory: VectorMemory | None = None, index_path: str | None = None):
        if vector_memory is not None:
            self.vector_memory = vector_memory
        elif index_path:
            self.vector_memory = VectorMemory(index_path=index_path)
        else:
            self.vector_memory = VectorMemory()

    def index_project(
        self,
        directory: str = ".",
        extensions: list[str] | None = None,
        excludes: list[str] | None = None,
        persist: bool = True,
    ) -> dict:
        """Index every eligible file below `directory`."""
        root = os.path.abspath(os.path.expanduser(directory))

        if not os.path.isdir(root):
            return {"error": f"❌ Not a directory: {root}"}

        ext_set = {e.lower() if e.startswith(".") else f".{e.lower()}" for e in (extensions or DEFAULT_EXTENSIONS)}
        skip_dirs = set(excludes or DEFAULT_EXCLUDES)

        indexed_files = 0
        skipped_files = 0
        chunks = 0

        for file_path in self._walk(root, skip_dirs):
            if os.path.splitext(file_path)[1].lower() not in ext_set:
                skipped_files += 1
                continue
            if SystemTools.is_sensitive_path(file_path):
                skipped_files += 1
                continue
            try:
                if os.path.getsize(file_path) > MAX_FILE_BYTES:
                    skipped_files += 1
                    continue
                with open(file_path, errors="replace") as f:
                    content = f.read()
            except OSError:
                skipped_files += 1
                continue

            if not content.strip():
                skipped_files += 1
                continue

            relative = os.path.relpath(file_path, root)
            for chunk in self._chunk(content):
                self.vector_memory.add(chunk, {"source": relative, "path": file_path, "kind": "project"})
                chunks += 1
            indexed_files += 1

        if persist:
            self.vector_memory.save()

        return {
            "root": root,
            "indexed_files": indexed_files,
            "skipped_files": skipped_files,
            "chunks": chunks,
            "backend": self.vector_memory.backend,
            "timestamp": datetime.now().isoformat(timespec="seconds"),
        }

    def _walk(self, root: str, skip_dirs: set) -> list[str]:
        """Collect eligible file paths below the root directory."""
        files = []
        for current, dirs, names in os.walk(root):
            dirs[:] = [d for d in dirs if d not in skip_dirs and not d.startswith(".egg")]
            for name in names:
                files.append(os.path.join(current, name))
        return files

    @staticmethod
    def _chunk(content: str) -> list[str]:
        """Split file content into overlapping chunks."""
        lines = content.splitlines()
        if len(lines) <= CHUNK_LINES:
            return [content]

        chunks = []
        start = 0
        while start < len(lines):
            end = min(start + CHUNK_LINES, len(lines))
            chunk = "\n".join(lines[start:end]).strip()
            if chunk:
                chunks.append(chunk)
            if end >= len(lines):
                break
            start = end - CHUNK_OVERLAP
        return chunks

    def search(self, query: str, k: int = 5) -> list[dict]:
        """Search the indexed project for passages relevant to the query."""
        return self.vector_memory.search(query, k=k)

    def ask(self, question: str, k: int = 5) -> str:
        """Return a short answer with the matching source references."""
        results = self.search(question, k=k)
        if not results:
            return "ℹ Nothing in the indexed project matches that question."

        lines = [f"Matches for: {question}", ""]
        for index, result in enumerate(results, 1):
            metadata = result.get("metadata", {})
            source = metadata.get("source", metadata.get("path", "unknown"))
            snippet = result["text"].strip().replace("\n", " ")
            if len(snippet) > 240:
                snippet = snippet[:240] + "…"
            lines.append(f"{index}. [{source}] (score {result['score']})")
            lines.append(f"   {snippet}")
            lines.append("")

        lines.append("Use the excerpts above to answer the question.")
        return "\n".join(lines)

    def stats(self) -> dict:
        """Return statistics about the knowledge base."""
        stats = self.vector_memory.stats()
        sources = set()
        for document in self.vector_memory.documents:
            source = document.get("metadata", {}).get("source")
            if source:
                sources.add(source)
        stats["files"] = len(sources)
        return stats

    def clear(self):
        """Remove every indexed chunk."""
        self.vector_memory.clear()
        self.vector_memory.save()

    def summary(self) -> str:
        """Human readable summary of the knowledge base."""
        stats = self.stats()
        return (
            "Project Knowledge Base\n"
            f"   Backend   : {stats['backend_info']}\n"
            f"   Files     : {stats.get('files', 0)}\n"
            f"   Documents : {stats['documents']}\n"
            f"   Index file: {stats['index_path']}"
        )
