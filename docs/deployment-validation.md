# Phase 13 — Deployment acceptance checklist

Use with the [deployment specification](deployment.md). **Remaining Linux and live
steps require separate authorization.** No service installation, live
capture or fault injection is authorized by this checklist. Record the release,
host, versions, UTC window, expected and actual result, pass/fail or unverified
status and rollback decision for each gate. Keep private logs and identifiers
out of tracked reports. A failed prerequisite stops progression.

See the [December 26 readiness checklist](lagrange-readiness.md) for the
proposed order of attended transport checks and the remaining production gates.

## Before production

### 13.1 — Specification review

- [x] Approve the specification for account, paths, permissions, manual operations
  and [draft interlocks](deployment.md#startup-and-recovery-policy). Record the
  intentional Solstice shutdown and retained copies. Linux validation is pending.

### Solstice restart baseline

- [x] Verify [planned restart on December 18](project-status.md#solstice-restart).
  Confirm prior records through sequence 1,320, new collector and session IDs,
  sequence reset to 1 and continued append activity. Prefix verification
  covers only the post-restart observation window. Repeat independently on
  Lagrange during cutover.

- [x] Confirm [overnight Solstice continuity](project-status.md#overnight-solstice-collection)
  across December 17–18 PST, including session sequence, capture intervals,
  archive integrity and a subsequent append. This check covers local collection
  only. Linux acceptance and recovery tests remain pending.

### 13.2 — Readiness and health design

Use the approved [native storage matrix](native-storage-acceptance.md)
for the unchecked storage items below and SSD commissioning in 13.3.
Record isolated Linux, target and both service results separately.
The [internal e.2 gates](native-storage-acceptance.md#internal-e2-gates)
require separate authorization at each increment.

- [x] [Lab preparation through e.2a.4a](lab-qualification.md) including
  disconnected base boot and post-correction checks.
- [x] [e.2a.4a.1 serial management](lab-qualification.md#serial-qualification)
  passed through Stage D. Apply the [operator effort requirements](native-storage-acceptance.md#management-and-transfer)
  to Kepler work and Lagrange deployment planning.
- [x] [e.2a.4b DVD-only diagnostics](lab-qualification.md#dvd-only-diagnostics)
  passed on Kepler, including offline venv verification and evidence export.
- [x] [e.2a.3c supplementary dependency acquisition](lab-qualification.md#supplementary-wheels)
  passed for the three pinned wheels.
- [x] [e.2a.4c offline application verification](lab-qualification.md#offline-application-verification)
  passed on Kepler with 1,158 primary tests. Actual service contexts remain unverified.
- [x] [e.2a.5 scratch storage, lifecycle and recovery](lab-qualification.md#scratch-storage-and-recovery)
  passed all ten host cycles and local three-disk recovery with the
  [firmware limitation](lab-qualification.md#local-cold-recovery). This
  completes e.2a laboratory preparation.
- [x] [e.2b runner and fixtures](native-runner.md) complete and published with 73 passing synthetic runner tests.
- [x] Six e.2c pilot records accepted. See [Kepler guest results](native-runner.md#kepler-guest-results).
- [x] All 12 A2 and B1 records accepted.
- [x] C1, C2 and C3 accepted (12, 12 and 10 records).
- [x] Eight C4 ACL records accepted with restoration verified.
- [x] Consolidated C1–C4 results accepted.
- [x] B2, B3/B4 and B5 accepted (eight, six and four records).
- [x] Accepted the six E1.accounting, E3.writable and F1.quiet passes and
  the [24-record checkpoint](native-runner.md#guest-results-after-c4).
- [x] Accepted 14 D1, D3 and D4.ancestor/D4.fallback records.
- [x] Accepted the eight E2 passes and the
  [22-record checkpoint](native-runner.md#identity-access-and-capacity-results).
- [x] Accepted laboratory restoration, eight G2/G3 records and two F4.deep records.
- [x] Accepted both F4.cycles passes and the consolidated 12-record checkpoint.
  See [restoration and G2/G3/F4 results](native-runner.md#laboratory-restoration-and-subsequent-guest-results).
- [x] Verified both roles for F4.pressure, A4.uuid, D4.readonly, E3.bind-ro,
  G3.bind-ro and G3.wrong.
- [x] Verified genuine E3.super-ro and G3.super-ro transitions and restoration
  in both roles. See [RO-3 and cumulative results](native-runner.md#ro-3-and-cumulative-results).
- [x] Verified A5.filtered, G2.unavailable, F1.allocation, A3.permit, A3.deny,
  D2.baseline, F3.namespace and F3.profile in both roles.
  The [150-record checkpoint](native-runner.md#150-record-checkpoint)
  contains 150 PASS, 12 NOT_RUN and 1,050 case objects at that checkpoint.
- [x] Accepted D2.translated for both roles using an independently qualified
  mapping witness. The [current checkpoint](native-runner.md#152-record-checkpoint)
  is 152 PASS and 10 NOT_RUN. Phase e.2c remains open.
- [x] Qualified F2.object on Transition RC2. Native F2 execution and G4
  rehearsal remain pending after verified closeout before dispatch.
- [ ] Review rollback and obtain separate authorization before another batch.
  Lagrange target repeats and actual service contexts remain pending.
  Production startup remains prohibited.

- [x] Exercise [13.2.1 configuration consistency](deployment.md#deployment-policy-and-configuration-checks)
  with synthetic documents for both roles. Verify explicit paths, missing
  settings, unlimited collector retries, both enabled watchdogs, sanitized
  errors and mixed temporary and permanent results.
  Host readiness and startup authorization remain untested.

- [x] Exercise [13.2.2a identity checks](deployment.md#storage-identity-evidence)
  with synthetic mount tables for both layouts, ambiguous topology,
  missing devices, incomplete acquisition and device-associated UUIDs.
- [x] Exercise [13.2.2b directory safety](deployment.md#directory-safety-evidence)
  using synthetic identities, permissions, denial causes, symlinks, incomplete
  paths and conflicting mount associations. Distinguish protected, inaccessible,
  missing and unsafe fallback directories. Require administrative write denial
  for protection.
- [ ] Before mounting, record the protected underlying directory's root
  ownership, restrictive mode and denied service writes. Review a safe
  independent maintenance check without disturbing the active mount.
- [ ] Verify actual service identities, supplementary groups, restrictions,
  traversal and archive access in each native service context. Confirm
  unsafe paths block and temporary storage absence allows reevaluation.
- [x] Exercise [13.2.2c capacity readiness](deployment.md#capacity-evidence)
  with synthetic measurements for both layouts, reserved blocks, exact
  thresholds, simultaneous shortages, conflicting associations and recovery.
- [x] Exercise [integrated storage evaluation](deployment.md#integrated-storage-readiness)
  (13.2.2d.1) with synthetic observations. Check single identity evaluation,
  standalone compatibility, independent findings, fallback protection and
  explicit ancestor revalidation during a disputed observation window.
- [x] Exercise [Linux mount acquisition](deployment.md#linux-mount-acquisition)
  (13.2.2d.2a) with scripted procfs, descriptor and namespace observations.
  Check read limits, cleanup, disputes, direct nested evidence evaluation,
  missing descriptors and the absence of positive identity without a UUID.
  Verify wrapper invariants, initial versus final fdinfo failures, root
  parent visibility and topology changes independent of mount options.
- [x] Exercise [descriptor-associated UUID acquisition](deployment.md#descriptor-associated-filesystem-uuid)
  (13.2.2d.2b) using simulated architecture, ioctl buffers, error responses
  and changing mount observations. Verify the coherent UUID failure retry
  invariant and composition of independent provider and integrated findings.
- [ ] Confirm the target UAPI request, response size and layout, kernel ext4
  support, independent UUID agreement and unprivileged access in both service
  contexts during separately authorized native acceptance. Synthetic tests
  cannot establish these properties.
- [x] Exercise [structural acquisition](deployment.md#structural-directory-acquisition)
  (13.2.2d.3a) with scripted descriptors, no-follow flags, obstructions,
  fallback visibility, contradictory metadata and partial or failed cleanup.
  Verify final result invariants, native error classifications and simulated
  descriptor borrowing across the mount and UUID provider boundary.
- [ ] Separately validate Linux descriptor semantics, mount associations,
  readable leaf conversion and cleanup in both service namespaces. Include
  unreadable fallback directories, synthetic links and unexpected objects.
- [x] Exercise [execution credential acquisition](deployment.md#execution-credential-evidence)
  (13.2.2d.3b.1) using synthetic thread and namespace bindings, bounded
  credential and mapping documents, profile mismatches and cleanup failures.
- [ ] During separately authorized Linux acceptance verify procfs visibility,
  independent expected identities, all ID positions, supplementary groups,
  capability sets, NoNewPrivs and namespace and mapping assumptions in both
  service contexts. Verify actual execution restrictions independently.
- [ ] Establish the provenance of each service's procfs mount, its PID
  namespace and visibility of the calling thread. Confirm the relationship
  to the service's active PID namespace without assuming equal numeric TIDs.
  Verify the user namespace, parent mapping interpretation and expected
  account ID space independently. Check each relevant mount's ID mapping
  separately before relying on filesystem permission semantics.
- [x] Review the AArch64 ABI against published sources and exercise
  [effective access](deployment.md#effective-access-evidence) using injected
  calls, synthetic credentials, walk cleanup failures and independent
  per-component corroboration fixtures (13.2.2d.3b.2). Check walk binding
  despite metadata reuse, withholding after failed cleanup, corroboration
  conflicts and invalid expected identity during structural uncertainty.
- [ ] During authorized Linux acceptance verify target ABI and libc,
  descriptor-empty-path semantics, syscall filtering and errno behavior in
  both service contexts. Check ancestor and fallback protection separately
  from archive access, including ACL masks, identity mappings, read-only
  restrictions and descriptor association. No privilege expansion or fallback.
- [x] Exercise provisional [descriptor capacity](deployment.md#descriptor-capacity-acquisition)
  with 58 synthetic tests (13.2.2d.4a), including borrowed descriptor zero,
  changed associations, failed finalization, read-only flags and exact counters.
- [x] Exercise [coordinated revalidation](deployment.md#coordinated-storage-observation)
  (13.2.2d.4b) in 121 synthetic tests. Cover independent walks, both UUID
  observations, namespace and mapping drift, restriction changes, partial
  data, retained ancestors, repeated failures and cleanup. Check positive
  coverage, fallback absence, result substitution and ordinary simulated
  changes in allocation and timestamps. Native behavior remains unverified.
- [ ] During separate native acceptance verify the descriptor budget,
  procfs view, mount and superblock flags against ST_RDONLY, remounts,
  replacement and device loss in each service context. Confirm that normal
  allocation changes do not invalidate observations.
- [x] Exercise [storage assessment](deployment.md#storage-assessment) in
  99 synthetic tests (13.2.2d.4c). Check exact request and identity binding,
  unavailable or inconsistent assurance, finalized access, fallback,
  read-only scope, independent failures and aggregate precedence.
  Include empty assurance, stopping ancestors, missing and inaccessible
  mountpoints, prefix invalidation and independent capacity failures.
- [ ] Establish independent production context assurance under separate
  authorization. Validate invocation, credentials, procfs, namespaces, ID
  mappings, service restrictions and per-component ACL semantics in both
  actual services. A synthetic READY result cannot authorize startup.
- [ ] Validate native available counters, quota limitations and policy margins
  under both services. Verify measurements belong to the approved mount.
- [ ] In 13.2.4 evaluate warning lead times above the startup floor, including
  the risk of restart inhibition before a warning based on exhaustion.
- [ ] Under separate authorization validate native Linux evidence in each
  service namespace (13.2.2e). Verify actual path mount ID, UUID association,
  missing and replaced devices and detection of changing evidence.
- [ ] Specify clock evidence, maximum skew and safe behavior
  during unavailable or changing prerequisites. Plan reactivation after a long
  outage and suppression of invalid-configuration restart loops.
- [ ] Define independent freshness and capacity checks, notification ownership
  and recovery actions. Demonstrate that a running but non-writing service
  is detectable before granting unattended acceptance.
- [ ] Select a reviewed release. Reconcile local and distribution revisions.
  Repeat Solstice synthetic regressions under authorization. Carry forward
  [outstanding transport checks](project-status.md#session-follow-up-checks)
  to one authorized host at a time. Do not restart Solstice just for migration.

### 13.3 — Inventory and isolated installation

**Partial completion.** The [December 17 read-only inventory](deployment.md#initial-lagrange-inventory)
was brought forward to inform Phase 13.2.

- [x] Record hardware, memory, OS, kernel, systemd, Python, OpenSSH and
  capture utility availability. No tshark was found in PATH.
- [x] Inspect interface roles, routing and gateway path selection. Record
  operator confirmation of ordinary SSH separately from service access.
- [x] Record root storage, mount options, capacity, inode reserve, thermal
  and power observations, RTC detection and current synchronization data.
- [ ] Confirm venv support, provision tshark under authorization and verify
  its availability in the proposed service environment. Resolve storage,
  clock and power choices before writing production files.
- [ ] Follow [manual installation](deployment.md#manual-installation-and-provisioning)
  through the synthetic stage. Verify native dependency installation and imports.
  In an isolated validation checkout run the complete collector suite with
  `.venv/bin/python -m unittest discover -s tests -v` (baseline 1,158).
  Confirm synthetic executables cannot fall back to real capture commands.
- [ ] In a separate supported analysis environment run
  `MPLBACKEND=Agg .venv-analysis/bin/python -W error::UserWarning -m unittest discover -s tests_analysis -v`
  (historical baseline 100, later checkpoint 340). Record ARM package
  gaps separately. Analysis remains on Solstice. Reconcile both suites
  against the selected revision for [target A1](lagrange-a1.md).
- [ ] Use disposable directories on representative storage to test exclusive
  cross-process locks, hard links, directory and file fsync, ownership,
  symlink rejection, no-overwrite publication and low-space handling.

#### Hardware commissioning

The [hardware checkpoint](lagrange-hardware.md) records preliminary
observations only. Obtain separate approval for further hardware work,
interruption tests and any production operation.

- [x] Verify the SD boot, root and swap ancestry and exclude automatic
  mounting before USB connection. Record the headless default and
  [rollback procedure](lagrange-hardware.md#headless-operation-and-rollback).
- [x] Identify the unmounted BX500, verify USB 3 at 5 Gbps with UAS and
  record [SAT12 health and diagnostic limits](lagrange-hardware.md#smart-baseline).

The [December 25 SSD characterization](lagrange-hardware.md#december-25-ssd-characterization)
adds an explicit SAT baseline, successful internal self-tests and evidence
of SYNCHRONIZE CACHE (10) command acceptance. The physical-target gates,
recovery prerequisites and end-to-end integrity and durability checks remain
in force. Discard qualification is deferred.

- [x] Verify a complete offline SD image against its source, preserve the
  original and verify physical restoration to the spare. Demonstrate
  headless cold boot and independent SSH with the SSD attached and
  unmounted. [Boot-media recovery evidence](lagrange-hardware.md#december-25-boot-media-recovery)
- [x] Demonstrate local console and independent SSH recovery without the
  SSD. [December 27 recovery](lagrange-hardware.md#december-27-independent-recovery)
  passed with qualifications. Destructive commissioning still requires
  separate explicit authorization and the [target gates](native-storage-acceptance.md#target-commissioning).
- [x] Record [December 27 H1/H2 observations](lagrange-hardware.md#december-27-inventory-and-ssd-closeout)
  with qualifications. These operator observations leave native cases open.
- [x] Independently review the H3 procedure and record operator approval
  of the [filesystem design](deployment.md#telemetry-storage) only.
- [ ] Reconcile backup contents and recoverability, local administrative
  access and tool compatibility. Successful backup jobs alone leave image
  coverage unverified.
- [ ] Resolve the [H3 admission hold](native-storage-acceptance.md#december-27-h3-admission-review).
  Record e.2d scope, reviewed physical-target controls and the
  [A1 target repeat](lagrange-a1.md). Repeat H1/H2 and obtain explicit
  target-specific authorization before destructive work.

- [ ] Confirm a CR1220 backup battery is available before RTC installation.
  Verify physical installation, Linux driver registration and RTC initialization
  from trusted synchronized system time. Check ongoing RTC synchronization.
- [ ] Verify retention with all external power removed, automatic system time
  initialization at boot and actual drift against a trusted reference. Assess
  invalid-time, oscillator-stop and battery-failure evidence. Some battery
  failures may be undetectable.
- [ ] Cold boot without WAN or external NTP. Demonstrate startup only within
  approved clock uncertainty bounds and recovery when trustworthy time returns.
- [ ] Reconfirm identity and transport before provisioning. Treat discard
  as unavailable unless separately validated end to end on disposable media.
  Qualify flush durability, endurance, thermal behavior and power margin.
  Review production power-loss mitigation.
- [ ] Sustain reads and writes with disposable data. Inspect USB resets, I/O
  errors and undervoltage indications. On isolated media test filesystem and
  archive recovery after unexpected power loss.
- [ ] Confirm persistent mounting, UUID, filesystem, options and permissions
  across boots. Demonstrate startup inhibition for missing and wrong devices
  without writes to the underlying root directory.

### 13.4 — Linux commissioning with synthetic inputs only

- [ ] If approved, run the [package lifecycle matrix](debian-packaging.md#lifecycle-safety-and-acceptance)
  on disposable fixtures before accepting the installed service contexts.

- [ ] Verify the target systemd version recognizes every directive. Run
  `systemd-analyze verify` against rendered test units with real test paths.
  Check the draft block skips execution. Use independently approved readiness
  gates, isolated storage, synthetic key and local stand-ins for all execution
  tests. Reject unsupported hardening or unexpected writable paths.
- [ ] Demonstrate delayed clock readiness, wrong or missing volume, read-only
  storage and return of the correct volume. Require no fallback directory,
  no incorrectly dated archives and no compression before readiness.
- [ ] Run the actual CLIs under service constraints. Verify key read access,
  compressor credential isolation, correct ownership and a rejected second
  synthetic writer. Verify both watchdogs and EOF reconnect with a stable
  collector ID, fresh session ID and sequence restarting at 1.
- [ ] Demonstrate protected credential replacement, interruption handling
  and rollback with synthetic inputs before relying on the procedure for
  a real key.
- [ ] Stop during capture, backoff and lock contention. Require bounded child
  cleanup and released locks. Simulate unexpected collector death and confirm
  restart, new IDs and preserved archive prefix. Exercise prolonged failure
  beyond the proposed retry budget and invalid TOML exit 2 without restart.
- [ ] Reopen complete synthetic tails missing a newline and truncated tails.
  Verify newline restoration or exact private preservation before truncation.
  Test interrupted publication, busy-date skip and late-record routing.
- [ ] Verify a controlled Pi reboot with synthetic services, including gateway
  unavailability. Check clock and mount gates, journal limits, capacity and
  stale-write detection. Verify rollback to a known-good test release.

### 13.5 — Separately authorized transport and provisioning

- [x] Operator reproduced read-only Inform key acquisition for the current
  controller environment and adoption. Protected in-memory comparison
  returned MATCH. Reconfirm applicability after controller or adoption changes.
- [x] The operator verified [current-device authentication](inform-key.md#what-a-successful-decode-proves)
  under Route B during attended M1. Production transport checks remain open.
- [ ] For production, approve independent custody and demonstrate isolated
  recovery without either runtime copy. Confirm the recovered candidate
  against approved current-device evidence. This production check does not
  gate attended M1. Historical key retention is optional.
- [ ] If the Debian design is approved, follow its [installation gate](debian-packaging.md#decision-gates)
  instead of selecting a parallel /opt release. Verify continued inhibition.

- [ ] Verify there is no competing capture. Provision the protected production
  files and independently verified host key. Validate effective SSH destination,
  identity and host checking. Confirm a mismatch fails closed using a test host.
- [ ] Under separate provisioning approval verify the [credential layout](deployment.md#boundaries-and-layout),
  explicit key path, effective collector read access and compressor isolation.
  Keep activation inhibited pending its own approval.
- [ ] In a bounded live test verify actual OpenSSH option termination, remote
  tcpdump arguments, tshark extraction, authenticated decoding and persistent
  writes. Confirm cleanup including remote capture termination. Test a controlled
  transport interruption and recovery on one authorized host before relying
  on unattended recovery. Preserve any real test records separately.

## Cutover and host rollback

### 13.6 — Supervised production start

- [ ] Arrange an authorized Solstice shutdown before cutover. Verify that
  collection remains stopped, automatic restarts are inhibited and no
  other local or remote capture remains. Local archive locks cannot coordinate
  hosts. Record the previous final capture and the intentional collection gap.
- [ ] Confirm the release, readiness gates, empty Lagrange archive, private
  permissions, health checks and fallback operator. Start only the collector
  under supervision. Verify ten consecutive accepted records, correct UTC
  routing, valid IDs and sequences, advancing bytes and both locks.
- [ ] Confirm a graceful stop and restart yield new IDs without changing the
  previous prefix. Check journal privacy and resource use over the first hour.
  Approve boot activation only after these checks pass.
- [ ] If cutover fails, stop and disable the Lagrange service, verify no residual
  capture or reactivation, and preserve its files. An unreachable host requires
  independent confirmation or isolation before authorized Solstice restart.
  Verify renewed appends and record the handoff interval.
- [ ] Keep Solstice history separate. For later authorized consolidation copy
  completed inactive files only, inventory hashes and verify destinations.
  Retain source provenance and overlapping UTC dates by host. Count matching
  JSONL/gzip pairs once and include each supplement once. Do not migrate locks,
  overwrite files or rewrite original timestamps.

## Subsequent reliability validation

### 13.7 — Live observation and recovery

- [ ] Observe the first UTC rollover. Verify date partitioning, previous file
  stability and identity/sequence continuity if the session spans midnight.
  Review freshness, rejections, resource trends and free capacity at 24 hours,
  72 hours and seven days.
- [ ] On the first eligible completed day, follow the [manual compression checks](deployment.md#manual-compression-and-future-scheduling).
  Require retained originals, independently matching data and continued writes.
- [ ] Under separate approval verify continued wired collection without
  Wi-Fi, WAN service, Solstice or VPN connectivity. Do not assume failover.
- [ ] Under individual approvals test production restart, Pi reboot, transport
  loss, gateway reboot and delayed network return. Check successful records,
  session boundaries and absence of orphaned pipelines after recovery.
- [ ] Under separate 13.7 authorization exercise device loss during collection
  with disposable storage and synthetic records. Check write and sync errors,
  exit and restart inhibition, no root fallback, preserved records and tail
  recovery after verified remount. Never unplug commissioned storage.
- [ ] Use disposable media and synthetic data for power interruption, full disk
  and corruption exercises. Never fault the sole production archive.

### 13.8 — Scheduling design review only

- [ ] Review bounded pending-date selection and independent integrity auditing
  against measured Pi workload and interrupted publication cases. No timer
  activation or automatic deletion is part of this plan.

## Independent infrastructure evaluations

These optional projects require separate authorization. Neither cellular
failover nor monitoring integration gates collector deployment.

### UPS acceptance

The [December 23–25 commissioning checkpoints](deployment.md#preliminary-ups-commissioning-and-measurement-coverage)
record brief transfer observations, overnight NUT availability and initial
Home Assistant integration. The December 25 operational transfer test passed
as observed by the operator, with limited retained evidence. Sustained
battery operation and runtime remain open.

- [ ] Reconcile the original pre-purchase checks for the installed model.
  Verify manufacturer specifications, model-specific
  low-load runtime, NUT compatibility, replacement battery availability and
  outlet count and spacing against the [load plan](deployment.md#household-load-and-ups-objectives).
- [x] Verify NUT startup and Wi-Fi disabled-state persistence across host
  cold boot, including both configured listeners and Home Assistant recovery.
  [Corrected cold-boot evidence](lagrange-hardware.md#december-25-nut-cold-boot)
- [ ] Verify longer-run telemetry continuity and recovery after USB
  reconnection. Review the scoped Home Assistant path in subsequent checks.
  Verify utility-loss and restoration status and battery-mode suppression
  by the power templates during separately authorized tests. Check audible
  alarm setting persistence during planned UPS maintenance.
- [x] Restore full output-branch metering and aggregate both branches in
  new helpers. [December 27 operator evidence](deployment.md#preliminary-ups-commissioning-and-measurement-coverage)
  covers preliminary online readings.
- [ ] Verify meter freshness, accuracy, relay restoration and consumption
  during active collection and compression under separate authorization.
  Remeasure the full chain after RTC and SSD installation and with UTR
  and phone charging during failover. Check battery runtime against the
  new and aged battery objectives as evidence becomes available.
- [ ] In controlled tests verify uninterrupted operation through brief outages,
  operation on battery during sustained outages and seamless early restoration.
- [ ] Verify coordinated graceful Linux shutdown near depletion, output cutoff
  and automatic restoration and boot after extended loss. Also restore utility
  power **after Linux halts but before UPS output turns off**. Require automatic
  recovery even if AC never cycles. A permanently halted host fails acceptance.
  Design the shutdown sequence around continued power for the remaining
  network equipment while reserve permits.
- [ ] Confirm local collection resumes after power restoration with WAN still
  unavailable once clock and storage prerequisites are satisfied.

### Cellular acceptance

- [ ] For the [proposed topology](deployment.md#proposed-on-demand-cellular-backup),
  check Verizon tethering allowances, iPhone hotspot activation and reconnection,
  UTR tethering and Ethernet interoperability, available UCG ports and WAN 2
  configuration support.
- [ ] Verify nonoverlapping addressing and routes. Exclude loops, particularly
  a UTR uplink through the LAN it would serve.
- [ ] Measure failover and failback times, session interruption, phone removal
  and loss of tethering. Check double NAT, carrier-grade NAT and inbound VPN
  limitations.
- [ ] Verify LAN services, wired and wireless access, firewall policies and
  local UCI collection across transitions. Check actual egress separately
  for each monitored WAN and measure the added UPS load.
