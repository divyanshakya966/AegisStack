"""
Memory Manager - Persistent conversation and project memory using SQLite.
"""

import sqlite3
import os
from contextlib import contextmanager
from datetime import datetime
from typing import Dict, Iterator, List, Optional

DB_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "memory.db")


class MemoryManager:
    def __init__(self, db_path: str = DB_PATH):
        self.db_path = os.path.abspath(db_path)
        parent = os.path.dirname(self.db_path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        self._init_db()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        """Open a connection, commit on success and always close it."""
        conn = sqlite3.connect(self.db_path)
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_db(self):
        """Initialize the SQLite database schema."""
        with self._connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    timestamp TEXT NOT NULL
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS reports (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    report_type TEXT NOT NULL,
                    title TEXT,
                    content TEXT NOT NULL,
                    timestamp TEXT NOT NULL
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS notes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    key TEXT UNIQUE NOT NULL,
                    value TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS actions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    action TEXT NOT NULL,
                    detail TEXT NOT NULL,
                    status TEXT NOT NULL,
                    timestamp TEXT NOT NULL
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS summaries (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    content TEXT NOT NULL,
                    message_count INTEGER NOT NULL,
                    timestamp TEXT NOT NULL
                )
            """)

    def save_message(self, role: str, content: str):
        """Save a conversation message."""
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO messages (role, content, timestamp) VALUES (?, ?, ?)",
                (role, content, datetime.now().isoformat())
            )

    def get_recent_messages(self, limit: int = 20) -> List[Dict]:
        """Retrieve recent conversation messages."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT role, content, timestamp FROM messages ORDER BY id DESC LIMIT ?",
                (limit,)
            ).fetchall()
        return [{"role": r[0], "content": r[1], "timestamp": r[2]} for r in reversed(rows)]

    def save_report(self, report_type: str, content: str, title: str = ""):
        """Save a generated report."""
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO reports (report_type, title, content, timestamp) VALUES (?, ?, ?, ?)",
                (report_type, title, content, datetime.now().isoformat())
            )

    def get_reports(self, report_type: Optional[str] = None) -> List[Dict]:
        """Retrieve saved reports, optionally filtered by type."""
        with self._connect() as conn:
            if report_type:
                rows = conn.execute(
                    "SELECT id, report_type, title, content, timestamp FROM reports "
                    "WHERE report_type=? ORDER BY id DESC",
                    (report_type,)
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT id, report_type, title, content, timestamp FROM reports ORDER BY id DESC"
                ).fetchall()
        return [{"id": r[0], "type": r[1], "title": r[2], "content": r[3], "timestamp": r[4]} for r in rows]

    def set_note(self, key: str, value: str):
        """Set a persistent key-value note."""
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO notes (key, value, updated_at) VALUES (?, ?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
                (key, value, datetime.now().isoformat())
            )

    def get_note(self, key: str) -> Optional[str]:
        """Get a persistent note by key."""
        with self._connect() as conn:
            row = conn.execute("SELECT value FROM notes WHERE key=?", (key,)).fetchone()
        return row[0] if row else None

    def clear_messages(self):
        """Clear all conversation messages."""
        with self._connect() as conn:
            conn.execute("DELETE FROM messages")

    def log_action(self, action: str, detail: str = "", status: str = "ok"):
        """Log an agent action (tool call, command execution, report)."""
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO actions (action, detail, status, timestamp) VALUES (?, ?, ?, ?)",
                (action, detail, status, datetime.now().isoformat())
            )

    def get_actions(self, limit: int = 50) -> List[Dict]:
        """Retrieve the most recent logged actions."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT action, detail, status, timestamp FROM actions ORDER BY id DESC LIMIT ?",
                (limit,)
            ).fetchall()
        return [{"action": r[0], "detail": r[1], "status": r[2], "timestamp": r[3]} for r in rows]

    def save_summary(self, content: str, message_count: int):
        """Store an auto-generated conversation summary."""
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO summaries (content, message_count, timestamp) VALUES (?, ?, ?)",
                (content, message_count, datetime.now().isoformat())
            )

    def get_latest_summary(self) -> Optional[Dict]:
        """Return the most recent conversation summary, if any."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT content, message_count, timestamp FROM summaries ORDER BY id DESC LIMIT 1"
            ).fetchone()
        return {"content": row[0], "message_count": row[1], "timestamp": row[2]} if row else None

    def stats(self) -> Dict:
        """Return memory statistics."""
        with self._connect() as conn:
            msg_count = conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
            report_count = conn.execute("SELECT COUNT(*) FROM reports").fetchone()[0]
            note_count = conn.execute("SELECT COUNT(*) FROM notes").fetchone()[0]
            action_count = conn.execute("SELECT COUNT(*) FROM actions").fetchone()[0]
            summary_count = conn.execute("SELECT COUNT(*) FROM summaries").fetchone()[0]
        return {
            "messages": msg_count,
            "reports": report_count,
            "notes": note_count,
            "actions": action_count,
            "summaries": summary_count,
            "db_path": self.db_path
        }
