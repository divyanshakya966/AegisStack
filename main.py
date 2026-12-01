#!/usr/bin/env python3
"""
AegisStack command-line entry point.
"""

import argparse
import logging
import sys

from agent.brain import AgentBrain
from agent.config import configure_logging, get_config
from ui.cli import CLI

VERSION = "1.1.0"


def parse_args():
    parser = argparse.ArgumentParser(
        description="AegisStack - Local security and engineering toolkit",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py                        # Start interactive CLI
  python main.py --model codellama      # Use a specific model
  python main.py --analyze-log /var/log/auth.log
  python main.py --review-code myfile.py
  python main.py --cve CVE-2021-44228 --live
  python main.py --pcap capture.txt
  python main.py --deps .
  python main.py --sast src/
  python main.py --refactor myfile.py
  python main.py --export report.md
  python main.py --index .
  python main.py --monitor /var/log/auth.log --interval 10
  python main.py --serve                # Local web dashboard
        """,
    )
    parser.add_argument("--model", default=None, help="Ollama model to use (default: llama3 or AEGIS_MODEL)")
    parser.add_argument("--analyze-log", metavar="FILE", help="Analyze a log file directly")
    parser.add_argument("--review-code", metavar="FILE", help="Review a code file directly")
    parser.add_argument("--refactor", metavar="FILE", help="Suggest refactoring steps for a file")
    parser.add_argument("--cve", metavar="CVE-ID", help="Explain a CVE or vulnerability")
    parser.add_argument("--live", action="store_true", help="Use the live CVE API for --cve")
    parser.add_argument("--pcap", metavar="FILE", help="Analyze a tshark/Wireshark text export")
    parser.add_argument("--deps", metavar="PATH", help="Audit dependencies in a project directory")
    parser.add_argument("--sast", metavar="PATH", help="Run static analysis on a path")
    parser.add_argument("--export", metavar="FILE", help="Export a report (or 'latest') to md/html/pdf")
    parser.add_argument("--formats", default="md,html,pdf", help="Export formats (default: md,html,pdf)")
    parser.add_argument("--index", metavar="DIR", help="Index a project into the knowledge base")
    parser.add_argument("--monitor", metavar="FILE", help="Watch a log file for new threats")
    parser.add_argument("--interval", type=int, default=5, help="Monitor poll interval in seconds")
    parser.add_argument("--serve", action="store_true", help="Start the local web dashboard")
    parser.add_argument("--host", default=None, help="Dashboard host (default: 127.0.0.1 or AEGIS_HOST)")
    parser.add_argument("--port", type=int, default=None, help="Dashboard port (default: 8000 or AEGIS_PORT)")
    parser.add_argument("--no-memory", action="store_true", help="Disable persistent memory")
    parser.add_argument("--verbose", action="store_true", help="Enable verbose output")
    parser.add_argument("--version", action="version", version=f"AegisStack {VERSION}")
    parser.add_argument(
        "--list-models",
        action="store_true",
        help="List the models installed on the Ollama server and exit",
    )
    parser.add_argument(
        "--show-config",
        action="store_true",
        help="Print the resolved configuration with secrets masked and exit",
    )
    return parser.parse_args()


def run_one_shot(args, brain):
    """Run the requested one-shot action. Returns True when an action was executed."""
    if args.analyze_log:
        print(brain.run_tool("log_analyzer", file_path=args.analyze_log))
        return True

    if args.review_code:
        with open(args.review_code, "r", errors="replace") as f:
            code = f.read()
        print(brain.run_tool("code_reviewer", code=code, filename=args.review_code))
        return True

    if args.refactor:
        with open(args.refactor, "r", errors="replace") as f:
            code = f.read()
        print(brain.run_tool("refactor_advisor", code=code, filename=args.refactor))
        return True

    if args.cve:
        print(brain.run_tool("vulnerability_explainer", cve_or_name=args.cve, live=args.live))
        return True

    if args.pcap:
        print(brain.run_tool("pcap_parser", file_path=args.pcap))
        return True

    if args.deps:
        print(brain.run_tool("dependency_scanner", path=args.deps))
        return True

    if args.sast:
        print(brain.run_tool("sast_scanner", path=args.sast))
        return True

    if args.export:
        formats = [f.strip() for f in args.formats.split(",") if f.strip()]

        if args.export in ("latest", ""):
            if not brain.memory:
                print("❌ Memory is disabled — cannot export the latest report.")
                return True
            reports = brain.memory.get_reports()
            if not reports:
                print("❌ No reports stored yet.")
                return True
            latest = reports[0]
            content = latest["content"]
            title = latest.get("title") or latest.get("type", "Security Report")
            report_type = latest.get("type", "report")
        else:
            with open(args.export, "r", errors="replace") as f:
                content = f.read()
            title = args.export
            report_type = "file"

        print(
            brain.run_tool(
                "report_exporter",
                content=content,
                title=title,
                report_type=report_type,
                formats=formats,
            )
        )
        return True

    if args.index:
        print(brain.run_tool("knowledge_index", directory=args.index))
        return True

    if args.monitor:
        monitor = brain.tools.tools["log_monitor"]
        monitor.watch([args.monitor], interval=args.interval)
        return True

    return False


def print_available_models(config):
    """Print the models available on the configured Ollama server."""
    from agent.config import MODEL_ROLES, discover_models

    print(f"Ollama host: {config.ollama_host}\n")
    available = discover_models(config.ollama_host)
    if not available:
        print("No models found. Start Ollama and pull a model with: ollama pull <name>")
        return

    print(f"{'MODEL':38} {'PARAMS':>7} {'SIZE':>8}  {'CONTEXT':<9} CAPABILITIES")
    for entry in available:
        capabilities = ",".join(entry["capabilities"]) or "completion"
        print(
            f"{entry['name']:38} {entry['parameters']:>7} {entry['size_gb']:>6} GB  "
            f"{entry['context_length']:<9} {capabilities}"
        )

    print("\nConfigured routing:")
    for role in MODEL_ROLES:
        marker = "*" if role == "default" else " "
        print(f" {marker} {role:10} {config.model_for(role)}")
    print("\n* default role. Edit config.local.json or set AEGIS_MODEL_ROLE to change.")


def _use_console_safe_encoding():
    """Avoid UnicodeEncodeError when the console cannot represent a symbol."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            try:
                reconfigure(errors="replace")
            except (AttributeError, ValueError, OSError):
                pass


def main():
    _use_console_safe_encoding()
    args = parse_args()
    config = get_config()
    if args.model:
        config.model = args.model
    if args.host:
        config.host = args.host
    if args.port:
        config.port = args.port

    if args.list_models:
        print_available_models(config)
        sys.exit(0)

    if args.show_config:
        import json

        print(json.dumps(config.redacted(), indent=2, default=str))
        sys.exit(0)

    configure_logging(config)
    logging.getLogger("aegis").info(
        "starting aegisstack %s", VERSION, extra={"event": "startup", "model": config.model}
    )

    brain = AgentBrain(model=config.model, use_memory=not args.no_memory, verbose=args.verbose)

    if args.serve:
        try:
            from web.app import serve

            serve(brain=brain, host=config.host, port=config.port, config=config)
        except RuntimeError as e:
            print(str(e))
            sys.exit(1)
        return

    if run_one_shot(args, brain):
        sys.exit(0)

    cli = CLI(brain)
    cli.run()


if __name__ == "__main__":
    main()
