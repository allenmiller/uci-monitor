# UCI Monitor

A persistent telemetry collection and diagnostic monitoring system for the Ubiquiti UniFi Cable Internet (UCI) DOCSIS cable modem.

## Overview

UCI Monitor captures, decrypts and archives the Inform messages exchanged between a UCI cable modem and its UniFi gateway.

The primary motivation is to preserve DOCSIS event logs and RF channel statistics that would otherwise be lost due to the modem's limited historical logging capabilities.

The collected telemetry provides a foundation for long-term monitoring, connectivity troubleshooting and identifying potential cable Internet service impairments.

No additional software is required on the UniFi gateway.

## Project status

**Under active development.**

Continuous telemetry collection, authenticated Inform decoding and persistent local archiving are implemented and validated.

The intended production environment is a Raspberry Pi running an unattended monitoring service.

### Implemented capabilities

- Remote packet capture using the gateway's native `tcpdump`.
- Continuous packet streaming over SSH.
- Automatic capture reconnection with bounded exponential backoff.
- HTTP extraction and TCP reassembly using `tshark`.
- AES-GCM authentication and decryption of Inform messages.
- Zlib payload decompression.
- Complete JSON telemetry preservation.
- Daily UTC-based JSONL archives with one append-only supplement per compressed date.
- Persistent storage across collector restarts.
- Missing newline repair and private preservation of ambiguous archive tails.
- Restrictive archive file permissions.
- Exclusive writer ownership per archive directory and locks for open UTC dates.
- Verified gzip preparation, atomic publication and recovery under a daily lock.
- Standalone compressor with UTC date discovery and a read-only preview.
- Automated unit and regression testing.

### Planned capabilities

- Controlled validation of compression on the deployment host.
- Stalled-stream watchdog.
- TOML-based configuration.
- Raspberry Pi and systemd deployment.
- Persistent DOCSIS event extraction and deduplication.
- Capture and event log gap detection.
- Historical RF channel statistics and error rate analysis.
- Historical visualization and diagnostic reporting.

## Architecture

```text
┌──────────────────────┐
│ Ubiquiti UCI Modem   │
└──────────┬───────────┘
           │
           │ UniFi Inform messages
           │ HTTP / TCP 8080
           ▼
┌──────────────────────┐
│ UniFi Gateway        │
│ Native tcpdump       │
└──────────┬───────────┘
           │
           │ SSH / PCAP stream
           ▼
┌──────────────────────┐
│ Monitoring Host      │
│                      │
│ tshark               │
│     │                │
│ Inform decoder       │
│     │                │
│ Telemetry archive    │
└──────────┬───────────┘
           │
           │ Historical telemetry
           ▼
┌──────────────────────┐
│ Analysis (planned)   │
│                      │
│ DOCSIS event DB      │
│ RF statistics       │
│ Visualization        │
└──────────────────────┘
```

The monitoring host performs all packet processing, decryption, storage and analysis.

Complete decoded Inform archives are the authoritative historical data source. Derived databases, metrics and reports should be rebuildable from these archives.

## Requirements

### Monitoring host

- macOS or Linux
- Python 3
- OpenSSH client
- Wireshark command-line utility (`tshark`)
- Python `cryptography` package
- Sufficient local storage for telemetry archives

Development and initial validation have been performed on macOS using Python 3.15.3 and TShark 5.0.0. The minimum supported Python version remains pending Raspberry Pi validation.

### UniFi environment

- Ubiquiti UCI cable modem
- Compatible UniFi gateway
- SSH access to the gateway
- Native `tcpdump` utility on the gateway
- UCI-specific Inform authentication key

The initial implementation has been validated against a UniFi Cloud Gateway Ultra.

Compatibility with other gateway models and firmware versions has not yet been established.

## Installation

Clone the repository:

```bash
git clone git@github.com:allenmiller/uci-monitor.git
cd uci-monitor
```

Create and activate a Python virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Install Python dependencies:

```bash
python -m pip install -r requirements.txt
```

Verify that the required external utilities are available:

```bash
command -v ssh
command -v tshark
```

### Authentication key

The collector requires the device-specific UCI Inform authentication key.

Store the key as a 32-character hexadecimal string in:

