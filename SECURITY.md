# Security Policy

## Table of Contents

- [Reporting a Vulnerability](#reporting-a-vulnerability)
- [Security Model](#security-model)
- [Hardening Guidance](#hardening-guidance)
- [Supported Versions](#supported-versions)
- [Supply Chain Controls](#supply-chain-controls)
- [Disclosure Timeline](#disclosure-timeline)
- [Scope](#scope)

---

## Reporting a Vulnerability

Please **do not open a public issue** for a security vulnerability.

Use GitHub's **Private Vulnerability Reporting** feature on the Security tab
of the repository, or contact the maintainer directly.

Include:

- A description of the vulnerability and its impact
- Steps to reproduce, including the configuration used
- The affected version or commit
- Any proof-of-concept code, written defensively
- A suggested remediation, if you have one

You will receive an acknowledgement within 48 hours and a status update within
seven days. Critical issues are prioritised for a patch.

## Security Model

AegisStack is a local-first tool. Its security properties are documented in
full in [docs/THREAT_MODEL.md](docs/THREAT_MODEL.md).

Key properties:

| Property | Implementation |
|----------|----------------|
| No arbitrary code execution from model output | Tools are a closed dispatch table; arguments are passed as data |
| No raw shell execution | Fixed command whitelist, blocked shell metacharacters, no pipes or redirection |
| Human confirmation for destructive actions | Sensitive commands and paths require explicit approval |
| Local data | No cloud model provider; outbound calls only to the configured Ollama host and opt-in CVE lookups |
| No third-party assets | The dashboard serves its own CSS and JavaScript under a strict CSP |
| Auditable | Every tool invocation is written to SQLite; requests are logged with identifiers |

Known limitations are listed under *Accepted Risks* in the threat model. They
are deliberate design decisions, not oversights, and the mitigations are
documented alongside them.

## Hardening Guidance

Before running the dashboard anywhere other than localhost:

1. Set `AEGIS_API_TOKEN` to a long random value and store it outside the
   repository.
2. Bind to `127.0.0.1` and put a TLS-terminating reverse proxy in front of the
   service.
3. Set `AEGIS_LOG_FORMAT=json` and ship the logs to your SIEM.
4. Run the container with a read-only root filesystem, dropped capabilities and
   `no-new-privileges`, as in the supplied `docker-compose.yml`.
5. Keep `data/` and `reports/` on encrypted volumes with restricted
   permissions. They contain conversation content and analysis results.
6. Ensure the Ollama endpoint is not reachable from untrusted networks.
7. Disable live CVE lookups where outbound traffic is not permitted.

The full checklist is in [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## Supported Versions

| Version | Supported | Notes |
|---------|-----------|-------|
| 1.1.x | Yes | Current release |
| 1.0.x | Security fixes only | Upgrade recommended |
| < 1.0 | No | Upgrade required |

See [VERSIONING.md](VERSIONING.md) for the release and support policy.

## Supply Chain Controls

| Control | Implementation |
|---------|----------------|
| Secret scanning | `gitleaks` in pre-commit and in the `security.yml` workflow |
| Static analysis | CodeQL and Semgrep |
| Dependency review | `actions/dependency-review-action` on pull requests |
| Dependency audit | `pip-audit` against `requirements.txt` |
| Vulnerability scanning | Trivy over the filesystem and the container image |
| SBOM | SPDX JSON generated on every release and attached to it |
| Provenance | Build provenance and cosign signatures for images and releases |
| Update automation | Dependabot for pip, GitHub Actions and Docker |

## Disclosure Timeline

| Stage | Target |
|-------|--------|
| Acknowledgement | 48 hours |
| Initial assessment | 7 days |
| Patch for critical issues | 14 days |
| Patch for high issues | 30 days |
| Public disclosure | 90 days after the patch, or immediately at the maintainer's discretion |

Reporters are credited in the release notes unless they prefer otherwise.

## Scope

The following are in scope:

- The agent, tool layer, persistence and web dashboard
- The container image and the CI/CD pipelines
- The command whitelist and the confirmation gates

The following are out of scope:

- Ollama and the model weights
- The host operating system and its configuration
- Vulnerabilities in optional third-party packages that have no fixed version
  available, unless the project pins an unsafe version
- Findings from automated scanners that are not accompanied by a working proof
  of concept
- Denial of service through resource exhaustion of an intentionally
  unrate-limited local-only service
