# Hybrid AI Agent

> A **local, private** DevSecOps AI assistant for cybersecurity analysis and software development — powered by Ollama and local LLMs.

![Python](https://img.shields.io/badge/Python-3.10+-blue?logo=python)
![License](https://img.shields.io/badge/License-MIT-green)
![Status](https://img.shields.io/badge/Status-Active-brightgreen)
![Ollama](https://img.shields.io/badge/Powered%20by-Ollama-orange)

---

## What Is This?

The Hybrid AI Agent is a local command-line AI assistant that combines:

- **Cybersecurity intelligence** — log analysis, nmap parsing, PCAP analysis, CVE explanations, password checking
- **Software development assistance** — code generation, code review, test generation, refactoring advice, project scaffolding
- **Supply chain security** — dependency audits and SAST (Bandit/Semgrep) integration
- **System automation** — safe file reading, whitelisted command execution, scheduled log monitoring
- **Persistent memory** — SQLite conversations plus vector memory and a searchable project knowledge base

Everything runs **100% locally**. No data leaves your machine.

---

## Demo

```
You: analyze /var/log/auth.log

Agent:
============================================================
SECURITY LOG ANALYSIS REPORT
============================================================
Source : /var/log/auth.log
Lines  : 2,847
Time   : 2025-01-15 14:22:31

🚨 THREATS FOUND (2 categories):
----------------------------------------
🟠 SSH Brute Force [HIGH] — 134 occurrence(s)
   Line 412: Jan 15 14:01:22 sshd[1234]: Failed password for root from 192.168.1.100
   ...
```

---

## Quick Start

### Prerequisites

- Python 3.10+
- [Ollama](https://ollama.com) installed and running
- At least one model pulled (e.g., `ollama pull llama3`)

### Installation

```bash
# 1. Clone the repository
git clone https://github.com/divyanshakya966/DevSecOps-AI-Agent.git
cd hybrid-ai-agent

# 2. Create virtual environment
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Start Ollama (in another terminal)
ollama serve

# 5. Pull a model
ollama pull llama3

# 6. Run the agent
python main.py
```

---

## Usage

### Interactive Mode

```bash
python main.py                    # Default (llama3)
python main.py --model codellama  # Use codellama for better code tasks
python main.py --no-memory        # Disable persistent memory
python main.py --verbose          # Debug mode
```

### One-Shot Commands

```bash
# Analyze a log file directly
python main.py --analyze-log /var/log/auth.log

# Review a code file
python main.py --review-code myapp.py

# Explain a CVE (add --live for the NVD/CIRCL API)
python main.py --cve CVE-2021-44228 --live

# Analyse a Wireshark/tshark text export
python main.py --pcap capture.txt

# Audit dependencies and run static analysis
python main.py --deps .
python main.py --sast src/

# Refactoring advice
python main.py --refactor myapp.py

# Export the latest report (or a file) to md/html/pdf
python main.py --export latest --formats md,html,pdf

# Index a project into the knowledge base
python main.py --index .

# Watch a log file for new threats
python main.py --monitor /var/log/auth.log --interval 10

# Local web dashboard
python main.py --serve --port 8000
```

### CLI Commands

| Command | Description |
|---------|-------------|
| `help` | Show all commands |
| `tools` | List available tools |
| `analyze <file>` | Analyze a log file for threats |
| `nmap <file>` | Parse nmap scan output |
| `pcap <file>` | Analyze a tshark/Wireshark text export |
| `vuln <cve/name>` | Explain a CVE or vulnerability |
| `cve <cve> [--live]` | Explain a CVE, optionally via the live API |
| `passcheck <pass>` | Check password strength |
| `monitor <file>` | Watch a log file and alert on new threats |
| `review <file>` | Review code for security issues |
| `refactor <file>` | Suggest refactoring steps |
| `generate <lang>` | Generate code template |
| `tests <file>` | Generate unit tests |
| `scaffold <name> [type]` | Create a project structure |
| `deps [dir]` | Audit dependencies for known vulnerabilities |
| `sast <dir> [engine]` | Run Bandit/Semgrep static analysis |
| `index [dir]` | Index a project into the knowledge base |
| `ask <question>` | Ask questions about the indexed project |
| `remember <text>` | Store a note in vector memory |
| `recall <query>` | Search vector memory |
| `export <file\|latest>` | Export a report to md/html/pdf |
| `read <file>` | Read a file |
| `run <command>` | Run a whitelisted command |
| `reports` | List stored reports |
| `memory` | Show memory statistics |
| `serve` | Start the local web dashboard |
| `voice` | Show voice interface status |
| `reset` | Clear conversation context |
| `exit` | Exit the agent |

### Natural Language

You can also just chat naturally:

```
You: Can you explain what Log4Shell is and how to fix it?
You: Review this Python file for SQL injection vulnerabilities
You: Generate a Flask REST API template
You: What are the risks of leaving port 445 open?
```

---

## Architecture

```
[CLI Interface]  [Web Dashboard]
       │                │
       ▼                ▼
[Agent Brain (LLM via Ollama)]
       │
       ▼
[Tool Controller]
 ┌────┴────┬────────────┬───────────┐
[Security] [Dev]    [System]  [Supply Chain]
   │         │         │           │
 logs      code     files/    pip-audit
 nmap     review   commands  npm audit
 pcap    refactor              SAST
 CVEs     tests
```

### Project Structure

```
hybrid-ai-agent/
├── main.py                    # Entry point
├── requirements.txt
├── README.md
│
├── agent/
│   ├── brain.py               # LLM orchestration, routing, summarisation
│   ├── tools.py               # Tool router
│   ├── memory.py              # SQLite persistence (messages, reports, actions)
│   ├── vector_memory.py       # Semantic memory (FAISS/Chroma/builtin)
│   ├── knowledge_base.py      # Project indexing and search
│   ├── reporter.py            # Markdown / HTML / PDF export
│   ├── monitor.py             # Scheduled log monitoring
│   ├── alerts.py              # Console / file / webhook notifications
│   └── system_tools.py        # File & command execution
│
├── security/
│   ├── log_analyzer.py        # Log threat detection
│   ├── nmap_parser.py         # Nmap output parsing
│   ├── pcap_parser.py         # Wireshark/tshark export parsing
│   ├── vulnerability.py       # CVE/vuln explainer (offline + live API)
│   └── password_checker.py    # Password strength
│
├── dev/
│   ├── code_review.py         # Static security analysis
│   ├── code_generator.py      # Code template generation
│   ├── test_generator.py      # Unit test generation
│   ├── project_scaffold.py    # Project structure creation
│   ├── refactor.py            # Refactoring advisor
│   ├── dependency_scanner.py  # Dependency auditing
│   └── sast_scanner.py        # Bandit / Semgrep integration
│
├── ui/
│   ├── cli.py                 # Interactive CLI
│   └── voice.py               # Optional speech interface
│
├── web/
│   ├── app.py                 # FastAPI dashboard
│   └── templates/index.html   # Self-contained dashboard UI
│
├── data/
│   ├── memory.db              # SQLite memory (auto-created)
│   └── vector_index.json      # Vector memory index (auto-created)
│
└── tests/
    └── ...
```

---

## Security Design

The agent is built with security-first principles:

- ❌ **No raw shell execution** — commands are strictly whitelisted
- ✅ **Confirmation prompts** for destructive or sensitive actions
- ✅ **Local-only** — no data sent to external APIs (live CVE lookups are the only
  optional exception and are never used unless you ask for them)
- ✅ **Sandboxed** — no arbitrary code execution from LLM output
- ✅ **Every action logged** to SQLite memory
- ✅ **No remote assets** in the dashboard — HTML/CSS/JS are served locally

### Whitelisted Commands

```python
ALLOWED_COMMANDS = {
    "ls", "pwd", "whoami", "id", "uname", "uptime", "df", "du",
    "free", "top", "ps", "netstat", "ss", "ifconfig", "ip", "ping",
    "date", "hostname", "env", "echo", "cat", "head", "tail", "wc",
    "find", "grep", "which", "whereis", "file", "stat"
}
```

Commands such as `find`, `grep`, `cat` and `env`, as well as any command that
touches sensitive paths (`/etc/shadow`, `~/.ssh`, `.env`, …), require an
explicit confirmation before they run:

```
⚠️  Sensitive command requires approval:
   cat ~/.ssh/id_rsa
Proceed? [y/N]
```

---

## Configuration

### Choosing Your Model

| Model | Best For | RAM Required |
|-------|----------|-------------|
| `llama3` | General purpose | ~8 GB |
| `codellama` | Code generation & review | ~8 GB |
| `mistral` | Fast, general purpose | ~4 GB |
| `llama3:70b` | Best quality | ~40 GB |

```bash
# Pull models
ollama pull llama3
ollama pull codellama
ollama pull mistral

# Use a specific model
python main.py --model codellama
```

### Environment Variables

```bash
# Optional .env configuration
OLLAMA_HOST=http://localhost:11434
LOG_LEVEL=INFO
NVD_API_KEY=your-nvd-api-key      # Optional: raises NVD rate limits
```

### Optional Extras

The core agent has no heavy dependencies. Install what you need:

```bash
pip install fastapi uvicorn python-multipart httpx   # Web dashboard (httpx = test client)
pip install bandit semgrep pip-audit                 # SAST + dependency auditing
pip install faiss-cpu chromadb                       # Vector memory backends
pip install sounddevice faster-whisper pyttsx3       # Voice interface
```

Every optional feature degrades gracefully: without `faiss` the built-in
vector store is used, without `bandit`/`semgrep` the built-in pattern scanner
runs, and without `pip-audit` a bundled advisory database is used.

---

## Extending the Agent

### Add a New Tool

1. Create your tool module:

```python
# security/my_tool.py
class MyTool:
    def analyze(self, input: str) -> str:
        return f"Result: {input}"
```

2. Register it in `agent/tools.py`:

```python
from security.my_tool import MyTool

# In __init__:
self.tools["my_tool"] = MyTool()
self._dispatch["my_tool"] = ("my_tool", "analyze")
```

3. Update the system prompt in `agent/brain.py` to describe the new tool.
4. Add a CLI shortcut in `ui/cli.py` and a test in `tests/`.

### Vector Memory Backends

`agent/vector_memory.py` picks a backend automatically:

| Backend | Selected when | Notes |
|---------|---------------|-------|
| `faiss` | `faiss-cpu` installed | Dense vectors, fastest |
| `chroma` | `chromadb` installed | Persistent collection |
| `builtin` | always available | TF-IDF style cosine similarity, no dependencies |

Force a backend with `VectorMemory(backend="faiss")`.

---

## Web Dashboard

```bash
pip install fastapi uvicorn python-multipart
python main.py --serve
```

Then open <http://127.0.0.1:8000>. The dashboard offers chat, log upload and
analysis, code upload and review, CVE lookup, live agent statistics and the
tool list. Everything is served locally — no CDN or external assets are used.

---

## Make Shortcuts

```bash
make run                      # start the interactive agent
make serve                    # start the local web dashboard
make test                     # run the test suite
make lint                     # run flake8
make deps DIR=.               # audit dependencies
make sast DIR=src             # run Bandit/Semgrep analysis
make index DIR=.              # index a project into the knowledge base
make export FORMATS=md,html,pdf
make monitor LOG=/var/log/auth.log
```

---

## Testing

```bash
# Run all tests
pytest tests/ -v

# Run with coverage
pytest tests/ --cov=. --cov-report=html

# Run a specific test file
pytest tests/test_log_analyzer.py -v

# Lint
flake8 . --max-line-length=120 --extend-ignore=E203,W503
```

Tests that need optional extras (web dashboard, vector backends) are skipped
automatically when those packages are not installed.

---

## Development Status

All planned capabilities are implemented and covered by the test suite:

- [x] Phase 1: Core agent + LLM integration
- [x] Phase 2: Tool system (security + dev + system)
- [x] Phase 3: Cybersecurity intelligence modules
- [x] Phase 4: Software development intelligence
- [x] Phase 5: Memory + persistence
- [x] Phase 6: Web dashboard, reports, monitoring, alerts, voice

### Future Ideas

- Docker containerization
- Multi-agent coordination
- Integration with threat intelligence feeds (Shodan, VirusTotal)
- Git repository security scanning
- Kubernetes/cloud security checks
- Real-time log tailing with streaming analysis

---

## Contributing

Contributions are welcome! Please read [CONTRIBUTING.md](CONTRIBUTING.md) first.

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/my-feature`)
3. Commit your changes (`git commit -m 'Add my feature'`)
4. Push to the branch (`git push origin feature/my-feature`)
5. Open a Pull Request

---

## ⚠ Legal & Ethical Notice

This tool is intended for:
- Security professionals performing **authorized** penetration testing
- Developers reviewing their **own** code
- System administrators managing **their own** infrastructure

**Never use this tool against systems you do not own or have explicit permission to test.**

---

## License

This project is licensed under the MIT License — see [LICENSE](LICENSE) for details.

---

## Acknowledgments

- [Ollama](https://ollama.com) — local LLM runtime
- [Meta LLaMA](https://llama.meta.gov) — language model
- [Rich](https://github.com/Textualize/rich) — terminal formatting
- [FastAPI](https://fastapi.tiangolo.com) — web dashboard framework
- [NVD](https://nvd.nist.gov) / [CIRCL](https://www.circl.lu) — CVE data sources
