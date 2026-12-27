# UCI Monitor — Agent Instructions

## Project objective

Develop a reliable, persistent monitoring system for the Ubiquiti UniFi UCI DOCSIS cable modem.

Capture and decode UniFi Inform messages, preserve complete telemetry, extract DOCSIS events, and analyze historical RF channel statistics.

The eventual production environment is a Raspberry Pi.

## Project context

Before making significant changes, read:

- `docs/project-status.md`
- `docs/telemetry-notes.md`

Inspect the current implementation and Git history. Documentation may lag behind the latest commits.

## Development environment

- Development host: macOS (Solstice)
- Production target: Raspberry Pi running Linux
- Python virtual environment: `.venv`
- Dependencies: `requirements.txt`
- External utilities: SSH and tshark
- Remote capture utility: tcpdump

Maintain compatibility with macOS and Linux.

## Development practices

- Make incremental, independently testable changes.
- Prefer Python standard library functionality where practical.
- Preserve existing behavior unless explicitly changing it.
- Keep capture, decoding, storage and analysis logically separated.
- Add automated tests for new functionality.
- Use synthetic data for automated tests.
- Select regression coverage by impact using [Testing](#testing).
- Update project documentation after significant milestones.
- Explain architectural decisions and tradeoffs.
- Do not commit or push changes without explicit authorization.
- Save review patches in the repository root by default. Keep them unstaged
  and out of commits unless explicitly requested.

## Testing

Review the whole candidate, including new files. Trace dependencies,
callers, shared fixtures and CLI behavior. Follow data across producers
and consumers even without a shared import. Apply all relevant rows below.
If isolation is uncertain, escalate to full regression.

### Synthetic suites

Run from the repository root. **Full regression** requires both discovery
commands, each in its own environment.

```bash
# Application, collector, deployment and storage
.venv/bin/python -m unittest discover -s tests -v

# Offline analysis, replay and reports
MPLBACKEND=Agg .venv-analysis/bin/python -W error::UserWarning -m unittest discover -s tests_analysis -v
```

At `c7e0996`, recorded results were 1,158 application and deployment
passes and 340 analytical passes. Reconcile discovery counts with the
candidate, including dynamically generated tests.

Add the separate [synthetic runner checks](docs/native-runner.md#files-and-inspection)
when the runner, its imported storage or deployment interfaces, shared
fixtures or runtime may be affected. Neither discovery command includes them.

```bash
.venv/bin/python -B -m unittest -v native_acceptance.checks
```

### Selecting coverage

Use focused tests during iteration. Implementation changes require focused
coverage of changed behavior and failure paths plus the complete affected
suites on the final candidate. A broader run can satisfy focused coverage
if its output confirms the selected cases ran. For a focused run, keep
the relevant interpreter and flags and replace the discovery arguments
with module names, for example `-v tests_analysis.test_batch_report`.

| Change or checkpoint | Minimum verification |
|---|---|
| Documentation-only design or procedures | Regression may be omitted when executable inputs are unchanged from the starting baseline and no new behavioral verification is claimed. Check inventory, whitespace, links, anchors, consistency and privacy. Consumed examples and templates count as inputs. |
| Formal acceptance closeout or unchanged publication | Apply the documentation checks above. Reuse results only with matching verification evidence and unchanged reviewed implementation and test SHA-256 fingerprints, runtime, dependencies and inputs. |
| Tests only | Run edited or new modules and affected consumers. For shared fixtures, mocks, oracles, test removals or discovery changes, run the complete affected suites and reconcile coverage. |
| Isolated analytical algorithm | Run the analytical suite. Include relevant reference models, boundary cases and downstream consumers. |
| Analytical reporting, serialization or visualization | Run the analytical suite. Check schema, privacy and that failures prevent completion. Exercise both reports for shared helpers. Inspect changed figures on synthetic data. |
| Application, collector, decoder or compressor internals | Run the application suite. Include affected CLI, session, recovery and failure paths. |
| Deployment or storage management | Run the application suite, including affected safety, locking, durability and readiness checks. Apply the runner rule above. |
| Parsing, configuration or validation confined to one component | Run its entire suite and cover each caller. For example, DOCSIS event parsing feeds coverage, occurrences and reports. |
| Contracts or integration across components | Run full regression and check both sides of the interface. Examples include writer/replay timestamps, session identity, JSONL, gzip and supplements, and TOML rules shared by collector, compressor and deployment. |
| Dependencies, packaging or runtime | Verify resolved dependencies, imports and entry points in the changed environment. Run each affected suite. Shared dependencies, shared runtime changes and packaging require full regression. |
| Significant integration milestone or release candidate | Require full regression before acceptance on the combined candidate, even for integration within one suite. Review cumulative changes since the last full run. |

### Evidence and escalation

Record the revision, fingerprints of uncommitted inputs, environment,
commands, counts, failures, errors and skips. Separate new runs from
retained evidence and identify its source revision or fingerprints.
Justify **each omitted suite** by impact and state remaining risks.
Prior passes cannot verify changed behavior. An unchanged closeout may
reuse matching checkpoint evidence but cannot fill a missing checkpoint.

Flag uncertain dependencies and unexpected failures, skips or discovery
changes to the operator. Preserve sanitized diagnostics, investigate and
expand coverage as needed. A passing retry alone cannot resolve a failure.
Hold acceptance and seek direction for unresolved issues or required
checks blocked by the environment or authorization limits.

Synthetic regression grants no authority for native acceptance, historical
replay, private data access, hardware tests, deployment or live operations.
These require separate explicit authorization. Benchmarks are outside
ordinary regression.

Isolated synthetic collector execution is permitted. Use temporary directories,
synthetic credentials and inputs, local SSH and tshark substitutes with no
real transport fallback, no network access and complete process and file cleanup.

Do not initiate live capture or access the gateway without explicit authorization.

## Security and privacy

Do not read, display, transmit, modify or commit the contents of:

- `secrets/`
- `captures/`
- `decoded/`
- `data/`
- `.env`
- SSH private keys

These locations may contain authentication keys, sensitive network information and private telemetry.

Request explicit authorization before accessing actual telemetry.

Do not install software on or modify the configuration of the UniFi gateway.

## Data preservation

Complete decoded Inform archives are the authoritative historical data source.

Derived databases and metrics must be rebuildable from the original archives.

Prioritize data integrity over storage efficiency.

Never silently discard telemetry or overwrite historical records.

Compression must be verified before removing original files.

## Operational precautions

A live collector may already be running in a tmux session.

Do not terminate, restart or interfere with an existing collector without explicit authorization.

Do not run multiple collectors against the same archive directory.

Use isolated synthetic directories for compressor CLI tests, including dry-run previews. Do not target live archives without explicit authorization and coordinated collector deployment.

## Phase 13 deployment constraints

Read `docs/deployment.md` and `docs/deployment-validation.md` before deployment work.
The systemd templates are blocked review drafts. Do not install, enable or bypass
their interlocks. Require explicit authorization for provisioning, service changes,
live tests and cutover. Confirm exclusive capture across hosts independently of
local locks. Keep Solstice history separate from the new Lagrange archive.

Require trustworthy UTC, correct mounted storage, archive freshness and capacity
checks before unattended use. Compression is manual, one authorized eligible
date at a time, retaining originals. No timer or automatic deletion.

## Current development priorities

1. Safe daily archive compression.
2. Automatic reconnection with backoff.
3. Stalled-stream watchdog.
4. Capture session identification.
5. Single-instance locking.
6. TOML configuration.
7. Raspberry Pi and systemd deployment.
8. Persistent DOCSIS event extraction and deduplication.
9. RF analytics and historical visualization.
