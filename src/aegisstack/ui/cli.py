"""
AegisStack interactive command-line interface.
"""

import os
import sys

try:
    import readline  # noqa: F401
except ImportError:  # pragma: no cover
    readline = None  # type: ignore[assignment]


try:
    from rich.console import Console
    from rich.panel import Panel

    HAS_RICH = True
except ImportError:
    HAS_RICH = False


BANNER = r"""
  A E G I S S T A C K

  Local-first security & engineering
  Private by design | Auditable by default
"""

BUILTIN_COMMANDS = (
    "help",
    "tools",
    "models",
    "model",
    "clear",
    "reset",
    "memory",
    "reports",
    "analyze",
    "nmap",
    "pcap",
    "vuln",
    "cve",
    "passcheck",
    "monitor",
    "review",
    "refactor",
    "generate",
    "tests",
    "scaffold",
    "deps",
    "sast",
    "index",
    "ask",
    "remember",
    "recall",
    "export",
    "read",
    "run",
    "serve",
    "exit",
    "quit",
)


HELP_TEXT = """
╔══════════════════════════════════════════════════════╗
║                 AEGISSTACK — COMMANDS                ║
╠══════════════════════════════════════════════════════╣
║ General                                              ║
║   help         Show this help                        ║
║   tools        List all available tools              ║
║   models       Show model routing and local models   ║
║   model <name> Set the default model                 ║
║   clear        Clear the screen                      ║
║   reset        Reset conversation context            ║
║   memory       Show memory statistics                ║
║   reports      List stored reports                   ║
║   exit / quit  Exit the agent                        ║
╠══════════════════════════════════════════════════════╣
║ Security Commands                                    ║
║   analyze <file>      Analyze a log file             ║
║   nmap <file|paste>   Parse nmap scan output         ║
║   pcap <file|paste>   Analyze a tshark text export   ║
║   vuln <name/cve>     Explain a vulnerability        ║
║   cve <CVE-ID> [--live]  Explain a CVE (live lookup) ║
║   passcheck <pass>    Check password strength        ║
║   monitor <file>      Watch a log file for threats   ║
╠══════════════════════════════════════════════════════╣
║ Development Commands                                 ║
║   review <file>       Review code for issues         ║
║   refactor <file>     Suggest refactoring steps      ║
║   generate <lang>     Generate code template         ║
║   tests <file>        Generate unit tests            ║
║   scaffold <name>     Create project structure       ║
║   deps [dir]          Audit dependencies             ║
║   sast <dir>          Run Bandit/Semgrep analysis    ║
╠══════════════════════════════════════════════════════╣
║ Knowledge & Reports                                  ║
║   index [dir]         Index a project for search     ║
║   ask <question>      Ask the indexed project        ║
║   remember <text>     Store a note in vector memory  ║
║   recall <query>      Search vector memory           ║
║   export <file>       Export a report md/html/pdf    ║
╠══════════════════════════════════════════════════════╣
║ System Commands                                      ║
║   read <file>         Read a file                    ║
║   run <command>       Run whitelisted command        ║
║   serve               Start the web dashboard        ║
╚══════════════════════════════════════════════════════╝

Or just chat naturally — the AI will route your request!
"""


