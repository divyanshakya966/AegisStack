# Production Readiness

## Table of Contents

- [Summary](#summary)
- [Capability Matrix](#capability-matrix)
- [Ready for Production Use](#ready-for-production-use)
- [Ready with Caveats](#ready-with-caveats)
- [Not Production Ready](#not-production-ready)
- [Assessment by Workload](#assessment-by-workload)
- [Path to a Certified Deployment](#path-to-a-certified-deployment)
- [Frequently Asked Questions](#frequently-asked-questions)

---

## Summary

AegisStack is a **production-quality engineering tool** that is **not a
certified security product**. It is ready to run on an analyst workstation, in
a CI pipeline, or as an internal assistant behind a reverse proxy. It is not
ready to replace a commercial scanner, a SIEM collector or a SOAR platform in
an environment where auditability and vendor support are contractual
requirements.

| Dimension | Assessment |
|-----------|------------|
| Functionality | Complete. Every planned capability is implemented and tested. |
| Code quality | Good. 74% coverage across 272 tests, clean lint and type check, no known secrets. |
| Security engineering | Good for a local tool. Threat model, authentication, rate limiting, hardening headers, secret scanning, SBOM and signing are in place. |
| Operational readiness | Good for a supervised single-host service. Structured logs, health probes, container packaging, systemd unit and backup guidance exist. |
| Compliance posture | Not addressed. No certifications, no formal audit evidence package, no vendor support commitment. |
| Scale | Not addressed. Single process, single user, no horizontal scaling. |

## Capability Matrix

| Capability | Status | Notes |
|------------|--------|-------|
| Log threat detection | Ready | Pattern-based, well tested, high false-positive rate on unusual logs |
| Nmap output parsing | Ready | |
| PCAP text export analysis | Ready | Operates on tshark/Wireshark text exports, not on binary captures |
| Vulnerability explanation | Ready | Offline knowledge base plus optional live NVD/CIRCL lookup |
| Password strength analysis | Ready | Entropy based |
| Static code review | Ready with caveats | Heuristic patterns; use Bandit or Semgrep for authoritative findings |
| SAST integration | Ready with caveats | Bandit and Semgrep when installed, built-in patterns otherwise |
| Dependency auditing | Ready with caveats | `pip-audit` and `npm audit` when installed, bundled advisory database otherwise |
| Refactoring advice | Ready | Heuristics with an optional model-assisted pass |
| Code and test generation | Ready | Templates, not a replacement for a reviewed workflow |
| Project scaffolding | Ready | Four templates |
| Report export | Ready | Markdown, HTML and a dependency-free PDF writer |
| Log monitoring | Ready for a single host | Not a distributed collector |
| Alerting | Ready | Console, file and webhook channels |
| Vector memory | Ready | FAISS, ChromaDB and a dependency-free fallback |
| Project knowledge base | Ready | |
| Web dashboard | Ready with caveats | Single process, no multi-user support, no TLS of its own; refuses a non-loopback bind without a token |
| Machine-readable output | Ready | JSON and SARIF 2.1.0 with documented exit codes for every one-shot mode |
| Natural-language routing | Ready with caveats | Accuracy depends entirely on the local model |

## Ready for Production Use

These can be relied on today:

- **One-shot analysis in CI.** Deterministic, no model involved, machine-readable
  output.
- **Local triage on an analyst workstation.** The command whitelist, the
  approval gate and the local-only data flow are appropriate for this
  environment.
- **Report generation.** Markdown, HTML and PDF export with no external
  dependency.
- **Dependency and SAST scanning** where Bandit, Semgrep or `pip-audit` are
  installed.
- **The container image.** Non-root, health-checked, scanned in CI, signed and
  published to a registry.
- **The audit trail.** Every tool call is recorded with its parameters and
  result.

## Ready with Caveats

| Area | Caveat | Mitigation |
|------|--------|------------|
| Web dashboard | Single process, in-memory rate limiting, no TLS | Run behind a TLS-terminating reverse proxy, one worker, proxy-side limits |
| Authentication | A single shared token, no roles, no rotation UI | Rotate the token on a schedule, restrict network access, use a proxy that enforces identity |
| Findings accuracy | Heuristic patterns produce false positives and false negatives | Treat output as triage input, confirm with an authoritative scanner |
| Natural-language routing | Depends on model capability | Prefer one-shot modes for anything repeatable |
| Persistence | SQLite in a single file, no encryption | Encrypt the volume, back up regularly |
| Live CVE lookups | Outbound network dependency | Disable when egress is restricted, use the offline knowledge base |
| Upstream dependencies | Optional extras enlarge the supply chain | Pin versions, rely on Dependabot and the dependency review workflow |

## Not Production Ready

The following are explicitly out of scope and should not be relied on:

- **A SIEM replacement.** There is no event pipeline, no correlation across
  hosts, no detection-as-code, no case management.
- **A certified vulnerability scanner.** There is no CVE feed ingestion at
  scale, no reachability analysis, no EPSS scoring, no vendor advisory
  subscriptions, no report attestation.
- **A SOAR platform.** There is no playbook engine, no approval workflow
  engine, no multi-tenant credential vault, no integration marketplace.
- **Multi-user operation.** One shared token, one SQLite file, one operator.
- **High availability.** No clustering, no failover, no horizontal scaling.
- **Regulated evidence.** No signing of findings, no chain of custody, no
  formal audit package, no compliance mappings such as ISO 27001 or PCI DSS
  control evidence.
- **An autonomous SOC agent.** The design deliberately keeps a human in the
  loop for anything destructive.
- **A penetration testing platform.** There is no exploit execution, no
  credential handling, no scope management.

## Assessment by Workload

| Workload | Fit | Rationale |
|----------|-----|-----------|
| Developer workstation assistant | Excellent | The intended use case |
| Pull-request triage helper | Good | One-shot review and dependency audit are deterministic |
| CI security gate | Good with tuning | `--json`, `--sarif` and `--fail-on` give a deterministic exit code, and the bundled GitHub Action wires it up; false positives will block builds if treated as fatal |
| SOC tier-1 analyst copilot | Fair | Useful for summarising and explaining findings; it does not add telemetry |
| Internal tool with a small team | Good | Behind a reverse proxy with a shared token |
| Internet-facing service | Not recommended | Requires work that is out of scope for this project |
| Compliance evidence generation | Not suitable | Findings are not attested or reproducible in an auditable way |
| Production incident response | Fair | Useful for log triage during an incident; not a substitute for the real telemetry |

## Path to a Certified Deployment

If the project must satisfy a certification or a customer's security review,
the following work is required. None of it is hidden inside the current code
base.

1. **Authoritative data sources.** Ingest NVD, OSV and vendor advisories on a
   schedule instead of relying on a bundled snapshot.
2. **Signature and provenance.** Sign findings with a key tied to the operator
   so that a report can be attributed and verified.
3. **Evidence chain.** Store the input, the rule version, the engine version
   and the output together, with an append-only audit log in an external
   system.
4. **Role-based access.** Replace the shared token with an identity provider and
   per-role authorisation.
5. **Central telemetry.** Ship events to a collector with schema versioning.
6. **Fuzzing and performance testing.** Fuzz the parsers and load-test the
   dashboard before exposing it under load.
7. **Third-party penetration test** of the dashboard, the command whitelist
   and the upload paths.
8. **Formal documentation of the change-control and release process.**

## Frequently Asked Questions

**Is this a replacement for a commercial security tool?**
No. It is a fast local assistant for triage and for automation glue. It uses
heuristics and public APIs, not licensed vulnerability intelligence.

**Can it run fully offline?**
Yes, with two caveats. The model must be pulled in advance, and live CVE
lookups must not be requested. The bundled advisory database, the offline
vulnerability knowledge base and all scanners work without network access.

**Is the data safe to keep on a laptop?**
It contains conversation history, report contents and indexed project code.
Treat `data/` as confidential and apply the same controls as any other
sensitive material on the machine.

**Can I run it on a server for a team?**
You can run one instance behind a reverse proxy with a shared token, but
expect the limits in [Not Production Ready](#not-production-ready). For a team,
prefer running the one-shot commands in CI and keeping the interactive parts on
individual workstations.

**How do I know a finding is accurate?**
Do not rely on a single source. Cross-check a finding with the authoritative
tool for that class of issue: `pip-audit` for Python packages, `npm audit` for
Node packages, Bandit or Semgrep for code, and the vendor advisory for a
vulnerability.
