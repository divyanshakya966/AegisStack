# Hybrid AI Agent — Development Roadmap

This document tracks the full development roadmap from beginner to advanced implementation.

---

## ✅ Phase 1 — Foundations (Weeks 1–3)

**Goal:** Build a working local chatbot with file reading capability.

### Skills
- Python (advanced)
- Linux commands
- Git/GitHub
- Networking basics
- Cybersecurity fundamentals
- REST APIs

### Tasks
- [x] Install Ollama and pull local LLM
- [x] Build simple chatbot loop
- [x] Learn prompt engineering
- [x] Implement tool/function calling pattern
- [x] Build CLI interface

### Outputs
- [x] Local chatbot (`ui/cli.py`)
- [x] LLM brain (`agent/brain.py`)

---

## ✅ Phase 2 — Tool System (Week 4–5)

**Goal:** Build the Tool Controller with security, dev, and system tools.

### Security Tools
- [x] `log_analyzer()` — Parse auth/syslog/web logs
- [x] `nmap_parser()` — Parse and analyze nmap output
- [x] `vulnerability_explainer()` — CVE & vuln explanations
- [x] `password_checker()` — Password strength analysis

### Dev Tools
- [x] `code_generator()` — Code template generation
- [x] `code_reviewer()` — Static security analysis
- [x] `test_generator()` — Unit test scaffolding
- [x] `project_scaffold()` — Project structure creation

### System Tools
- [x] `file_reader()` — Safe file reading
- [x] `command_runner()` — Whitelisted command execution

---

## ✅ Phase 3 — Cybersecurity Intelligence (Weeks 6–8)

**Goal:** Deep security analysis capabilities.

- [x] Log file threat detection (SSH brute force, SQLi, XSS, escalation)
- [x] IP frequency analysis
- [x] Nmap port risk assessment
- [x] CVE knowledge base
- [x] Live CVE API integration (NVD/CIRCL API)
- [x] Wireshark PCAP text export parsing
- [x] PDF/HTML/Markdown report generation

---

## ✅ Phase 4 — Software Development Intelligence (Weeks 9–11)

**Goal:** Powerful code assistance tools.

- [x] Multi-language static security analysis (Python, JS, C, SQL)
- [x] Code template generation
- [x] Unit test scaffolding
- [x] Project structure creation
- [x] Refactoring suggestions (heuristics + optional LLM review)
- [x] Dependency vulnerability scanning (pip-audit, npm audit, bundled advisory DB)
- [x] SAST integration (Bandit, Semgrep, built-in fallback)

---

## ✅ Phase 5 — Memory + Reasoning (Weeks 12–13)

**Goal:** Persistent agent memory.

- [x] Short-term memory (conversation context window)
- [x] Long-term memory (SQLite — messages, reports, notes, actions, summaries)
- [x] Vector memory (FAISS/ChromaDB backends, dependency-free fallback)
- [x] Project knowledge base indexing
- [x] Auto-summarization of long conversations

---

## ✅ Phase 6 — Interface + Automation (Weeks 14–16)

**Goal:** Polish and expand interface options.

- [x] CLI with rich formatting
- [x] Web dashboard (FastAPI, local-only assets, no CDN)
- [x] File upload via web UI (logs and source code)
- [x] Report export (PDF, HTML, Markdown)
- [x] Scheduled/automated log monitoring
- [x] Alerting & notifications (console, file, webhook)
- [x] Voice interface (Whisper STT + TTS)

---

## Future Ideas
- Docker containerization
- Multi-agent coordination
- Integration with threat intelligence feeds (Shodan, VirusTotal)
- Git repository security scanning
- Kubernetes/cloud security checks
- Real-time log tailing with streaming analysis

---

## Milestones (Portfolio Checkpoints)

| Milestone | Status | Description |
|-----------|--------|-------------|
| M1: Local chatbot | ✅ | LLM + CLI interface |
| M2: Security log analyzer | ✅ | Threat detection in logs |
| M3: Code review assistant | ✅ | Static security analysis |
| M4: Hybrid agent with tools | ✅ | Full tool routing |
| M5: Web UI + reports | ✅ | Dashboard, export, monitoring, alerts |
| M6: Persistent intelligence | ✅ | Vector memory, knowledge base, live CVE data |
