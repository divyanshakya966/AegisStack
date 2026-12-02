#!/usr/bin/env python3
"""
AegisStack command-line entry point.

This module is the target of the `aegis` console script installed by the
package. It can also be run directly with `python -m aegisstack.cli`.
"""

import argparse
import contextlib
import json
import logging
import sys

from aegisstack.agent.brain import AgentBrain
from aegisstack.agent.config import VERSION, configure_logging, get_config
from aegisstack.ui.cli import CLI

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_FINDINGS = 2
EXIT_NOT_HANDLED = -1
EXIT_INTERRUPTED = 130

#: Severities that `--fail-on` accepts.
FAIL_ON_CHOICES = ("critical", "high", "medium", "low", "info")


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser for the `aegis` command."""
    parser = argparse.ArgumentParser(
        prog="aegis",
        description="AegisStack - Local security and engineering toolkit",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  aegis                                # Start interactive CLI
  aegis --model codellama              # Use a specific model
  aegis --analyze-log /var/log/auth.log
  aegis --review-code myfile.py
  aegis --cve CVE-2021-44228 --live
  aegis --pcap capture.txt
  aegis --deps .
  aegis --sast src/
  aegis --refactor myfile.py
  aegis --export report.md
  aegis --index .
  aegis --monitor /var/log/auth.log --interval 10
  aegis --serve                        # Local web dashboard

CI usage:
  aegis --sast src --json --fail-on high
  aegis --sast src --sarif --output results.sarif
  aegis --deps . --json --output deps.json
  aegis --review-code app.py --json --fail-on critical

Exit codes:
  0   success, no finding reached the --fail-on threshold
  1   the requested action failed
  2   a finding reached the --fail-on threshold
  130 interrupted by the user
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

    output = parser.add_argument_group("machine-readable output")
    output.add_argument(
        "--json",
        action="store_true",
        help="Emit the findings as JSON instead of a text report",
    )
    output.add_argument(
        "--sarif",
        action="store_true",
        help="Emit the findings as SARIF 2.1.0 (for GitHub code scanning)",
    )
    output.add_argument(
        "--output",
        metavar="FILE",
        help="Write the machine-readable output to a file instead of stdout",
    )
    output.add_argument(
        "--fail-on",
        metavar="SEVERITY",
        choices=FAIL_ON_CHOICES,
        help=("Exit with code 2 when a finding reaches this severity. " "Use with --json or --sarif in a CI gate."),
    )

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
    return parser


def parse_args(argv=None):
    """Parse the command-line arguments."""
    return build_parser().parse_args(argv)


def run_one_shot(args, brain) -> int:
    """Run the requested one-shot action and return an exit code."""
    if args.analyze_log:
        print(brain.run_tool("log_analyzer", file_path=args.analyze_log))
        return EXIT_OK

    if args.review_code:
        with open(args.review_code, errors="replace") as f:
            code = f.read()
        findings = brain.tools.tools["code_reviewer"].scan(code, args.review_code)
        if args.json or args.sarif:
            return _emit_findings(args, "code-reviewer", findings, args.review_code)
        print(brain.run_tool("code_reviewer", code=code, filename=args.review_code))
        return EXIT_OK

    if args.refactor:
        with open(args.refactor, errors="replace") as f:
            code = f.read()
        print(brain.run_tool("refactor_advisor", code=code, filename=args.refactor))
        return EXIT_OK

    if args.cve:
        print(brain.run_tool("vulnerability_explainer", cve_or_name=args.cve, live=args.live))
        return EXIT_OK

    if args.pcap:
        print(brain.run_tool("pcap_parser", file_path=args.pcap))
        return EXIT_OK

    if args.deps:
        scanner = brain.tools.tools["dependency_scanner"]
        result = scanner.scan_findings(args.deps)
        if args.json or args.sarif:
            return _emit_findings(args, "dependency-scanner", result["findings"], result["root"])
        print(scanner.scan(args.deps))
        return EXIT_OK

    if args.sast:
        scanner = brain.tools.tools["sast_scanner"]
        result = scanner.scan_findings(args.sast)
        if args.json or args.sarif:
            return _emit_findings(args, "sast-scanner", result["findings"], result["target"])
        print(scanner.scan(args.sast))
        return EXIT_OK

    if args.export:
        formats = [f.strip() for f in args.formats.split(",") if f.strip()]

        if args.export in ("latest", ""):
            if not brain.memory:
                print("❌ Memory is disabled — cannot export the latest report.")
                return EXIT_ERROR
            reports = brain.memory.get_reports()
            if not reports:
                print("❌ No reports stored yet.")
                return EXIT_ERROR
            latest = reports[0]
            content = latest["content"]
            title = latest.get("title") or latest.get("type", "Security Report")
            report_type = latest.get("type", "report")
        else:
            with open(args.export, errors="replace") as f:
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
        return EXIT_OK

    if args.index:
        print(brain.run_tool("knowledge_index", directory=args.index))
        return EXIT_OK

    if args.monitor:
        monitor = brain.tools.tools["log_monitor"]
        monitor.watch([args.monitor], interval=args.interval)
        return EXIT_OK

    return EXIT_NOT_HANDLED


def _emit_findings(args, tool: str, findings, target: str) -> int:
    """Emit findings as JSON or SARIF and apply the severity gate.

    The exit code is non-zero when a finding reaches the threshold set with
    `--fail-on`, which is what turns the tool into a CI gate.
    """
    from aegisstack.agent.findings import build_json, build_sarif, meets_threshold

    if args.sarif:
        payload = build_sarif(tool, findings, target)
        document = json.dumps(payload, indent=2, default=str)
    else:
        payload = build_json(tool, findings, target)
        document = json.dumps(payload, indent=2, default=str)

    output = getattr(args, "output", None)
    if output:
        with open(output, "w", encoding="utf-8") as handle:
            handle.write(document)
            handle.write("\n")
        print(f"Wrote {len(findings)} finding(s) to {output}", file=sys.stderr)
    else:
        print(document)

    if meets_threshold(findings, args.fail_on):
        return EXIT_FINDINGS
    return EXIT_OK


def print_available_models(config):
    """Print the models available on the configured Ollama server."""
    from aegisstack.agent.config import MODEL_ROLES, discover_models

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
            with contextlib.suppress(AttributeError, ValueError, OSError):
                reconfigure(errors="replace")


def main(argv=None) -> int:
    """Run the command-line interface and return a process exit code."""
    _use_console_safe_encoding()
    args = parse_args(argv)
    config = get_config()
    if args.model:
        config.model = args.model
    if args.host:
        config.host = args.host
    if args.port:
        config.port = args.port

    if args.list_models:
        print_available_models(config)
        return EXIT_OK

    if args.show_config:
        import json

        print(json.dumps(config.redacted(), indent=2, default=str))
        return EXIT_OK

    configure_logging(config)
    logging.getLogger("aegis").info(
        "starting aegisstack %s", VERSION, extra={"event": "startup", "model": config.model}
    )

    try:
        brain = AgentBrain(model=config.model, use_memory=not args.no_memory, verbose=args.verbose)

        if args.serve:
            try:
                from aegisstack.web.app import serve

                serve(brain=brain, host=config.host, port=config.port, config=config)
            except RuntimeError as e:
                print(str(e))
                return EXIT_ERROR
            return EXIT_OK

        one_shot = run_one_shot(args, brain)
        if one_shot != EXIT_NOT_HANDLED:
            return one_shot

        CLI(brain).run()
        return EXIT_OK

    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        return EXIT_INTERRUPTED
    except BrokenPipeError:
        with contextlib.suppress(Exception):
            sys.stdout.close()
        return EXIT_OK
    except Exception as error:
        logging.getLogger("aegis").exception("unhandled failure", extra={"event": "fatal"})
        print(f"aegis: {error}", file=sys.stderr)
        print("aegis: set AEGIS_LOG_LEVEL=DEBUG for the full traceback.", file=sys.stderr)
        return EXIT_ERROR


if __name__ == "__main__":
    sys.exit(main())
