# Phase 12.1 — Standalone TOML configuration

The [loader](../uci_monitor/config.py) is implemented and tested independently.
**Neither application reads TOML yet.** Continue using the existing CLI options.
Phase 12.2 will introduce explicit configuration selection and CLI integration.

The [fictional example](../uci-monitor.example.toml) includes all 16 settings.
The repository ignores only the root local configuration name
`uci-monitor.toml` under the new rule. Keep deployment settings private
(recommended mode 0600). Keep the Inform key in a separate protected file.
Never put authentication material in TOML or commit local settings.

## Standalone API

The following example validates the tracked example without starting a collector
or accessing any archive or authentication file.

```python
from pathlib import Path
from uci_monitor.config import (
    load_config, resolve_collector_settings, resolve_compressor_settings,
)

overrides = load_config(Path("uci-monitor.example.toml"))
collector = resolve_collector_settings(overrides, {"count": 10})
compressor = resolve_compressor_settings(overrides, {"dry_run": True})
```

Loading requires standard-library `tomllib` (Python 3.11 or newer).
The project-wide Python minimum remains pending Raspberry Pi validation.
There is no file discovery. Only the explicitly selected file is opened.
The loader returns a read-only mapping of supplied settings keyed by existing
argument destinations. Use the resolvers to obtain validated, frozen settings.

The resolvers apply built-in defaults, then the shared document, then explicitly
supplied typed overrides. Omit unspecified override keys. Explicit zero and values
equal to built-in defaults both take precedence. For example, a CLI override
of `level=6` supersedes a file setting of 9. The file must be individually valid
even for settings overridden or unused by the selected application. Each
resolver checks its own cross-setting constraints after merging.

## File reference

All tables and keys are optional. Empty documents are valid. The compressor
requires an explicit archive directory from the file or an override.

| Table and key | Default | Type and constraints |
|---|---|---|
| `capture.gateway` | Existing collector gateway | String, SSH host or alias without whitespace or @ |
| `capture.interface` | `eth4` | String, remote tcpdump interface |
| `capture.mac` | Existing collector modem MAC | String, six colon-separated hexadecimal octets, either case |
| `capture.port` | 8080 | Integer from 1 through 65535, Inform TCP port |
| `capture.user` | `root` | String, SSH username without whitespace or @ |
| `authentication.key_file` | `secrets/uci_authkey` | String path to the separate hexadecimal Inform key file |
| `archive.directory` | Collector `data/telemetry`, compressor requires selection | String path shared by both applications |
| `reconnect.initial_delay_seconds` | 5 | Positive seconds |
| `reconnect.max_delay_seconds` | 60 | Positive seconds, at least the effective initial delay |
| `reconnect.reset_after_seconds` | 300 | Positive session seconds, also requires at least one accepted record |
| `reconnect.max_retries` | 0 | Nonnegative integer replacement budget, zero means unlimited |
| `watchdog.capture_idle_seconds` | 120 | Nonnegative monitored seconds without a complete nonblank line |
| `watchdog.accepted_record_seconds` | 300 | Nonnegative monitored seconds without an accepted record |
| `observation.gap_threshold_seconds` | 60 | Nonnegative decimal capture interval, strictly greater triggers a gap |
| `compression.grace_hours` | 24 | Nonnegative hours after the UTC day ends, representable as a duration |
| `compression.level` | 6 | Integer gzip level from 0 through 9 |

Capture strings must contain printable, nonblank text. Paths must be nonempty
and free of NUL. A relative TOML path starts at the directory of the selected
configuration pathname, even when that pathname is a symlink. Absolute paths
remain absolute. Defaults and explicit CLI paths keep working-directory
semantics even with a partial file. No home, variable or glob expansion occurs.
The loader preserves parent components and never resolves symlinks. Existing
operational ownership, permission and file-type checks remain necessary.

Time values accept finite TOML integers and floats. Booleans and quoted numbers
are rejected. TOML floats are parsed directly as `Decimal`. Supply exact decimal
or integer gap thresholds in typed overrides. No conversion to binary float
occurs for gap thresholds. Zero disables positive gaps while equal timestamps
and regressions remain observable. See [timestamp precision and monitored
time](telemetry-notes.md#phase-11-watchdogs-and-capture-gaps).

Each watchdog can be disabled with zero independently. Positive inputs retain
the one-nanosecond minimum even when float conversion would produce zero.
Retry delays must remain positive after conversion. The scheduled wait floor
remains one millisecond. Healthy sessions reset delay only. A positive grace
period must survive float conversion and fit Python's `timedelta` range.
Zero grace still requires a completed UTC day.

Unknown settings, invalid types, malformed documents and invalid effective
settings raise `ConfigurationError`. Diagnostics omit supplied values, unknown
names, paths and file contents. Do not log the overrides or raw parser exceptions.

## Operational boundaries

On Lagrange, the Raspberry Pi will connect directly to the UCG-Ultra over
Ethernet. There is no UPS. Preserve archiving, file and directory synchronization
and unlimited reconnection by default. Original removal always requires explicit
operator selection. This module performs no archival or destructive actions.

Count limits, disabling archiving, disabling synchronization, disabling
reconnection, date selection, dry runs, verbose output and original removal
remain CLI-only. Retention is deferred to Phase 12.3.

Phase 12.2 must review SSH destination construction, remote shell quoting,
option-like values and shell-sensitive arguments before applying file settings
to commands. File validation alone does not establish safe command construction.
Preserve existing help and abbreviation behavior, distinguish omitted options
from supplied defaults, and report configuration errors before operational
access. Keep the shared defaults synchronized with the current parsers until
integration establishes a single source of defaults.
