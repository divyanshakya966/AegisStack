"""
System Tools - Safe file reading and whitelisted command execution.
"""

import os
import re
import shlex
import subprocess

from aegisstack.agent.approval import ACTION_COMMAND, ACTION_FILE

# Security whitelist - only these commands can be run
ALLOWED_COMMANDS = {
    "ls",
    "pwd",
    "whoami",
    "id",
    "uname",
    "uptime",
    "df",
    "du",
    "free",
    "top",
    "ps",
    "netstat",
    "ss",
    "ifconfig",
    "ip",
    "ping",
    "date",
    "hostname",
    "env",
    "echo",
    "cat",
    "head",
    "tail",
    "wc",
    "find",
    "grep",
    "which",
    "whereis",
    "file",
    "stat",
}

# Commands that may be slow, read sensitive data or have side effects.
# These require an explicit confirmation before they are executed.
SENSITIVE_COMMANDS = {"find", "grep", "env", "cat", "head", "tail", "du", "ping", "top", "stat"}

# Paths that expose credentials or other sensitive material.
SENSITIVE_PATH_PATTERN = re.compile(
    r"(/etc/(shadow|gshadow|sudoers)|/etc/passwd|\.ssh/|id_rsa|id_ed25519|"
    r"\.aws/credentials|\.kube/config|\.netrc|\.env\b|credentials|secret)",
    re.IGNORECASE,
)

# Flags that turn a read-only command into a destructive one.
DESTRUCTIVE_FLAGS = re.compile(r"(^|\s)(-{1,2}(delete|exec|execdir|remove|wipe|shred))\b", re.IGNORECASE)

MAX_FILE_SIZE_MB = 10


class SystemTools:
    """File reading and whitelisted command execution.

    Sensitive actions are gated by an approval token issued by the
    `ApprovalAuthority`. A boolean "confirmed" flag is deliberately not
    accepted: a flag can be set by whoever calls the tool, including the
    model, whereas a token can only be minted after a human agreed.
    """

    def __init__(self, authority=None):
        from aegisstack.agent.approval import ApprovalAuthority

        self.authority = authority or ApprovalAuthority()

    def read_file(self, file_path: str, approval: str = "") -> str:
        """Safely read a file and return its contents.

        Reading a path that looks sensitive requires a valid approval token.
        """
        path = os.path.abspath(os.path.expanduser(file_path))

        if not os.path.exists(path):
            return f"❌ File not found: {path}"

        if not os.path.isfile(path):
            return f"❌ Path is not a file: {path}"

        if self.is_sensitive_path(path) and not self.authority.verify(approval, ACTION_FILE, path):
            return (
                f"⚠ CONFIRMATION REQUIRED\n"
                f"File: {path}\n\n"
                f"This path looks sensitive. Run the read from the interactive CLI "
                f"to approve it explicitly."
            )

        size_mb = os.path.getsize(path) / (1024 * 1024)
        if size_mb > MAX_FILE_SIZE_MB:
            return f"❌ File too large ({size_mb:.1f} MB). Max allowed: {MAX_FILE_SIZE_MB} MB."

        try:
            with open(path, errors="replace") as f:
                content = f.read()
            lines = content.splitlines()
            preview = "\n".join(lines[:200])
            suffix = f"\n\n[... {len(lines) - 200} more lines not shown ...]" if len(lines) > 200 else ""
            warning = ""
            if self.is_sensitive_path(path):
                warning = "⚠ Warning: this path looks sensitive — handle the contents with care.\n\n"
            return f"File: {path}\n\n{warning}{preview}{suffix}"
        except Exception as e:
            return f"❌ Error reading file: {e}"

    @staticmethod
    def is_sensitive_path(path: str) -> bool:
        """Return True when a path is likely to hold credentials."""
        return bool(SENSITIVE_PATH_PATTERN.search(path))

    def requires_confirmation(self, command: str) -> bool:
        """Return True when a whitelisted command still needs user confirmation."""
        if not command or not command.strip():
            return False

        parts = command.strip().split()
        base_cmd = parts[0]

        if base_cmd not in ALLOWED_COMMANDS:
            return False

        if DESTRUCTIVE_FLAGS.search(command):
            return True

        if base_cmd in SENSITIVE_COMMANDS:
            return True

        if SENSITIVE_PATH_PATTERN.search(command):
            return True

        return False

    def run_command(self, command: str, approval: str = "") -> str:
        """Run a whitelisted system command safely.

        A sensitive command requires an approval token that matches the
        command exactly. The token is minted by the approval authority after
        the operator has explicitly approved the action.
        """
        if not command or not command.strip():
            return "❌ No command provided."

        base_cmd = command.strip().split()[0]

        if base_cmd not in ALLOWED_COMMANDS:
            return (
                f"❌ Command '{base_cmd}' is not in the whitelist.\n"
                f"Allowed commands: {', '.join(sorted(ALLOWED_COMMANDS))}"
            )

        dangerous = ["|", ";", "&", ">", "<", "`", "$", "(", ")", "{", "}", "\\"]
        for char in dangerous:
            if char in command:
                return f"❌ Command contains disallowed character: '{char}'"

        if self.requires_confirmation(command) and not self.authority.verify(approval, ACTION_COMMAND, command):
            return (
                f"⚠ CONFIRMATION REQUIRED\n"
                f"Command: {command}\n\n"
                f"This command may be slow or expose sensitive data.\n"
                f"Run it from the interactive CLI to approve it explicitly."
            )

        try:
            result = subprocess.run(shlex.split(command), capture_output=True, text=True, timeout=15)
            output = result.stdout.strip()
            error = result.stderr.strip()
            if error:
                return f"⚠ Command completed with warnings:\n{error}\n\nOutput:\n{output}"
            return f"✅ $ {command}\n\n{output}" if output else f"✅ $ {command}\n(no output)"
        except subprocess.TimeoutExpired:
            return "❌ Command timed out (15s limit)."
        except Exception as e:
            return f"❌ Failed to run command: {e}"

    def list_allowed_commands(self) -> str:
        return f"Whitelisted commands ({len(ALLOWED_COMMANDS)}):\n" + ", ".join(sorted(ALLOWED_COMMANDS))
