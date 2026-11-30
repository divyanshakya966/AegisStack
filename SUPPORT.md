# Support

## Table of Contents

- [Where to Ask](#where-to-ask)
- [Before You Report](#before-you-report)
- [Issue Templates](#issue-templates)
- [Security Issues](#security-issues)
- [Scope of Support](#scope-of-support)
- [Commercial Support](#commercial-support)

---

## Where to Ask

| Topic | Channel |
|-------|---------|
| Usage questions | GitHub Discussions, if enabled for this repository |
| Bugs | GitHub Issues |
| Feature requests | GitHub Issues labelled `enhancement` |
| Vulnerabilities | Private vulnerability reporting, see [SECURITY.md](SECURITY.md) |
| Documentation defects | GitHub Issues labelled `documentation` |

The maintainer responds to issues on a best-effort basis. There is no response
time guarantee for general support requests.

## Before You Report

Include the following so the issue can be reproduced without a follow-up
round trip:

```bash
python main.py --version
python -c "import sys; print(sys.version)"
ollama --version
```

Also include:

- The command or request that produced the problem, exactly as issued
- The full output, including any traceback
- Your operating system and whether the agent runs from a source checkout or a
  container
- The relevant environment variables, with secrets removed

## Issue Templates

Use the provided templates:

- **Bug report**: for anything that behaves differently from the documentation
- **Feature request**: for new capability, with the use case and the outcome
  you want
- **Pull request**: for changes, with the reason and the testing performed

## Security Issues

Never open a public issue for a vulnerability. Follow the disclosure process
in [SECURITY.md](SECURITY.md).

## Scope of Support

The maintainer supports:

- Installation and configuration
- The CLI, the one-shot modes and the web dashboard
- The tools, their output format and their accuracy
- The container image and the CI/CD pipelines
- The documentation

The maintainer does not support:

- The behaviour or accuracy of a specific local model
- Vulnerabilities in optional third-party packages
- Custom modifications to the command whitelist for a specific engagement
- Incident response, forensic analysis or legal advice
- Any use of the tool outside the scope of the legal and ethical notice

## Commercial Support

This project is maintained on a best-effort basis and carries no service-level
agreement. For contractual support, an audit trail suitable for compliance
evidence, or a certified deployment, see
[docs/READINESS.md](docs/READINESS.md) for the engineering work that would be
required.
