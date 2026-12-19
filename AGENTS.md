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
- Run the complete test suite after modifications.
- Update project documentation after significant milestones.
- Explain architectural decisions and tradeoffs.
- Do not commit or push changes without explicit authorization.
- Save review patches in the repository root by default. Keep them unstaged
  and out of commits unless explicitly requested.

## Testing

Run the complete test suite using:

```bash
.venv/bin/python -m unittest discover -s tests -v
```

The baseline is 1,158 tests (338 through Phase 12.2 and 820 deployment tests).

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
