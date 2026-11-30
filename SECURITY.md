# Security Policy

## ⚠ Ethical Use

This tool is designed for **authorized** security testing only.

- ✅ Testing your own systems
- ✅ Authorized penetration testing engagements
- ✅ CTF (Capture the Flag) competitions
- ❌ Unauthorized access to systems you do not own
- ❌ Illegal activity of any kind

## Reporting a Vulnerability

If you discover a security vulnerability in this project, please **do not** open a public issue.

Instead:
1. Use GitHub's **Private Vulnerability Reporting** feature, or
2. Email the maintainer directly

Please include:
- A description of the vulnerability
- Steps to reproduce
- Potential impact
- Any suggested fixes

We aim to respond within **48 hours** and patch within **7 days** for critical issues.

## Security Architecture

### What the agent can do
- Read files from your filesystem (with path validation)
- Run a strict whitelist of system commands (sensitive ones need confirmation)
- Call local Ollama API
- Write generated projects and exported reports to disk (project scaffolding,
  report export) — nothing else is written outside those directories
- Query public CVE APIs **only** when you explicitly request a live lookup

### What the agent cannot do
- Execute arbitrary shell commands
- Access the network (except local Ollama and opt-in CVE lookups)
- Escalate privileges
- Execute code produced by the LLM

### Safety Controls
- Command whitelist with blocked shell metacharacters (`|`, `;`, `&`, `>`, `<`, …)
- Explicit confirmation prompt for sensitive commands and sensitive paths
- No evaluation or execution of LLM output — tool results are rendered as text
- Every tool call is logged to SQLite (`actions` table) for auditing

### Data Privacy
- All conversations are stored locally in SQLite (`data/memory.db`)
- No data is transmitted to external servers
- The LLM runs entirely on your machine via Ollama
- The web dashboard serves only local assets — no CDN requests
