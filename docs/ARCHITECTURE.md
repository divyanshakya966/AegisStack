# Architecture

## Table of Contents

- [Purpose and Scope](#purpose-and-scope)
- [Architectural Goals](#architectural-goals)
- [Non-Goals](#non-goals)
- [Component Map](#component-map)
- [System Context](#system-context)
- [Request Flows](#request-flows)
- [Data Model](#data-model)
- [Trust Boundaries](#trust-boundaries)
- [Design Decisions](#design-decisions)
- [Extension Points](#extension-points)
- [Known Limitations](#known-limitations)

---

## Purpose and Scope

AegisStack is a local-first security and engineering toolkit. It routes
natural-language requests from a terminal or an HTTP client to a fixed
catalogue of security and development tools, and it records every action it
takes so the work can be audited after the fact.

The system is deliberately single-host. It is designed to run on an analyst
workstation, inside a lab, or as a sidecar next to an Ollama inference server.
It is not a distributed platform and it does not attempt to be one.

## Architectural Goals

| Goal | How it is met |
|------|---------------|
| Local-first operation | The LLM runs through Ollama on the same host or a trusted LAN address. No cloud model provider is contacted. |
| No arbitrary code execution | The LLM can only request one of a fixed set of tools. Tool arguments are data, never code. |
| Auditable actions | Every tool invocation is written to the `actions` table with its parameters and result. |
| Graceful degradation | Optional engines (Bandit, Semgrep, pip-audit, FAISS, ChromaDB) fall back to built-in implementations. |
| Auditable supply chain | Dependency audits, static analysis and report generation are first-class features of the agent itself. |
| Small dependency surface | The core agent requires only `requests` and `rich`. Everything else is optional. |

## Non-Goals

- Multi-tenancy, user management or role-based access control.
- Horizontal scaling or a shared job queue.
- A hosted or cloud-managed service.
- Replacing a SIEM, SOAR platform or vulnerability scanner with certification.
- Autonomous action without a human in the loop for anything destructive.

## Component Map

| Path | Responsibility | Public entry points |
|------|----------------|---------------------|
| `src/aegisstack/cli.py` | Entry point, argument parsing, one-shot modes, dashboard launcher, JSON and SARIF emission | `main()`, `parse_args()`, `run_one_shot()` |
| `src/aegisstack/__init__.py` | Version constant and the package, repository and checkout-detection paths | `__version__`, `PACKAGE_ROOT`, `REPO_ROOT`, `IS_SOURCE_CHECKOUT` |
| `src/aegisstack/agent/approval.py` | Mints and verifies single-purpose, action-bound approval tokens | `ApprovalAuthority.token()`, `.verify()` |
| `src/aegisstack/agent/findings.py` | Normalises findings into JSON and SARIF 2.1.0 documents | `build_json()`, `build_sarif()` |
| `src/aegisstack/agent/config.py` | Configuration from defaults, a local file and the environment, plus structured logging and model discovery | `load_config()`, `get_config()`, `configure_logging()`, `discover_models()` |
| `src/aegisstack/agent/brain.py` | LLM orchestration, tool-call parsing, context management, summarisation | `AgentBrain.chat()`, `AgentBrain.run_tool()` |
| `src/aegisstack/agent/tools.py` | Tool registry and dispatch table | `ToolController.run()`, `ToolController._dispatch` |
| `src/aegisstack/agent/memory.py` | SQLite persistence for messages, reports, notes, actions and summaries | `MemoryManager` |
| `src/aegisstack/agent/vector_memory.py` | Semantic memory with FAISS, ChromaDB or a built-in store | `VectorMemory.add()`, `VectorMemory.search()` |
| `src/aegisstack/agent/knowledge_base.py` | Project indexing and search over an indexed codebase | `ProjectKnowledgeBase.index_project()`, `.search()` |
| `src/aegisstack/agent/system_tools.py` | File reading, whitelisted command execution, approval gates | `SystemTools.read_file()`, `.run_command()`, `.requires_confirmation()`, `.is_sensitive_path()` |
| `src/aegisstack/agent/reporter.py` | Markdown, HTML and dependency-free PDF export | `ReportExporter.export()` |
| `src/aegisstack/agent/monitor.py` | Scheduled log watching and delta detection | `LogMonitor.watch()`, `.check_once()` |
| `src/aegisstack/agent/alerts.py` | Console, file and webhook notification channels | `AlertManager.notify()` |
| `src/aegisstack/security/log_analyzer.py` | Threat detection in auth, syslog and web logs | `LogAnalyzer.analyze()` |
| `src/aegisstack/security/nmap_parser.py` | Nmap output parsing and port risk scoring | `NmapParser.parse()` |
| `src/aegisstack/security/pcap_parser.py` | tshark/Wireshark text export analysis | `PcapParser.analyze()` |
| `src/aegisstack/security/vulnerability.py` | Offline vulnerability knowledge base plus optional NVD/CIRCL lookup | `VulnerabilityExplainer.explain()` |
| `src/aegisstack/security/password_checker.py` | Password strength and entropy scoring | `PasswordChecker.check()` |
| `src/aegisstack/dev/code_review.py` | Multi-language static security review | `CodeReviewer.review()` |
| `src/aegisstack/dev/code_generator.py` | Project and file templates | `CodeGenerator.generate()` |
| `src/aegisstack/dev/test_generator.py` | Unit-test scaffolding | `TestGenerator.generate()` |
| `src/aegisstack/dev/project_scaffold.py` | Project structure creation | `ProjectScaffold.create()` |
| `src/aegisstack/dev/dependency_scanner.py` | `pip-audit`, `npm audit` and a bundled advisory database | `DependencyScanner.scan()` |
| `src/aegisstack/dev/sast_scanner.py` | Bandit, Semgrep and a built-in pattern scanner | `SastScanner.scan()` |
| `src/aegisstack/dev/refactor.py` | Heuristic refactoring advisor with an optional LLM pass | `RefactorAdvisor.analyze()` |
| `src/aegisstack/ui/cli.py` | Interactive terminal interface and command router | `CLI.run()`, `CLI._handle_builtin()` |
| `src/aegisstack/web/app.py` | FastAPI dashboard with authentication, rate limiting and hardened responses | `create_app()`, `serve()`, `ensure_safe_bind()` |
| `main.py` | Compatibility shim for the legacy `python main.py` invocation | `main()` |

## System Context

```
                    +---------------------------+
                    |        Ollama (LLM)       |
                    |  local inference server   |
                    +-------------+-------------+
                                  |
                    HTTP (chat)  |  no prompts leave the host
                                  v
+---------+      +-------------+-------------+      +-------------------+
|  CLI    | ---> |         AgentBrain         | ---> |  ToolController   |
| (ui/)  |      |  routing, context, logging  |      |  fixed dispatch   |
+---------+      +------+-------------+--------+      +---------+---------+
                     |             |                           |
                     |             |                           +--> security/*
                     |             +--> agent/memory.py <---------+--> dev/*
                     |                    (SQLite)                +--> agent/system_tools.py
                     +--> agent/vector_memory.py                    (whitelist + confirmation)
                     +--> agent/knowledge_base.py
                                                                          |
                                                                          v
                                                            local filesystem / subprocess
```

The only outbound network calls the agent can make are to the configured
Ollama host and, when explicitly requested, to the NVD or CIRCL vulnerability
APIs. Nothing else leaves the machine.

## Request Flows

### Natural-language chat turn

```mermaid
sequenceDiagram
    participant U as User
    participant C as CLI
    participant B as AgentBrain
    participant L as Ollama
    participant M as MemoryManager
    participant T as ToolController

    U->>C: "find SSH brute force in /var/log/auth.log"
    C->>B: chat(message)
    B->>M: save(user message)
    B->>B: build context (history + knowledge base)
    B->>L: POST /api/chat
    L-->>B: tool call request (JSON)
    B->>B: parse and validate tool name
    B->>T: run(log_analyzer, file_path=...)
    T-->>B: report text
    B->>M: save(report + action record)
    B->>L: POST /api/chat (tool result)
    L-->>B: final answer
    B->>M: save(assistant message)
    B-->>C: answer
    C-->>U: rendered output
```

If the tool requires confirmation (for example `cat` on a sensitive path), the
brain calls the confirmation callback supplied by the CLI and aborts the tool
call when the operator declines.

### Tool call that produces a report

```mermaid
sequenceDiagram
    participant B as AgentBrain
    participant T as ToolController
    participant R as ReportExporter
    participant FS as Filesystem
    participant M as MemoryManager

    B->>T: run(log_analyzer, file_path=...)
    T-->>B: report content
    B->>M: store_report(type, content)
    B->>T: run(report_exporter, content, formats=[md,html,pdf])
    T->>R: export(content, formats)
    R->>FS: write reports/report_<timestamp>.md/.html/.pdf
    R-->>T: list of written paths
    T-->>B: result
    B->>M: save(action record)
```

### Dashboard request

```mermaid
sequenceDiagram
    participant H as HTTP client
    participant M as Security middleware
    participant A as Auth dependency
    participant R as Rate limiter
    participant E as FastAPI route
    participant B as AgentBrain

    H->>M: request + X-Request-ID
    M->>A: require_auth
    A-->>M: ok / 401 / 403
    M->>R: enforce_rate_limit
    R-->>M: ok / 429
    M->>E: route handler
    E->>B: brain.chat / brain.run_tool
    B-->>E: result
    E-->>M: response
    M->>M: attach security headers, X-Request-ID, Cache-Control
    M-->>H: response + structured access log
```

## Data Model

### SQLite (`data/memory.db`)

| Table | Purpose | Key columns |
|-------|---------|--------------|
| `messages` | Conversation history (user and assistant turns) | `id`, `role`, `content`, `timestamp` |
| `reports` | Generated analysis reports | `id`, `type`, `title`, `content`, `created_at` |
| `notes` | Explicit user notes (`remember` command) | `id`, `content`, `tags`, `created_at` |
| `actions` | Audit trail of every tool invocation | `id`, `tool_name`, `parameters`, `result`, `created_at` |
| `summaries` | Rolling conversation summaries used for context compression | `id`, `summary`, `created_at` |

The database is opened through a context manager that commits on success and
closes the connection, so a failed tool call cannot leave a half-written
transaction behind.

### Vector memory (`data/vector_index.json`)

Documents are embedded into a fixed 256-dimensional vector. Three backends are
supported and selected in this order: FAISS, ChromaDB, built-in store. The
built-in store keeps the vectors in a JSON file and performs cosine similarity
in pure Python. It is slower but has no dependencies, which keeps the core
install small.

### Knowledge base

Project indexing walks a directory, skips binary and oversized files, and
stores one document per file together with metadata such as the relative path
and the detected language. Search reuses the vector store, so the knowledge
base and the conversational memory share one backend.

## Trust Boundaries

| Boundary | Untrusted input crossing it | Control |
|----------|----------------------------|---------|
| HTTP client to dashboard | Uploads, chat messages, headers | Bearer-token authentication, rate limiting, upload size cap, strict CSP, no stack traces in responses |
| Analyst to CLI | File paths, pasted command output | Path validation, command whitelist, explicit approval for sensitive paths and commands, approval tokens bound to the exact action |
| Filesystem to scanners | Log files, source files, PCAP exports | Treated as plain text, never executed, size-limited on upload |
| LLM to tool layer | Tool name and JSON arguments | The tool name must exist in the dispatch table; unknown tools are rejected; arguments are passed as data; privileged parameters are stripped from model-issued calls |
| Indexed content to the prompt | Text from indexed project files | The context is fenced, marked untrusted, sent as a user message and stripped of angle brackets, so it cannot be read as an instruction |
| Tool layer to subprocess | Whitelisted commands only | No shell metacharacters, no pipes, no redirection, no privilege escalation |
| Process to network | LLM calls and optional CVE lookups | Explicit Ollama host configuration, live lookups opt-in per request |

The most important invariant is that **LLM output never becomes code**. The
brain parses the model's response into a tool name plus arguments, validates
the name against the dispatch table, and passes the arguments to the tool as
ordinary Python values.

## Design Decisions

**Per-task model routing.** The agent resolves a model per task role
(`default`, `code`, `security`, `fast`, `summarize`, `vision`) rather than
using one model for everything. The mapping comes from the local
configuration file, so an operator can point code work at a code model and
security explanations at a security model without changing code. The role
that explains a tool result follows the tool, not the wording of the request.
See [MODELS.md](MODELS.md).

**Dispatch table instead of dynamic discovery.** `ToolController._dispatch`
maps a stable tool name to `(instance, method)`. Tool names are therefore a
closed vocabulary that can be reviewed, documented and audited. A model cannot
invent a callable.

**Optional extras with built-in fallbacks.** Bandit, Semgrep, pip-audit,
FAISS and ChromaDB are all optional. Each one has a deterministic fallback so
the agent never fails merely because an optional package is missing. This
matters for air-gapped environments where installing new packages is slow or
prohibited.

**Dependency-free PDF writer.** `src/aegisstack/agent/reporter.py` writes a minimal but valid
PDF itself instead of pulling in ReportLab. Report generation therefore works
on a machine with only `requests` and `rich` installed.

**Local assets only.** The dashboard ships its own CSS and JavaScript and
serves them from `/static`. No CDN, no external font, no analytics beacon.
A strict `Content-Security-Policy` is possible precisely because nothing is
inlined.

**Approval gates for destructive commands.** `SystemTools.requires_confirmation()`
classifies a command as sensitive based on the command name, the presence of
shell metacharacters and the paths it touches. The CLI prompts the operator,
then mints a signed token with `ApprovalAuthority` that is bound to the exact
action and target. The token is verified before the action runs, so an
approval for one command cannot be replayed for another.

**The model cannot approve itself.** Tool calls that originate from the model
go through `AgentBrain.run_model_tool()`, which removes privileged parameters
(`confirmed`, `confirmation`, `approval`, `approve`, `force`, `bypass`)
before dispatch. Only the trusted path, `AgentBrain.run_tool()`, can carry an
approval token.

**Findings are first-class.** Scanners expose structured findings through
`scan_findings()` alongside their human-readable output. The CLI turns them
into JSON or SARIF 2.1.0 with `src/aegisstack/agent/findings.py`, which keeps
the machine-readable output independent of the presentation layer.

**Structured logging.** Logs are emitted as one JSON object per line by
default (`AEGIS_LOG_FORMAT=json`) so that a container runtime or a log
collector can ingest them without a grok pattern.

## Extension Points

### Add a tool

1. Implement the analysis logic in the appropriate package (`src/aegisstack/security/`,
   `src/aegisstack/dev/` or `src/aegisstack/agent/`).
2. Instantiate it in `ToolController.__init__` and add it to `self.tools`.
3. Register the dispatch entry in `self._dispatch`:

   ```python
   self._dispatch["your_tool"] = ("your_tool", "analyze")
   ```

4. Add the tool to the CLI help table in `src/aegisstack/ui/cli.py` and to the
   `REPORT_TOOLS` set in `src/aegisstack/agent/brain.py` if it returns a report.
5. Add tests in `tests/`.

No change to the LLM prompt is required: the tool list is generated from the
dispatch table.

### Add an export format

Extend `ReportExporter.export()` with a new writer that returns a dict with a
`path` key. The web dashboard and the CLI both call the same method, so both
pick the new format up automatically.

### Add a web route

Add the handler to `create_app()` in `src/aegisstack/web/app.py`. Attach
`Depends(require_auth)` and `Depends(enforce_rate_limit)` to every route that
touches agent state, and return JSON rather than HTML for anything other than
the dashboard page.

### Add an alert channel

Implement the channel interface in `src/aegisstack/agent/alerts.py` and register it in
`AlertManager`.

## Known Limitations

- **LLM accuracy.** Tool selection depends on the local model. Small models
  select the wrong tool more often. One-shot CLI modes bypass the LLM entirely
  and are deterministic.
- **Single process.** SQLite is accessed from one process. The dashboard runs
  with a single worker; running multiple uvicorn workers against the same
  database is not supported.
- **No multi-tenancy.** There is no user model, no per-user isolation and no
  authorisation beyond the shared optional token.
- **Rate limiting is in-memory.** Limits reset when the process restarts and
  are not shared between instances.
- **No scheduler.** `LogMonitor` runs inside the agent process. It is suitable
  for a workstation or a sidecar, not for a cluster-wide scheduler.
- **Detection quality.** The built-in pattern scanners are heuristics. They
  find common issues and miss context-dependent ones. Treat the output as
  triage input, never as a compliance verdict.
- **No provenance for generated code.** Generated projects and reports are not
  signed.