class CLI:
    def __init__(self, brain):
        self.brain = brain
        self.console = Console() if HAS_RICH else None
        self.running = False

        if getattr(self.brain, "confirm_callback", None) is None:
            self.brain.confirm_callback = self._confirm_action

    def _print(self, text: str, style: str = ""):
        if HAS_RICH and self.console and style:
            self.console.print(text, style=style)
        else:
            print(text)

    def _print_banner(self):
        if HAS_RICH:
            self.console.print(BANNER, style="bold cyan")
            self.console.print(
                Panel(
                    f"Model: [bold]{self.brain.model}[/bold] | Memory: {'✅ ON' if self.brain.memory else '❌ OFF'}",
                    style="dim",
                )
            )
        else:
            print(BANNER)
            print(f"  Model: {self.brain.model} | Memory: {'ON' if self.brain.memory else 'OFF'}\n")

    def _confirm_action(self, command: str) -> bool:
        """Ask the user to approve a sensitive action."""
        self._print(f"\n⚠️  Sensitive command requires approval:\n   {command}", "bold yellow")
        try:
            answer = input("Proceed? [y/N] ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            return False
        return answer in ("y", "yes")

    @staticmethod
    def _clear_screen() -> None:
        """Clear the terminal without spawning a shell."""
        if not sys.stdout.isatty():
            return
        try:
            sys.stdout.write("\033[2J\033[H")
            sys.stdout.flush()
        except (OSError, ValueError):
            pass

    def _enable_line_editing(self):
        """Enable readline editing and command completion when available."""
        if readline is None:
            return
        readline.set_completer(self._complete_command)
        readline.parse_and_bind("tab: complete")

    @staticmethod
    def _complete_command(text: str, state: int):
        """Return the built-in command that matches the prefix and completion state."""
        matches = [name for name in BUILTIN_COMMANDS if name.startswith(text)]
        if state < len(matches):
            return matches[state]
        return None

    def _show_models(self):
        """Display the model routing and the models installed locally."""
        from aegisstack.agent.config import MODEL_ROLES, discover_models

        self._print("\nModel routing:", "bold cyan")
        models = getattr(self.brain, "models", {}) or {}
        for role in MODEL_ROLES:
            selected = models.get(role) or getattr(self.brain, "model", "?")
            marker = " *" if role == "default" else "  "
            self._print(f"{marker} {role:10} {selected}")

        config_file = getattr(getattr(self.brain, "config", None), "config_file", None)
        if config_file:
            self._print(f"\nConfig file: {config_file}", "dim")
        else:
            self._print("\nConfig file: none (using defaults and environment)", "dim")

        available = discover_models(getattr(self.brain, "ollama_host", None))
        if not available:
            self._print("\nNo models found. Is Ollama running?", "yellow")
            return

        self._print("\nInstalled models:", "bold cyan")
        for entry in available:
            capabilities = ", ".join(entry["capabilities"]) or "completion"
            self._print(
                f"   {entry['name']:38} {entry['parameters']:>7}  "
                f"{entry['size_gb']:>5} GB  ctx={entry['context_length']:<7} {capabilities}"
            )
        self._print("\nSwitch the default model with: model <name>", "dim")

    def _set_model(self, name: str):
        """Change the default model for the current session."""
        if not name:
            self._print("Usage: model <name>", "yellow")
            return
        self.brain.model = name
        self.brain.models["default"] = name
        self._print(f"Default model set to {name}", "green")

    def _read_file(self, path: str) -> str:
        """Read a file for analysis."""
        with open(path, errors="replace") as f:
            return f.read()

    @staticmethod
    def _read_password(argument: str):
        """Read a password without putting it in the process list.

        A password typed as an argument is visible to every other process on
        the machine through `ps` and is kept in the shell history. The
        argument form is deprecated and will be removed in a future version.
        Use the interactive form instead.
        """
        if argument:
            import warnings
            warnings.warn(
                "Passing password as argument is deprecated and insecure. "
                "Use interactive input instead.",
                DeprecationWarning,
                stacklevel=2,
            )
            return argument

        try:
            import getpass

            return getpass.getpass("Password: ")
        except (EOFError, KeyboardInterrupt):
            print()
            return None

    def _handle_builtin(self, user_input: str) -> bool:
        """Handle built-in commands. Returns True if handled."""
        parts = user_input.strip().split(None, 1)
        cmd = parts[0].lower()
        arg = parts[1] if len(parts) > 1 else ""

        if cmd in ("exit", "quit", "q"):
            self._print("\nGoodbye!", "bold green")
            self.running = False
            return True

        if cmd == "help":
            print(HELP_TEXT)
            return True

        if cmd == "tools":
            print(self.brain.tools.list_tools())
            return True

        if cmd == "models":
            self._show_models()
            return True

        if cmd == "model":
            self._set_model(arg)
            return True

        if cmd == "clear":
            self._clear_screen()
            self._print_banner()
            return True

        if cmd == "reset":
            self.brain.reset_conversation()
            self._print("✅ Conversation context cleared.", "green")
            return True

        if cmd == "memory":
            if self.brain.memory:
                stats = self.brain.memory.stats()
                print(
                    f"Memory Stats:\n"
                    f"  Messages: {stats['messages']}\n"
                    f"  Reports: {stats['reports']}\n"
                    f"  Notes: {stats['notes']}\n"
                    f"  Actions: {stats['actions']}\n"
                    f"  Summaries: {stats['summaries']}\n"
                    f"  DB: {stats['db_path']}"
                )
            else:
                self._print("⚠ Memory is disabled.", "yellow")
            return True

        if cmd == "reports":
            self._show_reports()
            return True

        if cmd == "analyze" and arg:
            print(self.brain.run_tool("log_analyzer", file_path=arg))
            return True

        if cmd == "vuln" and arg:
            print(self.brain.run_tool("vulnerability_explainer", cve_or_name=arg))
            return True

        if cmd == "cve" and arg:
            pieces = arg.split()
            cve = pieces[0]
            live = any(flag in ("--live", "-l") for flag in pieces[1:])
            print(self.brain.run_tool("vulnerability_explainer", cve_or_name=cve, live=live))
            return True

        if cmd == "passcheck":
            password = self._read_password(arg)
            if password is None:
                return True
            print(self.brain.run_tool("password_checker", password=password))
            return True

        if cmd == "review" and arg:
            try:
                code = self._read_file(arg)
                print(self.brain.run_tool("code_reviewer", code=code, filename=arg))
            except FileNotFoundError:
                self._print(f"❌ File not found: {arg}", "red")
            return True

        if cmd == "refactor" and arg:
            try:
                code = self._read_file(arg)
                print(self.brain.run_tool("refactor_advisor", code=code, filename=arg))
            except FileNotFoundError:
                self._print(f"❌ File not found: {arg}", "red")
            return True

        if cmd == "read" and arg:
            print(self.brain.run_tool("file_reader", file_path=arg))
            return True

        if cmd == "run" and arg:
            print(self.brain.run_tool("command_runner", command=arg))
            return True

        if cmd == "scaffold":
            parts2 = arg.split() if arg else []
            name = parts2[0] if parts2 else ""
            ptype = parts2[1] if len(parts2) > 1 else "python-cli"
            if name:
                print(self.brain.run_tool("project_scaffold", name=name, project_type=ptype))
            else:
                self._print("Usage: scaffold <project-name> [type]", "yellow")
                print(self.brain.tools.tools["project_scaffold"].list_types())
            return True

        if cmd == "generate":
            parts2 = arg.split(None, 1) if arg else []
            lang = parts2[0] if parts2 else "python"
            desc = parts2[1] if len(parts2) > 1 else ""
            print(self.brain.run_tool("code_generator", language=lang, description=desc))
            return True

        if cmd == "tests" and arg:
            try:
                code = self._read_file(arg)
                print(self.brain.run_tool("test_generator", code=code, filename=arg))
            except FileNotFoundError:
                self._print(f"❌ File not found: {arg}", "red")
            return True

        if cmd == "nmap":
            if arg and os.path.exists(arg):
                print(self.brain.run_tool("nmap_parser", file_path=arg))
            elif arg:
                print(self.brain.run_tool("nmap_parser", raw_output=arg))
            else:
                self._print("Usage: nmap <file_or_paste_output>", "yellow")
            return True

        if cmd == "pcap":
            if arg and os.path.exists(arg):
                print(self.brain.run_tool("pcap_parser", file_path=arg))
            elif arg:
                print(self.brain.run_tool("pcap_parser", raw_output=arg))
            else:
                self._print("Usage: pcap <file_or_paste_export>", "yellow")
            return True

        if cmd == "deps":
            target = arg or "."
            print(self.brain.run_tool("dependency_scanner", path=target))
            return True

        if cmd == "sast":
            pieces = arg.split() if arg else []
            target = pieces[0] if pieces else "."
            engine = pieces[1] if len(pieces) > 1 else "auto"
            print(self.brain.run_tool("sast_scanner", path=target, engine=engine))
            return True

        if cmd == "index":
            target = arg or "."
            print(self.brain.run_tool("knowledge_index", directory=target))
            return True

        if cmd == "ask" and arg:
            print(self.brain.tools.tools["knowledge_base"].ask(arg))
            return True

        if cmd == "remember" and arg:
            doc_id = self.brain.tools.tools["vector_memory"].add(arg, {"source": "note"})
            self.brain.tools.tools["vector_memory"].save()
            self._print(f"✅ Stored in vector memory (id {doc_id}).", "green")
            return True

        if cmd == "recall" and arg:
            print(self.brain.run_tool("vector_search", query=arg, k=5))
            return True

        if cmd == "export":
            self._export_report(arg)
            return True

        if cmd == "monitor" and arg:
            self._monitor(arg)
            return True

        if cmd == "serve":
            self._serve()
            return True

        return False

    def _show_reports(self):
        """List the reports stored in the agent memory."""
        if not self.brain.memory:
            self._print("⚠ Memory is disabled.", "yellow")
            return
        reports = self.brain.memory.get_reports()
        if not reports:
            self._print("ℹ No reports stored yet.", "yellow")
            return
        print(f"Stored reports ({len(reports)}):")
        for report in reports[:20]:
            print(f"  • [{report['type']}] {report['title']} — {report['timestamp']}")

    def _export_report(self, arg: str):
        """Export a report to Markdown, HTML or PDF."""
        pieces = arg.split() if arg else []
        formats = ["md", "html", "pdf"]
        source = pieces[0] if pieces else "latest"

        if source in ("latest", ""):
            if not self.brain.memory:
                self._print("❌ Memory is disabled — cannot export the latest report.", "red")
                return
            reports = self.brain.memory.get_reports()
            if not reports:
                self._print("❌ No reports stored yet.", "red")
                return
            latest = reports[0]
            content = latest["content"]
            title = latest.get("title") or latest.get("type", "Security Report")
            report_type = latest.get("type", "report")
        elif os.path.isfile(source):
            content = self._read_file(source)
            title = os.path.splitext(os.path.basename(source))[0]
            report_type = "file"
        else:
            self._print(f"❌ File not found: {source}", "red")
            return

        result = self.brain.run_tool(
            "report_exporter",
            content=content,
            title=title,
            report_type=report_type,
            formats=formats,
        )
        print(result)

    def _monitor(self, arg: str):
        """Watch a log file for new threats."""
        pieces = arg.split()
        path = pieces[0]
        interval = int(pieces[1]) if len(pieces) > 1 else 5

        monitor = self.brain.tools.tools["log_monitor"]
        monitor.watch([path], interval=interval)

    def _serve(self):
        """Start the local web dashboard."""
        try:
            from aegisstack.web.app import serve

            self._print("Starting dashboard on http://127.0.0.1:8000 — press Ctrl+C to stop.", "bold cyan")
            serve(brain=self.brain)
        except RuntimeError as e:
            self._print(str(e), "red")
        except KeyboardInterrupt:
            self._print("\nDashboard stopped.", "bold green")

    def run(self):
        """Start the interactive CLI loop."""
        self._print_banner()
        print("  Type 'help' for commands or just chat naturally.\n")
        self._enable_line_editing()
        self.running = True

        while self.running:
            try:
                user_input = input("You: ").strip()
            except (KeyboardInterrupt, EOFError):
                self._print("\nGoodbye!", "bold green")
                break

            if not user_input:
                continue

            if self._handle_builtin(user_input):
                continue

            print()
            if HAS_RICH:
                with self.console.status("[bold cyan]Thinking...[/bold cyan]"):
                    response = self.brain.chat(user_input)
            else:
                print("Thinking...")
                response = self.brain.chat(user_input)

            print(f"\nAgent: {response}\n")
            print("-" * 60)
