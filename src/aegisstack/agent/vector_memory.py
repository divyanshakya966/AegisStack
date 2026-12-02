"""
Vector Memory - Semantic search over past interactions and indexed files.

Three backends are supported and selected automatically:

  • faiss   — dense vectors via `faiss-cpu` (when installed)
  • chroma  — persistent ChromaDB collection (when installed)
  • builtin — dependency-free TF-IDF style vector store with cosine similarity

The builtin backend keeps the agent fully local and dependency free, so vector
memory works out of the box.
"""

import json
import math
import os
import re
from collections import Counter
from datetime import datetime
from typing import Any

TOKEN_PATTERN = re.compile(r"[A-Za-z0-9_]+")
DEFAULT_INDEX_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "vector_index.json")


def tokenize(text: str) -> list[str]:
    """Split text into lowercase tokens."""
    return [token.lower() for token in TOKEN_PATTERN.findall(text or "")]


class VectorMemory:
    """Vector index with automatic backend selection."""

    def __init__(self, index_path: str = DEFAULT_INDEX_PATH, backend: str = "auto", dim: int = 256):
        self.index_path = os.path.abspath(os.path.expanduser(index_path or DEFAULT_INDEX_PATH))
        self.dim = dim
        self.backend = self._select_backend(backend)
        self.documents: list[dict] = []
        self._faiss_index: Any = None
        self._chroma_collection: Any = None
        self._load()

    def _select_backend(self, backend: str) -> str:
        """Resolve the backend to use, falling back to the builtin store."""
        backend = (backend or "auto").lower()

        if backend == "auto":
            if self._module_available("faiss"):
                return "faiss"
            if self._module_available("chromadb"):
                return "chroma"
            return "builtin"

        if backend == "faiss":
            return "faiss" if self._module_available("faiss") else "builtin"
        if backend == "chroma":
            return "chroma" if self._module_available("chromadb") else "builtin"
        return "builtin"

    @staticmethod
    def _module_available(name: str) -> bool:
        """Return True when an optional module can be imported and used.

        Unlike find_spec, this actually attempts to import the module to catch
        runtime import failures (e.g., missing native dependencies for faiss).
        """
        try:
            __import__(name)
            return True
        except (ImportError, ValueError, OSError, RuntimeError):
            return False

    def backend_info(self) -> str:
        """Human readable description of the active backend."""
        descriptions = {
            "faiss": "FAISS dense vector index",
            "chroma": "ChromaDB persistent collection",
            "builtin": "Built-in TF-IDF vector store (no extra dependencies)",
        }
        return descriptions.get(self.backend, self.backend)

    def add(self, text: str, metadata: dict | None = None) -> int:
        """Add a document to the index and return its identifier."""
        if not text or not text.strip():
            return -1

        metadata = dict(metadata or {})
        metadata.setdefault("timestamp", datetime.now().isoformat(timespec="seconds"))

        if self.backend == "faiss":
            return self._add_faiss(text, metadata)
        if self.backend == "chroma":
            return self._add_chroma(text, metadata)

        doc_id = len(self.documents)
        self.documents.append(
            {
                "id": doc_id,
                "text": text,
                "metadata": metadata,
                "tokens": dict(Counter(tokenize(text))),
            }
        )
        return doc_id

    def add_document(self, text: str, metadata: dict | None = None) -> int:
        """Alias for :meth:`add` matching the wording used in the README."""
        return self.add(text, metadata)

    def _add_faiss(self, text: str, metadata: dict) -> int:
        """Add a document to the FAISS index."""
        import faiss
        import numpy as np

        vector = np.array([self._hash_vector(text)], dtype="float32")
        if self._faiss_index is None:
            self._faiss_index = faiss.IndexFlatIP(self.dim)
        self._faiss_index.add(vector)
        doc_id = len(self.documents)
        self.documents.append(
            {
                "id": doc_id,
                "text": text,
                "metadata": metadata,
                "tokens": dict(Counter(tokenize(text))),
            }
        )
        return doc_id

    def _add_chroma(self, text: str, metadata: dict) -> int:
        """Add a document to the ChromaDB collection."""
        import chromadb

        if self._chroma_collection is None:
            client = chromadb.PersistentClient(path=os.path.join(os.path.dirname(self.index_path), "chroma"))
            self._chroma_collection = client.get_or_create_collection("aegisstack_memory")
        doc_id = len(self.documents)
        self._chroma_collection.add(ids=[str(doc_id)], documents=[text], metadatas=[metadata])
        self.documents.append(
            {
                "id": doc_id,
                "text": text,
                "metadata": metadata,
                "tokens": dict(Counter(tokenize(text))),
            }
        )
        return doc_id

    def search(self, query: str, k: int = 5) -> list[dict]:
        """Return the `k` documents most similar to the query."""
        if not query or not query.strip() or not self.documents:
            return []

        if self.backend == "faiss":
            return self._search_faiss(query, k)
        if self.backend == "chroma":
            return self._search_chroma(query, k)
        return self._search_builtin(query, k)

    def _search_builtin(self, query: str, k: int) -> list[dict]:
        """Cosine similarity search over the builtin token vectors."""
        query_tokens = Counter(tokenize(query))
        if not query_tokens:
            return []

        scored = []
        for document in self.documents:
            score = self._cosine(query_tokens, document.get("tokens", {}))
            if score > 0:
                scored.append(
                    {
                        "id": document["id"],
                        "text": document["text"],
                        "metadata": document.get("metadata", {}),
                        "score": round(score, 4),
                    }
                )

        scored.sort(key=lambda item: item["score"], reverse=True)
        return scored[:k]

    def _search_faiss(self, query: str, k: int) -> list[dict]:
        """Search the FAISS index."""
        import numpy as np

        if self._faiss_index is None:
            return self._search_builtin(query, k)

        vector = np.array([self._hash_vector(query)], dtype="float32")
        scores, indices = self._faiss_index.search(vector, min(k, len(self.documents)))
        results = []
        for score, index in zip(scores[0], indices[0], strict=False):
            if index < 0 or index >= len(self.documents):
                continue
            document = self.documents[index]
            results.append(
                {
                    "id": document["id"],
                    "text": document["text"],
                    "metadata": document.get("metadata", {}),
                    "score": round(float(score), 4),
                }
            )
        return results

    def _search_chroma(self, query: str, k: int) -> list[dict]:
        """Search the ChromaDB collection."""
        if self._chroma_collection is None:
            return self._search_builtin(query, k)

        raw = self._chroma_collection.query(query_texts=[query], n_results=min(k, len(self.documents)))
        documents = (raw.get("documents") or [[]])[0]
        metadatas = (raw.get("metadatas") or [[]])[0]
        distances = (raw.get("distances") or [[]])[0]

        results = []
        for index, text in enumerate(documents):
            metadata = metadatas[index] if index < len(metadatas) else {}
            distance = float(distances[index]) if index < len(distances) else 0.0
            results.append(
                {
                    "id": index,
                    "text": text,
                    "metadata": metadata,
                    "score": round(max(0.0, 1.0 - distance), 4),
                }
            )
        return results

    def get(self, doc_id: int) -> dict | None:
        """Return a stored document by id."""
        for document in self.documents:
            if document["id"] == doc_id:
                return document
        return None

    def remove(self, doc_id: int) -> bool:
        """Remove a document from the builtin store."""
        for index, document in enumerate(self.documents):
            if document["id"] == doc_id:
                self.documents.pop(index)
                return True
        return False

    def clear(self):
        """Remove every indexed document."""
        self.documents = []
        self._faiss_index = None
        self._chroma_collection = None

    @staticmethod
    def _cosine(left: Counter, right: dict) -> float:
        """Compute cosine similarity between two token frequency maps."""
        if not left or not right:
            return 0.0

        common = set(left) & set(right)
        numerator = sum(left[token] * right[token] for token in common)
        if numerator == 0:
            return 0.0

        left_norm = math.sqrt(sum(value * value for value in left.values()))
        right_norm = math.sqrt(sum(value * value for value in right.values()))
        if left_norm == 0 or right_norm == 0:
            return 0.0

        return numerator / (left_norm * right_norm)

    def _hash_vector(self, text: str) -> list[float]:
        """Build a deterministic hashed bag-of-words vector."""
        vector = [0.0] * self.dim
        for token, count in Counter(tokenize(text)).items():
            index = hash_token(token) % self.dim
            vector[index] += float(count)
        norm = math.sqrt(sum(value * value for value in vector))
        if norm:
            vector = [value / norm for value in vector]
        return vector

    def save(self, index_path: str | None = None) -> str:
        """Persist the index to disk atomically."""
        path = os.path.abspath(os.path.expanduser(index_path or self.index_path))
        parent = os.path.dirname(path)
        if parent:
            os.makedirs(parent, exist_ok=True)

        payload = {
            "backend": self.backend,
            "dim": self.dim,
            "saved_at": datetime.now().isoformat(timespec="seconds"),
            "documents": self.documents,
        }
        # Write to temporary file first, then atomically rename
        tmp_path = path + ".tmp"
        try:
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2)
            os.replace(tmp_path, path)
        except Exception:
            # Clean up temp file on failure
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
            raise
        return path

    def _load(self):
        """Load a previously saved index when available."""
        if not os.path.isfile(self.index_path):
            return
        try:
            with open(self.index_path, encoding="utf-8") as f:
                payload = json.load(f)
        except (json.JSONDecodeError, OSError):
            return

        documents = payload.get("documents")
        if isinstance(documents, list):
            self.documents = documents

    def stats(self) -> dict:
        """Return statistics about the vector index."""
        return {
            "backend": self.backend,
            "backend_info": self.backend_info(),
            "documents": len(self.documents),
            "index_path": self.index_path,
        }

    def summary(self) -> str:
        """Human readable summary of the index."""
        stats = self.stats()
        return (
            "Vector Memory\n"
            f"   Backend    : {stats['backend_info']}\n"
            f"   Documents  : {stats['documents']}\n"
            f"   Index file : {stats['index_path']}"
        )


def hash_token(token: str) -> int:
    """Stable hash for a token (Python's hash() is randomised per process).

    Uses FNV-1a 32-bit hash for better distribution and fewer collisions
    compared to the simple polynomial hash.
    """
    # FNV-1a 32-bit constants
    FNV_OFFSET_BASIS = 0x811C9DC5
    FNV_PRIME = 0x01000193

    value = FNV_OFFSET_BASIS
    for char in token:
        value ^= ord(char)
        value = (value * FNV_PRIME) & 0xFFFFFFFF
    return value
