# Phase 13 — Permanent Collector Deployment

**Phase 13.1 specification complete.** Both service templates remain blocked
drafts. Neither has been installed or validated on Linux.
Lagrange will collect over wired Ethernet directly from the UCG-Ultra.
Solstice remains the development, analysis and fallback host. Use the
[acceptance checklist](deployment-validation.md) to decide when to proceed.
This document grants no access to either host, the gateway or private files.

## Initial Lagrange inventory

The operator performed a read-only inventory on December 17, 2026. This
portion of Phase 13.3 was brought forward to inform readiness design.
The observations below describe the host at inspection time. Production
service behavior remains unvalidated.

| Area | Observations |
|---|---|
| Hardware | Raspberry Pi 4 Model B Rev 1.5, AArch64, four Cortex-A72 cores, maximum 1.8 GHz |
| Memory | 4 GB nominal, 3.7 GiB visible, approximately 3.3 GiB available |
| Operating conditions | About three days of uptime, negligible load, 31.1 °C, `vcgencmd get_throttled` returned `0x0` |
| Platform | Debian GNU/Linux 13.8 (Trixie), kernel `6.18.65+rpt-rpi-v8`, systemd 257.13 |
| Runtime | Python 3.13.5, OpenSSH 10.0p2, local tcpdump installed. No tshark found in PATH. Virtual environment support and native `cryptography` installation remain unverified. |
| Storage | Approximately 32 GB SD/MMC boot media. The 29.3 GiB ext4 root partition was mounted `rw,noatime` with about 20.1 GiB available, 1.73 million free inodes and 9% inode utilization. No dedicated telemetry device was attached. |
| Power | Intermittently unreliable household power, no UPS installed |

**Routing.** Active `eth0` connects directly to the UCG-Ultra. Active
`wlan0` provides management access. Both use DHCP on separate IPv4 subnets.
Default route metrics were 100 for Ethernet and 600 for Wi-Fi. The kernel
selected Ethernet for the intended gateway IPv4 destination. No custom
policy routing was observed. Ethernet had IPv6 ULA and link-local connectivity
with no IPv6 default route observed. The operator verified ordinary SSH
from Lagrange to the gateway. Service-account authentication and the actual
capture pipeline remain untested.

**Time.** No hardware RTC was detected. The system reported synchronization
and active NTP using an external Debian pool source at stratum 2. The poll
interval was 34 minutes 8 seconds, offset +777 microseconds, jitter 1.180 ms
and frequency correction −10.200 ppm. This sample establishes neither a
clock accuracy guarantee nor a holdover bound.

### Design implications for review

