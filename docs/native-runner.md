# Native storage acceptance runner

**13.2.2e.2b complete and published. See [guest results](#kepler-guest-results) for e.2c.**
[e.1](native-storage-acceptance.md) remains authoritative. Lab preparation
is complete with the [local firmware limitation](lab-qualification.md#local-cold-recovery).
No further e.2c invocation, deployment, production authority or device action is approved.

## Files and inspection

Under [native_acceptance](../native_acceptance/), the package initializer is
inert. [The entry point](../native_acceptance/__main__.py) lists the
[inventory](../native_acceptance/matrix.py) unless explicitly armed.
[The contract](../native_acceptance/contract.py) validates tickets and handles
results. [Fixtures](../native_acceptance/fixtures.py) implement the disposable
guest administrator and barrier. [The boundary client](../native_acceptance/boundary.py)
requires independent authorization for both superblock transitions.
[The observer](../native_acceptance/observe.py)
calls the real acquisition and assessment APIs. [Synthetic checks](../native_acceptance/checks.py)
are outside both application suites. No service, management or transport dependency.

Safe inspection and synthetic verification on Solstice from the checkout root

```sh
.venv/bin/python -B -m native_acceptance
.venv/bin/python -B -m unittest -v native_acceptance.checks
```

## Execution contract

For later authorized V execution only. One reviewed ticket binds one
case.variant, environment and role to one boot and namespace. No wildcards,
default targets, fallback search, retry, automatic rollback or arbitrary
shell input. The only role values are collector and compressor. Run each
separately. U requires an already restricted observer. P requires a separate
administrator and drops supplementary groups, bounding capabilities, GIDs
and UIDs with NoNewPrivs before observing in a child. The observer checks all
four ID positions, empty groups and five zero capability sets. Neither role
starts an application command. The coordinator uses the exact policy, role
and ServiceIdentity again in assess_storage with no authority. A passing
negative control can have a BLOCKED application report. READY is never expected.

Use a fresh root-owned 0755 directory `/run/storage-acceptance` on tmpfs.
Create private 0700 admin and observer subdirectories owned by root and the
restricted UID respectively. Prepare four root-owned regular JSON files,
readable by the intended caller and never group or other writable. Have the
external supervisor check every file and source before loading Python.
Use a trusted immutable release tree, no links, shadow packages, bytecode
caches or user-writable ancestors. Keep Python, tools and environment pinned.
The ticket and separate approval string prevent accidental execution.
They cannot authenticate a dishonest administrator.

- `request.json` contains exactly the fields in `contract.FIELDS`. Use
  environment V, a fresh 3–32 character lowercase run name beginning with a
  letter, digits and hyphens allowed, UID and GID 1000–59999 for a dedicated
  otherwise idle account, and integer deadline seconds up to 90 or 900 for
  F4.cycles. Set approval to `P/run/case.variant/role` or its U equivalent.
  For P the authorization must cover the named mutation, restoration and
  C1.valid repeat. Require individual destructive approval for F2–F5.
- Pin application and runner Git revisions separately as 40 lowercase hex
  digits. For application_sha and runner_sha use source_hash on uci_monitor
  and native_acceptance separately. Hash sorted relative Python filenames,
  each followed by NUL, lowercase file SHA-256 and LF, as one SHA-256 stream.
  Verify complete offline inputs independently, including non-Python files.
- Pin boot UUID, initial_namespace and namespace mount inode numbers,
  user_namespace inode and raw self uid_map and gid_map SHA-256 values.
  Pin system, a and b as distinct objects with node (whole VirtIO basename),
  serial, uuid (filesystem) and device (partition major:minor). System means
  the disk containing root. Match independent provisioning records and
  live kernel identities. Never derive approval from the discovered values.
- provenance, headers and regression are lowercase SHA-256 pins for the
  other three files named after those fields with suffix `.json`.
  [compare_proofs](../native_acceptance/contract.py) specifies required
  fields. Provenance repeats the independent identity, revision, account
  and approval bindings, inventory digest and all safety attestations.
  Include prior_record for B3.restored, F3 and D2.translated and the earlier
  UID or namespace for the F3 comparison. Headers require the reviewed
  AArch64 syscall numbers, flags, ioctl request and reference record digest.
  Regression requires application revision, PASS and record digest.
  Privately verify referenced records including filtered execution policy,
  header provenance, mount mappings, dependencies and quota status before
  issuing proofs. Claims about the host cannot be established inside a guest.

Example **only after separate authorization**, with the reviewed package
and application directories under the same root. Run under an independent
process-group supervisor. Use the digest of the exact request bytes
supplied through the approved management path.

```sh
"$PYTHON" -I -B -S -c 'import sys,runpy; sys.path.insert(0,"/opt/storage-review"); runpy.run_module("native_acceptance",run_name="__main__")' execute "$REQUEST_SHA256" P/trial-001/C1.valid/collector
```

The invocation is local to the guest. Use an empty environment except
trusted system PATH and C locale, no inherited descriptors beyond standard
streams, a private session and single-threaded supervisor. Require external
CPU, memory, task, evidence and elapsed limits. Suggested starting limits
are 1 CPU, 256 MiB, 16 processes and 1 MiB evidence per run. Review against
the 3 GiB guest and live headroom. Bound management independently.
The runner limits command waits to five seconds each, uses a monotonic
deadline, alarm and bounded result size. Hard expiry may leave only a start
record. Treat signal death, stalled kernel I/O, missing final records,
management loss, mismatched digests or incomplete cleanup as uncertain.
Stop, retain and reconcile independently. Never replay. A hung kernel may
require separately approved offline recovery.

### Persistent between-walk changes

[The fixture supervisor](../native_acceptance/transitions.py) witnesses
F2.object, F2.mount, G4.prefix, F2.restriction and G3.disputed. This is a
runner contract. It grants no live authority. Each role needs its own
approval, isolated disposable clone, verified private namespace, sole
administrator of the fixture and independent export review. A second
console alone cannot establish the state between walks.

Use the existing fork-local sequenced socket and absolute deadline.
Each grant requires a fresh run binding, the expected phase, a quiet
channel and a live restricted child with the verified parent, start times,
namespaces, maps and credentials. The parent holds directory anchors and
checks visible paths, mountinfo, statx and statmount. Compare every live
path and readable descriptor via procfs at the second root open and again
at the final credential sample, while both walks remain open. G4 stops
at the writable prefix. The parent must still check the leaf below it.

- F2.object parks the exact prepared object and requires a distinct
  replacement with comparable ownership and mode on the same mount.
- The four mount cases require the recorded system fallback and a unique
  A bind. F2.mount and G4.prefix add exactly one B layer above A.
  F2.restriction and G3.disputed set only the bind read-only while the
  backing superblock remains writable. Qualify the pinned ARM64 kernel
  and descriptor operations (open_tree, move_mount, mount_setattr)
  before use. Unsupported interfaces stop the run.
- Recheck pins and visible objects immediately before the operation.
  Confirm the exact delta before granting W1 and verify it again at W1
  and child exit. Require the disputed finding and withheld evidence.
  G4 retains only its independently matched structural prefix.
  G3.disputed omits discarded counters and the capacity flag.

Record the unique mount IDs of the original tree and both sources before
setup changes. Compare each detached clone's statx unique ID with the
attached layer. Pass the setup pins across fork as values. A reused legacy
mount ID cannot establish continuity. Restore the original mount pins
before restoring metadata. F2.object requires a sole trusted parent, an
exclusive directory-relative create, a separately verified empty root-owned
directory and matching held and visible identities before fchown. Keep both
directory handles and both parent handles through reversal. Use
renameat2 with RENAME_NOREPLACE for both moves. Preserve any unidentified
object and stop if a required descriptor operation is unavailable.

The final descriptor grant releases the restricted child to finish
assessment. Only a complete successful child record may finalize W1.
Validate the diagnostics, aggregate readiness and retry, withheld evidence,
probe coverage, acquisition counts, resources and both walks. Require two
UUID queries for ordinary unstacked leaves, just W0 for F2.mount, and
none for G4.prefix. G4 stops before the leaf and must report the matched
ancestor prefix with null access. G3.disputed records that one sample was
taken without retaining its values or a read-only flag. Preserve partial
checkpoints as incomplete evidence. A verified contradiction retains FAIL.

Preserve the transition journal in private.json alongside the existing
barrier, observations and restoration evidence. Retain the independent
supervisor log and all original files. Missing or ambiguous observations
cannot prove a change. Contradictions retain FAIL, unresolved execution
retains uncertainty and neither permits replay. On successful observation,
unwind only verified layers in reverse order, check the exposed identities,
restore original objects and metadata, verify exact layout and repeat
C1.valid. Require independent marker, release and teardown verification.
No polling, automated recovery or additional serial protocol is required.

### Mandatory superblock transition checks

Only E3.super-ro and G3.super-ro use the native boundary protocol. An
older supervisor cannot run these variants. Keep the existing request and
seven native objects. Re-pin the eight runner source files and use the
reviewed supervisor, inventory adapter and separate journal exporter.
No qualification message authorizes a native command.

Before starting the privileged fixture, the single-threaded supervisor
creates an exclusive root-owned 0700 directory at /run/uci-ro3-RUN with a
0600 gate socket. Never reuse a directory. Use a fresh Unix SOCK_SEQPACKET
connection per transition, no inherited socket, no ancillary descriptors
and canonical JSON packets of at most 8192 bytes. Both processes check
kernel peer credentials, direct parentage, PID/start identity, namespace
and endpoint identity. The connection closes before the observer forks.
A request binds the exact ticket digest, case, role, run, boot, both
processes, source revisions and hashes, disks, owned layer, deadline,
direction, ordinal and fresh challenge. Bind scratch source mounts and
the validated snapshot pair through the supervisor journal digest.

1. Require exclusive writable A and B, one owned writable A root bind,
   no restricted child and no conflicting references. Independently check
   the original source mounts, device and filesystem identities, security
   options, marker and metadata. Enumerate all relevant task and namespace
   views, pins, mounts, descriptors, raw devices, mappings, holders and
   swap twice. Compare full fingerprints including equal-count changes.
   Stop on missing, changing, ambiguous or inaccessible evidence.
2. Publish both scans and the decision before granting one command.
   Use the same monotonic clock. Reject at or beyond 100 ms from first
   scan start or 5 ms from final scan completion, including journaling,
   IPC and validation. Earlier deadlines prevail. Check immediately before
   dispatch of the fixed mount utility. Retain the attempted dispatch
   timestamp before invocation, including on timeout or failure. Expiry
   before invocation leaves it absent. Only a successful return changes
   the receipt from uncertain to returned. Preserve the primary error
   if receipt delivery fails. The inert marker shares authentication,
   response validation, socket checks, command preparation and the final
   clock check. Its separate domain and response cannot authorize dispatch.
   Neither syscall entry latency nor
   atomic exclusivity is guaranteed. Require the controlled isolated guest
   and exclusive administrative lifecycle throughout.
3. After entry verify source ro/ro and bind rw/ro or ro/ro independently.
   Preserve B unchanged. Require the existing W0, UUID, walk, assessment
   and restricted observation checks. After reaping the child, require
   verified entry, successful observation and a new restricted-state
   inventory and grant before restoring A. Bind the observation digest
   and compare it with the final private bytes. Verify rw/rw before
   ordinary bind removal, then require original topology, independent
   writable control and complete ordinary teardown.
4. Keep exclusive sequenced, hash-linked supervisor evidence outside the
   native output tree. Export even on failure, verify against the ticket
   and receipts, and require complete independent reconciliation before
   any subsequent ticket. Keep existing limits, including the 45-second
   ticket, five-second command timeout and bounded evidence transfers.

Missing evidence, peer loss, expiry, command errors or uncertain state
stop progression. Never request another grant or retry a command. Failed
cleanup can leave actual storage state uncertain even when the cleanup
result is FAIL. A dead restoration peer can leave A restricted. Preserve
partial evidence and require independent read-only reconciliation and
separate authorization for exceptional recovery. No automatic remount,
forced or lazy unmount, or reboot. This protocol requires separate ARM64
release and mounted-state qualification before use.

## Coverage

Each row inherits the exact [approved comparisons](native-storage-acceptance.md#matrix-conventions)
and teardown. The list command expands variants. The table shows native scope
and setup, with exceptions in the last column. Y entries remain in the
corresponding application synthetic suites. T and S repeats are inventory
only until platform adapters, authority and recovery have been reviewed.
The e.2b entry point rejects them. F5S is a repeat, giving 38 families.

| Family | Scope | Variants and evidence or remaining gate |
|---|---|---|
| A1 | VT U | platform. ABI widths, byte order, libc, interpreter and kernel. Require separate pinned headers, imports and regression evidence |
| A2 | VTS P | directory, link, fifo. Match both pinned walks to the fixture. Require two distinct readable conversions matching type, device, inode and fdinfo mount ID for directories and none for link or FIFO |
| A3 | VTS U | permit, deny. Filter permits syscall 439. Verify leaf X/R/W on 0700 versus X/R with W returning EACCES on 0500. Bind probes to component indices |
| A4 | VTS U | uuid. Two real 17-byte ioctl responses, length 16, independent filesystem bytes and descriptor reuse |
| A5 | V P | filtered. Child-only ENOSYS filter. Y errno, buffer, abi |
| B1 | VTS P | dedicated, root, escaped (V only). Run selected layout later on T/S. Parent chain, device and UUID |
| B2 | VTS P | wrong-uuid, other-volume. V also wrong-type and sub-bind. A whole bind or duplicate UUID alone cannot identify backing |
| B3 | VTS P | absent then restored in a new run. Independently pair the records |
| B4 | VTS P | intervening. No fallback bundle under another covering filesystem |
| B5 | V P | stack, churn. Corroborate visible layer by fdinfo and unwind verified layers. Require coherence and unchanged associated storage through unrelated bind |
| C1 | VTS P | valid, uid, gid, mode, owner, group, other. Wrong UID at 0700 can prevent readable conversion. Retain obstruction and withhold unresolved leaf interpretation |
| C2 | VTS P | parent-link, parent-file, leaf-link, leaf-file, missing, inaccessible. Stop at first obstruction |
| C3 | VTS P | protected, writable, missing, inaccessible, unreadable. Root-backed mountpoint only, no archive write |
| C4 | VTS P | user-allow, user-mask, group-allow, group-mask. Named ACL, primary group, effective mask and syscall comparison |
| D1 | VTS P | profile and V-only mismatch. Vary expectation alone |
| D2 | VTS P | baseline and V-only translated where supported. Independently establish proc, PID and per-mount mappings. Withhold if inaccessible |
| D3 | VTS P | allowed, denied, fallback. For denied require a 0100 observer-owned leaf with X allowed and both R and W returning EACCES. Ancestor denial alone cannot pass |
| D4 | VTS P | ancestor, fallback, readonly. Gate unexplained pending an independent fixture for a denial without a known cause. A mode-based denial belongs to D3. Y temporary, unresolved |
| E1 | VTS P | accounting. Independent quiescent statvfs and borrowed fstatvfs, reserved delta and inode counters |
| E2 | VT U | equal, bytes, inodes, both. Floors relative to available values. Y huge, malformed |
| E3 | VTS P | writable, bind-ro, super-ro. Compare mount, superblock and ST_RDONLY |
| F1 | VTS P | quiet twice with both samples retained and compared across walks, UUID, topology, probes and findings. Counter drift alone is permitted. For allocation, allocate, sync and release 64 KiB on scratch across the barrier |
| F2 | VTS P | object, mount, restriction. Record original, observer-owned prepared, replacement and restored identities. Check parked identity before removal and original identity after mode and owner restoration |
| F3 | V P | namespace, profile in separate reviewed environments. Y credentials, transition, disputes. No unsafe within-window switch |
| F4 | VTS P | cycles (1,000), V-only deep (32 components, 67 explicit descriptors maximum) and pressure. Counts, RSS and timing. Pressure disables trace-only descriptor opens and requires EMFILE from an application open, unavailable evidence and no coherent success |
| F5 | VT P | withdrawal disabled. Needs reviewed virtual withdrawal protocol, offline recovery and later separate expendable physical USB test |
| F5S | S P | sandbox-withdrawal disabled. Requires both final invocations and isolated loss visibility without physical removal |
| F6 | Y | close, cleanup, unwind, limits |
| G1 | VTS U | untrusted. Coherent mechanism observation with access withheld and no READY |
| G2 | VTS P | owner-low with group-readable wrong UID, invalid, unavailable via child fstatfs filter with wrong GID. Y provider |
| G3 | VTS P | writable, bind-ro, super-ro, wrong, absent, disputed. Retain read-only reason only for associated storage |
| G4 | VTS P | prefix. Unsafe ancestor with downstream mount dispute. Y namespace, credentials, cleanup |
| G5 | Y | request, assurance, empty, stop, profile, duplicates, retry, evaluation, discard |
| H1 | T U | inventory. Pending actual Pi, transport and power baseline |
| H2 | T P | identification. Pending independent device identity and SD ancestry exclusion |
| H3 | T P | provision. No formatting path. Requires separately approved empty device and geometry |
| H4 | T P | qualification, discard, abrupt, power. Budget arithmetic only. Each optional experiment separately gated |
| H5 | T P | present, absent, restored, wrong. Boot and management recovery pending |
| H6 | T P | release. Requires reviewed target evidence and fixture retirement |

## Later execution procedure

1. **Prepare and review offline.** Follow [local recovery](lab-setup.md#local-recovery)
   including the firmware comparison, 128 GiB limit, 200 GiB reserve, stopped
   original, independent three-disk backing and new disposable VM identity.
   Do not register the cold copy. Require marker, package, system and both
   scratch disk checks before any mutation. Verify the exact serial, partition,
   UUID, extent, mount, holder, swap and signature inventory from trusted
   records through to the running clone. Verify no shared writable storage,
   physical passthrough, agents, forwarding, routes or production inputs.
   A cloned filesystem can repeat an original UUID. Guest proofs alone
   cannot distinguish the original. Keep it stopped and inaccessible.
2. **Pin the release.** The [preserved guest payload](lab-qualification.md#offline-application-verification)
   came from `99f03235a8ac4d40f1e648c524a1c4a6b3903ba6`.
   Its uci_monitor tree matches the e.2b development base
   `eaca1e7cfb5ba3e74eb8525e2c3ce769ebfcfd4b` in Git. Verify bytes again
   in the clone. Select the actual later reviewed runner commit independently.
   Assemble allowlisted regular files on read-only offline media, no repository
   metadata or private inputs. Verify both manifests and import origins after
   transfer. Use the pinned venv, verify approved native imports and run the
   primary regression separately. Review native headers against the exact
   guest ABI offline. Missing evidence or utilities block applicable runs.
   Eject media and recheck isolation.
3. **Prepare the supervisor.** Require a private mount namespace with
   recursively private propagation, genuine procfs, known user and PID
   namespaces and reviewed self and per-mount mapping evidence. Record
   kernel, libc, systemd, package versions, interpreter and clock confidence
   separately. Require a trusted exclusive administrative session, no other
   observer processes, no external users of scratch, no competing namespace
   changes and no privilege-bearing inherited descriptors. Use an external
   deadline and record process exit even when the inner runner dies.
   Verify Python standard library, mount, umount, getfacl, setfacl, unshare,
   setpriv, stat, findmnt, lsblk, blkid and independent recovery access.
4. **Establish the allowlist.** Under a new root-owned 0755
   `/var/lib/storage-acceptance` on ext4 root, use only preverified empty
   protected directories a and b. Test denied observer writes by access
   inspection, never a trial write. Mount the exact approved scratch partitions
   there in the private namespace, ext4 rw,nodev,nosuid,noexec, no additional
   binds, ACLs, quota or aliases. Check disk A and B root inode 2, root
   ownership and original modes. No reformatting. Keep existing markers
   untouched. The external supervisor owns these initial mounts and the
   final unmount and underlying checks. All system-disk fixture changes
   are limited to this disposable subtree. Evidence is in tmpfs.
5. **Issue one ticket.** For U only, prepare a stable A root owned by the
   dedicated UID and GID with mode 0700 before dropping privileges, except
   0500 for A3.deny. Independently verify ordinary DAC, no ACL overrides
   and a writable mount. For A3 require a reviewed filter that admits
   faccessat2 with the approved flags. Bind its digest as filter_record
   and attest filter_allows_faccessat2 in provenance. Seccomp mode alone
   is insufficient. Repeat the deny control before supervisor restoration,
   then confirm the ordinary 0700 stable control externally. Keep B
   protected. Run without groups or capabilities, with NoNewPrivs and for A3
   a separately verified syscall filter. Preserve the original mounted-root
   metadata for restoration by the supervisor after U. For P start with
   protected scratch roots. The parent creates only the named run subtree,
   transient binds and explicitly scoped scratch changes. B1.root and
   F2.object use dedicated disposable system-disk test directories.
   C3 never provisions an archive on exposed storage. Stop immediately on
   namespace, mount, privilege, marker, resource or backing disagreement.
6. **Order.** Start with A1 and stable controls for both roles, then A2–A4,
   B1, C1.valid, D1–D3 baseline, E1–E2 and G1. Review before negative
   structure, access, capacity and identity variants. Pair B3 absence with
   a new restoration observation. Isolate filtered controls, translated
   namespace and profile comparisons, read-only superblock and all F/G
   transitions. D2.translated requires independently prepared nonidentity
   UID and GID maps and retained visibility for validation. Do not grant
   capabilities to the observer to overcome a limitation. Run quiet F1 and
   F4 before destructive barriers. Use fresh disposable clones for destructive
   variants and after any uncertainty, resource fault or drift. No F5 until
   a separate approved withdrawal and offline recovery mechanism exists.
7. **Barrier and teardown.** The second root open pauses after the first
   walk and acquisition. The administrator receives a single packet, performs
   the selected operation, checks it and acknowledges. Changed state persists
   through final observation except the intentional allocate/release pair.
   No timed sleeps. A failed or uncertain run stops without automatic repair.
   On success unwind only recorded mounts and created identities, restore
   ACLs and modes, check layout and counts and repeat the stable observation.
   Then the external supervisor verifies child exit, namespace and limit
   restoration, sync, clean unmount, underlying protection and unchanged
   marker hashes. Require review of both records before case acceptance.
8. **Export before shutdown.** Use [Stage D](lab-setup.md#routine-stage-d-operation)
   within qualified limits, verify guest and host byte counts and SHA-256,
   publish exclusively and index privately. Never lose a tmpfs record on
   shutdown. On export failure stop and arrange separately authorized
   preservation before powering down. Preserve ambiguous environments,
   avoid replay, and follow the stopped-clone identity and disposal procedure.
   Confirm the original and cold copy still match. Automate preparation and
   group authenticated work. Human input is limited to credentials, significant
   approvals and unavoidable GUI operations. In the next authorized private
   controller copy distinguish login and sudo prompts, confirm login before
   requesting elevation, and confirm elevation. No controller change here.

**Lagrange.** Follow [target commissioning](native-storage-acceptance.md#target-commissioning)
with a local operator, independent SD recovery, stable power, reviewed
SSH management and separate evidence transfer. Replace the V-only identity
and mount setup with a reviewed physical target adapter before T. Require
actual service invocation and independently reviewed authority before S.
Keep both startup interlocks. Neither a VM nor a shell can certify those gates.

H4 remains disabled. The planning helper checks a four-hour ceiling, 16 GiB
cumulative payload including rewrites, 2,000 mutations, no outstanding
flush and strictly less than 20 GiB dedicated-device writes including a
positive overhead allowance. Begin with 8 GiB checksum-known payload, then
bounded bursts and idle monitoring only under later approval. Payload cannot
substitute for measured total writes. Stop before approaching limits, on
unreliable accounting, mismatch, reset, I/O or flush failure, undervoltage,
unsafe temperature or unstable power. Require file and directory flushes,
remount readback and health comparisons. Quarantine failures. No fill,
endurance, discard, abrupt loss or power experiment is authorized.

## D2.translated runner contract

This V-only P case and its restored C1.valid control each require a fresh
restricted observer. Both roles passed in the [152-record checkpoint](#152-record-checkpoint). The ordinary request fields
are unchanged. The application, parent identity maps, initial user namespace
and private mount namespace remain independently pinned.

Before issuing a ticket, check both sealed D2.baseline exports against the
accepted inventory, including case, role, PASS, cleanup, request and summary
digests. The independently pinned regression proof adds a `d2` object with
exactly three distinct lowercase SHA-256 values. `collector` and `compressor`
identify the respective private record bytes. `rehearsal` identifies the
approved witness manifest. Never populate these pins from the proposed
ticket. The provenance proof must supply the same-role `prior_record` and
a `translation` object with these exact fields.

| Field | Value |
|---|---|
| uid | `"0 0 1\n1000 45000 1\n"` |
| gid | `"1001 45001 1\n"` |
| inner | `[1000, 1001]` |
| rehearsal | Reviewed rehearsal digest from the independent proof |

Each map row is child ID, parent ID and count. Reserve the outer identities
45000 and 45001 independently. UID zero preserves root anchor ownership
and requires trusted setup. GID zero is unmapped. The initial-view parent
owns preparation and restoration. It pins the blocked supervisor's PID,
start time and mount namespace before granting setup. The supervisor uses
SETUID, SETGID, SETFCAP, SETPCAP and SYS_PTRACE for bootstrap, retaining
only SYS_PTRACE for cross-process checks after mapping. Deny setgroups.
Complete bootstrap within five seconds and the original absolute deadline.

Require genuine procfs, direct namespace ancestry and matching boot, process,
thread, parent and namespace identities. Before granting acquisition and
again after it, verify all four UID and GID positions in both views, empty
groups, all five capability sets empty and NoNewPrivs. Retain independent
anchors continuously through both walks. Verify statx unique mount identity,
statmount basic filesystem and mount fields with ID mapping clear, fdinfo
mount IDs and associated mount rows for the root, ancestors, scratch roots,
bound leaf and procfs. Compare each ordered component of each walk against
its projected anchor including mode, UID, GID, device, inode and mount ID.
Check both readable conversions. No between-walk transition is permitted.

The private record stores the parent pin, worker and observer exits,
`translated` witness data and separate `observations` for each action.
Require canonical, run-bound completions and matching wait status at both
hops. Exit 0 requires complete evidence. Exit 2 carries a verified
contradiction, 3 a blocked prerequisite and 4 an uncertain outcome.
Preserve checkpoints and available partial observations. Missing, malformed,
truncated, late or inconsistent completions cannot certify a result.
Keep uncertain execution or cleanup blocked, retain evidence and stop
without replay regardless of the application's storage retry advice.

Keep packets within 8,192 bytes and the worker frame within 49,152 bytes.
Budget 24,576 serialized bytes per action for the translated report so
both actions and fixture metadata fit the 65,536-byte private record.
Check the complete seven-object export and enclosing log. Split oversized
delivery inputs into separately size- and digest-pinned data parts within
the existing 65,536-byte upload limit. Validate ordered reconstruction,
bounded decompression, exact source inventory and import origins before use.

Offline checks do not qualify scratch visibility, process authority or
restoration on the guest. Require an actual reviewed release, independent
supervisor qualification and separate role approvals. Verify namespace
release, descriptor closure, restoration, markers and export before any
further ticket.

## Records and verification

The fresh directory name is run-environment-case.variant-role. Schema 1
uses started.json, private.json and summary.json with exclusive publication
and 0600 files. The request and proof hashes bind private versions, fixture
identity and expected variant to the matrix and runner revision. Keep those
inputs with the records. Private output includes UTC with confidence
unverified, elapsed seconds, phase, preconditions, observed metadata, ordered
checks including duplicates, timing and resource samples where obtained,
execution and cleanup outcomes, retention and reason. Keep barrier, reference
and supervisor evidence separately identifiable. Verify summary digest against
the exact private bytes. A partial record cannot establish success.

Private failures include a stable checkpoint such as control.probe-results,
pressure.no-application-emfile, walk.count, stable.repeat or object.parked.
Keep the observed component sequence, terminal obstruction, conversions,
probe indices, pressure source, child exit and mount layers when available.
The terminal missing or inaccessible component alone lacks an open descriptor.
All other component and trace counts must match. Each unmount checks the
visible layer against the recorded device, inode, mount ID and topology,
then verifies the layer exposed. Numeric ID order conveys no ownership.
The summary omits checkpoint details and exception text. Incomplete records
and abrupt supervisor loss still require independent reconciliation.

Illustrative synthetic summary with a placeholder digest

```json
{"case":"C1.valid","environment":"V","role":"collector","execution":"PASS",
 "cleanup":"FAIL","status":"FAIL","reason":"contradiction","sha256":"<64 hex digits>"}
```

Only the fixed summary fields are candidates for publication after review.
Never publish raw records, UUIDs, serials, device numbers, credentials,
unrelated host details or telemetry. FAIL denotes contradiction or cleanup
failure. BLOCKED denotes missing prerequisites or uncertain completion.
Invalid tickets and missing records require supervisor reconciliation.
NOT_RUN means native execution never started. Host preparation, clone startup
and qualification-only rehearsals do not change it. Only an independent reviewed applicability
disposition can assign NOT_APPLICABLE. The runner never assigns it.
Runner PASS covers only the scoped comparison and local cleanup. A failed
outer cleanup invalidates acceptance even with a passing inner record.

**Solstice verification.** On the development base, 1,158 primary tests
passed in 3.382 s and 100 analysis tests passed in 5.267 s. Commands were
`.venv/bin/python -m unittest discover -s tests -v` and
`MPLBACKEND=Agg .venv-analysis/bin/python -W error::UserWarning -m unittest discover -s tests_analysis -v`.
All 73 separate synthetic runner tests passed. Coverage includes selection, pins, proof and
budget rejection, barriers, deadlines, interruptions, evidence integrity,
redaction, cleanup and scripted application integration. The prior ARM64
1,158 result and controller results (70 original, 88 phase-specific with
70 inherited) remain separate. At e.2b publication all native cases were NOT_RUN.

### Published B2 evidence extension

For new B2 records, the restricted observer copies `policy_uuid` from
the effective policy before acquisition. Compare it with the authorized
ticket independently of the mounted source. Wrong-uuid expects B while
observing A. Other-volume expects A while observing B. Both require two
matching descriptor UUID observations of the actual volume. Wrong-type
and sub-bind retain expectation A.

Only wrong-type adds `observations.tmpfs`. Before the application probe,
the observer selects the mountinfo row by descriptor mount ID and records
the namespace, mount and parent IDs, path, root, filesystem, device,
inode and separate ordered mount and superblock option lists. The parent
checks the ticket namespace and fixture layer, including the restricted
mount flags. Require the superblock size limit and the same descriptor's
`f_blocks × f_frsize` to agree at 1 MiB. Free and available space vary
with use and cannot establish the limit.

Keep these fields in private evidence. Recheck them after export against
the pinned ticket, fixture layer and independently established inventory.
The accepted and published extension passed 80 synthetic runner tests,
including the 73 tests from e.2b. The 60 accepted guest records retain
their original runner revision (`7bba9e2`) and need no new fields.
At publication of that extension, B2 was still NOT_RUN.

### Published B5.churn evidence extension

The application measures access during the primary walk (W0). Its second
walk (W1) rechecks identity. Only for B5.churn, the runner records the
application calls separately from supplemental W1 probes. At the second
UUID query, the restricted observer borrows the still-pinned W1 path
descriptors for effective search and write checks on each ancestor and
search, read and write checks on the archive. These checks write no files.
The application retains descriptor ownership and its original probe sequence.

Compare both windows in private `observations.churn` against the ticket,
thread, restricted credentials, mount namespace, component indices, object
identities and application trace. Require the same archive mount on A,
both A UUID readings and coherent associated storage. Capacity remains
a single application sample. The observer checks the sibling before the
change and brackets the supplemental probes with descriptor-selected
observations of the held B bind. Cross-check those observations against
the administrator's covered and mounted objects and the intended sibling
path. Require W0, change, held and W1 finalization in order. Stop on
missing or conflicting evidence. The post-restoration C1.valid control
cannot establish W1 access.

The accepted extension passed 89 synthetic runner tests. A separate
scripted integration check exercised real application acquisition for
both roles. Both walks remained pinned during supplemental probes and
the application observations, access logs and cleanup matched controls.

At B5 extension publication, 74 of 162 selectable guest records were accepted, including
60 on `7bba9e2` and 14 B2–B4 records on `bdf89ca`. The remaining 88,
including both B5 variants, were NOT_RUN. The C4 checkpoint below is
historical. Pin the complete runner source inventory and verify the
complete bounded serial envelope before delivery. Use a fresh exclusive
release alongside the previous releases, recheck the unchanged application
and immutable runtime, and verify source hashes, permissions and isolated
import origins before issuing tickets.

### Published consolidated runner evidence revision

The E3 preflight stopped before issuing tickets. The previous runner
checked the descriptor read-only bit during acquisition but omitted it from
the export. The accepted revision retains the Boolean in
`observations.e3.read_only` from the same W0 capacity acquisition.
The seven-counter array is unchanged. The single sample at index zero
must match the retained counters, finalized primary walk, namespace,
mount ID, device, inode and UUID. No additional filesystem call is needed.

Compare the private export with the ticket and the administrator's
archive bind on A. Require agreement across both walks and the before
and after mount tables. The descriptor flag must agree with the effective
mount and superblock flags independently of the account's write probe.

| Variant | Per-mount | Superblock | Descriptor ST_RDONLY |
| --- | --- | --- | --- |
| E3.writable, G3.writable | rw | rw | false |
| E3.bind-ro, G3.bind-ro, G3.wrong | ro | rw | true |
| E3.super-ro, G3.super-ro | rw or ro | ro | true |

Filesystem writability alone establishes neither account access nor
service readiness. For G3.wrong, retain the raw restriction from A even
though policy expects B. The assessment must report the UUID mismatch,
withhold trusted identity and assessed capacity, and suppress the
filesystem read-only finding. G3.absent and G3.disputed export no discarded
capacity sample or associated flag.

The following fields remain private. Compare them independently after
export against the ticket, fixture and synchronization records.

- G2.invalid and G3.wrong retain `policy_uuid` from the policy before
  acquisition. Compare B against the actual A bind, descriptor device,
  visible mount and both A UUID queries.
- D1.profile and D1.mismatch separate `expected_identity` from
  `actual_identity`. Compare the requested UID, GID and supplementary
  groups with the observed real, effective, saved and filesystem IDs
  and groups. Only the expected UID changes for the mismatch.
- F1.allocation records the created object, descriptor identity, size,
  allocated blocks, completed synchronization, pre-unlink identity and
  successful unlink. After W1, one read-only pathname check confirms
  absence. The allocation and release still occur before the held reply.
- F4.cycles retains the baseline and latest descriptor and thread counts,
  iteration and stage before comparison. A mismatch preserves that
  comparison. The runner reuses existing enumerations.
- G4.prefix exports the reconciled ancestors with their paths, status,
  metadata and null access. Compare the projection against both pinned
  walks and the administrator's A-to-B transition below the unsafe parent.

A3 still needs independent filter qualification, D2 needs independent
per-mount mapping evidence and F3 needs verified prior-record pairing.
D4.unexplained and F5.withdrawal remain gated. This revision does not
implement those prerequisites.

The intermediate E3 candidate passed 97 synthetic runner tests. The
published consolidated runner passed 106, including nine more tests.
The complete prospective
delivery script measured 56,166 bytes with a fixed-width placeholder
revision. Rebuild and reverify the exact published envelope before
delivery against the unchanged 65,536-byte ceiling.

At consolidated runner publication the six E1.accounting, E3.writable and F1.quiet role
records were NOT_RUN. The 78 accepted records retain
their original evidence and revisions (60 on `7bba9e2`, 14 on `bdf89ca`
and four on `a333eb2`). The remaining 84 selectable guest records were
NOT_RUN. These fields apply only to new records on the revised runner.

## Kepler guest results

Phase 13.2.2e.2c covers mechanism checks in environment V on a disconnected,
disposable ARM64 Debian clone. The published runner at `7bba9e2` used
application inputs from `99f0323`. The later Lagrange documentation
checkpoint at `a797894` left those implementation bytes unchanged. The
1,158 passing guest regression tests establish a separate prerequisite.
Lagrange and actual systemd service contexts were outside scope.

### Accepted initial pilot

| Variant | Collector | Compressor | Scope |
|---|---|---|---|
| A1.platform | PASS | PASS | Platform and environment checks |
| G1.untrusted | PASS | PASS | Trusted access withheld and no overall READY without authority |
| C1.valid | PASS | PASS | Valid dedicated fixture |

All six records had coherent stable repeats, successful runner cleanup
and verified supervisor teardown. One successful authenticated session
took 45.83 seconds including reconciliation. The six supervisors occupied
1.76 seconds in total. The session exported 112,296 bytes. Peak case
memory was 26.90 MiB with at most three tasks. The operator entered login
and elevation credentials once each during this successful session.
Earlier troubleshooting and recovery required additional operator time.

### Preparation and recovery history

The following stops occurred before a native ticket was issued. They do
not count as failed cases or as successful acceptance observations.

- The replacement offline image preserved Rock Ridge names and the
  verified payload. A virtual optical capacity of 12,492 sectors remains
  unexplained. Capacity alone does not establish media state. The private
  workflow requires corroborated absence on the host, an open virtual
  tray, read-only device, no optical mounts and unchanged isolation.
  This exception applies only to the qualified virtual optical drive.
- The supervisor corrected read-only signature inspection to use
  `wipefs --output TYPE` with no-action mode. Serial recovery established
  a clean login independently. Status commands suppress paging and color,
  delimit fields explicitly and retain strict control-byte rejection.
- The dependency copy exceeded the native 1 MiB file-size limit and failed
  with `EFBIG`, leaving an incomplete temporary environment. A separate
  preparation step now derives limits from
  the approved inventory (13,871,088 bytes per file, 22,217,339 bytes
  total). A digest handoff error stopped the first corrected preparation.
  After correction, 167 files, ownership, modes, hashes and import origins
  verified. Each case rechecks the immutable runtime. Native execution
  retains the 1 MiB file ceiling, one CPU, 256 MiB memory, no swap and
  16 tasks.
- The first scratch mount included `relatime`. The private supervisor
  requires `rw,nosuid,nodev,noexec` in any order, permits only optional
  `relatime` and rejects duplicate options. It checks superblock options
  separately and verifies the visible mount, namespace and backing device.
- The interrupted mount namespace was gone. Marker checks passed.
  Removing three empty child directories changed parent metadata. The
  old compound check stopped cleanup. On independent reinspection only
  the original timestamp proximity test was false. Both parents matched
  the preserved identities, modes, owners and mount associations, with
  no extended attributes or children. Metadata times agreed with the
  child removals. Both parents were removed nonrecursively after recheck.
  The original assertion did not identify its failing condition.

Raw observations, identifiers, program hashes, prior failures, manifests
and record digests stay in private laboratory storage. No production
mount policy, application, published runner or startup interlock changed.

### Accepted A2 and B1 batch

All 12 role records passed on the same recovered clone. Every record
had a distinct ticket, independently corroborated observations, a coherent
stable control, successful cleanup and supervisor teardown. Each export
was checked before advancing. The host rechecked the seven evidence
objects per record, the ticket and program digests and the result links.
The session also reverified all 42 pilot objects against the retained
guest copies. No regression, media build, reboot or clone creation was
repeated.

A2 compared pinned object types and identities, including readable
conversion for the directory and no conversion for the link or FIFO.
B1 covered dedicated and root-backed layouts and a path containing a
space. The root-backed fixture was confined to the disposable guest.

| Variant | Role | Result | Runner ms | Supervisor ms | Peak MiB | Export bytes |
|---|---|---|---:|---:|---:|---:|
| A2.directory | Collector | PASS | 25.109 | 309 | 26.91 | 19,818 |
| A2.directory | Compressor | PASS | 25.859 | 288 | 26.61 | 19,837 |
| A2.link | Collector | PASS | 22.722 | 300 | 27.00 | 18,708 |
| A2.link | Compressor | PASS | 25.894 | 318 | 26.98 | 18,732 |
| A2.fifo | Collector | PASS | 22.511 | 314 | 26.89 | 18,711 |
| A2.fifo | Compressor | PASS | 22.741 | 300 | 27.03 | 18,735 |
| B1.dedicated | Collector | PASS | 25.239 | 295 | 26.86 | 19,815 |
| B1.dedicated | Compressor | PASS | 25.127 | 290 | 26.65 | 19,841 |
| B1.root | Collector | PASS | 23.637 | 291 | 27.00 | 19,328 |
| B1.root | Compressor | PASS | 23.612 | 307 | 27.02 | 19,351 |
| B1.escaped | Collector | PASS | 25.137 | 287 | 27.13 | 19,797 |
| B1.escaped | Compressor | PASS | 25.530 | 297 | 26.75 | 19,813 |

Runner elapsed totals 293.118 ms within 3.596 seconds of supervisor
commands. Every case peaked at three tasks with zero cgroup memory events.
The maximum guest case peak was 27.13 MiB.
The host sampled a launcher peak of 434.9 MiB RSS and 100.7% CPU.
Memory pressure remained normal. The session took 77.68 seconds from
binding to closure. It uploaded 134,989 bytes in 4.56 seconds and
downloaded 233,132 bytes in 1.76 seconds, including 646 preflight bytes.
The two local prompts took about seven seconds through elevation,
including controller overhead. No manual commands or GUI steps were needed.
The clone remained running with the serial session logged out. The
original Kepler stayed stopped.

### C1–C4 guest results

Both roles passed every variant below. All 42 C1–C4 records are accepted.
They exclude C1.valid, counted once per role in the pilot.
Each record had a separate ticket, a coherent dedicated
stable control, verified fixture restoration and supervisor teardown.
The host checked the exported evidence and its digests. Each batch used
one grouped session with two local credential prompts.

| Batch | Passes | Session (s) | Runner total (ms) | Peak case MiB | Case log bytes |
|---|---:|---:|---:|---:|---:|
| C1 | 12 | 82.70 | 303.252 | 28.96 | 231,924 |
| C2 | 12 | 79.93 | 273.212 | 27.09 | 223,771 |
| C3 | 10 | 71.73 | 233.350 | 27.08 | 188,810 |
| C4 | 8 | 64.86 | 208.908 | 27.32 | 160,720 |

Session time includes authentication and transfer. Case logs exclude
preflight. Peak task count was three.

- **C1 ownership and mode.** uid retained metadata on the root-owned
  0700 leaf with descriptor access denied and no trusted identity.
  gid (0700) and mode (0710) retained valid dedicated storage identity
  despite policy violations. owner (0755), group (0775) and other
  (0757) identified the first unsafe ancestor at component six.
- **C2 obstructions.** Both pinned walks agreed on parent-link and
  parent-file at component six and leaf-link and leaf-file at seven.
  Links were detected without following them and files stopped traversal.
  missing established absence. inaccessible established permission
  denial without reporting a missing directory. These fixtures used the
  disposable root filesystem, separate from the dedicated controls.
- **C2 host audit correction.** A post-export check decoded a Linux device
  number using Darwin major/minor rules. Comparing the guest device
  number directly with the preserved guest root and corroborating it
  against guest mountinfo, walk mount IDs and the ticket resolved the
  discrepancy. No native replay or criteria change was needed.
- **C3 fallback.** All five root-backed cases reported `mount_absent`
  without trusted dedicated identity. writable (0777, `fallback_writable`)
  and missing required operator action. protected (0755, write denied),
  inaccessible (permission denial without false absence) and unreadable
  (0111, metadata retained without readable conversion or capacity)
  allowed automatic retry. C3 wrote no archive data and made no changes
  to fallback archive ownership.
- **C4 ACLs.** user-allow and group-allow granted search, read and write
  through a named rwx entry and rwx mask (0770). user-mask and group-mask
  retained the entry with an r-x mask (0750). Descriptor checks permitted
  search and read and returned EACCES for write. Numeric ACLs matched
  the observer UID or primary GID on the root-owned scratch fixture.
  Credential maps were unchanged, supplementary groups empty and all
  capability sets zero. All eight assessments remained blocked. Access
  checks wrote no archive data. Both scratch roots returned to root
  ownership and 0755 with no residual ACLs or other extended attributes.

Before the C4 launch, profile verification caught an unintended kernel
version substitution during batch identifier replacement. The rejected
draft was preserved privately. The corrected profile passed normalized
supervisor comparison before execution.

### Guest results after C4

Both roles passed every variant below. All 24 additional records
and this consolidated checkpoint are accepted.
At the 84-record checkpoint, the original 60 on `7bba9e2` and these 24
records were accepted. The remaining 78 were NOT_RUN. The six-record
E1/E3/F1 session took 63.63 seconds including authentication, historical
verification and delivery. Verified records arrived 4.84–5.05 seconds apart.

| Runner | Variants for collector and compressor | Passes |
|---|---|---:|
| `bdf89ca` | B2.wrong-uuid, B2.other-volume, B2.wrong-type, B2.sub-bind | 8 |
| `bdf89ca` | B3.absent, B3.restored, B4.intervening | 6 |
| `a333eb2` | B5.stack, B5.churn | 4 |
| `e69d7c3` | E1.accounting, E3.writable, F1.quiet | 6 |

Three preflight stops preceded execution. B2 lacked the effective policy
UUID and sufficient tmpfs evidence. B5 lacked W1 access measurements.
E3 omitted the descriptor read-only flag from exports. The published
extensions above filled those gaps before the respective tickets ran.
The B5 integration check also verified application descriptor ownership
and cleanup. The three successful serial deliveries used 44,267, 48,687
and 56,167 bytes respectively. The last included one extra blank line
relative to the estimate. Each installed seven pinned runner sources in
a separate release with verified hashes, permissions and isolated import
origins. The approved application and immutable runtime were reused.

Historical checks grew from 420 objects before B2 to 476 before B3/B4,
518 before B5 and 546 before the final six. Starting with B3/B4, bounded
operations verified disjoint inventories within the 65,536-byte ceiling.
The final session verified 420 + 98 + 28 objects against all 78 prior
records, requiring complete coverage and matching boot and device
identities before issuing tickets.

- B2 distinguished actual A with policy B from actual B with policy A.
  Both descriptor UUID readings agreed with the visible device. The
  restricted tmpfs limit measured 1 MiB and the A sub-bind exposed a
  root below the filesystem root. All four blocked for operator action.
  Whole-filesystem binds and duplicate UUIDs remain limitations.
- B3 verified the protected root-backed fallback and automatic retry.
  Each restored ticket referenced its role's verified absence record.
  Fresh fixtures established the dedicated association in a separate
  observation. Continuous recovery was outside scope. B4 rejected
  archive association through the intervening mount.
- B5 verified stacked visibility by descriptor identity, withheld trusted
  association and exposed each predecessor during reverse teardown.
  The unrelated sibling mount was held between W0 and W1 finalization.
  Application W0 and supplemental runner W1 access agreed with unchanged
  archive identity, mount and associated storage.
- E1 matched all seven scratch counters. At 4,096 bytes per fragment,
  954,367 available blocks yielded 3,909,087,232 bytes. Free blocks
  exceeded available blocks by 56,499. Free and available inodes both
  measured 262,131. E3 retained a false descriptor read-only flag with
  the matching sample and writable mount and superblock. Account access
  is a separate observation. F1 preserved both coherent iterations per
  role with matching walks, mount topology, access and UUID. Counters
  matched in this trial. The repeat comparison permits counter drift.
  This bounded observation establishes no long-duration guarantee.

Every record had a coherent dedicated stable control, restored fixtures,
verified supervisor teardown and independent host verification. These
laboratory results confer no production readiness or startup authority.

### Identity, access and capacity results

Both roles passed every variant below on `e69d7c3`. All 22 records and
this consolidated checkpoint are accepted. That brought the guest total
to 106 accepted records before the overnight suspension. The E2 session
took 74.41 seconds including authentication and preflight. Verified records
arrived 4.87–5.02 seconds apart.

| Cases | Role records | Independent comparisons |
|---|---:|---|
| D1.profile, D1.mismatch, D3.allowed | 6 | All four UID and GID positions, supplementary groups, expected identity and descriptor access |
| D3.denied, D3.fallback | 4 | Leaf denial after successful ancestor search and protected fallback without a dedicated mount |
| D4.ancestor, D4.fallback | 4 | Raw denials and conservative classification |
| E2.equal, E2.bytes, E2.inodes, E2.both | 8 | Exact available-capacity boundaries and combined shortages |

For D1.profile, guest and application credential checks confirmed that
all five capability sets were empty and NoNewPrivs was set. Exports
retain actual and expected IDs and groups. D1.mismatch changed only
the expected UID. Both roles blocked with service_identity_mismatch,
required operator intervention and issued no access probes.

D3.allowed and D4.ancestor observed successful search and denied writes
on protected ancestors. The dedicated archive allowed search, read and
write probes. D3.denied retained metadata on the observer-owned mode
0100 leaf, allowed search, denied read and write and withheld trusted
identity. Both fallback cases confirmed a root-owned mode 0755 directory
on the system filesystem, denied writes and reported mount_absent with
automatic retry. D4 inferred neither administrative denial nor a temporary
restriction. These access probes wrote no archive data. An incomplete
application observation was expected where evidence was unavailable.

E2 used the unprivileged observer on scratch A. Both walks, both UUID
queries and the administrator's mount record agreed. The descriptor
sample matched all seven independently sampled filesystem counters.
Available bytes were 954,367 available blocks × 4,096 bytes per fragment.
Available inodes were 262,131. The supervisor checked the ext4 features
and mount options for quotas and recorded no quota restriction. This
result cannot guarantee writable capacity on a quota-managed volume.

| Variant | Byte floor | Inode floor | Capacity result for both roles |
|---|---:|---:|---|
| E2.equal | 3,909,087,232 | 262,131 | capacity_valid |
| E2.bytes | 3,909,087,233 | 262,131 | capacity_bytes_low |
| E2.inodes | 3,909,087,232 | 262,132 | capacity_inodes_low |
| E2.both | 3,909,087,233 | 262,132 | capacity_bytes_low and capacity_inodes_low |

Equality passed both floors with no capacity retry. Overall readiness
remained unknown with automatic retry. Every shortage blocked with
automatic retry. Only policy floors changed to create shortages.
No space or inodes were deliberately consumed.

The four sessions verified 588, 630, 658 and 686 historical objects
respectively before issuing tickets. The final split covered 420 + 98 +
28 + 140 distinct objects. Each record passed its dedicated stable
control, fixture restoration, ordinary teardown and independent export
checks. These laboratory profiles do not qualify production service
contexts or authorize startup.

### Laboratory restoration and subsequent guest results

At this checkpoint, 118 of 162 selectable guest records had passed
and 44 remained NOT_RUN. Both F4.cycles records and this
12-record checkpoint are accepted. No native execution
failed or was incomplete.

Before boot, three scratch images differed in allocated space from the
suspension inventory. The cause remains unknown. Independent inspection
confirmed file identities, logical lengths, SHA-256 digests, QCOW2
structure and independent backing across all nine images. Host free space
exceeded the recovery budget. No image repair or compaction was needed.

Only the disposable clone resumed. The persistent immutable environment
and existing regression evidence verified. The operator attached the
verified read-only ISO for application restoration and ejected it after
unmount. The controller verified optical absence and delivered the
seven-file runner at `e69d7c3` to a fresh volatile release. The original
742 evidence objects were restored separately from live jobs in six
bounded parts and verified in aggregate against the original exports.
Each batch checked the complete history before issuing tickets.

| Cases in both roles | Passes | Prior objects verified | Independent findings |
|---|---:|---:|---|
| G2.owner-low, G2.invalid | 4 | 742 | Wrong owner and mode coexisted with both capacity shortages. With expected volume B and observed A, the UUID mismatch blocked trust and dependent capacity findings. |
| G3.writable, G3.absent | 4 | 770 | Writable mount and superblock agreed with the descriptor sample. Without a dedicated mount, the protected fallback blocked with automatic retry and no trusted UUID, retained capacity sample or read-only finding. |
| F4.deep | 2 | 798 | Both walks agreed on 32 distinct directory identities, both readable conversions and the dedicated leaf. Peak additional descriptors reached 67. |
| F4.cycles | 2 | 812 | Each role completed 1,000 observations with a peak of 17 additional descriptors. Both retained final counts matched baseline. |

The G3 writable result established storage identity and valid capacity.
Overall readiness remained unknown. These guest trials do not qualify
actual service contexts or authorize startup.

Offline verification rejected an F4.deep draft when a count substitution
also changed the runtime digest. The rejected draft was preserved and
the accepted digest restored before normalized verification and launch.
The F4.cycles offline test initially referenced the preceding inventory.
It passed with the current 812 pins before guest authentication.

The runner checked descriptor and thread counts after every iteration
and at completion. It retains the latest comparison, including a mismatch
before rejection. Both roles started and ended at five descriptors and
one thread under the runner's counting convention. Each retained 11
peak-RSS samples at iterations 1, 101 through 901 in steps of 100, and
1,000. The last three samples were equal within each role.

| F4.cycles role | Native time | Maximum observation | Peak RSS (KiB) | Cgroup peak (bytes) |
|---|---:|---:|---:|---:|
| Collector | 5.359 s | 13.286 ms | 20,352 | 33,685,504 |
| Compressor | 5.354 s | 11.367 ms | 20,360 | 33,402,880 |

The grouped session took 43.74 seconds. Each unit peaked at three tasks
with no memory-limit or OOM events. Tickets retained 45 seconds, one CPU,
256 MiB memory, no swap, 16 tasks and a 1 MiB file ceiling. All 12 records
passed dedicated stable controls, fixture restoration, ordinary teardown
and independent export checks. The resulting inventory covers 826 objects.
The cycle results cover only the measured interval.

### RO-3 and cumulative results

The two roles passed F4.pressure and A4.uuid, then D4.readonly,
E3.bind-ro, G3.bind-ro and G3.wrong. This brought the previous 118 passes
to 130. The four superblock records below used runner `1c4369f` and
application `99f0323`. The collector E3 result was sealed first. A second
supervised session verified the common baseline once and sealed each
remaining result before proceeding to the next.

Each row shows the larger measured interval across entry and restoration.
Times are milliseconds from the first scan start or final scan completion
to attempted dispatch, and from attempted dispatch to command return.

| Case | Role | First scan | Final scan | Command | Result |
|---|---|---:|---:|---:|---|
| E3.super-ro | Collector | 22.263 | 0.917 | 23.767 | PASS |
| E3.super-ro | Compressor | 22.024 | 0.905 | 23.787 | PASS |
| G3.super-ro | Collector | 22.565 | 0.939 | 25.309 | PASS |
| G3.super-ro | Compressor | 22.848 | 0.981 | 28.671 | PASS |

All eight transitions met the 100 ms, 5 ms and five-second limits.
Each grant used two matching inventories of the isolated scratch devices,
namespace views, holders, descriptors and mappings. The separate
hash-linked journal bound each request to the ticket and participants.
The A bind showed rw/ro at W0. The descriptor, mount ID, device, inode,
UUID and capacity sample agreed. Write access returned EROFS and the
assessment reported filesystem_read_only, blocked with automatic retry.
Scratch B stayed unchanged. Each case restored rw/rw before ordinary
teardown, passed its independent C1.valid control and passed postflight.

The second session continued an independently identified idle shell after
a login presentation rejection. Framed identity and isolation checks
preceded elevation. The logout presentation check rejected a control byte.
Independent console inspection confirmed only the serial getty remained.
These controller events are separate from native execution outcomes.

At RO-3 completion, 134 records had passed and 28 remained NOT_RUN.
The 938 case objects excluded 72 additional entries in four journals.

### 150-record checkpoint

As of December 21, 2026 UTC, **150 of 162 selectable guest records passed**.
The sealed inventory contains 1,050 case objects, seven per record.
No native execution failed or was incomplete.

| Subsequent guest results | Collector | Compressor | Cumulative PASS |
|---|---|---|---:|
| A5.filtered and G2.unavailable | PASS | PASS | 138 |
| F1.allocation | PASS | PASS | 140 |
| A3.permit and A3.deny | PASS | PASS | 144 |
| D2.baseline and F3.namespace | PASS | PASS | 148 |
| F3.profile | PASS | PASS | 150 |

The filter cases combined independent process observations with provider
results and clean controls. F1.allocation exercised a 64 KiB allocation and
unlink. D2.baseline and F3.namespace used the pinned ARM64 kernel and full
mount rows bound to descriptors. F3.namespace used a distinct mount
namespace from its authenticated same-role D1.profile predecessor.

Revision `815f91544a2c3b3265144aaa3a8403e9d59aa363` extended the same
mapping capture to F3.profile. The ARM64 release passed 1,158 application
tests and 134 runner checks. Both roles used dedicated numeric UID and GID
59002 instead of the same-role D1.profile values of 59001. No permanent
account was created. The supervisor checked for identity use before and
after each run. Paired thread samples matched the parent-observed child
PID and the requested credentials. The observer retained no supplementary
groups or capabilities and ran with no new privileges. Application source,
storage backing and UID/GID maps matched the predecessor. The comparison
used separate runs without a credential switch during acquisition.

Each F3.profile ticket passed mount and descriptor reconciliation, a coherent
C1.valid repeat and restoration checks. The collector seal preceded compressor
authorization. Automated logout validation rejected a presentation byte after
each of the release and native sessions. Independent console inspection
confirmed only the serial getty remained in each case.

### Private evidence index

Paths are relative to the private laboratory root. The checkpoint manifests
cover session evidence and the sealed manifests identify the private workflows.

| Record | Manifest | SHA-256 |
|---|---|---|
| Pilot evidence | `tools/kepler-serial/pilot-06/checkpoint09.sum` | `542a3aec5323f7c907c8d8b27bfd3bef03270b787dab901548e8a7d90ceb896b` |
| Pilot workflow | `tools/kepler-serial/pilot-06/sealed09.sha256` | `52ab840c80924cf428ff49bfc64b5af4f07c9429f51d4d528bfb559b31ecca55` |
| A2/B1 evidence | `tools/kepler-serial/pilot-06/checkpoint10.sum` | `874def2d3049f355ed3ef598d266d61ac66459953ab684ba39f4fd51df05c0f3` |
| A2/B1 workflow | `tools/kepler-serial/pilot-06/sealed10.sha256` | `d74b63265a5001358e07493e8ff71228b831224f95e70e2d9c9f6b9523217d10` |
| C1 evidence | `tools/kepler-serial/pilot-06/checkpoint11.sum` | `5f4b7cbcc6d1929d25b562d519dc8f8dac83906984d3081f3efca2e07e603d0d` |
| C1 workflow | `tools/kepler-serial/pilot-06/sealed11.sha256` | `574700cc8204a6dcb5b9e4e77f284115c0a8af59ac38dcf1bbec542190a131df` |
| C2 evidence | `tools/kepler-serial/pilot-06/checkpoint12.sum` | `f6502e70c2e46c74a4400a98442463a327f314ecd9a2733d9381fac00b448c4b` |
| C2 workflow | `tools/kepler-serial/pilot-06/sealed12.sha256` | `21e795fbf23e181d110bd25f9eaff7fc555984eac33b1587cbd88b0d2146bf55` |
| C3 evidence | `tools/kepler-serial/pilot-06/checkpoint13.sum` | `27e84a3e65f6a2bb6638e8dababac0c91e0c290ad908a36ccbf9b7742279de9c` |
| C3 workflow | `tools/kepler-serial/pilot-06/sealed13.sha256` | `c278c2789093dca6b78b9840973d2212be07c95d2758125aa25fc4de20617f42` |
| C4 evidence | `tools/kepler-serial/pilot-06/checkpoint14.sum` | `eba18926d070b3f50aacb5ddf2d626d9c7b63f73fa0f71d678fb8875f92ca951` |
| C4 workflow | `tools/kepler-serial/pilot-06/sealed14.sha256` | `2a1e8d997f12b61581f22b42949356e063d4244ebadd7a62314f1d78fe788b4e` |
| B2 stop | `tools/kepler-serial/pilot-06/offline15.sum` | `c045a8c5980b0b2cb9a9e2f6ff1c7fbe4b98d8243b0d2546966fb7013c4a2fda` |
| B2 evidence | `tools/kepler-serial/pilot-06/checkpoint16.sum` | `afda1263a524d54031ebe0557235cdafad823983505a0855357f4cd106bcbe1f` |
| B2 workflow | `tools/kepler-serial/pilot-06/sealed16.sha256` | `932465b3c3aba12a7933051d3e1dd15e4804c90da5261b8f80285c42d8799b7d` |
| B3/B4 evidence | `tools/kepler-serial/pilot-06/checkpoint17.sum` | `fce7b9e538d8bce7bfc738a41874ded76eb0fbf675ee966b6fa847d523ed4053` |
| B3/B4 workflow | `tools/kepler-serial/pilot-06/sealed17.sha256` | `dd4d1444418d9d5d9503b8286b089b41d3bdaa68330362c83c59283d6aca5da0` |
| B5 stop | `tools/kepler-serial/pilot-06/offline18.sum` | `31f7e19f0643c90dcc664bb4f5dd54e86420da40ab688d59a0eae1e6463287e3` |
| B5 evidence | `tools/kepler-serial/pilot-06/checkpoint19.sum` | `45ad320915ab7760054f2ed8191d34dd77bbc7e4e08908ee25a80e1e8c076c11` |
| B5 workflow | `tools/kepler-serial/pilot-06/sealed19.sha256` | `3b4a071fc64b0eda0dd818afba14048e6e3719dcd419287eb63f85ef2c0ef7ef` |
| E3 stop | `tools/kepler-serial/pilot-06/offline20.sum` | `bb59fbd2053d241d27f7497aa4afe775b03ce83ad606e2f538e0ff8316ae8f77` |
| E1/E3/F1 evidence | `tools/kepler-serial/pilot-06/checkpoint21.sum` | `1e3c51283ac1ae155914250a870a997228a35992df42d107c91fd82964b08c0a` |
| E1/E3/F1 workflow | `tools/kepler-serial/pilot-06/sealed21.sha256` | `29fad490bbaddc1b85e780c28f6823d28037f791bf3c618088d44e0e5de23fef` |
| B2 review | `records/b2-evidence-review-01/manifest.sum` | `b7230c6fb9494f9befc5df3ac217350b769e0c98b7fb1d7d821a80dd8574a7e5` |
| B5 integration | `records/b5-integration-01/manifest.sum` | `693f9660ac6ba410e5c6d0ddbec403ce0818a2c16f23bd8c5c4c8171f365de6d` |
| E3 review | `records/e3-evidence-review-01/manifest.sum` | `ce9656912df7e327473c8fa0fe5a7aad27198d1d324d54f404d35e55f30a5136` |
| Consolidated review | `records/consolidated-evidence-review-01/manifest.sum` | `dfaa6bc8df13086fa284cd62ee0f80c9474780192c658e704b10e238b2ac02ba` |
| D1 and D3.allowed evidence | `tools/kepler-serial/pilot-06/checkpoint22.sum` | `300c130682a89b316ef9e3979b137fe7cdd60fb265dfcd759837a569f4627327` |
| D1 and D3.allowed workflow | `tools/kepler-serial/pilot-06/sealed22.sha256` | `670e34bf5be5e62a14bb6851777f045fd3f113521ff36fe5849b1c61b78fc5b1` |
| D3.denied and D3.fallback evidence | `tools/kepler-serial/pilot-06/checkpoint23.sum` | `f3a03a1a5397b8326f42a695f63e7827ccfc5eea4fccbf46bf38a1cbf10e20e0` |
| D3.denied and D3.fallback workflow | `tools/kepler-serial/pilot-06/sealed23.sha256` | `baf4fede762bf508280502aa37ed17cdff4f2f77d1ad6d0fd118f4eb88510ca6` |
| D4.ancestor and D4.fallback evidence | `tools/kepler-serial/pilot-06/checkpoint24.sum` | `48024c6e226344a8e5dab74558e4c37386f726b02a12d136c81c1a1e5a0928eb` |
| D4.ancestor and D4.fallback workflow | `tools/kepler-serial/pilot-06/sealed24.sha256` | `b049f5316c47a91e7173cfa7e08df43c508b29eac1e37b35ddc14595512dd1ae` |
| E2 evidence | `tools/kepler-serial/pilot-06/checkpoint25.sum` | `7f538b92b4de8ac6f51e102f59fb1fd9d0d027cea08657d90ab53d22de48aa13` |
| E2 workflow | `tools/kepler-serial/pilot-06/sealed25.sha256` | `cc40d8a225673ac7d0f221fb33079af98580854e7206759618dffdb4f8d70381` |
| Suspension | `records/pilot-suspension-02/SHA256SUMS` | `020deca35e57300d30f78851e4e6573d3c896d34479b364548eb59f82ab0814a` |
| Allocation reconciliation | `records/pilot-resume-02/reconciliation.sum` | `5f2e4ed91e19484322b56e8ccf73be8e30b4d11e623af104119d23be6ce7e2de` |
| Restoration evidence | `tools/kepler-serial/pilot-06/checkpoint26.sum` | `bb73cbf1de24d252f1e0edc3fd6d888b8d28dde06c957b2a27542a95124fd3a8` |
| Restoration workflow | `tools/kepler-serial/pilot-06/restore26b.sha256` | `7cc6d378caa93a50bd0cf7333505a6c892b1e151f5e4ebd47fe2e1f2638513a2` |
| G2 evidence | `tools/kepler-serial/pilot-06/checkpoint27.sum` | `d37449f517859db983a119f0c18c20b5899cad04548aee2162d2c2e103a019cd` |
| G2 workflow | `tools/kepler-serial/pilot-06/sealed27.sha256` | `5a0007cfd10c06093d8a38bcd373d3457daacaddff7a28b81206bef2f688520c` |
| G3 evidence | `tools/kepler-serial/pilot-06/checkpoint28.sum` | `0c1646d14694ef940c919f2ba0dba06a78afcefbfc2edfc8de9c4981be7d7736` |
| G3 workflow | `tools/kepler-serial/pilot-06/sealed28.sha256` | `617d6d00bcf92524b359fb2c09d18d7bbb350e1ddfb8e9a5d3f884ed0e0df556` |
| F4.deep evidence | `tools/kepler-serial/pilot-06/checkpoint29.sum` | `1c64ee6af9e77c510d283c40550af30285bc1bef6279c0585a03fd2b8c876524` |
| F4.deep workflow | `tools/kepler-serial/pilot-06/sealed29.sha256` | `7ccc7f863ba1bf6422fa3d5fba01b8de7317c22fb07c5face6e112a46bc1afe1` |
| F4.cycles evidence | `tools/kepler-serial/pilot-06/checkpoint30.sum` | `cd107c2dda720c2e39e83ee12da3df4a9e80bd09fb01ad00b1d32645195ecf00` |
| F4.cycles workflow | `tools/kepler-serial/pilot-06/sealed30.sha256` | `e05d30c68d9aa73ae3b91095a84f06ccec49ce0f61c0cca30a76f0042b9d0a1d` |
| F4.pressure evidence | `tools/kepler-serial/pilot-06/checkpoint31.sum` | `9bed913027492293b657a7829d1c51d6fcef06cccd5242b44de476f989553ca1` |
| A4.uuid evidence | `tools/kepler-serial/pilot-06/checkpoint32.sum` | `debb9e75ce1fab8ce51548ca2230b3357d2b54e0f9a3fb79849e99855b60a03d` |
| Read-only and wrong-volume evidence | `tools/kepler-serial/pilot-06/checkpoint33.sum` | `3825d37da36bbee89b1b9a97683624851b95090bf7f45299d4063af871174649` |
| E3.super-ro collector | `tools/kepler-serial/ro3-native-01-resume/checkpoint.sum` | `91ae8d5647dc27cef06e2422022a130c6ff989cbd453c9e8e4f68e27f590b099` |
| RO-3 completion | `tools/kepler-serial/ro3-native-02-resume/checkpoint.sum` | `366289e11d3fd673ca6e9976ab53231a98b6eb11379f63969b21d430d93549d7` |
| Cumulative inventory | `tools/kepler-serial/ro3-native-02-resume/inventory134.json` | `10ed41da95f23f63a751b9f3c9304d5f2e72adb2189099eaf8ec31cc6efce0b3` |
| A5.filtered and G2.unavailable | `tools/kepler-serial/sf23-03/checkpoint.sum` | `605b458b00af486265002835747aaf4ba11daaa9d6b9fd99eac779ef4790fb87` |
| F1.allocation | `tools/kepler-serial/al1-01/checkpoint.sum` | `d4113dab5affeb754721ee116a85883f80f982d7e73e3c64b6d558e0d6c1dbee` |
| A3.permit and A3.deny | `tools/kepler-serial/a3-02/checkpoint.sum` | `3acedf0cc096a9f7b24e8b4dd629cb031e835aa360718489cd107c91821f7601` |
| D2.baseline and F3.namespace | `tools/kepler-serial/nsnative-01/checkpoint.sum` | `30803f814ada46b6c000de04629cdf58c2d8b3bcddad3cfb6d936ca67fa39e07` |
| F3.profile ARM64 release | `tools/kepler-serial/fprelease-01/release.sum` | `4619215938ece012b6ac9320c364d078428860393a1a39e16dd0f45270fa6b3e` |
| F3.profile completion | `tools/kepler-serial/fpnative-01/checkpoint.sum` | `c825b5ba143939efc029e0cb08f8a0d0ca2e2c908d44d230a3d9138536f636d2` |
| 150-record inventory | `tools/kepler-serial/fpnative-01/inventory150.json` | `17f8883edd9cc6922b95cb5768b4a8ff8b6c906314644b1b5a0f828397ddf4f9` |

### 152-record checkpoint

Both separately authorized `D2.translated` records passed on 22 December
2026 Pacific time. The sealed 150-record inventory remains the historical
checkpoint. The two additional records bring the selectable Kepler
inventory to **152 PASS and 10 NOT_RUN**.

| Case | Collector | Compressor | Published runner |
| --- | --- | --- | --- |
| D2.translated | PASS | PASS | `a2b0fcc` |

The witness-only rehearsal established effective UID and GID translation.
The subsequent scratch integration qualified the witness against the actual
mounts and held descriptors. The first scratch integration stopped during
fixture preparation. Independent restoration verification and focused
harness corrections preceded a fresh successful integration. That incident
occurred during qualification, before native execution.

Each role used its own accepted `D2.baseline` predecessor and sealed evidence.
The independent witness bound the observer and supervisor to their process,
namespace and descriptor identities. It reconciled all seven components in
both application walks, confirmed zero observer capabilities and empty
supplementary groups with NoNewPrivs, and used kernel mount fields to
confirm the absence of mount-local ID translation. Both roles and their
restored controls reported coherent observations with valid storage
identity and capacity. Application readiness remained unknown because access
evidence was unavailable. The acceptance records establish the scoped
comparison and restoration, with production readiness still unqualified.

### Transition RC2 and F2.object rehearsal

Published runner `5b3e4a3` pins unique mount identities from fixture setup
through W0, W1 and restoration. It ties authorized mount identity changes
to the detached mount descriptor, requires descriptor-bound verification
of the F2.object replacement before metadata changes, and requires
complete case-specific observations and assessment before W1 finalization.
Independent reconstruction passed 168 runner checks and 1,158 application
tests. Focused synthetic checks rejected changed unique IDs with unchanged
legacy associations, replacement substitution and incomplete results.

The qualification-only F2.object rehearsal on that release verified
pre-mutation ownership, descriptor association for all seven pathname
components in each walk, synchronized W0 and W1, the expected disputed
assessment and withholding, restoration of the exact original object and a
coherent control. The 17,719-byte evidence export fit the existing limit.
The rehearsal exercised object replacement with mount identity held fixed.
The distinct mount-transition variants still need live qualification.

### Interrupted work and remaining acceptance

The F2.object collector increment passed host admission and started the
clone. It stopped before guest authentication, fixture work or native
dispatch. Both serial endpoints were free and the clone shut down
gracefully with its scratch disk digests unchanged. The G4.prefix increment
ended after verification of the cold copy and saved two-port configuration.
The clone stayed unregistered and unbooted, with guest provisioning and
qualification still pending. Both closeouts preserved their prior evidence
and verified a stopped laboratory. These interruptions did not start
native execution and therefore did not produce acceptance failures.

Both roles remain **NOT_RUN** for F2.object, F2.mount, G4.prefix,
F2.restriction and G3.disputed. Renew clone and host admission, exact
runner delivery, runtime integrity, scratch identity and role-specific
evidence pins before a separately authorized ticket. G4.prefix can be
qualified independently of the F2 native records. Its rehearsal must
verify the writable prefix and downstream mount association. Qualify the
owned-layer cover for F2.mount and the per-mount restriction and evidence
requirements for F2.restriction and G3.disputed before their native tickets.
See the [remaining execution plan](native-remaining-execution-plan.md).

D4.unexplained still needs an independently established condition.
F5.withdrawal remains outside the selectable inventory and requires
separate withdrawal and recovery authorization.

### Remaining work and batch sizing

For planning, the two F4 sessions took 33.30 and 43.74 seconds for two
records each. Lagrange target and actual service contexts remain NOT_RUN.
Further batches require separate approval. Both production interlocks remain
in force.

## Batch safeguards

Plan a reviewed list of individually authorized tickets. Group compatible
U controls and P fixtures separately by namespace, profile and risk.
Automate ticket preparation, command entry, export and reconciliation in
the external management workflow. Reuse one authenticated Stage D session
for compatible serial commands. No per-case login or manual transcription.
For each ticket use a fresh process, isolated layout, unique output, deadline,
stable repeat and teardown. Verify the inner and outer results and preserve
evidence before advancing. Stop the batch on any discrepancy or uncertainty.
Retain separate approval and fresh-clone boundaries for destructive work.

Use the [qualified Stage D limits](lab-qualification.md#serial-qualification).
Fit each quiet command including overhead within 120 seconds, scripts within
64 KiB, exports within 1 MiB per file and 8 MiB per session. Do not borrow
the package transaction deadline for F4. If a long case cannot fit a
qualified profile, leave it blocked pending a reviewed solution. Size batches
from pilot measurements and leave headroom. Do not extend controller limits.

The inventory covers 81 selectable V variants across two roles.
Use the [measured batch sizes](#remaining-work-and-batch-sizing) for
ordinary follow-up planning. The original whole-phase estimates included
preparation and regression and do not predict remaining execution time.
