# Lagrange collection readiness

December 30, 2026 · Operator checkpoint

**[M1 PASS](project-status.md#december-29-commissioning-checkpoint)** —
attended collection verified current-device authentication and clean shutdown.
Console autologin is disabled. Authenticated local login and administrative
recovery passed after reboot. Lagrange returned to its normal UPS-powered
location. Permissions, capacity, clock synchronization, throttling and UPS
checks passed for the trial.

**M2 and M2B PASS.** Two hours of supervised collection and 12 hours
under a transient systemd service completed cleanly. M2B ran independently
of Solstice and ended at its planned timeout (124). The [trial totals](project-status.md#december-29-commissioning-checkpoint)
reconciled to 2,284 lines and 43,942,810 bytes across all three trials.

**24-hour provisional run PASS.** The transient unit used synchronized
writes, expected timeout status 124 and no reconnect or automatic restart.
The [verified totals and separate post-upgrade check](project-status.md#december-30-commissioning-results)
support bounded collection only. Reconfirm exclusive capture before restart.

The operator accepted LC-02 and [LC-04A and LC-04B](project-status.md#lc-04-foreground-runtime-acceptance)
with qualifications. LC-03 approves root-backed storage for bounded,
attended M1 only. The checklist below retains the original trial limits. The [deployment specification](deployment.md)
and [acceptance checklist](deployment-validation.md) govern execution.
Both systemd drafts stay blocked. This checklist does not grant access or
authorize installation, a test, a configuration change or cutover.

The December 27 baseline included wired SSH, UPS-backed power, corrected NUT
startup on both boot cards, and NTP synchronization after startup. The
original boot card was restored. Local console and independent SSH
recovery without the SSD passed with qualifications on December 27.
The [H1/H2 observations](lagrange-hardware.md#december-27-inventory-and-ssd-closeout)
are complete with qualifications. The SSD is still unpartitioned and
unmounted. The [December 30 update](lagrange-hardware.md#december-30-commissioning)
records RTC installation and migration to 64 GB microSD with qualifications. Reconfirm current host, archive and capture state under
separate authority before handoff.
[Hardware and recovery evidence](lagrange-hardware.md)

## Operating boundaries

| Mode | Entry and limits |
|---|---|
| **Initial attended collection** | M1 passed the foreground Phase 13.5 test on the approved release and dedicated test storage. One operator actively observes a count- and time-bounded run and can stop it. Verify current UTC, actual transport, secure key use, archive writes and end-to-end cleanup. No boot activation, automatic process restarts, fault injection or compression. A successful test is evidence for transport only. |
| **Extended supervised collection** | M2 passed with the same configuration and root-backed archive. Transport interruption and reconnect remain unqualified. |
| **Bounded provisional collection** | M2B passed. The 24-hour extension passed. Both use transient units independent of the blocked production templates. No boot activation or automatic restart. |
| **Permanent unattended collection and manual compression** | Requires approved release and verified production readiness at startup and on recovery, actual contexts for both roles, and an accepted supervised cutover before boot activation. After collection is accepted, the compressor remains a separately authorized one-date manual operation. No timer or automatic deletion is approved. |

## Priority 1 · Prerequisites for the first attended test

The following M1 planning checklist is retained for reference. M1 is complete.

Effort is a planning allowance for hands-on work unless marked elapsed.
It excludes scheduling, downloads, package or access problems and approval
wait. Entry checks apply again before any extended or production start.

| Requirement | Current evidence and gate | Dependency, operator involvement, effort and authorization |
|---|---|---|
| **A1. Read-only target preflight** | LC-02 accepted with qualifications. Wired management, tshark and venv support observed. Refresh time, health and storage at admission. **All modes.** | Operator provides the approved management path and window. Inspect host, runtime, planned effective user and tool PATH, UTC synchronization, intended storage identity and headroom, UPS and recovery access. Inventory only. **30–60 min.** Authorize read-only Lagrange access, with any Solstice or gateway checks separately scoped. [Target inventory](deployment.md#initial-lagrange-inventory) |
| **A2. Review the test boundary, release and archive** | The design supports explicitly identified root-backed storage. The production deployment plans dedicated SSD storage, which is uncommissioned. **All modes** need verified storage. LC-03 approves a fresh private root-backed directory for M1. Provisioned for the trial. It is separate from the production path, Solstice history and recovery artifacts. | Operator and reviewer approve the release, test account, storage location, owner and mode, filesystem identity, byte/inode floor and write budget before any write. Keep fsync enabled. Verify one writer, locks and closeout. Never use it as an automatic fallback. **30–60 min** for review and initial storage checks, excluding qualification. [Storage policy](deployment.md#startup-and-recovery-policy) |
| **A3. Target runtime and synthetic commissioning** | LC-04 accepted the restricted foreground runtime, native offline extraction and disposable synthetic exercises with qualifications. Preserve the tested release and verify the real path separately. **All modes.** Production also needs formal target and service-context acceptance. | Select a reviewed release and use a native ARM64 venv with pinned packages and the required binaries. Install only under provisioning approval. In the approved isolated test context, exercise actual CLI entry points with synthetic credentials and local stand-ins and no real transport fallback. Confirm create, append, fsync, locks, supervised stop and child cleanup. Operator approves packages, test files and scope. **1–3 h** if dependencies are available, plus any separately required Phase 13.4 work. [Manual provisioning](deployment.md#manual-installation-and-provisioning) · [Synthetic commissioning](deployment-validation.md#134--linux-commissioning-with-synthetic-inputs-only) |
| **A4. Verify trustworthy UTC and safe conditions** | NTP synchronized after cold boots, with substantial pre-sync discrepancies. Ten-minute RTC retention passed. Longer holdover and drift remain open. UPS has approximately 16 minutes of transfer evidence and working local monitoring. **All modes** require trustworthy UTC and safe power. An attended window may use verified current synchronization with a reviewed skew bound and an operator stop rule. | Operator agrees on the time source, approved skew and stability thresholds, verifies them immediately before the first write, and observes time, storage and power during the run. Stop on loss of the evidence needed to bound UTC, a material clock step or degraded power. Keep timezone and observed UTC window in private evidence. **15–30 min** per initial window, plus attendance. Authorize read-only checks and the time-bound decision. [Clock and startup policy](deployment.md#startup-and-recovery-policy) |
| **A5. Provision scoped real access** | Dedicated identity, restricted gateway authorization, strict host verification and protected Inform access passed for M1. **All modes.** No real credentials before synthetic commissioning. | Operator provisions the dedicated identity and authorized Inform key via private channels, independently verifies the host fingerprint, and confirms effective strict SSH settings, explicit identity and known-hosts, and no password or agent fallback. Use explicit TOML and protected absolute paths. No gateway installation or configuration change. **30–90 min** after A3, subject to access. Authorize credential provisioning, any gateway access and actual capture separately. [Credential steps](deployment.md#manual-installation-and-provisioning) |
| **A6. Establish cross-host ownership and rollback** | Solstice collection remains stopped. Local archive locks cannot establish exclusive capture on the gateway or across hosts. **All modes.** | During the authorized window, record the previous writer’s last accepted capture, stop it gracefully if active, inhibit its reactivation and verify no local or remote capture remains before Lagrange starts. Confirm an operator can independently check cleanup and restore Solstice if authorized. Decide the allowed telemetry gap with the operator. **15–30 min** plus the test and closeout. Require explicit approval to inspect, stop or restart Solstice, manipulate reactivation, verify gateway capture state and start Lagrange. [Single-writer cutover and rollback](deployment-validation.md#cutover-and-host-rollback) |

### Decisions before approving the abbreviated test path

- **Test storage and context.** Apply the approved LC-03 boundary only to
  the attended M1 archive. Obtain explicit foreground execution authority. If the existing review requires a commissioned mount or final
  service context for any live test, changing that sequencing requires an
  explicit decision. Preserve the SSD, service and startup gates for production.
- **Synthetic commissioning before credentials.** The operator accepted
  LC-04A and LC-04B as the synthetic prerequisite for bounded attended M1
  only. Preserve the actual service sandbox and remaining Phase 13.4 checks.
  Real credential access, provisioning and the handoff need separate approval.
- **Clock and RTC.** Apply the approved clock criteria to the observed
  session. A working NTP indication alone does not authorize writing.
  Any proposal to leave RTC or WAN-free cold-boot qualification out of a
  permanent deployment requires a separate review of the source, error bound,
  holdover, fail-closed behavior and acceptance criteria.

### Proposed first live session and closeout

Once A1–A6 and the test boundary are approved, propose **10 accepted
records or a 10-minute operator deadline, whichever comes first**. Use
`--no-reconnect` to exit on the first transport failure. With reconnection
enabled, `--max-retries 0` (TOML `reconnect.max_retries = 0`) allows
unlimited replacement attempts. Keep watchdogs and fsync enabled.
[Collector retry options](../README.md#reconnection-and-shutdown)

A count cap does not bound a stalled storage call. The
operator remains present, owns the deadline and uses the agreed stop and
recovery procedure if graceful stop cannot be confirmed. A deadline with
fewer than ten records is an incomplete result.

Verify OpenSSH option termination, the intended remote capture arguments,
tshark extraction, authenticated decoding, correct UTC routing, identities
and sequences, advancing bytes and held locks. Stop on incorrect identity,
time, path, capture overlap, record rejection, storage error, missing progress
or loss of supervision. Retain private test evidence. The default closeout
is to restore the previously authorized Solstice collection state after
verifying Lagrange termination, closed files, released locks and no local
or remote capture remaining. Obtain separate restart authorization before
restarting Solstice. If Lagrange is unreachable, establish termination
independently or verify isolation of its capture path before authorized
Solstice restoration. Extended Lagrange collection requires a new decision
and a separately authorized window. Allow **20–40 min** for execution and closeout, in addition to
provisioning and handoff. [Transport gate](deployment-validation.md#135--separately-authorized-transport-and-provisioning)

## Priority 2 · Extended supervised observation

| Outstanding check | Current evidence and gate | Dependencies, operator involvement, effort and authorization |
|---|---|---|
| **Steady writes and bounded recovery** | M2 and M2B demonstrated steady writes. Production resource margin and transport recovery remain open. **Extended and permanent.** | Review the initial result, then provision a time- and space-bounded window with a named operator and coverage throughout. Recheck trust, capture exclusivity and the archive floor. Observe at least the first hour for UTC, valid IDs, fresh records, resource and thermal trends. Verify graceful restart, new IDs and stable prior bytes. **1–2 h elapsed** with active supervision for a first window. Authorize each window and any restart or transport interruption separately. [Supervised start checks](deployment-validation.md#136--supervised-production-start) |
| **Rollover and reliability observations** | UTC rollover and protected supplements have prior, differently scoped evidence. Target rollover with modern identity, stalled-write visibility, outages and longer reliability are pending. **Permanent acceptance** and optional separately scoped extended observations. | Record accepted sequence boundaries, previous file stability and archive growth across rollover. Preserve the existing 24 h, 72 h and seven-day checks at production validation. Assign an operator for each review and recovery response. **30–60 min** review per milestone plus observation time. Obtain individual approval for faults, reboot and transport loss. Use disposable synthetic fixtures for storage fault cases. [Reliability checklist](deployment-validation.md#137--live-observation-and-recovery) |

## Priority 3 · Production collector and manual compressor gates

| Outstanding check | Current evidence and gate | Dependencies, operator involvement, effort and authorization |
|---|---|---|
| **Native guest evidence and e.2 review** | **152 PASS, 10 NOT_RUN, zero failures across 162.** F2.object rehearsal passed. The F2 collector attempt and G4 provisioning stopped before dispatch. F2.object, F2.mount, F2.restriction, G4.prefix and G3.disputed remain open in both roles. D4.unexplained and F5.withdrawal stay separately gated outside the count. **Production path** via applicable guest dispositions and e.2 review before destructive target work. | Review prior restoration, retained clones, case qualification and release pins. A native ticket needs independent observation and operator authentication, scoped approvals and verified cleanup. The five pairs are estimated at **76–136 min** after prerequisite qualifications. Admission, unqualified mechanisms and review may add materially to that estimate. [Remaining native work](native-remaining-execution-plan.md#cases-and-estimates) |
| **Local recovery and SSD-absent boot** | [PASS with qualifications](lagrange-hardware.md#december-27-independent-recovery) for both pre-commissioning access paths. Original card restored. | Preserve verified backups and local recovery access. Authenticated console access passed after hardening. Test [H5 absence behavior](native-storage-acceptance.md#boot-without-the-ssd) after mount provisioning. |
| **SSD commissioning and physical acceptance (e.3)** | Operator H1/H2 closeout is qualified. [H3 remains on hold](native-storage-acceptance.md#december-27-h3-admission-review). Filesystem, persistent mount, fallback exclusion, end-to-end flush/durability and target repeats remain open. **Production collector and compressor on the dedicated SSD.** | After e.2 review and recovery, the operator explicitly authorizes each device and destructive scope. Revalidate H1/H2 and complete H3–H6 including exact identity, approved filesystem and UUID, bounded disposable checks, protected underlying path and present, late, absent and wrong-device controls. Retain discard disabled pending qualification. **3–5 h hands-on + 4–12 h elapsed** per the recorded e.3 allowance. Separate approval for withdrawal, power tests or discard. [Target acceptance](native-storage-acceptance.md#target-commissioning) |
| **RTC and startup clock resilience** | NTP after startup was demonstrated. Ten-minute retention with NTP disabled passed. Bounded pre-sync UTC, longer retention and drift, WAN-free recovery and response to major steps remain open. **Permanent.** Current UTC is a separate gate for every attended window. | Confirm battery status, verify OS registration, calibration and retention, measure drift and validate recovery with and without external NTP. Operator agrees on the time bound and local recovery method and attends power and cold-boot checks. **1–2 h hands-on** for remaining checks, plus elapsed observation for the agreed drift and outage windows. [Hardware checks](deployment-validation.md#hardware-commissioning) |
| **Production release, startup interlocks and actual contexts (e.4)** | Both templates have the blocking `ExecCondition`. The final launcher, verified readiness checks and independent production context assurance are incomplete. **Permanent collector and compressor, including Phase 13.6 service cutover.** | Review the installation route and pin the release. With e.3 complete, review and qualify a non-live assessment entry point, final units and rollback. Verify persistent inhibition, fail-closed clock/storage/health behavior, recovery and retry policy. Run each S variant for both actual invocations on approved scratch storage with independent context assurance and no live side effect. **3–5 h hands-on + 1–2 h elapsed** for the recorded e.4 qualification after design and implementation, which remain unestimated. Authorize launcher and unit work, sandbox review, each test and later activation separately. Preserve the blocked drafts until approved controls exist. [Actual contexts](native-storage-acceptance.md#actual-service-contexts) · [Startup interlocks](deployment.md#startup-and-recovery-policy) |
| **Independent health, alert ownership and supervised cutover** | Writer activity and current process checks have operational precedents. Independent freshness, capacity, reactivation and reporting remain pending on target. **Permanent.** | Require trustworthy time, exact backing storage, space and inode floors, recent accepted appends and a way to distinguish stale data from missing monitoring. Demonstrate the false-healthy case and recovery from readiness loss. Name an operator for warnings and fallback. Under a separate cutover approval, repeat A6, start the approved service under supervision, apply the ten-record, restart and first-hour checks, and authorize boot activation only once those pass. **1–2 h** supervised cutover after implementation and acceptance, plus reliability review windows. [Health and freshness](deployment.md#timing-and-health) · [Cutover](deployment-validation.md#136--supervised-production-start) |
| **Power resilience and recovery** | Monitoring-only NUT, corrected cold-boot startup and short transfer evidence exist. Both output branches are metered. Accuracy, freshness, relay restoration, endurance, coordinated shutdown and recovery remain open. **Permanent resilience acceptance.** Stable power and a stop rule apply to attended work. Cellular failover remains a separate evaluation. | Reconcile the existing UPS checklist. Demonstrate recovery even if utility returns after Linux halts and before UPS output cycles, without risking the sole archive. Operator attends each exercise and reviews dependencies for the network equipment. Allow **1–2 h hands-on** plus each planned discharge and recovery window. Require explicit authorization for interruption, shutdown policy, recovery configuration and fault tests. [UPS acceptance](deployment-validation.md#ups-acceptance) |
| **Compression on one eligible completed UTC date** | Solstice verified gzip and original retention. Target compressor context, headroom and concurrent-writer behavior remain open. **Production compressor only.** | After both roles’ required context checks and stable collection, choose one authorized inactive eligible date. Check clock, path, space, date lock and grace period. Operator reviews a dry run, then verifies independent decompression, SHA-256, byte and record counts, retention and continued writes. **20–60 min** hands-on plus processing and eligibility wait. Every real date needs approval. Schedule design, automated compression and deletion remain outside approved operation. [Manual compression](deployment.md#manual-compression-and-future-scheduling) |

## Parallel work and next authorization

The [frozen-window analytics increment](analysis-roadmap.md#first-implementation-increment--frozen-window-connection-health-report)
needs no target work, native ticket or cutover. Release and dependency review,
the test boundary review, RTC and storage evidence review, health and launcher
design, and Kepler qualification review can proceed in parallel with it
offline. The corresponding operational or implementation work remains
independently authorized. Physical or live work that affects the same host,
gateway or recovery resources needs coordinated windows.

**Current scope.** The operator reproduced acquisition and confirmed a
match with the working credential. The optional backup was independently
verified. Independent-host disaster recovery remains unverified. Preserve
the full [Phase 13.5 requirements](deployment-validation.md#135--separately-authorized-transport-and-provisioning)
for production. These results grant no further execution authority.
Historical execution remains on HOLD.

Native [A1.platform](lagrange-a1.md), permanent deployment, reconnect
qualification, storage durability and UPS shutdown remain open. Synchronized
writes do not establish power-loss durability.

For SSD work, resolve the [e.2d and target admission decisions](native-storage-acceptance.md#december-27-h3-admission-review)
before execution. H3 design approval leaves both writes on hold.
