# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).

---

## [1.1.0] — 2026-11-30

### Added
- Live CVE lookups against the NVD and CIRCL APIs (optional, offline fallback kept)
-  PCAP/Wireshark text export parser with flow, DNS and plaintext-traffic analysis
- Report export to Markdown, HTML and PDF (dependency-free PDF writer)
- Dependency vulnerability scanner (`pip-audit`, `npm audit`, bundled advisory DB)
- SAST integration for Bandit and Semgrep with a built-in pattern fallback
- Refactoring advisor with heuristics and an optional AI review pass
- Vector memory with FAISS/ChromaDB backends and a dependency-free fallback
- Project knowledge base indexing and semantic search over your codebase
- Automatic summarisation of long conversations
-  Scheduled log monitoring with console, file and webhook alerting
- Local web dashboard (FastAPI) with chat, log upload and code review
- Optional voice interface (Whisper STT + TTS)

### Changed
- Sensitive commands now require an explicit confirmation before execution
- Every tool action is logged to SQLite and can be inspected with `memory`
- Brain tool-call parsing now handles fenced JSON and nested parameters
- Fixed project scaffolding for `python-api`, `security-tool` and `node-api`
  templates (literal braces previously broke file generation)
- Fixed empty-log handling in the log analyzer
- `flake8` now passes on the whole repository (was failing before)

---

## [1.0.0] — 2025-01-01

### Added
- Log analyzer with threat pattern detection (SSH brute force, SQLi, XSS, privilege escalation)
- Nmap output parser with port risk assessment
- CVE and vulnerability explainer knowledge base
- Password strength checker with entropy calculation
- Code reviewer with multi-language static security analysis (Python, JS, C, SQL)
- Code generator with templates (CLI, Flask API, Express API, C tool, scanner)
- Unit test generator for Python and JavaScript
- Project scaffold creator (python-cli, python-api, security-tool, node-api)
- Agent brain with LLM routing and tool dispatch
- Persistent memory (SQLite — messages, reports, notes)
- System tools (safe file reading, whitelisted commands)
- Interactive CLI with rich terminal formatting
- GitHub documentation (README, ROADMAP, CONTRIBUTING, SECURITY)
- CI/CD pipeline with GitHub Actions
- One-shot mode (--analyze-log, --review-code flags)

---

## [Unreleased]

### Planned
- Multi-agent coordination
- Threat intelligence feed integration (Shodan, VirusTotal)
- Git repository security scanning
- Kubernetes/cloud security checks
- Real-time log tailing with streaming analysis
