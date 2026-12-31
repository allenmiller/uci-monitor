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

## Hardware and resilience plan

The selections below include the December 19 nondestructive inventory and
the [December 24–30 hardware checkpoints](lagrange-hardware.md). Lagrange runs
headless over SSH. [Hardware commissioning](deployment-validation.md#hardware-commissioning)
and failover validation remain pending.

| Component | Selection | Status |
|---|---|---|
| Computer | Raspberry Pi 4 Model B Rev 1.5, 4 GB | Existing |
| Boot storage | SanDisk High Endurance 64 GB microSD | [Migration accepted with qualifications](lagrange-hardware.md#december-30-commissioning). Original 32 GB preserved. 16 GB [independent recovery without the SSD](lagrange-hardware.md#december-27-independent-recovery) passed with qualifications |
| RTC | Adafruit PiRTC DS3231, product 4282, $15.95 | Installed. Ten-minute unpowered retention passed with NTP disabled |
| Telemetry SSD | Crucial BX500 240 GB, CT240BX500SSD1 | Nondestructive characterization complete, unmounted |
| USB 3 SATA adapter | StarTech USB3S2SAT3CB | 5 Gbps UAS, explicit SAT for SMART |
| UPS | CyberPower CST1500SUC, 1500 VA / 900 W | Local NUT and Home Assistant telemetry operating |
| Cellular backup | UniFi UTR and Verizon-connected iPhone | Existing, failover unconfigured and untested |

### Telemetry storage

**H3 design approved. Execution on hold.** Use GPT with one Linux
filesystem partition at LBA 2,048 through 468,860,927 inclusive on the
reviewed 468,862,128-sector disk (512 bytes per sector). The start and
exclusive end are MiB aligned. Use ext4 with 4 KiB blocks, an internal
journal, eager inode-table and journal
initialization, 1% privileged blocks, default write barriers and no
discard at creation or in use. Finish H3 unmounted. The 20% operating
margin below is separate from privileged blocks. Base available-space
decisions on unprivileged availability without deducting that 1% again.

The H5 proposal is to mount by filesystem UUID at `/var/lib/uci-monitor/telemetry`
with `noatime,nodev,nosuid,noexec`. Review the [absence and timeout
policy](native-storage-acceptance.md#boot-without-the-ssd) separately.
[Leave discard disabled](lagrange-hardware.md#december-25-ssd-characterization)
pending controlled qualification. TRIM qualification can be deferred for the
anticipated low-write-volume workload. Retain UAS, write-back caching and
the default I/O scheduler and read-ahead. Keep archive fsync enabled, retain
original archives and disable automatic deletion. Neither journaling nor a
consumer SSD guarantees protection against power loss.

Phase 13.2.2 should support explicitly identified root-backed storage and
dedicated mounts independently of device model. If dedicated storage is
selected, a missing or incorrect device must inhibit collection. Never
fall back to the underlying root filesystem.

At 69 MB/day and the [observed 44.97:1 compression ratio](project-status.md#historical-compression-validation),
keeping both copies takes about 25.7 GB/year in decimal units. A planning
reserve of 20% leaves 192 GB of a nominal 240 GB, or roughly 7.5 years
before filesystem overhead, scratch space, growth and additional sources.
This estimate carries no retention commitment.

### Clock resilience

The DS3231 addresses cold boots after power loss when Comcast and external
NTP may still be unavailable. Its battery backs the temperature-compensated
oscillator during complete power removal. The nominal ±2 ppm specification
at 0–40 °C corresponds to about 0.173 seconds/day. A defensible uncertainty
bound must account for initial calibration error, elapsed time, aging,
temperature, battery condition and measured drift.

For Phase 13.2.3, evaluate the standard Linux RTC interface as one source
of evidence. Leave I2C access to the Linux driver and keep the collector
independent of the RTC model. Distinguish synchronized operation, bounded
holdover, cold boot without trusted time and clock discontinuities. Account
for the observed 34-minute 8-second NTP poll interval when assessing freshness.
The RTC preserves time while a UPS sustains operation.

### Household load and UPS objectives

The operator reports most outages last under an hour. The longest in about
two years lasted roughly five hours. Comcast availability during local
power loss is unknown. For this history the operator prefers a conventional
UPS over a larger LiFePO4 power station.

Before the relocation, the Home Assistant plug measured the UCI, UCG-Ultra,
USW Flex Mini, U7 Pro and its power supply, Lagrange and two smaller Raspberry
Pi or Arduino systems together. Visual inspection of about one month of graphs
suggested an earlier 29–30 W baseline and a recent 30–37 W range with an
observed upper end near 37 W. One reading was 35.06 W. No statistics were
computed from exported samples.

Plan for 40 W nominal and 45 W conservative including modest SSD and RTC
allowances. Both exclude the UTR and phone charging. Protect the full
measured chain and evaluate power distribution for those additional loads.

The selection criteria included automatic voltage regulation, preferably pure
sine wave output, replaceable batteries, USB monitoring via Network UPS Tools
(NUT), reliable output restoration and sufficient well-spaced battery-backed
outlets.
The CyberPower CP1500PFCLCD and APC BR1500MS2 were earlier candidates. The
runtime objectives remain at least two hours with new batteries and at least
one hour with aged serviceable batteries. Longer outages remain a separate
resilience consideration. Five hours is desirable but optional. Actual
runtime remains unmeasured.

Continue operating through short interruptions and longer outages while
capacity permits. If utility power returns early, avoid interruption. Near
depletion, shut Linux systems down gracefully and allow UPS output to switch
off. On restoration, require automatic infrastructure boot. Resume local
collection once storage and time are ready even if WAN service is still down.
See the [shutdown and restart tests](deployment-validation.md#ups-acceptance)
for the case where utility power returns before output switches off.

### Preliminary UPS commissioning and measurement coverage

The operator reported that protected infrastructure remained operational
during two brief utility-input interruptions on December 23, 2026 Pacific
time, lasting about 14 seconds and one second. No network interruption was
observed. Home Assistant history was consistent with continuous output at
its sampling resolution. Rated transfer time, sustained discharge and full
UPS acceptance remain unverified.

Before relocation, typical output was 34–36 W and settled input was 40–42 W.
The apparent input-minus-output overhead was about 5–6 W and instantaneous
utility-mode efficiency was about 86%. The power difference includes charging,
conversion losses and other internal consumption. Meter accuracy, rounding
and asynchronous reporting can affect individual samples. Matched accumulated
energy differences over the same interval are preferable for characterizing
utility-mode efficiency. Battery-mode efficiency requires separate measurements.

On December 24, Home Assistant began displaying separate 24-hour histories
for input minus output and `100 × output / input`. The initial efficiency
helper used a 1 W calculation guard. On December 25, continuing output and
near-zero utility input produced a spike during an interruption. The operator
updated both calculations to require the NUT status token `OL` and exclude
`OB`, with valid numeric readings, input above 10 W and nonnegative output.
The helpers return no numeric value otherwise, and preserve negative net
power and efficiency above 100% when the inputs qualify. The input guard is
provisional and specific to this load. Charging can still affect the ratio,
and asynchronously updated sensors can still produce transient readings.
Normal online operation passed the operator's check. Battery-mode suppression
awaits a subsequent interruption test.

From approximately 20:00 PST on December 24 until the December 27 meter
installation the Pi and SSD bypassed the output meter. Input covered the
entire UPS. The difference included the unmetered load and efficiency was
understated. Preserve this history without backfilling estimates. The
original meter also had a placement-related telemetry gap while its load
retained power.

**December 27.** The operator reported both output branches metered after
a clean shutdown, installation and normal restart. New helpers sum the two
valid, nonnegative outputs and preserve the earlier definitions. Retain the
online and input guards above and leave qualified results unclamped.
Preliminary observations suggested 35–36 W combined output for 40–41 W
input, about 4–6 W apparent overhead and 86–90% apparent efficiency.
These observations establish neither calibrated efficiency nor statistical
ranges. Qualify sampling skew, accuracy, meter consumption, charging,
independent status freshness, relay restoration, runtime and active
collector and compressor loads separately.

On December 25, Home Assistant retrieved NUT telemetry and the operator
reported normal operation through an approximately 90-second utility-input
interruption. **PASS — operator-observed operational transfer test, with
limited retained evidence.** No detailed battery-mode trace was retained.
This leaves measured runtime, full discharge and shutdown acceptance open.

The [initial local NUT checkpoint](lagrange-hardware.md#ups-usb-and-local-nut)
established monitoring only. Automatic shutdown remains unconfigured. Battery
exhaustion can still cause abrupt loss of power to Lagrange. Shutdown design
must account for preserving power to the remaining network infrastructure.

### Wired management and NUT integration

On December 25 the operator disabled Wi-Fi to remove the second routing
path. Ethernet, SSH and local UPS telemetry continued to work. The wireless
interface lost its addresses and routes, while connection profiles were
retained and Netplan files were untouched. Home Assistant traffic now routes
over Ethernet through the gateway. NetworkManager radio state can be reverted
with `sudo nmcli radio wifi on`. Wired address assignment and Wi-Fi disablement
survived the operator's subsequent cold boots.

Home Assistant connection attempts initially did not reach the host's wired
interface, while a client on the wired subnet could query NUT. The effective
UniFi rules enforced network isolation despite an apparently permissive zone
matrix. A persistent IPv4 policy exception
allowed only the Home Assistant source to the wired NUT destination on TCP
3493, with stateful return traffic. The operator verified rule ordering and
counters and observed that the isolation rule continued to match traffic.
The integration worked with the scoped exception. The broader architecture
remains deferred. See the [network architecture review](project-status.md#unifi-network-architecture-review).

NUT listens on loopback and the wired IPv4 address. The exception scopes the
new inter-network path. Same-segment clients and other authorized paths may
still reach the server, and ordinary telemetry queries do not require
authentication. The [cold-boot corrections](lagrange-hardware.md#december-25-nut-cold-boot)
restored both listeners after restart and keep the shutdown monitor masked.
The deployment remains monitoring-only.

### Proposed on-demand cellular backup

```text
Comcast -> UCI ---------------------> UCG-Ultra WAN 1
Verizon -> iPhone tethering -> UTR -> UCG-Ultra WAN 2 (Ethernet)
UCG-Ultra -> existing wired and wireless LAN
```

The UCG would handle failover and failback while preserving SSIDs, VLANs,
DHCP, DNS, firewall policies and wired connectivity. Manual phone tethering
is acceptable. Neither unattended cellular service nor a dedicated cellular
subscription is required. External address changes may interrupt sessions.

This could cover Comcast-only failures and outages affecting both power and
Comcast if Verizon remains available and UPS capacity suffices. The operator
usually observes Verizon service during power loss, without a quantified
guarantee. [Cellular acceptance](deployment-validation.md#cellular-acceptance)
is a separate infrastructure task. Permanent collection must remain independent
of Wi-Fi, WAN availability, Solstice and VPN access. Route metrics alone do
not demonstrate automatic Wi-Fi failover.

## Boundaries and layout

The [Debian packaging direction](debian-packaging.md) is approved in principle.
The following /opt architecture remains in force pending formal review.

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
5. Review [Inform key recovery](inform-key.md#replacement-and-recovery)
   and the [open provisioning checks](deployment-validation.md#135--separately-authorized-transport-and-provisioning).
   Provision the Inform key through an authorized private channel. Use the
   [configuration reference](configuration.md) to set all site-specific values,
   including the remote username, and absolute key and archive paths. Do not
   use source defaults as site configuration. Protect staging files from first
   creation. Never place secrets in arguments, unit files, Git or reports.
6. Only after readiness gates and service validation are approved, install
   reviewed units as root-owned 0644 files under `/etc/systemd/system/`, reload
   systemd and follow the cutover checklist. Leave boot activation off until
   acceptance. The manual compressor has no installation target or timer.

## Deployment policy and configuration checks

The [configuration checks](../uci_monitor/deployment.py) validate policy
and application settings independently of any host observations. Provision a separate root-managed policy at
`/etc/uci-monitor/deployment.toml` (proposed root:uci-monitor, 0640).
The [fictional example](../deployment/deployment.example.toml) contains the
entire schema. Both roles require all four strings and both positive integer
thresholds under `[storage]`. Older policies must add both thresholds explicitly.
Missing or unknown fields
and unknown sections fail validation. Application TOML remains unchanged.

| Field | Requirement |
|---|---|
| `archive_directory` | Explicit absolute directory matching both application resolvers |
| `mountpoint` | `/` for explicitly root-backed storage or exactly `archive_directory` for a dedicated mount |
| `filesystem_type` | Initially only `ext4`, for either layout |
| `filesystem_uuid` | Nonzero UUID with ASCII hexadecimal groups of 8-4-4-4-12 digits separated by hyphens. Case is normalized to lowercase. |
| `minimum_available_bytes` | Minimum unprivileged available bytes, example 536870912 (512 MiB) |
| `minimum_available_inodes` | Minimum unprivileged available inodes, example 1024 |

Use the filesystem UUID of the approved volume. Partition identifiers, device
paths, arbitrary labels and other UUID encodings are unsupported. Switching
to root storage requires explicit policy selection and the root filesystem's
own UUID. There is no automatic fallback.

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

### Storage identity evidence

Phase 13.2.2a provides [synthetic evidence evaluation](../uci_monitor/storage_identity.py).
`check_configuration()` still reads only the two selected documents.
Separately, `evaluate_storage_identity(policy, evidence)` returns a report
for the supplied observation. A ready result covers identity only. It
cannot authorize startup or establish writability, capacity or safe permissions.

The provider must collect evidence in the consuming service's mount
namespace during one consistent observation window. Supply the requested
archive path, acquisition status, mountinfo text, independently observed
effective mount ID for the archive path and the filesystem UUID associated
with that mount's device major/minor pair. Do not derive the effective ID
by looking up the expected mountpoint. Do not combine observations from
different namespaces, stale device mappings or changing mounts. Report
incomplete or inaccessible evidence if consistency cannot be established.

Only declare a table complete after successful acquisition through EOF.
`parse_mountinfo()` accepts a syntactically valid last record with or without
a terminating LF. For a nonempty table without final LF,
`evaluate_storage_identity()` returns unknown with automatic retry, even
when the last record parses. A final LF alone cannot reveal omitted rows.

The parser reads identity fields, skips optional fields before the separator
and decodes escaped spaces, tabs, newlines and backslashes once. Both the
per-mount and superblock option lists must start with `ro` or `rw` and
contain no empty comma-separated elements. The access flags may differ.
The parser does not interpret other options or assess writability. See
[descriptor-associated acquisition](#linux-mount-acquisition) for the
initial Linux provider. Native acceptance remains pending.

Selection follows path components from the namespace root to the archive.
Each deeper covering mount must name the preceding mount as parent.
Stacked mounts anywhere on that chain are ambiguous regardless of row order.
An independently observed effective mount ID must agree with the deepest
covering mount. The UUID source must match its device before UUID comparison.

| Evidence | Readiness | Retry |
|---|---|---|
| Expected mount, filesystem root `/`, type and associated UUID verified | Ready | None |
| Complete coherent table lacks the exact dedicated mount, even if a parent contains the archive | Blocked | Automatic |
| Unexpected mount over root-backed storage, mounted subdirectory, wrong type or confirmed wrong UUID | Blocked | Operator |
| Unavailable, incomplete, truncated, ambiguous or inconsistent observations, including an unrelated UUID source | Unknown | Automatic |
| Malformed mount records or unsupported observed UUID encoding | Unknown | Operator |

A complete table can establish dedicated mount absence even if the archive
path cannot be opened. Conflicting observations require reevaluation.
Independent findings are retained, so a confirmed wrong type remains
blocking even when the UUID is unavailable. Diagnostics omit paths, device
numbers, mount text and UUIDs.

Cloned UUIDs and whole-filesystem bind mounts may be indistinguishable.
Lexical paths cannot establish symlink safety. Mount replacement or device
number reuse can invalidate a check before use. Keep the underlying directory
protected and review revalidation and service mount lifecycle controls before
integration. No check pins a mount or removes the time-of-check/time-of-use race.

### Directory safety evidence

Phase 13.2.2b adds a [pure evaluator](../uci_monitor/directory_safety.py).
Call `evaluate_directory_safety(policy, expected_identity, storage, evidence)`
with the existing deployment policy, independently established service identity,
the same immutable storage identity evidence and ordered directory observations.
No new TOML fields or host queries are involved. Both services use these rules.

**Identity and context.** Resolve the approved account independently of the
observed archive owner. Reject UID zero, primary GID zero or membership in
supplementary GID zero. Compare effective UID, primary GID and supplementary
group membership, ignoring group order and duplicates. Missing identity makes
access uncertain. A confirmed mismatch requires operator correction.

A future provider must explicitly attest via `context_verified` that access
evidence represents the intended service execution context. Matching numeric
IDs alone cannot establish equivalent capabilities, namespaces, ACL behavior,
security policy or systemd sandbox restrictions. Never substitute a privileged
observer's access. Keep access unknown if the context cannot be established.

**Path observations.** Supply a frozen tuple in exact order from `/` through
the configured archive. Each present component carries full file mode, owner,
group, device major/minor, inode and mount ID where known. Keep missing,
inaccessible and unavailable observations distinct. Stop at an obstruction
without following a link. The evaluator ignores descendants of rejected
components and preserves independent violations from the trustworthy prefix.

| Component | Structural requirements | Effective service access |
|---|---|---|
| Ancestor | Root-owned directory, no group or other write bits, even with sticky bit | Search allowed, write denied |
| Archive on approved filesystem | Directory owned by service UID and primary GID, exactly 0700 including no special bits | Search, read and write allowed |
| Exposed dedicated mountpoint during confirmed absence | Root-owned directory, no group or other write bits | Write denied |

The exact archive group check is deployment-specific. The existing writer
continues to check effective UID and mode. Symbolic links and non-directories
block at any component. Confirmed missing provisioned directories require
correction. Inspection failure alone cannot prove absence.

**Association.** The evaluator reruns the storage identity check on the supplied
snapshot. On verified storage or confirmed dedicated mount absence, it compares
each component's mount ID and device with its covering mount. A device change
at a mount boundary is expected. Repeated device/inode pairs along the chain
or conflicting mount evidence prevent readiness. Check this association before
interpreting a present object's type, ownership or access. Stop at a conflict
and retry automatically. A purported symlink or unsafe owner on that same
contradictory component cannot establish an operator fault. Never follow a
link or inspect descendants through a rejected component. Independently
confirmed ancestor violations still require correction. With unresolved
storage identity, withhold all leaf interpretation, including object type.
The root-to-parent path still has its own safety requirements.

Mount IDs are namespace-local and reusable. The provider must collect both
observations in the same service mount namespace and consistent time window,
mark changing evidence incomplete and recheck identity near use. Future
descriptor-relative traversal should inspect each component without following
symlinks. These observations do not pin paths or prevent substitution, mount
disappearance or races between evaluation and subsequent application opens.

**Access and retry.** Each required permission has one explicit observation.
Mode bits alone cannot establish effective access or explain denial.

| Observation | Readiness | Retry |
|---|---|---|
| Unknown or unavailable required access | Unknown | Automatic |
| Confirmed denial, cause unresolved | Blocked | Automatic |
| Confirmed administrative denial | Blocked | Operator |
| Confirmed temporary restriction, such as a transient read-only mount | Blocked | Automatic |
| Prohibited ancestor or fallback write access allowed | Blocked | Operator |

For prohibited writes to ancestors and exposed fallback directories, only
an explicit administrative denial establishes protection. Unknown, unexplained
or temporary denial yields `ACCESS_UNAVAILABLE` (unknown, automatic retry).
Required archive writes retain the denial classifications above.
Confirmed unsafe ownership, permissions or types require operator intervention
even if other evidence is unavailable. Invalid field types fail construction.
Malformed path ordering requires operator review. Incomplete evidence cannot
yield ready. Successful checks cover only directory safety at observation time.
Capacity, actual writes, synchronization and startup authorization remain separate.

**Dedicated mount absence.** Preserve `MOUNT_ABSENT` and automatic retry
when the exposed directory is protected or cannot be fully inspected. Never
apply archive UID, GID or mode requirements to that fallback directory.
A positively missing provisioned mountpoint (`DIRECTORY_MISSING`), unsafe
fallback protection or unsafe ancestors require operator correction.
An inaccessible mountpoint is insufficient evidence of absence and retains
automatic retry. A visible mounted archive cannot establish the state
of the hidden directory. Verify it before mounting and preserve commissioning
evidence. For later maintenance, separately review an isolated view of the
parent filesystem without submounts or mount propagation. Confirm the view
exposes the underlying device without unmounting active storage. Prior evidence
can become stale. No such inspection is implemented here.

### Capacity evidence

Phase 13.2.2c adds [capacity evaluation](../uci_monitor/storage_capacity.py).
`evaluate_storage_capacity(policy, storage, evidence)` returns a report for
the common collector and compressor floor. It calls the identity evaluator
first and returns any non-ready identity report unchanged. A missing SSD
therefore preserves automatic retry even when root storage has ample space.
No capacity result authorizes startup.

Supply immutable `CapacityEvidence` for the same archive path, effective
mount ID and device major/minor as the verified storage observation. A
future provider must establish one mount namespace and acquisition window,
ideally using the verified archive descriptor with `fstatvfs`. Mount IDs can
be reused. Set `consistent=False` for detected replacement or a transiently
incoherent sample. Discard that sample and acquire fresh evidence. Ordinary
changes between separate complete samples are expected.

In `CapacityMeasurement`, multiply total, free and available block counts
(`f_blocks`, `f_bfree`, `f_bavail`) by `f_frsize` using integer arithmetic.
Do not substitute `f_bsize`. Use `f_files`, `f_ffree` and `f_favail` for inodes.
Linux currently reports equal free and available inode counts. Preserve
both fields. Compare only available values so reserved blocks cannot satisfy
the floor. Quotas, concurrent allocations, access restrictions and metadata
needs can still prevent writes. A sample reserves no capacity.

Construction rejects incorrect types (including boolean counters) and
malformed association fields with sanitized `ValueError`. A future provider
must map those construction failures to `CAPACITY_EVIDENCE_INVALID` without
logging inputs. Report missing observations as unavailable instead of filling
in zeroes. The evaluator validates numeric ranges only after association.
For ext4 require a positive fragment size and positive totals, with
`0 <= available <= free <= total` independently for blocks and inodes.

| Observation | Reason | Readiness / retry |
|---|---|---|
| Incomplete or unavailable acquisition, missing measurement or association | `EVIDENCE_UNAVAILABLE` | UNKNOWN / AUTOMATIC |
| Transient inconsistency or conflicting path, mount ID or device | `EVIDENCE_INCONSISTENT` | UNKNOWN / AUTOMATIC |
| Malformed or impossible counters in an associated sample | `CAPACITY_EVIDENCE_INVALID` | UNKNOWN / OPERATOR |
| Available bytes below minimum | `CAPACITY_BYTES_LOW` | BLOCKED / AUTOMATIC |
| Available inodes below minimum | `CAPACITY_INODES_LOW` | BLOCKED / AUTOMATIC |
| Both available values at or above minimum | `CAPACITY_VALID` | READY / NONE |

Report both shortages independently, including zero availability. Recheck
after conditions change without automatic cleanup. The example inode floor
allows margin for locks, rollover, supplemental archives, recovery files and
compression scratch files. Review both example values during commissioning.

The shared floor cannot establish working space for a specific compression
operation. Future admission must protect collector headroom and account for
conservative temporary output, allocation and metadata costs. Publication
hard-links the temporary gzip, so both names share its blocks. The observed
44.97:1 ratio is no guarantee. With originals retained, compression consumes
additional space and cannot provide emergency capacity recovery.

### Integrated storage readiness

Phase 13.2.2d.1 adds [pure storage evaluation](../uci_monitor/storage_readiness.py).
`evaluate_storage_readiness(policy, expected_identity, evidence)` returns a
`Report` for supplied evidence only. A frozen `StorageEvidence` contains one
identity observation, directory evidence, capacity evidence and an explicit
`consistent` boolean. Represent unavailable inputs with their acquisition
status. No new policy fields, native observation or startup authority are
part of this check.

**Coherent window.** Set `consistent=True` only when the provider can
establish a common observation window and service namespace. The evaluator
computes storage identity once and owns its findings. The directory and
capacity helpers contribute only local results. The standalone functions
continue to include relevant identity failures in their own reports.
Preserve repeated independent findings, even identical codes. Existing
report ordering, readiness and retry precedence apply.

Each subsystem must match the policy path and verified mount and device
where applicable. A local mismatch with an independently stable identity
withholds the disputed subsystem's conclusions. For example, an unrelated
capacity sample cannot establish a shortage or success. A verified
directory can still pass. A directory ownership violation and an independently
associated capacity shortage can both be reported. When identity fails,
withhold capacity and archive leaf conclusions. Retain independent service
and ancestor findings and check an exposed fallback only on confirmed mount
absence. Report absence once. A protected fallback permits automatic retry.

**Disputed window.** If the provider cannot isolate a discrepancy, including
a possible mount replacement, it must set `consistent=False`. This produces
`EVIDENCE_INCONSISTENT` (unknown, automatic retry) and suppresses all
snapshot identity conclusions, archive and fallback leaf findings, capacity
results and successes. An invalid independently supplied expected account
still requires correction. A complete-looking chain confers no trust.

`revalidated_ancestors` defaults to zero. Only in a disputed window may
the provider explicitly attest to a positive count of freshly revalidated
root-first components. This attestation covers their paths, mount and device
associations, metadata and any service identity, context and access evidence
used for that prefix. If those facts cannot be independently established,
shorten the prefix or leave it empty. Construction requires ordered present
ancestors with mount IDs, excludes the leaf and rejects unavailable chains.
Evaluation ignores the remaining chain and stale mount table for prefix
checks. Normal traversal stops still apply. A confirmed violation can
require operator intervention. A safe prefix never establishes readiness.
Fresh coherent evidence is evaluated independently on the next call.

### Native storage acquisition plan

Keep separate review gates after the portable evaluator.

- **13.2.2d.2a** acquires descriptor-associated mount evidence. Only
  synthetic validation has been performed.
- **13.2.2d.2b** adds [filesystem UUID acquisition](#descriptor-associated-filesystem-uuid).
  Target ABI, kernel and service-context tests remain pending.
  No privilege expansion or silent fallback is approved.
- **13.2.2d.3a** adds [structural directory acquisition](#structural-directory-acquisition).
- **13.2.2d.3b.1** adds [execution credential evidence](#execution-credential-evidence).
- **13.2.2d.3b.2** adds [provisional effective access](#effective-access-evidence).
- **13.2.2d.4a** adds [provisional capacity](#descriptor-capacity-acquisition).
- **13.2.2d.4b** adds [coordinated observation](#coordinated-storage-observation).
- **13.2.2d.4c** adds [storage assessment](#storage-assessment).
- **13.2.2e** follows the approved [native storage acceptance plan](native-storage-acceptance.md).
  Linux, target hardware and actual service tests require separate approval.
  Preserve existing mount rules pending actual observations of both systemd
  service namespaces, including possible sandbox-created mount boundaries.

### Descriptor capacity acquisition

Phase 13.2.2d.4a implements `linux_capacity.acquire_directory_capacity(walk)`.
Only synthetic execution has been validated. An active structural walk owns
the readable archive descriptor, including descriptor zero. The provider
borrows it for one `os.fstatvfs` sample without opening a path or writing.
Before and after sampling, it checks directory type, read-only descriptor
access mode without O_PATH, device, inode, full mode, UID, GID and mount ID
against the structural leaf. It compares mount namespace device and inode
across the window and reuses bounded fdinfo reads with single-close cleanup.

For d.4b compare the raw namespace pair `(st_dev, st_ino)` used by the
mount provider with the credential `NamespaceIdentity` device and inode
fields. Both capacity fields require unsigned 64-bit integers, excluding
Booleans and inode zero. The archive device major/minor pair is separate.

A complete `CapacityAcquisition` retains the namespace pair, walk token,
exact leaf metadata and a separate Boolean from `f_flag & ST_RDONLY`.
Other flag bits are ignored. Opening a directory for reading tells us
nothing about filesystem write restrictions. Missing or malformed flags
cannot establish writable storage. Neither flag state classifies access
denials. The portable capacity evaluator alone cannot enforce this flag.

The seven raw integer fields are `f_frsize`, `f_blocks`, `f_bfree`, `f_bavail`,
`f_files`, `f_ffree` and `f_favail`. Byte calculations use the fragment size
directly. The existing evaluator checks numerical ranges and thresholds
only after verifying identity. Reserved blocks can reduce available bytes.
Linux/glibc may copy `f_ffree` into `f_favail`, so the latter gives no
independent service-account inode assurance. Quotas, metadata costs and
concurrent allocations may further restrict actual writes.

| Observation | Provisional outcome |
| --- | --- |
| No readable descriptor, I/O or ambiguous access error | Unavailable, automatic retry |
| Unsupported platform or facility, missing mask or ENOSYS | Unavailable, operator review |
| Missing or noninteger counter, malformed flags or EOVERFLOW | Invalid capacity evidence, operator review |
| EBADF, ESTALE, ENODEV, descriptor or namespace mismatch | Disputed, automatic retry |
| Malformed initial fdinfo / malformed final fdinfo | Operator review / disputed automatic retry |
| Bounded read limit or failed temporary descriptor cleanup | Operator review. Cleanup failure also invalidates local consistency |

All capacity findings are UNKNOWN. The provider restricts
`EVIDENCE_UNAVAILABLE` to automatic retry. Unsupported fdinfo encoding
at either check yields `FDINFO_INVALID` for operator review. An unavailable
final namespace observation discards the sample without claiming a change.
A confirmed change adds an automatic dispute while preserving earlier
findings, including repeated reasons and operator retry precedence.

Failures retain sanitized independent findings and discard the sample and
flag. An unavailable sample alone leaves unrelated observations intact.
Local consistency only indicates absence of a detected dispute.
`matches_finalized_walk` requires successful structural finalization with
the same token and leaf object. Further association is mandatory even
after that check. Exposed fallback capacity and unidentified filesystems
cannot establish intended archive readiness.

### Coordinated storage observation

Phase 13.2.2d.4b adds `linux_storage.acquire_storage_observation(policy,
role, expected)`. Only synthetic tests have exercised the coordinator.
It returns a frozen `StorageObservation` for the supplied deployment policy,
service role and independent expected identity. Neither application calls it.

1. Sample execution credentials and open the primary structural walk W0.
   Borrow its readable directory handle for mount and UUID observation I0.
   If unavailable, request topology only. Observe access on pinned path
   components between credential samples. Take one capacity sample on
   the readable descriptor when available.
2. Keep W0 pinned and open W1 independently from root. Repeat mount and
   UUID acquisition I1 on W1, subject to the same ext4 and mount guards.
   Recheck the original readable descriptor and take final credentials.
3. Exit W1, then W0. Only then reconcile finalized records. Each walk owns
   its descriptors exclusively. Unexpected exceptions unwind both scopes.
   Close failures survive independently and ambiguous closes are never
   retried. A walk retains at most 32 path descriptors and one readable
   descriptor. Two walks plus one transient provider descriptor require
   at most 67 explicit descriptors beyond the process baseline. Kernel
   calls can block despite bounded traversal and procfs reads.

**Association.** Compare full credential records including native thread,
mount and user namespaces, both mappings, filesystem IDs, groups, capability
sets and NoNewPrivs. Compare mount namespace pairs across I0, I1 and capacity
when supplied. A coordinator-only mount trace binds the walk token, raw
namespace pair, observed inode and closing mount table. Compare distinct
walks by root-first path, status, full mode including type, UID, GID,
filesystem device, inode and mount ID. For access and capacity require
the exact W0 token and original metadata objects. Equal values from a
different window cannot substitute. No descriptor escapes either walk.

Only finalized reconciliation constructs a result. A private initialization
guard prevents accidental direct assembly or replacement of the policy,
role, expected identity, findings, state or window-bound payloads. It is
a programming safeguard with no service authority. COHERENT requires a
complete primary structural acquisition. Reconciliation checks the retained
capacity flag against mount restrictions before finalization. Unknown
findings are limited to acquisition diagnostics. The coordinator preserves
provider retry dispositions and multiplicity, including operator review
for unsupported procfs encoding and automatic retry for ordinary missing
observations.

**Mount and restriction checks.** Compare relevant covering mounts and their
parents across both opening and closing tables of I0 and I1. Ignore table
order, unrelated activity and option noise. For each relevant record track
the leading ro/rw indicators of the per-mount and superblock lists separately.
Either ro indicator on the effective mount implies an expected ST_RDONLY
observation. A transition in either indicator or a contradictory sampled
flag disputes the observation. No second counter sample is needed. Allocation
counters, timestamps and directory sizes do not establish object identity.
The flag relationship still needs Linux acceptance under the actual services.

| State | Retained observations |
| --- | --- |
| COHERENT | Complete locally associated observations. A stable wrong UUID, low space or read-only filesystem can still be coherent. |
| INCOMPLETE | Useful associated evidence remains. For example, capacity failure alone preserves mount and structural observations. A missing UUID at either end withholds the UUID and capacity. |
| DISPUTED | Contradiction. Drop dependent evidence. At most retain a separately revalidated structural ancestor prefix. |
| UNAVAILABLE | Insufficient evidence for a usable window, including failed finalization without an established contradiction. No dependent payload. |

Each retained component with metadata requires a unique covering mount
with matching mount ID and filesystem device. Missing or ambiguous coverage
withholds the chain. A demonstrated conflict disputes it, even if another
component has no coverage. A confirmed absence followed by presence (or the
reverse) differs from inspection failure. A stable obstruction can remain
visible.

For the supported dedicated layout, fallback access requires a present
leaf, no record at the configured mountpoint and unambiguous root coverage
in all four snapshots. A missing or inaccessible leaf, intervening mount,
stacked mount, unexpected filesystem at the target or missing UUID cannot
by itself establish exposed fallback. A protected fallback can still be
observed when opening a readable descriptor fails. It contributes no
intended archive capacity. Verified partial
access observations can preserve a stopping ancestor. All probes remain
provisional. No service-context assurance follows from stable credentials.

A disputed prefix begins at root, ends before the archive leaf and stops
at the first differing, absent or ambiguously associated component. Each
retained component must agree with both walks and its covering mount in
all four snapshots. It carries no access or identity assurance. Only
localized disputes established during reconciliation can retain this prefix.
A provider inconsistency, disputed execution context or failed cleanup
suppresses it. In particular, discarded capacity namespace evidence cannot
establish namespace agreement. Preserve invalid expected identity independently. Recompute
observed profile findings only for surviving credential associations.
Retain independent provider failures in order, including repeated codes.
The integrated assessment includes coordinator findings once.

Pinned descriptors establish continued object access while the second walk
checks pathname reachability. Neither makes the observations atomic. Mount
ID reuse, cloned UUIDs, changes reversed between samples, in-place updates
and replacement after the final check can escape detection.

### Storage assessment

Phase 13.2.2d.4c provides
`storage_assessment.assess_storage(policy, role, expected, observation, authority=...)`.
The caller supplies the exact request objects and a finalized
`StorageObservation`. Equal copies cannot rebind a request. No additional
native sampling occurs. The frozen `StorageAcquisition` retains the observation,
an optional portable bundle and the complete report. Use this report for
assessment. The portable bundle alone lacks acquisition diagnostics and
the independently observed read-only restriction.

**Association and availability.** For a retained identity, a private
evaluation computes the identity report once. Reuse requires the exact
policy object, immutable identity evidence object and consistency state.
The report is computed internally and cannot be supplied as an argument.
COHERENT can still fail policy. INCOMPLETE retains usable observations.
An unavailable capacity marker carries no counters and does not conceal
directory or identity violations. DISPUTED and UNAVAILABLE return no
bundle. Discarded identity is never reconstructed or evaluated. Only a
coordinator-supplied revalidated ancestor prefix can contribute structural
checks after a dispute, without access, leaf or context claims. An
unexpected intervening mount cannot supply a fallback bundle. An absent
bundle can never yield READY.

For MOUNT_ABSENT, reuse the coordinator's exposure test on the finalized
walk and retained representative of the four matching mount snapshots.
Fallback requires a present, root-backed leaf. If exposure is unconfirmed,
withhold leaf metadata and access but check associated structural ancestors.
A positively missing provisioned mountpoint requires operator correction.
Inspection failure alone leaves absence unproven. Ambiguous or discarded
mount evidence cannot support a fallback role.

**Independent assurance.** The default authority is unavailable.
`ContextAuthority.assess(role, expected, observation)` may return a typed
`ContextAssurance` bound to this exact request and observation. Independent
facts must cover intended invocation, execution credentials, mount and user
namespaces, procfs provenance, UID and GID mapping semantics and service
restrictions. Stable native observations do not establish these facts.
Only test fixtures currently issue assurance. No Boolean override or
production issuer exists.

For each retained component require the original sample, component, role,
walk token and metadata object before using search, read or write results.
Require service context and ID mapping corroboration on that component,
and POSIX permission and ACL assurance for the archive leaf. The assembly
layer alone issues FINAL_ASSOCIATION. The existing `classify_write` rule
requires explicit POSIX and ACL corroboration to classify a protected
ancestor or exposed fallback denial as administrative. Without that
corroboration a denial remains unresolved. A temporary restriction must
explain the specific write. Conflicts with allowed writes yield unknown
write access. Wrong roles, missing required context or conflicting context
withhold access. Neither ownership, mode nor read-only state proves durable
administrative denial.

The portable context flag covers the observed chain. Missing global facts
or missing or conflicting required facts on a sampled component withhold
access for the chain. Empty component assurance cannot establish trust.
An allowed ancestor write or denied search stops acquisition at that
ancestor. The sample constructor rejects subsequent probes, so no assurance
is required for an unobserved descendant. A fully assured stopping violation
survives. Unobserved components receive no access values. Even empty
assurance retains its original observation binding across ordinary dataclass
replacement. This guard detects accidental reuse and cannot authenticate
an issuer.

**Finding ownership.** Evaluate archive access and capacity only for the
verified intended archive. Use retained fallback access only after confirmed
dedicated mount absence and root exposure. A positively associated read-only
capacity sample adds `FILESYSTEM_READ_ONLY` (BLOCKED / AUTOMATIC) independently
of byte, inode and directory findings. Missing flags cannot imply writable
storage. The coordinator owns expected identity and execution profile
findings, acquisition failures and cleanup errors. Do not add portable
duplicates for profile findings already owned by the coordinator.
Invalid expected identities prevent COHERENT acquisition. Stable execution
mismatches can include IDs outside the filesystem projection. With verified
intended storage, an absent capacity sample currently always carries an
acquisition failure. Keep that failure once. Retain the portable unavailable
finding if there is no corresponding provider failure reason. The coordinator
aggregates provider findings without a separate provenance tag, so this
rule depends on the current capacity-provider failure contract.
Preserve repeated independent findings and provider-specific retry
dispositions. BLOCKED precedes UNKNOWN and READY. OPERATOR precedes
AUTOMATIC and NONE.

These results inherit the coordinator's observation races. Native acceptance
must verify mount and superblock restrictions against ST_RDONLY in both
actual service contexts. No assessment authorizes production startup.

### Linux mount acquisition

Phase 13.2.2d.2a provides [acquire_storage_identity](../uci_monitor/linux_mounts.py).
Call `acquire_storage_identity(policy, directory_fd, operations=...)` with
scripted operations for synthetic tests. Omitting the adapter selects native
operations only on Linux. Importing the module performs no observation.
The interface is independent of the production applications and grants no
startup authority.

The caller supplies a normal read-only directory descriptor already opened
for the archive and owns its entire lifetime. Zero is valid. Keep it open
and unchanged in the same execution thread, without descriptor reuse, for
the entire synchronous call. The provider never closes, modifies or retains
it. Full traversal and pathname revalidation are deferred. With `None`,
the provider samples topology alone. Two coherent complete valid tables
can establish dedicated mount absence even without an open directory.
They cannot establish positive filesystem identity.

Only the thread-specific Linux procfs sources `/proc/thread-self/mountinfo`,
`/proc/thread-self/fdinfo/<fd>` and `/proc/thread-self/ns/mnt` are used.
There is no process-wide fallback. The upstream Linux 6.18
[per-thread entries](https://github.com/torvalds/linux/blob/v6.18/fs/proc/base.c)
and [fdinfo implementation](https://github.com/torvalds/linux/blob/v6.18/fs/proc/fd.c)
support this design. Actual visibility under both service restrictions
requires separate acceptance.

Each mountinfo read is limited to 4 MiB and each fdinfo read to 64 KiB.
Read at most 64 KiB per call, with 4,096 attempts per source including EOF
and up to three explicit interruption retries. Short reads continue. At the
byte limit require EOF on a one-byte probe. These are work bounds, with no
wall-clock guarantee for blocked kernel calls. Require nonempty LF-terminated
input and strict UTF-8. Mount escapes are decoded once by the existing parser.
Each opened procfs file receives one close attempt, including on failure.

Verify the directory type, inode, device and read-only access mode before
and after sampling. An inspection-only `O_PATH` descriptor is unsuitable.
Require exactly one complete positive ASCII decimal `mnt_id` field in
fdinfo (up to ten digits, signed 32-bit positive range). Match the observed
ID and device against the covering mount. Compare the namespace device and
inode and the relevant parsed topology across both samples, including
covering ancestors, competing mounts, parent relationships and the
descriptor's mount. Row order and unrelated changes are immaterial.
Stable ambiguity remains subject to the identity evaluator's rejection.
Mount options are outside the identity comparison.

**Result contract.** Frozen `IdentityAcquisition` carries `evidence`,
`consistent` and a tuple of sanitized acquisition findings. A consistent
result requires COMPLETE mount acquisition. Completeness describes the read
through EOF. The evaluator still decides mount table syntax validity.
The only permitted finding on a coherent window is one UUID-specific
operator finding for an associated ext4 mount with no usable UUID.
The wrapper independently requires `Retry.OPERATOR` for this finding.
Transient UUID failures leave the UUID absent and add no provider finding.
Valid UUID evidence requires the matching mount ID and device and no findings.
A disputed result requires at least one sanitized failure and INCOMPLETE or
UNAVAILABLE evidence. Retain those findings for retry decisions.
The standalone evaluator sees only the nested
evidence and cannot diagnose every provider failure. Mount-window failures
clear the nested table, mount ID and UUID and set consistency false, so
even direct evaluation cannot infer stale presence, absence or mismatches.
Propagate a disputed window to the integrated contract. Do not infer a
trusted prefix here. Independent cleanup failures remain separate findings.

| Observation | Nested acquisition | Finding and disposition |
|---|---|---|
| Unsupported platform | UNAVAILABLE | NATIVE_PLATFORM_UNSUPPORTED, unknown / operator |
| Initial namespace or table open unavailable | UNAVAILABLE | EVIDENCE_UNAVAILABLE, unknown / automatic |
| Partial read, missing LF, interruption exhaustion or unresolved I/O denial | INCOMPLETE | EVIDENCE_UNAVAILABLE, unknown / automatic |
| Unsupported UTF-8 encoding or confirmed unsuitable borrowed descriptor | INCOMPLETE | EVIDENCE_UNAVAILABLE, unknown / operator |
| Required descriptor flag facility demonstrably absent | INCOMPLETE | NATIVE_FACILITY_UNSUPPORTED, unknown / operator |
| Size or read-attempt limit exceeded | INCOMPLETE | ACQUISITION_LIMIT_EXCEEDED, unknown / operator |
| Malformed, missing or repeated mount ID in complete initial fdinfo | INCOMPLETE | FDINFO_INVALID, unknown / operator |
| Valid initial mount ID followed by malformed, missing or repeated ID in complete final fdinfo | INCOMPLETE | EVIDENCE_INCONSISTENT, unknown / automatic |
| EBADF during initial or final descriptor inspection | INCOMPLETE | EVIDENCE_INCONSISTENT, unknown / automatic |
| Changed namespace, relevant topology, descriptor identity or device disagreement | INCOMPLETE | EVIDENCE_INCONSISTENT, unknown / automatic |
| Uncertain close | INCOMPLETE | ACQUISITION_CLEANUP_FAILED, unknown / operator |
| Identical complete but syntactically malformed mount tables | COMPLETE | Evaluator returns MOUNTINFO_INVALID, unknown / operator |
| Stable valid mount evidence | COMPLETE | Existing mount rules apply. Positive identity also requires a matching UUID |

Only final mount ID parsing uses the revalidation classification. Read
limits, decoding failures and independent close failures retain their
operator dispositions on either sample.

### Descriptor-associated filesystem UUID

The Linux provider uses the same borrowed readable directory descriptor
for a single `FS_IOC_GETFSUUID` query after the initial fdinfo and device
checks and before the second mount table, fdinfo, descriptor and namespace
checks. Require an unambiguous covering ext4 mount at the configured
mountpoint. Skip the query for a missing descriptor, exposed fallback,
contradictory topology or device, or prior cleanup failure. The query
observes the filesystem UUID independently of the configured UUID.

**ABI.** Initially target little-endian Linux AArch64 with 64-bit pointers.
The [Linux 6.18 filesystem UAPI](https://github.com/torvalds/linux/blob/v6.18/include/uapi/linux/fs.h)
defines `struct fsuuid2` as one length byte followed by 16 bytes. The
[generic ioctl layout](https://github.com/torvalds/linux/blob/v6.18/include/uapi/asm-generic/ioctl.h)
encodes `_IOR(0x15, 0, struct fsuuid2)` as
`(2 << 30) | (17 << 16) | (0x15 << 8) = 0x80111500`.
The [ext4 driver](https://github.com/torvalds/linux/blob/v6.18/fs/ext4/super.c)
sets the superblock UUID and the [generic ioctl](https://github.com/torvalds/linux/blob/v6.18/fs/ioctl.c)
copies those bytes to userspace. With a zeroed mutable 17-byte buffer and
mutation enabled, [Python fcntl.ioctl](https://docs.python.org/3.13/library/fcntl.html#fcntl.ioctl)
returns the integer status and updates the buffer. Require integer zero,
exact buffer size, length byte 16 and a non-nil UUID. Preserve byte order
with `UUID(bytes=...)` and canonical lowercase hyphenated text.

Use `result.identity_report(policy)` for standalone retry decisions. On a
coherent window it combines the existing evaluator's findings with any
independent UUID acquisition failure. Nested evidence alone still fails
closed for missing UUIDs but lacks the operator diagnosis. On a disputed
window use the sanitized acquisition failures alone. Preserve independent
operator findings alongside revalidation or cleanup failures.

The [assessment](#storage-assessment) already includes independent
provider findings from the coordinator. Do not append them again, call
`identity_report()` again or deduplicate checks. With otherwise valid observations, an unsupported ioctl
leaves nested identity and integrated evaluation UNKNOWN / AUTOMATIC.
Including the independent provider finding yields UNKNOWN / OPERATOR.

| UUID observation | Result on an otherwise valid mount |
|---|---|
| Associated UUID matches policy | Identity READY only |
| Associated UUID differs | UUID_MISMATCH, blocked / operator |
| Unsupported ABI or ENOTTY, EOPNOTSUPP, ENOSYS on the validated descriptor | UUID_UNAVAILABLE plus NATIVE_FACILITY_UNSUPPORTED, unknown / operator |
| Invalid return, size, length or nil UUID | UUID_UNAVAILABLE plus UUID_INVALID, unknown / operator |
| Permission denial, interruption, EINVAL or other unresolved I/O failure | UUID_UNAVAILABLE, unknown / automatic |
| EBADF, ESTALE or ENODEV during query | Discard window, EVIDENCE_INCONSISTENT, unknown / automatic |

No errno alone establishes permanent administrative denial. Unexpected
programming exceptions propagate. Public diagnostics use check codes only.
No cached metadata, raw device access, subprocess or privilege fallback
is used. A single query limits calls and samples one filesystem attribute
inside the existing window. Repeating it could detect a persistent in-place
UUID change but would still miss a change that reverted between samples.
In-place UUID changes after the query can go undetected.

Matching samples cannot exclude intermediate replacement, reused mount IDs
or a detached descriptor whose former pathname has changed. Directory
association, effective access and coordinated revalidation remain separate
review gates. Revisit actual systemd namespace topology during native acceptance.

### Structural directory acquisition

Phase 13.2.2d.3a provides a single-use `DirectoryWalk(policy)` in
`uci_monitor/linux_directory.py`. Synthetic validation covers the provider.
Neither service invokes it. Native Linux acceptance remains pending.

**Traversal.** Pin `/` with `O_PATH | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC`.
Open each single child name relative to its pinned parent with
`O_PATH | O_NOFOLLOW | O_CLOEXEC`. Omitting `O_DIRECTORY` on children allows
inspection of a link itself, FIFO, device or other unexpected object without
opening it for data. Record full mode, numeric owner and group, device,
inode and mount ID using descriptor metadata and the mount provider's
bounded thread-specific fdinfo reader. Stop at the first non-directory,
non-root-owned or group/other-writable ancestor. A repeated device/inode
pair disputes the observation. Existing evaluators own policy conclusions.

**Bounds.** Allow 32 components including root, 255 encoded bytes per name
and 4,096 encoded bytes per path. Hold at most 32 path descriptors, one
readable descriptor and one transient fdinfo descriptor. These bounds
cannot limit elapsed time in a blocked kernel operation.

| Observation | Structural result |
|---|---|
| Single child open returns ENOENT | Missing in that pinned parent, subject to later pathname revalidation |
| Path open returns EACCES or EPERM | Inaccessible, no inference about administrative denial |
| ENOTDIR, ELOOP, root ENOENT or other ambiguous open error | Unavailable, no confirmed absence |
| Directory leaf inspected | Attempt a separate read-only directory open of `.` relative to the pinned leaf |
| Ordinary readable open failure | Retain path metadata for possible exposed fallback evaluation, report unavailable evidence |
| Stale descriptor, conflicting readable metadata or mount ID | Discard chain, inconsistent evidence, automatic retry |
| Unsupported facility, resource bound or cleanup failure | Withhold usable chain, report operator finding |

The readable descriptor must match all structural fields of the pinned
leaf. It can be borrowed by the existing mount and UUID provider. Without
it, topology alone may demonstrate dedicated mount absence. It cannot
confirm positive filesystem identity. Never assume the exposed directory
is the intended archive. The hidden fallback remains a commissioning check.

**Lifetime.** Inside the context, `observation` is provisional.
`borrow_component(index)` and `readable_archive_fd` lend descriptors only
while active. Zero is valid. Never retain, close or modify a borrowed
descriptor. On exit the walk revokes borrowing and attempts every owned
close in reverse order, including after partial acquisition. Each uncertain
close contributes a separate finding. Never retry close on a reusable number.
Only consume `result` after exit. Failed cleanup or an exceptional body
discards the chain. Programming exceptions propagate. A failed entry
exception unwinds owned descriptors without publishing a successful result.

**Native failures.** For path opens, readable conversion and metadata
inspection, ENOSYS means the required facility is unavailable in this
execution context (`NATIVE_FACILITY_UNSUPPORTED`, operator review).
The component may be unavailable even when prior observations remain
trustworthy. EBADF and ESTALE dispute the chain. EINVAL, EPERM and
filesystem-specific errors such as EOPNOTSUPP alone cannot establish
permanent failure. Preserve the path status above or retry unavailable
observations automatically. Failure to open the readable descriptor alone
retains pinned fallback metadata. Failure to verify acquired descriptor
metadata discards the chain. Shared fdinfo parsing limits still apply.

**Trust.** The finalized constructor enforces local consistency exactly
when component observations survive. A partial chain ending at an obstruction
can be consistent. Only unavailable evidence or unsupported facility findings
may accompany such retained observations. An inconsistent result requires
an empty, non-complete chain and at least one sanitized acquisition finding.
All findings are UNKNOWN and retain individual retry dispositions, including
each cleanup failure. Neither a local result nor a borrowed descriptor
establishes continued pathname reachability.
Structural evidence has no observed identity, verified context or effective
access. It cannot authorize startup. Phase 13.2.2d.4 must independently
rewalk from root, check namespace and cross-provider associations, account
for final cleanup findings and establish any trustworthy ancestor prefix
before using disputed observations. Never include the archive leaf in that
prefix. Replacement and restoration between samples can escape detection.

### Execution credential evidence

Phase 13.2.2d.3b.1 provides `linux_credentials.acquire_credentials(expected)`.
The caller supplies an independently established `ServiceIdentity`. There
is no account lookup, current-user default or inference from archive ownership.
Neither application invokes the provider.

**Observation window.** Sample the native thread ID and device/inode pairs
for both `/proc/thread-self/ns/mnt` and `/proc/thread-self/ns/user`. Read
`status`, `uid_map` and `gid_map` under the same thread-specific procfs root.
Repeat the binding check, take a second complete sample, then check the
binding a third time. Require equal bindings and equal parsed samples.
A later provider can repeat the call on the same thread and compare the
frozen credentials, including both maps and namespace associations. Compare
only consistent results and retain independent findings. Reused identifiers
and changes reversed between observations can escape detection. This local
window cannot establish coordinated storage consistency.

**Procfs assumptions.** The synchronous caller must use a stable, genuine
procfs view where its own thread is visible. Linux resolves
[`/proc/thread-self`](https://github.com/torvalds/linux/blob/v6.18/fs/proc/thread_self.c)
at lookup to the calling thread's `<tgid>/task/<tid>` in the PID namespace
associated with that procfs instance. An invisible thread yields ENOENT,
so required evidence is unavailable. On Linux,
[CPython's native thread ID](https://github.com/python/cpython/blob/v3.13.5/Python/thread_pthread.h#L367)
uses [gettid](https://github.com/torvalds/linux/blob/v6.18/kernel/sys.c#L957)
in the caller's active PID namespace. The numbers can differ. The provider
compares native IDs only across its own samples and never constructs procfs
paths from them. This suffices for local same-thread consistency under these
assumptions. It cannot authenticate the procfs mount or establish that its
PID namespace and the observed user namespace belong to the intended service.

**Mapping interpretation.** In [Linux UID and GID maps](https://github.com/torvalds/linux/blob/v6.18/kernel/user_namespace.c#L575-L613)
the first column belongs to the target user namespace. The second column
uses the opener's user namespace when different from the target. For the
same-namespace self reads here it uses the parent when one exists, otherwise
the initial namespace itself. The third column is the range length.
Consequently `outside` need not denote a host ID. Compare expected credentials
in the service's independently established ID space. Stable observations alone
cannot establish how those IDs map to host accounts or individual mounts.

**Limits and parsing.** Reuse the bounded mount provider reader, including
complete LF framing, strict UTF-8, at most 4,096 reads and three explicit
interrupt retries per document. Limits constrain resources but cannot bound
time in blocked kernel I/O. Reject NULs. Retain no raw documents or unrelated
status fields. Optional seccomp diagnostics are omitted.

- Status is limited to 128 KiB. Require one each of Uid, Gid, Groups,
  CapEff, CapPrm, CapInh, CapAmb, CapBnd and NoNewPrivs. Each ID row has
  four unsigned decimal values below the reserved all-ones 32-bit ID.
  Normalize up to 4,096 supplementary entries as sorted unique membership.
  Capability masks contain 1–16 hexadecimal digits. NoNewPrivs is 0 or 1.
- Each map is required, with up to 64 KiB and 1–340 positive-length ranges.
  Check both coordinate spaces for overlap and reserved-ID overflow.
  Compare in inside-ID order. Translated ranges are valid observations.
  Even identity-looking maps cannot establish initial user namespace
  membership, absence of ID-mapped mounts or trusted permission semantics.

**Final results.** A consistent `CredentialAcquisition` retains immutable
credentials even when the profile fails. Its constructor checks findings
against the supplied expected identity and observed values. An empty tuple
means no local discrepancy. It conveys no affirmative readiness. A disputed
or unavailable result carries sanitized acquisition failures and no observed
credentials. Independent invalid expected identity and repeated cleanup
failures survive, with operator retry taking precedence.

| Observation | Finding and disposition |
|---|---|
| Invalid expected UID, primary GID or supplementary GID including zero | SERVICE_IDENTITY_INVALID, blocked / operator |
| Any real, effective, saved or filesystem ID differs from the respective expected ID, or group membership differs | SERVICE_IDENTITY_MISMATCH, blocked / operator |
| Any nonempty capability set or NoNewPrivs disabled | SERVICE_PRIVILEGE_MISMATCH, blocked / operator. This does not demonstrate privilege bypass. |
| Malformed complete initial fields or mappings | CREDENTIAL_EVIDENCE_INVALID, unknown / operator |
| Changed binding, status or map, or malformed parsed revalidation | EVIDENCE_INCONSISTENT, unknown / automatic |
| Missing, inaccessible or incomplete documents | EVIDENCE_UNAVAILABLE, unknown / automatic |
| Unsupported platform or facility, encoding failure, resource limit or uncertain close | Independent unknown / operator finding |

**Trust boundary.** Credential acquisition never sets `context_verified`.
The [assessment interface](#storage-assessment) requires independent
assurance. Matching credentials alone cannot supply this evidence.
Production issuance and validation remain deferred.

### Effective access evidence

Phase 13.2.2d.3b.2 implements `linux_access.acquire_directory_access(walk,
expected)` for use inside an active `DirectoryWalk`. Neither service calls it.
Only synthetic tests have run. Target ABI, syscall filtering, filesystem
semantics and both intended service contexts still require Linux acceptance.

**Reviewed ABI.** The [Linux 6.18 syscall table](https://github.com/torvalds/linux/blob/v6.18/scripts/syscall.tbl)
assigns 439 to [faccessat2](https://github.com/torvalds/linux/blob/v6.18/fs/open.c#L514-L518).
For little-endian Linux AArch64 with 64-bit long and pointers and 32-bit int,
lazily load [libc syscall](https://github.com/bminor/glibc/blob/release/2.41/master/sysdeps/unix/sysv/linux/aarch64/syscall.S)
with ctypes errno handling. Declare the fixed number and result as C long.
Pass explicit variadic C int fd, non-null pointer to an empty C string,
C int mode and C int [flags](https://github.com/torvalds/linux/blob/v6.18/include/uapi/linux/fcntl.h)
0x1200 (AT_EMPTY_PATH and AT_EACCESS). Capture errno immediately.
[Empty-path access](https://man7.org/linux/man-pages/man2/access.2.html)
uses the borrowed O_PATH descriptor. AT_EACCESS keeps current credentials,
so filesystem IDs matter. No reconstructed paths, emulation or write probes.

**Local window.** Validate the independent expected identity even when
the walk is unavailable. Retain invalid expected identity and structural
unavailability together without native credential reads. Require a clean
credential profile before probing. Recheck an initially rejected observed
profile without probing. A changed profile cannot establish a stable mismatch.
Compare the entire credential acquisition
again afterwards, including thread, namespace, ID maps and privilege sets.
Check O_PATH, full metadata and mount ID on each borrowed descriptor before
and after its requests. No descriptor survives in the output. Never close
a borrowed descriptor. Stop at missing, unsafe or non-directory components.
Probe ancestor search and write separately. Stop before descendants if
search fails or ancestor write succeeds or is uncertain. An unresolved
write denial permits further observation without proving protection.

For a structurally valid leaf collect separate search, read and write
observations even when the readable conversion was unavailable. Its role
is unresolved. Only a verified archive needs all three permissions.
Confirmed exposed fallback uses only write protection. Unidentified
storage cannot support a leaf policy conclusion.

| Native result | Provisional interpretation |
|---|---|
| Zero | ALLOWED, ignore stale errno |
| EACCES | DENIED, cause unresolved |
| EROFS on write | DENIED, retain read-only distinction without inferring duration |
| EPERM, ENOENT, EINTR, resource or other uncertain errors | UNKNOWN, no inference of absence |
| ENOSYS or EINVAL on fixed invocation | NATIVE_FACILITY_UNSUPPORTED, unknown / operator |
| Malformed response | ACCESS_RESULT_INVALID, unknown / operator |
| EBADF, ESTALE or changed association | EVIDENCE_INCONSISTENT, unknown / automatic |

Disputed windows discard dependent observations. Preserve independent
acquisition failures. The access result includes credential findings once.
Successful checks cannot guarantee subsequent operations or authorize startup.

**Finalization boundary.** Each single-use walk creates one immutable
process-local marker shared by its final result, access sample and component
observations. Compare markers by identity even when values compare equal.
The marker carries no descriptors, authority or guarantee of continued
filesystem consistency. It cannot authenticate a caller.

Use `part.provisional.write` only for provisional inspection. The pure
`classify_write` rule returns UNKNOWN for every outcome without a consistent
finalized walk from the same window, including after uncertain cleanup.
Check the exact metadata object and leaf position as well. Mixed samples,
component or role conflicts and explicit disputes also withhold the result.
With successful local finalization and no dispute, a denial lacking sufficient
corroboration remains DENIED. Local ALLOWED or DENIED still requires the
coordinator's independent context and association checks before policy use.

**Independent interpretation.** The assembly layer supplies final
association. Only synthetic authorities currently supply independent
`WriteEvidence` facts. Bind all facts to the exact sample, finalized walk,
component, role and coordinated window. FINAL_ASSOCIATION must establish those relationships, including
confirmed dedicated mount absence and exposure for FALLBACK. A pathname
or root owner cannot identify that role. Withhold disputed observations
or supply CONFLICT, never treat a disputed association as merely absent
corroboration. SERVICE_CONTEXT requires independent execution assurance.
ID_MAPPING and POSIX_ACL apply to the observed directory and its own
filesystem in that namespace.

TEMPORARY_WRITE_RESTRICTION must explain this specific denied write.
An unrelated temporary condition cannot qualify. A conflicting assertion
against an allowed write yields UNKNOWN. ADMIN_DENIED requires EACCES on
a protected ancestor or exposed fallback, root ownership, clear group and
other write bits, and independently verified POSIX permission and ACL semantics.
Under [POSIX ACL mask rules](https://man7.org/linux/man-pages/man5/acl.5.html)
the group bits bound named user and group access when a mask is present.
Archive identity cannot establish ancestor permissions on another mount.
EROFS, unresolved or temporary denial never establishes durable protection.

**Coordination and reporting.** The [coordinator](#coordinated-storage-observation)
checks association after both walks finalize. The [assessment](#storage-assessment)
evaluates retained identity once and composes independent findings without
generic deduplication. Direct access samples alone cannot establish service trust.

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

Revisit the [capacity estimate](#telemetry-storage) as journal, scratch and
supplemental archive usage changes. Compression adds disk
usage while originals are retained. Measure actual trends, CPU, memory, storage
latency and temperature. Trial a 20% free-space warning plus projected days
remaining and a critical reserve for continued writes. Phase 13.2.4 must
forecast time to the configured startup floor using headroom above it.
At about 70.5 MB/day combined growth, 512 MiB represents about 7.6 days.
A seven-day critical warning based solely on time to exhaustion could arrive
after a restart is already blocked. Evaluate the proposed 30-day warning
and seven-day critical lead times against the floor, alongside percentage
and inode warnings. No runtime thresholds are enforced here.
Defer compression when
headroom is inadequate. Escalate rather than deleting. Thresholds remain
provisional. Archive fsync reduces power-loss risk. Sustained UPS runtime,
shutdown recovery and SSD durability still require separate validation.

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