- **Phase 13.2.2.** Support explicit identification of either root-backed
  storage or a dedicated mount. A missing dedicated device must block
  startup without falling back to root. Current free space appears adequate
  for isolated tests. At 69 MB/day raw and the [observed 44.97:1 ratio](project-status.md#historical-compression-validation),
  retaining originals and gzip copies needs about 26 GB/year before overhead.
  That exceeds the available space. Evaluate write endurance and a dedicated
  USB 3 SSD before permanent deployment.
- **Phase 13.2.3.** Distinguish synchronized operation, bounded holdover,
  cold boot without trusted time and clock discontinuities. Allow for the
  observed 34-minute 8-second polling interval when evaluating freshness.
  Evaluate a battery-backed RTC for cold starts during simultaneous power
  and WAN outages.
- **Resilience.** Evaluate UPS protection for the UCI, UCG and Lagrange
  together. Verify that wired collection can continue independently of
  Wi-Fi, WAN service, Solstice and VPN connectivity. Route metrics alone
  do not demonstrate automatic Wi-Fi failover.

## Boundaries and layout

One unprivileged system account and private primary group, both named
`uci-monitor`, run two independent services. Give the account a non-login shell,
no sudo, no supplementary capture privileges and the home below. SSH streams
remote tcpdump output to local tshark on stdin. Only the gateway needs capture
rights. Do not change the gateway as part of installation.

| Path | Owner and mode | Purpose |
|---|---|---|
| `/opt/uci-monitor/releases/<release-id>/` | root:root 0755 | Immutable source, files 0644, executable bits where required, native root-managed `.venv` |
| `/opt/uci-monitor/current` | root-managed symlink | Select one complete release |
| `/etc/uci-monitor/` and its `credentials/` and `ssh/` | root:uci-monitor 0750 | Trusted configuration directories |
| `/etc/uci-monitor/uci-monitor.toml` | root:uci-monitor 0640 | Shared explicit configuration |
| `/etc/uci-monitor/credentials/inform.key` | root:uci-monitor 0640 | Inform key only |
| `/etc/uci-monitor/ssh/known_hosts` | root:uci-monitor 0640 | Independently verified gateway host key |
| `/var/lib/uci-monitor/` | root:uci-monitor 0750 | Prevent service creation of missing archive roots |
| `/var/lib/uci-monitor/home/` and `.ssh/` inside it | uci-monitor:uci-monitor 0700 | Account home and SSH client files |
| `~/.ssh/config` and `~/.ssh/id_ed25519` | uci-monitor:uci-monitor 0600 | Dedicated client policy and identity |
| `/var/lib/uci-monitor/telemetry/` | uci-monitor:uci-monitor **0700** | New private local archive, files 0600 |

Use umask 0077. Keep only the service account in its group. The TOML loader and
[decoder](../uci_monitor/decoder.py) read files without enforcing ownership.
The decoder requires 16 bytes after hex decoding. Root-owned 0640 supports
service reads and administrative replacement. Root-owned 0600 would block
the service. Keep the SSH identity owner-only and validate client permissions
separately. The [archive check](../uci_monitor/filesystem.py) requires the
effective UID and exactly 0700. A root-owned or group-shared archive fails.
The compressor therefore shares the UID but its proposed unit masks the key
directory and service home and isolates networking. This does not create a
separate security principal. Protect the whole account and restrict journal access.

## Manual installation and provisioning

These are future steps after authorization. Recheck the inventory and confirm
storage, power supply, package sources and supported unit directives before installation.

1. Select a reviewed commit available to the installer. Record revision and
   package provenance. Transfer only release files, excluding local data,
   configuration, credentials, virtual environments and review patches.
2. Install a supported native Python with venv, OpenSSH client and tshark.
   TOML needs Python 3.11 or newer. Verify the pinned `cryptography` package
   in [requirements.txt](../requirements.txt) on the actual ARM platform.
   Build the venv at its final release path. Keep analysis dependencies separate.
   Verify binaries against the draft PATH. Do not copy a macOS environment.
3. Create the account and layout, verify the intended volume first, then create
   the archive there and synchronize new directories and parents. Use an empty
   production archive. Keep Solstice originals and verified copies independent.
4. Complete synthetic commissioning before provisioning real credentials.
   Provision a dedicated Lagrange identity separately under approval. Verify
   the gateway fingerprint through an independent trusted channel. Require
   strict host checking, explicit known-hosts and identity files, identities
   only, public-key batch authentication, no agent forwarding or password
   fallback. Verify effective SSH policy as the service user. A changed host
   key requires investigation, never automatic acceptance. Decide how to allow
   unattended key use after reboot without relying on an operator's agent.
5. Provision the Inform key through an authorized private channel. Use the
   [configuration reference](configuration.md) to set all site-specific values,
   including the remote username, and absolute key and archive paths. Do not
   use source defaults as site configuration. Protect staging files from first
   creation. Never place secrets in arguments, unit files, Git or reports.
6. Only after readiness gates and service validation are approved, install
   reviewed units as root-owned 0644 files under `/etc/systemd/system/`, reload
   systemd and follow the cutover checklist. Leave boot activation off until
   acceptance. The manual compressor has no installation target or timer.

## Deployment policy and configuration checks

Phase 13.2.1 provides a [library](../uci_monitor/deployment.py) for configuration
consistency only. Provision a separate root-managed policy at
`/etc/uci-monitor/deployment.toml` (proposed root:uci-monitor, 0640).
The [fictional example](../deployment/deployment.example.toml) contains the
entire schema. The sole required string, `storage.archive_directory`, independently
defines the intended archive location. Unknown sections and keys fail validation.
Keep application settings in the existing application TOML.

Call `check_configuration(role, config_path, policy_path)` with a `Role` and
two explicit absolute file names. It reads each selected document once.
No CLI overrides are applied. Both roles use the shared application parser
and require explicit `archive.directory` matching the policy. The compressor
uses its own resolver without requiring collector settings or access to keys.
Shared field syntax and scalar validation still apply to both roles.

The collector also resolves both applications and requires their effective
archive paths to agree. Specify `gateway`, `interface`, `port`, `mac` and
`user` under `capture`, plus `authentication.key_file`. An explicit value
equal to a default qualifies. Inherited site values do not. Timing and
compression defaults remain available.

For unattended collection, the resolved `reconnect.max_retries` must be
zero (unlimited). Both `watchdog.capture_idle_seconds` and
`watchdog.accepted_record_seconds` must be positive. The defaults satisfy
all three requirements. Each violation independently blocks collector
readiness and requires operator correction. These deployment checks leave
the compressor and ordinary CLI settings unchanged.

Use absolute POSIX paths for selections, archive and collector key. Root,
empty components, trailing separators, dot and parent components and
nonprintable characters are rejected. Pass original strings for selections
to retain spelling that Path objects may already have normalized. The checks
inspect raw TOML paths before rebasing and compare paths lexically. They
do not inspect credentials, probe the archive, resolve storage aliases or
verify ownership, systemd arguments or mount identity. These remain separate
deployment checks. Ordinary application CLI path rules are unchanged.

Each immutable check carries a stable reason code, readiness and retry
disposition. Reports retain individual results including duplicates in
deterministic order. Blocked outranks unknown, then ready. Operator action
outranks automatic retry, then none. Invalid or unreadable configuration
requires correction even alongside temporary unavailability. Diagnostics
omit document values and paths. Ready covers only the checks supplied.
No process exit mapping or permission to start follows from this report.

### Contracts for later review

- Persistent administrative inhibition must survive reboot and power loss.
  Only explicit clearance can resume collection. A review deadline may warn
  but never clears inhibition. Reserve `/run/uci-monitor/` for volatile
  observations. Losing them cannot establish administrative permission.
- Distinguish trusted time, bounded holdover, unavailable evidence and
  significant discontinuities. Inhibit compression whenever eligibility
  is uncertain. Clock sources, uncertainty bounds, storage identity and
  collector response to major clock steps await further measurements and review.
- Separate observed archive activity, confirmed successful acceptance
  and inferred health. Creation or modification time alone cannot prove
  acceptance. Freshness and capacity require independent assessment.

## Startup and recovery policy

Review templates for the [collector](../deployment/systemd/uci-monitor.service.in)
and [manual compressor](../deployment/systemd/uci-monitor-compress@.service.in)
use a deliberate `ExecCondition=/usr/bin/false` block. On supporting systemd
versions this skips execution without reporting a service failure. **Do not
install these drafts or just remove the block.** Older managers might ignore
unknown directives. Replace it only with verified readiness controls for both
services. Phase 13.1 supplies no preflight executable.

- **Clock.** Network and time targets express ordering. Require a measured
  bound on UTC error from a trusted local time source or battery-backed RTC
  with known drift and recent calibration. Verify source health, age and offset
  at boot and after large time steps. Agree on tolerances after measuring clock behavior.
  A plausible saved timestamp alone cannot establish elapsed outage time.
  When uncertain, hold both services and surface the reason. Recheck locally
  without requiring public Internet access. Clock errors can misdate records
  or prematurely qualify archives.
- **Storage.** Compare the effective configured path and actual backing mount
  with the approved deployment inventory. For dedicated storage require the
  exact mountpoint, filesystem UUID or equivalent stable identity, expected
  filesystem type and writable state. Check ownership, mode, free bytes and
  inodes. Keep the underlying unmounted directory root-owned and unwritable
  by the service. Do not create a fallback archive. Test mount loss and bind
  the units to the required mount lifecycle where applicable. Ordering via
  `RequiresMountsFor` alone cannot detect the wrong volume. For shared root
  storage explicitly record that choice and check the backing filesystem.
- **Retry.** A candidate is `Restart=on-failure` every 120 seconds with start
  limiting disabled and `RestartPreventExitStatus=2` for invalid configuration
  reported by the main CLI. Short outages already retry inside the collector.
  Sustained process retries avoid exhausting a five-start budget during a long
  outage. They can also repeat failing writes, lock conflicts or bad key loads
  indefinitely. Exit 1 combines several such failures. Evaluate a finite budget
  with explicit operator recovery against slow retries plus independent alerts.
  Keep configuration errors distinct from transient readiness failures. Skipped
  conditions, failed mount dependencies and pre-start failures do not all follow
  main-process restart rules. Require a tested reactivation path after clock or
  mount recovery. Policy and delays remain provisional.
- **Shutdown.** Test SIGTERM to the main process first with mixed kill mode,
  allowing cooperative child cleanup, flush and lock release before systemd
  escalation. The draft allows 60 seconds against two bounded five-second
  waits per child plus storage time. A hung filesystem can exceed this.
  Check for children in separate sessions. Intentional service stops must stay
  stopped. Check the application summary because prior record rejections can
  produce exit 1 even during requested shutdown.
- **Isolation and logs.** Validate read-only system paths, writable telemetry,
  private temporary storage, disabled core dumps, no extra capabilities,
  SSH home discovery, tshark profile access and compressor path masking on
  Linux. Bound journal use and review inherited subprocess stderr privately.
  Confirm logs remain useful after reboot without exposing site details.

## Timing and health

Keep [current settings](configuration.md#file-reference) initially. The roughly
22-second cadence and the [Solstice run](project-status.md#solstice-shutdown)
are observations, not reporting guarantees. That run provides no recovery timing.

| Setting | Current and proposed | Rationale |
|---|---|---|
| Transport retry | 5, 10, 20, 40, then 60 s indefinitely | Tolerate extended gateway reboot without rapid attempts |
| Delay reset | 300 s and at least one accepted record | Avoid repeated short-session resets |
| Idle / accepted watchdogs | 120 / 300 s | About 5 / 14 typical intervals, independent monitored time |
| Positive gap threshold | Strictly over 60 s | About 2.7 typical intervals, diagnostic only |
| SSH connect / keepalive | 10 s / 15 s, count 3 | Verify on real transport, no guaranteed detection time |
| Compression | Level 6, 24 h after UTC day end | Solstice succeeded in 0.234 s, Pi runtime unknown |

**Before unattended use**, require an independent local check of recent successful
appends, service state, restart count, free space, inodes and storage errors.
A running process can be retrying or blocked in filesystem I/O. Cross-check
growth of the active base or supplement across UTC rollover against advancing
accepted-record diagnostics. A modification time alone can reflect recovery.
Trial warning after 120 seconds without progress and escalation after 300 seconds,
using monotonic time and separate startup and planned-stop handling. Distinguish
stale collection from an unavailable health check. Define who receives and
acknowledges warnings before commissioning. No monitoring framework is included.

Budget roughly 69 MB/day raw, about 26 GB/year with retained gzip copies,
before journal, scratch, supplement and growth allowances. Compression adds disk
usage while originals are retained. Measure actual trends, CPU, memory, storage
latency and temperature. Trial a 20% free-space warning plus projected days
remaining and a critical reserve for continued writes. Defer compression when
headroom is inadequate. Escalate rather than deleting. Storage medium, thresholds,
RTC and UPS choices remain provisional. Without a UPS, fsync reduces risk but
cannot guarantee controller or media survival.

## Manual compression and future scheduling

After authorization, preview one explicit eligible UTC date with the same
configuration and `--dry-run`. Review before starting the matching manual
`uci-monitor-compress@YYYY-MM-DD.service` instance. Its `--date=%i` selects one
canonical date. Never add original removal. Inspect the action and counts since
a busy or ineligible skip can exit successfully. Verify the retained original
and independently decompress and compare SHA-256, byte count and complete
record count. Check concurrent collection. Do not stop the writer for compression.

The collector holds directory ownership across reconnects and releases its
daily lock during backoff. The compressor takes the same nonblocking date lock,
rechecks eligibility and publishes without overwrite. Later records for a
published date go to the append-only supplement. Keep stable lock files in place.

An unrestricted run revisits retained pairs. The [recovery path](../uci_monitor/compression.py)
hashes the original, decompresses the gzip and synchronizes verified state again.
After one year this could reread about 25 GB of originals per batch. Before any
timer, review bounded pending-date selection, missed runs, busy-date retries and
a separate integrity audit. Preserve conflict detection, source identity checks,
full verification and interrupted two-link publication recovery. File existence
alone cannot certify completion. Scheduling and Phase 12.3 retention stay deferred.

## Changes and rollback

- **Upgrade.** Prepare and test a new release beside the current one. Verify
  schema and config compatibility, record the previous release and ensure no
  compression is in progress. Stop the collector gracefully and check for
  surviving processes and open files. Atomically replace the selection symlink
  in its parent and sync the parent. Reload systemd if units changed. Restart
  under observation and verify new identities, archive growth and existing bytes.
- **Configuration replacement.** Validate a protected same-directory candidate
  with both resolvers and the service account's access rights. Preserve the
  previous file privately. Flush and fsync the candidate, atomically replace
  the destination and sync the parent. Quiesce both applications for related
  key and configuration changes. Restart deliberately. There is no live reload.
- **Rollback.** Stop failed services and prevent automatic reactivation.
  Restore the previous compatible release, units and configuration using the
  same procedure. Preserve every archive written by either version. If history
  or formats are incompatible, stop for review. For host fallback follow the
  [single-writer procedure](deployment-validation.md#cutover-and-host-rollback).