```text
secrets/uci_authkey
```

Protect the key directory and file:

```bash
chmod 700 secrets
chmod 600 secrets/uci_authkey
```

Never commit the authentication key to version control.

The [authentication key notes](docs/project-status.md#6-authentication-key) describe the key format and investigation findings. A complete retrieval procedure is not documented.

## Usage

### Offline packet capture decoding

Decode a previously collected PCAP file:

```bash
python decode_inform.py captures/uci-inform.pcap
```

Decoded Inform documents are written to the `decoded/` directory.

### Continuous telemetry collection

Run the live collector:

```bash
python collect_inform.py \
    --gateway GATEWAY_HOSTNAME \
    --interface CAPTURE_INTERFACE \
    --mac UCI_MANAGEMENT_MAC
```

Replace the gateway hostname, capture interface and modem management MAC address with the appropriate values for your environment.

The collector reconnects automatically after unexpected capture EOF. The count limit applies to accepted records across the whole invocation. A connected but silent pipeline can remain stalled indefinitely. Inactivity detection is planned for Phase 11.

For a limited collection test:

```bash
python collect_inform.py --count 5
```

To display all available collector options:

```bash
python collect_inform.py --help
```

### Reconnection and shutdown

| Option | Default | Meaning |
|---|---:|---|
| `--no-reconnect` | Off | Exit on the first transport loss |
| `--retry-initial-delay` | 5 s | First delay and delay after a healthy session |
| `--retry-max-delay` | 60 s | Upper bound, at least the initial delay |
| `--retry-reset-after` | 300 s | Minimum session duration to reset the delay, also requiring one accepted record |
| `--max-retries` | 0 | Replacement pipelines allowed over the entire invocation. Zero allows unlimited retries |

Delays and the reset threshold must be positive finite seconds. Scheduled waits have a 1 ms floor even for smaller configured maxima, so rounding cannot turn a tiny delay into an immediate retry. Consecutive short or empty sessions produce delays of 5, 10, 20, 40, 60, 60 seconds by default, without jitter. A healthy session resets the next delay only. With `--max-retries 2`, at most three pipelines can start including the initial attempt.

SSH disconnects, gateway unavailability and remote tcpdump termination normally surface as unexpected EOF. SSH status 255 can also indicate persistent configuration or authentication trouble. It remains retryable without parsing SSH diagnostics. Use a finite retry limit or `--no-reconnect` when troubleshooting. Missing local executables, local launch or cleanup failures, invalid Inform keys, collector lock contention, storage failures and unexpected program errors stop collection.

An incompatible tshark can start and immediately exit. The [tshark manual](https://www.wireshark.org/docs/man-pages/tshark.html) provides no portable exit-code rule for distinguishing this from truncated upstream input. Either child can still be running at EOF. Ambiguous EOF remains retryable, even with a nonzero tshark status. A persistent misconfiguration can therefore retry indefinitely with default settings. Startup reports the interface, port and archive sync mode. Gateway, modem MAC and local paths are omitted for privacy.

During backoff the collector keeps directory ownership and closes the active archive. The next accepted record reopens its UTC date under the daily lock, including supplemental routing if the date was compressed while disconnected. UTC diagnostics distinguish scheduled retries, session starts and first accepted records. The summary counts actual replacement attempts separately from transport losses and rejected records.

Ctrl-C and SIGTERM request orderly shutdown. While a compressor owns the date lock, the collector checks for shutdown between attempts about every 100 ms. Cancellation reports the pending record as unarchived and unaccepted. Once acquired, the lock protects recovery and append through completion. Child cleanup allows each process five seconds after termination and another five after kill. Failure to confirm reaping stops collection. In-flight archive work and child cleanup can delay exit. Successful count completion or intentional shutdown, even before the first record, exits 0 if there were no record failures. A recovered disconnect alone does not cause failure. Rejected records still produce final status 1, as do fatal errors, exhausted retries and transport loss with reconnect disabled. Invalid arguments exit 2.

### Telemetry archives

By default, decoded telemetry is stored in:

```text
data/telemetry/
```

Archives are organized by UTC capture date:

```text
inform-2026-12-15.jsonl
inform-2026-12-16.jsonl
```

Each line contains a complete JSON record with three primary components:

| Component | Contents |
|---|---|
| `capture` | Packet timestamp, frame number, TCP stream and live collection identifiers |
| `header` | Decoded Inform protocol header |
| `document` | Complete decoded Inform telemetry |

New live records include `capture.collector_id` for the collector invocation, `capture.session_id` for the capture pipeline and `capture.session_sequence` starting at 1 for accepted records within that pipeline. Both IDs are canonical UUIDv4 strings. The IDs stay fixed and numbering continues across UTC midnight. Older archives and offline decoding remain valid without these fields. See [capture identity](docs/telemetry-notes.md#live-capture-identity).

The collector appends to existing daily archives and synchronizes records to disk by default.

Use a private local archive directory owned by the effective user with mode `0700`. The writer creates missing archive directories and rejects unsafe existing directories without changing their permissions. Daily files must be singly linked regular files. Keep parent directories trusted.

On reopening a daily archive, the writer restores a missing newline on a complete telemetry record. It saves an ambiguous tail byte for byte in a private `inform-YYYY-MM-DD.jsonl.recovery-<random>.bin` file before truncating the archive. Treat these files as sensitive telemetry and retain them for manual review. An interrupted attempt can leave an incomplete or duplicate copy.

By default the writer flushes and synchronizes records, repairs and recovery copies, and synchronizes the directory on daily open and after recovery file creation. `--no-fsync` still flushes writes but skips all of these synchronization calls. A power loss can then lose both a tail and its recovery copy. See [recovery and durability](docs/project-status.md#recovery-and-durability).

The [compression library](docs/project-status.md#atomic-publication-and-recovery) publishes or recovers one explicit UTC date under the daily lock. It waits 24 hours after the end of the UTC day by default, never overwrites a final gzip and retains the original unless removal is explicitly requested. The collector does not run compression.

When a final gzip exists, the writer sends later arrivals for that UTC date to `inform-YYYY-MM-DD.late.jsonl`. It leaves the gzip and any retained original untouched. The supplement remains uncompressed and is reused across restarts. A supplement without its gzip stops writing for that date. Preserve the files for inspection.

For replay, read one base copy per date and then the supplement, if present. Prefer the verified gzip when the original was retained. See [supplemental archives](docs/project-status.md#supplemental-archives) for conflict handling and timestamp precision.

**Synthetic testing only.** The running pre-upgrade collector does not participate in locking. Live publication still requires a coordinated upgrade and separate authorization.

An archiving collector claims the directory before starting capture. A competing writer exits with an error. The writer holds a separate lock on the open daily file until it closes. Leave the hidden lock files in place. The `--no-archive` option skips archive setup and locking.

Older collectors do not honor these advisory locks. Never start a second collector against a directory used by an older process.

### Standalone archive compressor

Use only isolated synthetic fixtures until a coordinated collector upgrade and controlled live validation are authorized. The examples assume an existing private directory named `synthetic-archives` owned by the caller with mode `0700`. The command never creates the directory or repairs its permissions.

```bash
.venv/bin/python compress_archives.py --help
.venv/bin/python compress_archives.py --archive-dir ./synthetic-archives --dry-run
.venv/bin/python compress_archives.py --archive-dir ./synthetic-archives --date 2020-01-01 --verbose
.venv/bin/python compress_archives.py --archive-dir ./synthetic-archives --date 2020-01-01 --remove-original
```

| Option | Behavior |
|---|---|
| `--archive-dir PATH` | Required. No default location |
| `--date YYYY-MM-DD` | Select one UTC date. Otherwise process discovered dates oldest first |
| `--dry-run` | Advisory metadata preview without locks, changes or content verification |
| `--remove-original` | Explicitly remove verified base JSONL after successful publication or recovery. Default keeps it |
| `--grace-hours HOURS` | Finite nonnegative hours after the day ends, default 24. Current and future dates remain excluded |
| `--level LEVEL` | Gzip level 0–9 for new copies, default 6 |
| `--verbose` | Show settings, completed operation sizes and sanitized causes for uncertain removals |

Discovery considers exact daily JSONL, gzip and supplemental names. Preview cannot establish lock availability, valid record boundaries, gzip integrity or equality. A real operation rechecks the date under the writer's lock. Gzip-only entries are reported without verifying their contents. Keep supplemental files and recovery binaries for independent replay and inspection.

The summary measures logical bytes for completed operations. `new_gzip` counts newly published copies and `existing_gzip` counts pre-existing gzip files. `net_change` is new gzip bytes minus confirmed original bytes removed. A positive value means growth. Retained originals produce no removal credit. Failed or uncertain operations are excluded, so the total may differ from the actual change on disk.

Exit codes are 0 for success and ordinary skips, 1 for conflicts, operational errors or an explicitly requested missing date, 2 for invalid arguments and 130 for interruption. Ordinary date errors allow later dates to proceed. If removal is uncertain, the batch stops. Inspect the affected files before retrying. See [batch processing](docs/project-status.md#batch-processing) for details.

## Available telemetry

The decoded Inform documents contain approximately 70 top-level fields, including:

| Field | Description |
|---|---|
| `ev_log_docsis` | DOCSIS event log |
| `ev_log_unifi` | UniFi event log |
| `ds_table` | Downstream SC-QAM statistics |
| `us_table` | Upstream SC-QAM statistics |
| `ofdm_table` | Downstream OFDM statistics |
| `ofdma_table` | Upstream OFDMA statistics |
| `ci_state_table` | Cable interface state |
| `sys_stats` | System statistics |
| `uptime` | Modem uptime |

Complete telemetry is retained rather than limiting collection to a predefined set of metrics.

## Repository structure

```text
uci-monitor/
├── AGENTS.md
├── README.md
├── requirements.txt
├── decode_inform.py
├── collect_inform.py
├── compress_archives.py
├── uci_monitor/
│   ├── __init__.py
│   ├── decoder.py
│   ├── capture.py
│   ├── compression.py
│   ├── filesystem.py
│   ├── locking.py
│   └── storage.py
├── tests/
│   ├── test_decoder.py
│   ├── test_capture.py
│   ├── test_compression.py
│   ├── test_compressor_cli.py
│   ├── test_durability.py
│   ├── test_locking.py
│   ├── test_publication.py
│   ├── test_reconnect.py
│   ├── test_sessions.py
│   ├── test_storage.py
│   ├── test_supplemental.py
│   └── test_writer_locking.py
└── docs/
    ├── project-status.md
    └── telemetry-notes.md
```

Local working directories excluded from version control include:

```text
.venv/
secrets/
captures/
decoded/
data/
```

## Development

Activate the virtual environment:

```bash
source .venv/bin/activate
```

Run the complete automated test suite:

```bash
python -m unittest discover -s tests -v
```

Development principles:

- Prioritize reliability and data integrity.
- Preserve complete original telemetry.
- Keep capture, decoding, storage and analysis logically separated.
- Make incremental, independently testable changes.
- Use synthetic telemetry for automated tests.
- Maintain compatibility with macOS and Linux.
- Avoid unnecessary dependencies.
- Avoid modifying the UniFi gateway.

## Documentation

- [Project status](docs/project-status.md) — implementation status, validated milestones, architectural decisions and development roadmap.
- [Telemetry notes](docs/telemetry-notes.md) — protocol investigation, DOCSIS event behavior and RF telemetry observations.

## Security and privacy

Decoded Inform messages may contain sensitive device identifiers, network information and authentication-related tokens.

Authentication keys, packet captures, decoded telemetry and historical archives must not be committed to version control.

Git exclusions are not a substitute for appropriate filesystem permissions and access controls.

The collector requires privileged SSH access to the UniFi gateway. Protect SSH credentials and restrict access to the monitoring host.

## Related projects

The following projects provided useful references during the Inform protocol investigation:

- [uci-inform-exporter](https://gitlab.com/robry84/uci-inform-exporter)
- [NetworkOptimizer](https://github.com/Ozark-Connect/NetworkOptimizer)

## Disclaimer

This is an independent project and is not affiliated with or endorsed by Ubiquiti.

The UniFi Inform protocol and telemetry formats may change with firmware or controller updates.

The project is under active development and is not yet intended for unattended production use.
