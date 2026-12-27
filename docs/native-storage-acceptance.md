# Native storage acceptance

**13.2.2e.1 design approved and complete. Guest execution is in progress.**
This plan grants no execution, installation, hardware or service approval.
The [deployment specification](deployment.md#native-storage-acquisition-plan)
defines the contracts. This matrix supplies the evidence required by the
[acceptance checklist](deployment-validation.md#before-production).

At `f86b82b27d13a4bacf2b330cadb1f3cdeada18a8` the 1,258 passing
tests include 820 deployment tests using fabricated observations and
operations. They establish how the code handles those inputs. Kernel
responses, physical durability and the effective systemd environment
require separate evidence. Production context authority is unavailable.
No result in this plan authorizes startup.

## Review gates

Estimates are hands-on hours plus unattended elapsed hours, excluding
procurement, downloads, debugging and later implementation. Each gate needs
a reviewed record and separate authorization for the next execution.

| Gate | Entry and completion decision | Hands-on | Unattended |
| --- | --- | ---: | ---: |
| e.1 design | Complete. Matrix, environments, evidence handling and safety limits approved for planning | 1–2 | 0 |
| e.2 isolated Linux | Lab preparation complete with local firmware limitation. Runner published. Guest execution in progress. Review rollback before each additional batch. Require applicable guest cases, clean teardown and explicit disposition of guest limitations | 7–11 | 2–4 |
| e.3 Lagrange | Review e.2 results and target inventory delta. Separately approve destructive steps. Require commissioning record, target repeats, persistent mount and protected absence across boots | 3–5 | 4–12 |
| e.4 actual services | After e.3 and reviewed launcher, units and independent assurance design, require separate passing records for both final service contexts and verified rollback | 3–5 | 1–2 |

A required failure or blocked observation keeps its gate open. If the guest
kernel lacks a required facility, record that result and review a compatible
guest kernel before claiming e.2. Hardware arrival alone does not authorize
commissioning. Clock design, health work and launcher development can proceed
under independent approvals while native gates remain open. The RTC is not a
storage prerequisite. Record clock trust separately and use monotonic elapsed
times. No unattended operation pending the independent deployment gates.

## Isolated lab

### Internal e.2 gates

Phase 13.2.2e.2a laboratory preparation is complete. See the
[qualification report](lab-qualification.md) and [local recovery procedure](lab-setup.md#local-recovery).
[e.2a.5](lab-qualification.md#scratch-storage-and-recovery) passed on the
tested installation with the [firmware limitation](lab-qualification.md#local-cold-recovery).
The 1,158 primary tests on Kepler cover application regression only.
The [e.2b implementation](native-runner.md) is complete and published.
The six-record e.2c pilot and 12-record A2/B1 batch are accepted.
The consolidated C1–C4 results add 42 accepted records, including eight C4 passes.
B2–B5 added 18 accepted records. Six more passes in E1.accounting,
E3.writable and F1.quiet are accepted. Phase e.2c remains in progress.
The 14 D1, D3 and protected D4 records and eight E2 threshold passes
are accepted. The [restoration and G2/G3/F4 results](native-runner.md#laboratory-restoration-and-subsequent-guest-results)
add 12 passes across both roles. The next 16 passes include F4.pressure
and all four RO-3 records. See [RO-3 and cumulative results](native-runner.md#ro-3-and-cumulative-results).
The [150-record checkpoint](native-runner.md#150-record-checkpoint) adds
16 passes across both roles for filter, allocation, mapping, namespace and
profile cases. The [152-record checkpoint](native-runner.md#152-record-checkpoint)
adds both accepted D2.translated records. The current selectable inventory
is 152 PASS and 10 NOT_RUN. The F2.object rehearsal qualified the object
transition, and subsequent F2 and G4 interruptions ended before native
dispatch. See [Kepler guest results](native-runner.md#kepler-guest-results).
Target repeats and actual service contexts remain pending. Subsequent
batches require separate approval.
Review each output before authorizing the next activity. The e.2 estimate
includes runner development and one clean run, excluding discrepancy fixes.

1. **e.2a — Lab preparation, complete.** Recheck the
   [platform](#virtualization-selection), isolation and storage headroom
   before using a disposable copy. Preserve the disconnected baseline.
2. **e.2b — Runner and fixtures, complete and published.** A version-controlled, opt-in native
   acceptance runner and reproducible recipes reside outside both unittest trees.
   They specify pinned inputs, fixture-only allowlists, explicit case selection,
   role separation, barriers, limits, abort and cleanup paths and redaction.
   Import and ordinary discovery must never set up fixtures or run native
   experiments. Review synthetic driver tests, isolation and rollback before
   authorizing any native invocation. See the [runner contract](native-runner.md#execution-contract).
3. **e.2c — Execution.** Authorize named variants on a disconnected disposable
   clone. Run ordinary regressions separately. Capture the recipe and runner
   revisions, per-case records and teardown evidence. Stop on isolation loss.
4. **e.2d — Disposition.** Reproduce discrepancies on a fresh clone, distinguish
   fixture defects from provider defects and require separately reviewed
   fixes and reruns. Publish sanitized results only after review, carrying
   all unresolved cases and mandatory target repeats forward.

### Bootstrap and offline execution

See the [Debian packaging direction approved in principle](debian-packaging.md) for
reuse of a clean VM clone and later package lifecycle acceptance. Package
selection must precede final service-context sign-off.

#### Management and transfer

Run native cases locally on each Linux target. Keep transport selection,
framing and orchestration on the controlling host, outside application
and test logic. Use small host procedures without a common transport framework.

**Operator effort is a project requirement for Kepler and Lagrange deployment
planning.** Require human authorization and automate command entry, script
transfer and diagnostic collection. Complete automated preparation before
asking for input. Consolidate work into as few authenticated sessions as
practical. Limit routine operator involvement to credentials, significant
approvals and unavoidable brief GUI actions. Reserve manual intervention
for exceptional recovery. Reuse accepted evidence and extend tooling only
when a concrete operational requirement warrants it.

- Kepler keeps no virtual NIC. Use [Stage D serial administration](lab-setup.md#routine-stage-d-operation)
  for approved operations and bounded evidence export. Keep the graphical
  console for recovery and approved dependency media read-only. Never pass
  through physical host storage.
- Lagrange uses SSH for administration and deployment and SCP/SFTP for
  artifacts. No serial management console is available. SSH loss leaves
  process exit, host shutdown and rollback success unknown. Reconnect and
  check actual state or use independent on-site recovery before retrying.
  [Boot and SSH manageability without telemetry storage](#boot-without-the-ssd)
  require physical target evidence.
- A separate disposable network-enabled clone could later exercise SSH
  deployment workflows under explicit authorization. No such clone is
  planned for this increment. Never connect Kepler or an acceptance clone.

#### Virtualization selection

Prefer the no-cost distribution of [UTM](https://docs.getutm.app/) with
QEMU virtualizing an ARM64 Debian 13 systemd guest using Apple Hypervisor
Framework (HVF). Use the same platform for packaging clones by default.
Parallels Desktop is installed but unlicensed. Exclude paid licensing from
this plan. Only evaluate a replacement after documenting a failed requirement
and obtaining approval. Do not install multiple platforms for comparison.

Solstice reports macOS 27.3, arm64, 12 logical CPUs, 24 GiB memory and
hypervisor support. UTM 5.0.9 build 132 ran Kepler with HVF on this host.
[UTM release notes](https://github.com/utmapp/UTM/releases) mention macOS 27
and scripting, but Apple Virtualization features do not establish QEMU
behavior. [Issue 8006](https://github.com/utmapp/UTM/issues/8006) reports
a UTM 5.0.8 cold-launch failure via utmctl on macOS 27. Repeated cold
application activation passed on the selected build. [Repeated VM starts](lab-qualification.md#vm-lifecycle) and local
three-disk restoration passed on this installation. Reassess relevant
firmware or UTM changes before reuse.

| Alternative | When to reconsider | Qualification needed |
| --- | --- | --- |
| [VMware Fusion Pro](https://blogs.vmware.com/cloud-foundation/2024/11/11/vmware-fusion-and-workstation-are-now-free-for-all-users/) | No paid license required. Consider if UTM cannot meet recovery or management requirements. | Confirm exact macOS and Debian ARM support, local automation, multi-disk rollback and isolation. |
| [Lima with VZ](https://lima-vm.io/docs/config/vmtype/vz/) | Declarative Apple Virtualization Framework guests if repeating package builds proves difficult with UTM. | Verify exact host release, offline image provisioning and removal of shared mounts, forwarding and network dependencies. |
| [Direct QEMU](https://www.qemu.org/2021/12/14/qemu-6-2-0/) | AArch64 HVF and explicit device control if a UTM frontend limitation blocks testing. | Own firmware, console, image chains and cleanup. Verify the installed build supports HVF on this host. |

For any replacement platform, separately authorize a disposable trial.
Record macOS build, tool and backend versions and verify all of the following:

1. Confirm native ARM64 boot with active HVF for QEMU, no translation or
   software fallback, working systemd and a local console without networking.
2. Attach three independent virtual disks. With the guest shut down, snapshot
   or fully clone the baseline. Modify distinct disposable markers on all
   disks in the test copy and prove clean recovery without shared writable
   backing. Recheck firmware state and isolation after restore.
3. Verify NIC removal and all integration controls below inside the guest
   and in host settings. Reject automatic attachment on reboot or clone.
4. Test bounded local CLI inventory, status, cold launch with the GUI closed,
   graceful shutdown and repeat launch via utmctl or equivalent. Require
   reliable error reporting without guest SSH or an unattended GUI prompt.
   Record any manual clone steps. Stop on hangs or failed recovery.

#### Resource and isolation controls

- Start with 2 vCPUs, 3 GiB RAM, 20 GiB virtual system disk and two 4 GiB
  scratch disks. Budget space for full images and snapshot growth separately.
  Check host reserve and collector impact before allocation. Limit I/O, run
  one stress case at a time and suspend lab work if host pressure, collection
  delays or low space appear. Never pause the collector.
- Prefer verified offline installation media. A separately approved
  bootstrap window may use restricted egress for Debian installation,
  signed security updates and dependency preparation. Solstice's VPN may
  route guest NAT traffic into the home network. NAT is not isolation.
  Require an independently enforced allowlist for necessary mirrors and
  resolution only, denying host, LAN, VPN and other destinations over IPv4
  and IPv6. Verify policy and routes without contacting operational hosts.
  If isolation cannot be demonstrated, use offline media only.
- At every stage prohibit host disk passthrough, shared folders, clipboard,
  USB forwarding, production configuration and credentials. Use the guest
  console. Record package versions and input hashes, remove the virtual NIC,
  verify no external routes or unauthorized host integration and snapshot the clean,
  disconnected baseline. Recheck after restore. Never reconnect an acceptance
  clone. Refresh dependencies through a new reviewed bootstrap snapshot.
- Use ext4 root and separate scratch ext4 volumes. Keep mount propagation
  private. Establish a baseline user namespace and a disposable isolated
  variant with known mappings. Use guest-only administrative setup and a
  separate unprivileged observer with a controlled account, independent
  expected identity and restricted profile. Never run providers as setup
  root. Compare with independent fixture manifests and same-namespace
  references, not a second interpretation of provider output.
- Before native execution review a bounded offline driver, fixture inventory,
  independent supervisor, timeout and recovery plan. Use disposable inputs
  only. No capture, compression, production CLI or probing by trial writes.
  Separate fixture writes from observation. Stop on unexpected authority,
  namespace escape, wrong media or cleanup failure. Blocked kernel I/O may
  require guest reset. Never escalate the observer.

## Matrix conventions

Every row inherits the setup, teardown and record below. Split variants into
individual records with the same ID plus variant, environment and role.
**V** runs in e.2. **T** repeats on Lagrange in e.3. **S** requires independent
collector and compressor runs on target in e.4. Only listed repeats apply.
**Y** keeps the indicated edge cases synthetic. **U** uses the restricted
observer alone. **P** adds separate administrator fixture setup or recovery.
**Y-only** needs neither native execution nor privileges. Never induce faults
on valuable media. For S, prepare safe disposable fixtures before launch
and use final restrictions. If a required case cannot be isolated, mark it
BLOCKED. A guest cannot close a target or service requirement.

Start each variant from a known clean layout and record expected facts before
observation. Unless varied, use matching UUID and mount, root-owned protected
ancestors, service-owned 0700 leaf, adequate counters and both role requests.
Record the row-specific comparison, findings in order with multiplicity,
state, retry and outcome. Pass only if each expected distinction holds and
cleanup succeeds. After every case close observer handles, check descriptor
and process counts, restore fixture modes, ACLs, topology, options, limits and
namespace baseline, verify the underlying directory and repeat the stable
control. Revert disposable snapshots on doubt. On target stop and use the
approved recovery plan instead of resetting the host. Preserve failed records.

### A. Platform

Trace to `linux_directory.DirectoryWalk`, `linux_access`, `linux_mounts`
and their corresponding `tests/test_linux_*.py` ABI and facility cases.

| ID | Environment | Setup, observation and acceptance evidence |
| --- | --- | --- |
| A1 | VT U | Record kernel build, Python, libc, endianness, word widths and headers. Confirm little-endian AArch64, 64-bit long/pointer and 32-bit int. Check venv and native dependencies, run existing isolated suites on the selected revision and record package gaps separately from storage failures. |
| A2 | VTS P | Walk a directory, symlink and FIFO with O_PATH and O_NOFOLLOW. Compare pinned object type, device, inode and fdinfo mount ID to fixture facts. No link traversal or FIFO open for reading. Readable directory conversion must preserve association. |
| A3 | VTS U | Compare target headers and filtered execution with syscall 439, empty path and flags 0x1200 (AT_EMPTY_PATH and AT_EACCESS). Record separate permitted and denied controls and errno on pinned descriptors. Require effective semantics without path fallback. |
| A4 | VTS U | Check FS_IOC_GETFSUUID request 0x80111500 against target UAPI and actual ext4. On borrowed readable directory require integer zero, 17-byte response, length 16 and non-nil UUID matching independent provisioning bytes. Record agreement and continued descriptor usability. |
| A5 | V P + Y | Where available use a guest-only unsupported kernel or filtered fixture. Record observed errno and provider disposition. Unsupported facilities must fail closed without privilege expansion. Keep exact injected errno, malformed buffers and unsupported ABI combinations synthetic. |

### B. Mount identity

Trace to `linux_mounts.acquire_storage_identity`, `storage_identity.evaluate_storage_identity`
and tests for Linux mounts, storage identity and coordinated storage.

| ID | Environment | Setup, observation and acceptance evidence |
| --- | --- | --- |
| B1 | VTS P | Compare root-backed and exact dedicated fixtures in V, selected layout on target and services. Check mountinfo path boundaries, parent chain, fdinfo ID, device, namespace and independent UUID. Require valid identity only for matching ext4. Include escaped paths in V. |
| B2 | VTS P | Substitute a wrong expected UUID and separately an incorrect disposable volume. Record mismatch and operator block. In V also check wrong type and subdirectory bind rejection. A whole-filesystem bind or cloned UUID may be indistinguishable. Record that limit. |
| B3 | VTS P | Omit dedicated volume before launch, then restore it in a new observation. Require positive absence on complete topology, automatic retry with protected fallback and recovery of identity. Unavailable tables cannot prove absence. See C3. |
| B4 | VTS P | Insert an intervening mount without the requested leaf mount. Compare effective descriptor with covering path. Unexpected backing must not qualify as exposed root fallback. Record any sandbox-created boundaries. |
| B5 | V P | Stack mounts at one relevant point, then test unrelated mount churn separately. Require ambiguity or withheld association for stacks and unchanged identity for irrelevant changes. Compare namespace-local IDs only in the same acquisition window. |

### C. Structure

Trace to `linux_directory`, `directory_safety.evaluate_directory_safety`,
`test_linux_directory` and `test_directory_safety`.

| ID | Environment | Setup, observation and acceptance evidence |
| --- | --- | --- |
| C1 | VTS P | Compare valid chain with wrong leaf UID, GID, extra mode bits, untrusted ancestor and group or other writable ancestor separately. Record first obstruction and independent operator findings. Require exact leaf 0700 and no trust beyond an obstruction. |
| C2 | VTS P | Place link or regular file at ancestor and leaf independently. Remove a provisioned directory, then separately deny inspection. Record no-follow stop, confirmed missing versus unavailable evidence and no invented absence. |
| C3 | VTS P | Before mounting, compare root-owned non-writable fallback with writable, missing, inaccessible and unreadable variants. Keep associated metadata if readable conversion alone fails. Unsafe or confirmed missing requires operator correction. Mere inaccessibility leaves uncertainty. Never apply archive ownership to exposed fallback or write into it. |
| C4 | VTS P | Vary named-user and group ACLs and masks with known membership. Compare search and write outcomes against independently inspected effective ACL and mode. Record mapping and mask effects. No administrative inference from mode alone. |

### D. Execution and access

Trace to `linux_credentials.acquire_credentials`, `linux_access.acquire_directory_access`,
`classify_write` and corresponding credential, access and assessment tests.

| ID | Environment | Setup, observation and acceptance evidence |
| --- | --- | --- |
| D1 | VTS P | Compare real, effective, saved and filesystem UID/GID, supplementary membership, effective/permitted/inheritable/ambient/bounding capabilities and NoNewPrivs with independently specified account and unit profile. Require all ID positions to match, no bypass capabilities and NoNewPrivs set. In V vary expected profile without granting privileges. |
| D2 | VTS P | Establish genuine procfs source, PID namespace and calling-thread visibility independently. Compare thread-self samples and native TID stability without requiring cross-namespace numeric equality. Verify user and mount namespace anchors, parent-relative self UID/GID maps and each mount's ID mapping. Include translated guest fixture where supported. Record any unverified mapping. |
| D3 | VTS P | Compare pinned ancestor search and write, leaf search/read/write and fallback checks with known permitted and denied controls. Record skipped descendants. Missing permissions must not become allowed. Stable credentials alone confer no independent assurance. |
| D4 | VTS P + Y | Compare protected root-owned ancestor and fallback, temporary read-only restriction and unexplained denial. Retain raw denials. Only independent final association, context, mapping and POSIX ACL corroboration can establish administrative denial on eligible objects. Confirm temporary versus unresolved handling synthetically pending authority. No write probes. |

### E. Capacity

Trace to `linux_capacity.acquire_directory_capacity`, `storage_capacity.evaluate_storage_capacity`
and Linux and portable capacity tests.

| ID | Environment | Setup, observation and acceptance evidence |
| --- | --- | --- |
| E1 | VTS P | Compare one borrowed-descriptor fstatvfs sample to independent quiescent filesystem accounting. Record total, free and available blocks and inodes, fragment size and reserved difference. Require integer f_bavail × f_frsize and f_favail for floors, never substitution of free counters. |
| E2 | VT U + Y | Vary disposable policy around measured values without filling disks. Equality passes the respective floor, higher thresholds block automatically and both shortages survive. Keep huge counters and malformed inputs synthetic. Record quota status separately. Counters cannot guarantee write capacity under quotas. |
| E3 | VTS P | Compare writable control, per-mount read-only bind and separate read-only scratch superblock. Retain both mountinfo ro/rw fields, descriptor ST_RDONLY and topology. Expect either ro to imply the flag and both rw to clear it. Investigate any disagreement as disputed. Use independent isolated variants if sandbox stacking obscures the comparison. |

### F. Coordinated acquisition

Trace to `linux_storage.acquire_storage_observation` and `test_linux_storage`.
For races require a reviewed barrier around real operations, for example
after I0 and the single W0 capacity sample but before independent W1.
Use an out-of-band setup actor in the correct fixture namespace, acknowledge
the change and hold through I1 and final checks. Record event order and
confirm the change was visible. No sleeps as synchronization. If barriers
alter service context, use the guest for injection and leave affected service
claims open until a faithful exercise is possible.

| ID | Environment | Setup, observation and acceptance evidence |
| --- | --- | --- |
| F1 | VTS P | Repeat a quiet acquisition then allocate and release unrelated scratch data during the window. Compare W0/W1, I0/I1 and original descriptor. Expect coherent stable identity despite ordinary size, time and counter changes, with one counter measurement. |
| F2 | VTS P | In isolated disposable layouts only, persistently replace the path object, mount and ro/rw restriction separately across the barrier. Require detected contradictions to discard dependent evidence. A failed observation alone cannot prove replacement. Restore each fixture before the next run. |
| F3 | V P + Y | Compare isolated execution namespaces and profiles in separate runs. Only exercise within-window drift if safely achievable without elevating observer privileges. Keep unsafe credential switches, namespace transitions and exact dispute combinations synthetic. Record which changes were actually sampled. |
| F4 | VTS P | Compare open descriptors before and after 1,000 bounded cycles and record peak, latency, memory trend and exceptions. Check deepest supported walk in V against 67 additional explicit descriptors, excluding harness overhead. Lower guest soft limit separately. Require no leaks, borrowed-handle closure or false success under pressure. |
| F5 | VT P | During observation, simulate device loss on disposable virtual media first. Require separately approved target evidence using the actual USB transport and expendable media before valuable use. Record stale handles, kernel errors, timeouts and recovery after remount. Loss may leave a visible mount. Never infer absence or safety from cached success. Stop on blocked I/O and recover offline. |
| F5S | S P | Withdraw disposable backing in each actual sandbox during observation. Record visible topology, access failures and retained evidence. Require suppression of disputed data and verified recovery. No physical SSD removal. |
| F6 | Y-only | Retain injected ambiguous close, independent cleanup failures, exception unwind and exact resource limit cases. Require propagation, no double close and no disputed payload. Never corrupt a live descriptor to reproduce them. |

**Fault boundaries.** B3 exercises storage absent before invocation in all
environments. F2 tests sustained replacement and remounts using disposable
namespace-local fixtures, without disconnecting hardware. F5 tests device
loss inside the observation window. Require both S roles to exercise loss
visibility and failure handling on disposable backing through a controlled
fixture withdrawal or equivalent isolated fault. Record which effects were
reproduced. Keep any unobservable service behavior BLOCKED. This service
repeat cannot certify physical transport behavior, and the target F5 record
does not require pulling commissioned storage in either unit. Destructive
variants of F2–F5 require individual approval. Never disrupt real services.

Loss after collection begins belongs to [13.7](deployment-validation.md#subsequent-reliability-validation).
Startup observations cannot establish how later writes or synchronization
will behave.

### G. Final assessment

Trace to `storage_assessment.assess_storage`, `storage_readiness`, deployment
`Report`, `test_storage_assessment` and `test_storage_readiness`. Assess the
same finalized request in memory without further sampling.

| ID | Environment | Setup, observation and acceptance evidence |
| --- | --- | --- |
| G1 | VTS U | Assess a coherent observation with default unavailable authority. Require withheld trusted access and no overall READY. Record role, assurance gaps and sanitized ordered reasons. Provider success alone never authorizes startup. |
| G2 | VTS P + Y | Combine wrong ownership with independent low capacity where associated. Check separate invalid identity and unavailable capacity variants. Missing capacity must prevent readiness without hiding independent violations. Keep precisely injected provider failures synthetic. Current failure ownership depends on provider and coordinator contracts. A matching aggregate reason cannot prove provenance. |
| G3 | VTS P | Assess E3 and wrong, absent and disputed storage controls. Require FILESYSTEM_READ_ONLY only on verified associated intended storage with retained read-only evidence, BLOCKED with automatic retry. Structural identity failures remain visible. |
| G4 | VTS P + Y | Compare an independent unsafe ancestor with disputed downstream evidence. Only a positively revalidated structural prefix may survive without a bundle. No disputed leaf or effective access. Keep namespace, credential and cleanup prefix invalidation synthetic where unsafe. |
| G5 | Y-only | Recheck exact request and immutable assurance binding, empty samples, stopping ancestors, execution-profile ownership, repeated independent findings, operator retry precedence and single retained identity evaluation. No discarded identity evaluation or fabricated production assurance. |


## Target commissioning

The [December 27 H1/H2 record](lagrange-hardware.md#december-27-inventory-and-ssd-closeout)
closes the operator observations with qualifications. The [recovery-card boot](lagrange-hardware.md#december-25-boot-media-recovery)
demonstrated verified restoration and headless SSH with the SSD attached
and unmounted. On [December 27](lagrange-hardware.md#december-27-independent-recovery)
local console and independent SSH recovery passed with the SSD absent.
This satisfies both pre-commissioning access checks. It closes no native
case and leaves [H5 absence controls](#boot-without-the-ssd) open.
Reconcile the private
inventory and SMART baseline with fresh observations at e.3. Review
[discard, flush and power limitations](lagrange-hardware.md#commissioning-limits)
before H3. Preserve the verified independent SD backup and demonstrated
replacement-card recovery path. Destructive work still requires e.2 review,
fresh H1 and H2 checks and separate explicit H3 authorization.
The hardware wait does not block separately
authorized Kepler work or commissioning and packaging design.

Use a local operator, non-serial recovery, verified SD backup and a stable power
window. The [installed UPS](lagrange-hardware.md#ups-usb-and-local-nut) has
preliminary transfer observations. Sustained runtime and automatic power-loss
recovery remain unverified. Defer risky work during electrical instability or
remote-only access. Preserve the SD boot and root partitions. No validation
depends on the gateway, VPN, RTC delivery or collection cutover.

1. **H1 inventory (T, U).** Reconfirm Pi 4 Rev 1.5, AArch64, Debian 13.8,
   6.18.65+rpt-rpi-v8, Python 3.13.5 and systemd 257.13 against prior
   inventory. Record differences, available USB power and baseline error
   and throttling indicators. Repeat A1. Guest kernel, libc, procfs,
   security filters and virtual disks cannot establish Pi behavior.
2. **H2 identification (T, P).** Compare before/after device inventory,
   physical label, capacity, transport path and independent stable identifiers
   for the Crucial BX500 240 GB and StarTech USB3S2SAT3CB. Exclude the full
   SD boot/root ancestry, mounted, swap and otherwise held devices. Stop on
   ambiguous identity or existing data. Record negotiated USB 3 speed,
   UASP versus bulk-only transport, SMART passthrough and discard limits.
   Require review of degraded transport or missing diagnostics.
3. **H3 destructive gate (T, P).** Require explicit operator confirmation
   of the exact empty target and destructive scope. Reidentify immediately
   before provisioning. Create GPT and aligned ext4 on the SSD only. Record
   the filesystem UUID independently of the provider, check uniqueness and
   distinguish it from partition identity. Verify geometry and filesystem
   health. If uncertain stop without retrying on a different device.
4. **H4 disposable qualification (T, P).** Over about four hours, write
   8 GiB of checksum-known data initially, then alternate short bursts and
   idle monitoring. Cap cumulative payload writes including rewrites at
   16 GiB and metadata mutations (create, rename, delete) at 2,000. Reserve
   overhead within a proposed 20 GiB total host-write budget measured at
   the dedicated device, including journal traffic. Account for outstanding
   flushes before issuing another batch. If counters are unreliable or the
   budget approaches its limit, stop writes and record incomplete coverage.
   Internal NAND amplification is unknown. No endurance or fill test.
   Flush files and directories, cleanly unmount, remount and read back all
   retained checksums. Compare health indicators before and after. Stop
   immediately on mismatch, reset, I/O or flush error, undervoltage, unsafe
   temperature or unstable power. Preserve diagnostics and quarantine failures.
   Separate approval is required for discard on unused scratch space,
   abrupt device loss and any power experiment. Verify retained files after
   discard and leave it disabled if unverified. Protect the SD installation.
5. **H5 provisioning (T, P).** Record root-owned protected underlying
   directory and independent service denial before mounting. Review the
   [proposed options](deployment.md#telemetry-storage) and boot behavior
   before applying persistent changes. Mount by filesystem UUID at the
   exact policy path. Verify effective options, filesystem root, service
   UID/GID and 0700 mounted leaf independently. Test clean boots with SSD
   present, absent and restored, plus wrong-device controls. Require host
   recovery access, no fallback writes and renewed identity verification.
   Restore known-good mount configuration via verified local recovery on failure.
6. **H6 release (T, P).** Reconcile all T records, including F5 only on
   expendable media. Verify cleanup and repeat stable controls after any
   fault. Preserve private commissioning evidence and retire destructive
   fixtures before any valuable archives. Never repeat destructive tests
   against commissioned telemetry. No production start at this gate.

### December 27 H3 admission review

**HOLD for execution.** The [review gates](#review-gates) support
preparing a procedure. They require a reviewed disposition of applicable
guest cases, teardown and limitations before destructive work. No e.2d
sign-off or authority to bypass unresolved cases was found. The
[runner procedure](native-runner.md#later-execution-procedure) also
requires a reviewed physical target adapter before T. A manual command
draft cannot qualify that adapter or confer native PASS.

Offline review matched the sealed [150-pass inventory](native-runner.md#private-evidence-index)
to its published digest and reconciled the [selectable case matrix](../native_acceptance/matrix.py)
with the two separately sealed [D2.translated passes](native-runner.md#152-record-checkpoint).
The F2 and G4 stop records confirm no native dispatch. Across 81 variants
in two roles the result remains **152 PASS, 10 NOT_RUN, zero failures**.
This was a checkpoint and disposition review. It included no new guest
execution or independent replay of every underlying observation.

Completed guest controls support the methods for identifying a mount,
rejecting wrong UUIDs, checking absence and protected fallback, comparing
ownership, ACLs and credential mappings, checking available capacity,
distinguishing read-only layers and verifying stable repeats and cleanup.
They cannot identify a physical disk, authorize erasure, demonstrate
Pi boot behavior or prove write durability through a USB bridge.

#### Decision required at e.2d

The following is a recommendation for both collector and compressor.
None of the five pairs exercises a partitioner or formatter. For manual
H3 only, consider carrying them forward **as NOT_RUN** because it ends
unmounted and uses no archive path, provider verdict or readiness decision.

| Open pair | Why H3 can be assessed separately | Where the missing evidence matters |
|---|---|---|
| F2.object | No checked archive directory is replaced. Rebind the physical device before each write. Only a rehearsal passed. | Recheck scratch objects in H4 and the mountpoint in H5 after replacement. |
| F2.mount | No covering mount is created. Independently exclude use in every relevant namespace. | H4 remounts and H5 wrong-device controls need fresh mount association. |
| F2.restriction | No bind is used for access. Check device write protection and holders directly. | H4/H5 must distinguish changing bind restrictions from superblock read-only state. |
| G3.disputed | No provider capacity decision is consumed. Independently verify exact geometry and stop on conflicting identity. | Withhold disputed identity and capacity before scratch writes or readiness. Distinguish mount-only changes. |
| G4.prefix | No service path is provisioned. Protect system storage by independently tracing ancestry. | Verify protected ancestors before any mount and in H5. Retain only confirmed unsafe prefixes when deeper evidence is disputed. |

Review e.2 evidence, clean teardown, stopped environments and limitations.
For **each variant and role**, decide in writing whether it is required
before entry to the limited e.3 scope through H3 or may remain open for
that scope. Name the evidence, residual risk, independent safeguards,
approver and review trigger. Revisit before H4, H5 or any earlier dependent
T case. Authorize progression explicitly. A missing decision, failed
control or required open case blocks progression. Complete required guest
work under separate authority, reproduce discrepancies on fresh clones,
distinguish fixture and provider defects and review fixes and reruns.
If limited progression cannot be approved under the gates, finish the
applicable work or obtain an explicit plan revision. No waiver, blanket
e.2 closure or credit for unexecuted cases follows from this analysis.
Carry unresolved cases and mandatory T repeats into the reviewed record.
Two separately gated variants fall outside the ten. H3 makes no access
denial classification and induces no device loss. D4.unexplained needs
an independently established denial. F5.withdrawal requires guest-first
withdrawal and recovery approval before the later expendable-media T
repeat. Preserve the separate F5S sandbox controls for both services.
See the [remaining plan](native-remaining-execution-plan.md).

#### Physical adapter and sequence

**Before T, including manual H3.** H1–H3 are themselves T activities.
The [runner rule](native-runner.md#later-execution-procedure) therefore
applies before the first target repeat. The [selector](../native_acceptance/matrix.py)
admits V only. Its [contract](../native_acceptance/contract.py) and
[observer](../native_acceptance/observe.py) assume disposable VirtIO disks, two scratch filesystems and guest
mount setup. Never map a Pi to that profile or relax guest protections.

The shortest proposed path is independent review of a limited adapter
for H1–H3 in parallel with e.2d. The plan requires reviewed physical
controls. It prescribes no automated formatter. Specify which checks are
witnessed manually and which require code. Obtain explicit acceptance of
that division and qualify the required controls before use. Implement and
verify any missing enforcement first. The procedure review alone supplies
no such decision.

- Bind one authorized phase, host, boot, release, operator, deadline and
  recovery path. Separate restricted observation from privileged setup.
  Preserve independent supervision, trusted namespaces, before/after
  controls, abort, cleanup and independently verified private evidence
  transfer. Stop on uncertainty, interruption or drift.
- Support an inventory-only platform check without an SSD filesystem.
  For H2/H3 bind physical label and stable identifiers to USB route,
  geometry, current device numbers and disk sequence. Trace SD boot/root,
  aliases, mounts across namespaces, swap, loop backing and holders.
  Exclude all protected and in-use devices. Revalidate the sole partition
  and its parent after GPT. No reliance on a transient node name.

**Before manual H3.** Following e.2d and adapter review, separately
authorize [A1 and H1](lagrange-a1.md) and H2. Reconcile the target delta,
power margin, current verified independent backup, working local recovery
and administrative access, installed tool versions and options, fresh
health, stable power and empty-target exclusions. Resolve backup coverage
before reliance. Obtain explicit destructive authority for the exact SSD
and [approved design](deployment.md#telemetry-storage). Reidentify and
confirm **one GPT write**, verify the table and partition independently,
then reidentify and separately confirm **one ext4 creation**. Verify
health, geometry and unique filesystem UUID independently. Stop unmounted.

**Before H4/H5 or further native execution.** Review prior results and
remaining dependencies. Extend and qualify the adapter for each authorized
case, including verified mount and UUID binding, role credentials, ACLs,
scratch isolation, fault containment and measured write limits. Apply the
[H4 budget and H5 boot controls](#target-commissioning) under separate
approvals. Verify remount readback, protected fallback and present, late,
absent, restored and wrong-device behavior. Durability through actual power
removal remains unverified. Power loss, withdrawal and discard each need
separate authority.

**Before H6 and service activation.** Reconcile all required T evidence,
stable repeats, cleanup and retirement of fixtures. F5 requires expendable
media. H6 ends commissioning only. Require e.4 with reviewed launcher,
units, independent assurance, both [actual service contexts](#actual-service-contexts)
and rollback. Retain startup interlocks until separately authorized
cutover with trusted time, correct storage, capacity, health and capture
exclusivity confirmed.

### Boot without the SSD

H5 requires Lagrange to boot and remain remotely manageable without the SSD
while both uci-monitor roles stay inhibited. Verify management independently
from local recovery, with present, late, absent and wrong devices.
Record boot and management latency, mount job outcome, retry after restoration
and absence of root writes. Test the protected underlying directory before
mounting and after controlled absence. Never create a replacement archive.

Evaluate a UUID-based fstab entry with `nofail` and a bounded
`x-systemd.device-timeout` against measured cold enumeration and recovery
times. Consider a separate mount-job timeout for a present but stalled
device. Let boot proceed independently of storage. Compare explicit service
mount requirements and ordering with launcher readiness checks. A hard
dependency can prevent the launcher from running at all, requiring separate
reactivation after late arrival. Ordering alone cannot establish mount
identity. Require verified storage on each attempt, persistent administrative
inhibition and separately authorized activation. Review the generated unit
dependencies, timeout values and recovery policy with the launcher before
selecting any configuration.

## Actual service contexts

Run every S variant twice, once per role, on approved scratch storage before
cutover. Keep both draft ExecCondition interlocks intact. A lab unit or
interactive shell provides rehearsal evidence only. Until a separately
approved launcher can stop after assessment in the actual execution context,
mark these cases BLOCKED when attempted. Never invoke live capture or allow
compression as an acceptance side effect.

- Record final unit and drop-in digests, release, interpreter, invocation,
  explicit configuration and role. Distinguish collector invocation from
  compressor template instance with one explicit eligible date and originals
  retained. Verify effective restrictions inside the final process after
  sandboxing, including empty capability sets, NoNewPrivileges, syscall
  filters, ProtectHome, PrivateTmp, ProtectSystem=strict, ReadWritePaths and
  compressor PrivateNetwork. Check mount setup failures before process entry.
  An absent process supplies no provider evidence.
- Compare host and service topology separately. Check procfs provenance,
  PID visibility, user and mount namespaces, ID maps, ACLs and per-component
  operations under each exact invocation. Inspect sandbox binds, stacking,
  missing SSD visibility and fallback. Repeat E3 in each namespace and
  compare mount and superblock flags with ST_RDONLY. A sandbox mismatch
  blocks acceptance. Review the design before changing any restriction.
- Independently establish all eight ContextFact values and corroboration
  for the exact sampled components before trusting effective access.
  Require separate review of the authority source, binding, invalidation
  and negative controls. Recheck invocation substitutions, missing facts
  and conflicts. A synthetic authority, similar unit or matching IDs cannot
  supply production assurance. Without that review e.4 stays open.

## Evidence and limitations

Keep one private record per variant outside Git, with restricted permissions,
a versioned runner and fixture recipe, checksums and redacted results. Use a
small Markdown table or JSON record with these fields:

- Run ID, test ID, variant, role, source revision, local changes, environment,
  architecture, kernel, libc, systemd, interpreter and dependency versions.
- UTC window and time confidence, monotonic duration, setup and privileges,
  independent reference, preconditions, procedure and expected outcome.
- Observed values or comparisons, ordered diagnostics, status, artifact
  digests, cleanup verification, rollback, limitations and reviewer decision.

PASS requires observed agreement and verified cleanup. FAIL records a
contradiction or failed cleanup. BLOCKED means a prerequisite prevented
a reliable result. NOT_RUN means no attempt. NOT_APPLICABLE requires a
reviewed reason for exclusion. Never count inaccessible evidence as a pass.
Publish only sanitized summaries without raw procfs, credentials, addresses,
device identifiers, UUIDs or telemetry.

Repeat affected cases after changes to kernels, bridge firmware, filesystem,
unit restrictions or provider contracts. Sampling cannot exclude intermediate
replacement and restoration, namespace ID reuse, changes after observation,
latent write failure or sudden power loss. A successful flush test cannot
guarantee future durability. Decide VM tooling and offline dependencies,
recovery limits, transport exceptions, persistent boot policy, safe service
test entry and independent assurance ownership at their respective reviews.
