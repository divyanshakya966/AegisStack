"""
Memory Manager - Persistent conversation and project memory using SQLite.
"""

import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(__file__), "..", "..", "data", "memory.db")

#: Permissions for the data directory and the database file. The agent
#: stores conversations, reports and the audit trail there, so the files are
#: readable by the owner only.
DIR_MODE = 0o700
FILE_MODE = 0o600


def _restrictive_makedirs(path: str) -> None:
    """Create a directory that only the owner can read or write.

    Handles the race condition where the directory might be created by
    another process. Verifies the path is still a directory before chmod
    to mitigate TOCTOU symlink attacks.
    """
    try:
        os.makedirs(path, mode=DIR_MODE, exist_ok=True)
    except FileExistsError:
        pass
    try:
        if os.path.isdir(path) and not os.path.islink(path):
            os.chmod(path, DIR_MODE)
    except OSError:
        pass


class MemoryManager:
    def __init__(self, db_path: str = DB_PATH):
        self.db_path = os.path.abspath(db_path)
        parent = os.path.dirname(self.db_path)
        if parent:
            _restrictive_makedirs(parent)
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
            self._restrict_permissions()

    def _restrict_permissions(self) -> None:
        """Keep the database readable by its owner only."""
        try:
            os.chmod(self.db_path, FILE_MODE)
        except OSError:
            pass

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
            self._ensure_column(conn, "actions", "approved", "INTEGER NOT NULL DEFAULT 0")
            self._ensure_column(conn, "actions", "parameters", "TEXT NOT NULL DEFAULT '{}'")

    @staticmethod
    def _ensure_column(conn: sqlite3.Connection, table: str, column: str, definition: str):
        """Add a column to an existing table when it is not there yet.

        The audit trail gained columns after the first release, so an
        existing database has to be migrated in place instead of failing to
        start.

        Table and column names are validated against a whitelist to prevent
        SQL injection through the f-string pattern.
        """
        # Whitelist of allowed tables and columns for schema migrations
        allowed_tables = {"actions"}
        allowed_columns = {"approved", "parameters"}

        if table not in allowed_tables:
            raise ValueError(f"Table '{table}' not allowed for schema migration")
        if column not in allowed_columns:
            raise ValueError(f"Column '{column}' not allowed for schema migration")

        # Validate definition contains only safe SQL type definitions
        allowed_types = {"INTEGER", "TEXT", "REAL", "BLOB", "NOT NULL", "DEFAULT"}
        definition_upper = definition.upper()
        if not any(t in definition_upper for t in allowed_types):
            raise ValueError(f"Column definition '{definition}' contains disallowed types")

        columns = {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
        if column not in columns:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")

    def save_message(self, role: str, content: str):
        """Save a conversation message."""
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO messages (role, content, timestamp) VALUES (?, ?, ?)",
                (role, content, datetime.now().isoformat()),
            )

    def get_recent_messages(self, limit: int = 20) -> list[dict]:
        """Retrieve recent conversation messages."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT role, content, timestamp FROM messages ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [{"role": r[0], "content": r[1], "timestamp": r[2]} for r in reversed(rows)]

    def save_report(self, report_type: str, content: str, title: str = ""):
        """Save a generated report."""
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO reports (report_type, title, content, timestamp) VALUES (?, ?, ?, ?)",
                (report_type, title, content, datetime.now().isoformat()),
            )

    def get_reports(self, report_type: str | None = None) -> list[dict]:
        """Retrieve saved reports, optionally filtered by type."""
        with self._connect() as conn:
            if report_type:
                rows = conn.execute(
                    "SELECT id, report_type, title, content, timestamp FROM reports "
                    "WHERE report_type=? ORDER BY id DESC",
                    (report_type,),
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
                (key, value, datetime.now().isoformat()),
            )

    def get_note(self, key: str) -> str | None:
        """Get a persistent note by key."""
        with self._connect() as conn:
            row = conn.execute("SELECT value FROM notes WHERE key=?", (key,)).fetchone()
        return row[0] if row else None

    def clear_messages(self):
        """Clear all conversation messages."""
        with self._connect() as conn:
            conn.execute("DELETE FROM messages")

    def log_action(
        self,
        action: str,
        detail: str = "",
        status: str = "ok",
        approved: bool = False,
        parameters: str = "{}",
    ):
        """Log an agent action (tool call, command execution, report)."""
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO actions (action, detail, status, timestamp, approved, parameters) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    action,
                    detail,
                    status,
                    datetime.now().isoformat(),
                    1 if approved else 0,
                    parameters,
                ),
            )

    def get_actions(self, limit: int = 50) -> list[dict]:
        """Retrieve the most recent logged actions."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT action, detail, status, timestamp, approved, parameters "
                "FROM actions ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [
            {
                "action": r[0],
                "detail": r[1],
                "status": r[2],
                "timestamp": r[3],
                "approved": bool(r[4]),
                "parameters": r[5],
            }
            for r in rows
        ]

    def save_summary(self, content: str, message_count: int):
        """Store an auto-generated conversation summary."""
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO summaries (content, message_count, timestamp) VALUES (?, ?, ?)",
                (content, message_count, datetime.now().isoformat()),
            )

    def get_latest_summary(self) -> dict | None:
        """Return the most recent conversation summary, if any."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT content, message_count, timestamp FROM summaries ORDER BY id DESC LIMIT 1"
            ).fetchone()
        return {"content": row[0], "message_count": row[1], "timestamp": row[2]} if row else None

    def stats(self) -> dict:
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
            "db_path": self.db_path,
        }
