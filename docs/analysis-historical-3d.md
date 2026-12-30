# Increment 3D · Historical verification design

**[Synthetic verification preparation](#synthetic-preparation-acceptance) is ACCEPTED WITH QUALIFICATIONS.**
The [attended historical pilot](#historical-pilot-acceptance) is **ACCEPTED WITH QUALIFICATIONS**.
**Increment 3D is [CLOSED WITH QUALIFICATIONS](#operator-acceptance).**
All execution authorizations have been used. Earlier incomplete attempts
retain their dispositions.
Public baseline `015ed13628d9a4f5b8be072250c27759f5213ac9`.
[3C closed with qualifications](analysis-occurrences.md#increment-3c3-integrated-verification).
This design tests whether the accepted version 1 accounting can be
reproduced on specified frozen inputs, whether ordinary health survives
unchanged and what the additional evidence can explain. Keep all actual
input identities, measurements, diagnostics and findings private.

## Operator acceptance

The operator accepted both attended selections. The [128-record pilot](#historical-pilot-acceptance)
used only 387 MHz. The final verification used the frozen Increment 2.2
rollover selection and all 19 reference frequencies. Both reconciled
exactly against the independent reference within its defined scope.
Ordinary and integrated health matched exactly. The separate historical
comparison passed under the [RF control policy](#historical-rf-control-policy).
The independent reference does not reconstruct RF or codeword arithmetic.

The operator accepted the distinction between repeated sightings and
candidate multiplicity, with verified capture thresholds and witnesses.
These establish when evidence was observed. They cannot prove individual
event identity, onset, log completeness, absence of loss or event rates.
Neither selection establishes representativeness or scaling beyond the
verified workload. Preserve private measurements, receipts, integrity
checks and cleanup records. The attended supervision exception has expired.
No unattended execution, further replay or operational change is authorized.

Next is [Increment 3E](analysis-occurrences.md#implementation-and-decision-gates),
the reporting and time attribution review. It has not started.

## Decisions for the operator

The operator approved 3D-P01 through 3D-P06 after independent review
found no blocking design defects. The reviewed four-file candidate had
432 insertions and six deletions. This document then had 400 lines and
SHA-256 `f3439adb5a8d8aae092776b23bc4ca3ca6f03c39cad4bf2eb874c738a70a7599`.
The operator approved the design subject to Q-3D-01 through Q-3D-04.
The original design review preceded historical access.

| Decision | Approved direction |
|---|---|
| 3D-P01 · Selection | Start with a deterministic prefix. After review, reuse the exact accepted 2.2 selection and settings. Consider a different window only for a named gap. |
| 3D-P02 · Independence | Require a separately reviewed, read-only reference calculation from frozen bytes with exact per-position comparisons. |
| 3D-P03 · Compatibility | Compare ordinary and integrated computation with source-local analysis enabled in both. Use the earlier private numerical evidence as an additional control. |
| 3D-P04 · Admission | Approve or revise the proposed ceilings, supervisor and abort rules before each workload. |
| 3D-P05 · Custody | Approve the private location, reviewers, diagnostic allowlist, retention and disposal authority before access. |
| 3D-P06 · Acceptance | Judge integrity, numerical agreement, coverage and diagnostic usefulness separately. Require operator disposition before expansion or closeout. |

The separate authorization for reference and supervisor preparation covers
generated inputs only. All [historical permissions](#execution-authorizations)
remain outstanding. The four clarifications govern
[resource enforcement](#q-3d-01--resource-enforcement),
[exact comparison and independent health verification](#comparison-inventory)
and [deliberate corruption](#q-3d-04--reference-qualification).

## Selection and existing evidence

The [recorded datasets](analysis-roadmap.md#recorded-datasets-for-controlled-analysis)
are leads. Current availability, boundaries and equivalence have not been
checked for 3D. The [two-day assessment](analysis-roadmap.md#historical-comparison-coverage-assessment)
established known devices and ambiguous batch order throughout. The
[accepted 2.2 report](analysis-integration.md#historical-acceptance-gate)
used one local-enabled run. Every global comparison was suppressed and
global counter totals were unavailable. Separate source measurements
distinguished broad and frequency-specific error bursts. That is a
useful negative control for global continuity and a positive control
for local measurements. Neither assessment established occurrence totals.

1. **Pilot.** Select the first 128 complete LF-terminated records in
   physical order from the earliest base of that verified selection.
   During authorized preparation, copy the exact decompressed prefix into
   a new private plain file with the proper canonical UTC name. Bind its
   bytes to the verified parent, start, end and line count. Preserve all
   records including duplicates. Never select by event or RF outcome.
   Treat this as a partial-day batch. Recompute its reference, maxima
   and thresholds within the prefix. Later records can increase maxima
   or withdraw a family entirely. Stop if the parent cannot be verified,
   the prefix is short or any bound fails.
2. **Multi-archive comparison.** After pilot disposition, request the
   exact two-day frozen rollover window from the retained 2.2 manifest,
   including its original boundaries, representations, tails and range.
   Reuse its local-enabled parameters and private control results.
   This represents the prior ordering and overlap problem only. A date
   match, a completed day in place of a prefix, or a matching batch ID
   alone cannot establish equivalence. If inputs or controls are missing,
   stop and propose a separately approved replacement with a new baseline.
3. **Optional coverage extension.** If needed, nominate one bounded pair
   of adjacent frozen UTC days on documented identity and coverage grounds
   before looking at outcomes. Prefer a modern session crossing midnight
   with consecutive sequences and fixed eligible global neighbors. A
   genuine supplement requires its gzip base and separate approval.
   Never synthesize historical gaps or splice independent sessions.

Record each desired condition as **observed**, **absent in selection** or
**unverified**, with its private denominator and evidence source. Include
legacy, partial and identified points, unknown devices, calendar rollover
versus session continuation, interruption indicators (gaps, session changes
and clock regressions), suppressed and successful global and local counters,
duplicates, supplements, repeated and full logs, conflict, unresolved time,
folds and ties. A gap alone cannot diagnose why collection stopped.
The [earlier single-file coverage study](analysis.md#incident-001-coverage-replay)
motivates saturation checks. Its window and event convention supply no
3D count target. Historical global counter success, modern cross-midnight
continuity and supplemental replay remain open at design time.

## Execution authorizations

Require a separate operator decision for each row and each selection.
Record the approved purpose, exact actions and invocation counts, private
inputs and destinations, people, revision, parameters, limits and stop
conditions. Permissions expire after the specified attempt.

| Step | Scope of one approval |
|---|---|
| Reference and supervisor preparation | [Accepted with qualifications](#synthetic-preparation-acceptance) for generated inputs only. Coverage includes all six dispositions, mixed signatures, earlier unresolved evidence, simultaneous repeats, ties, deliberate mismatches, resource abort, privacy and cleanup failures. |
| Inventory | Read only named private manifests, prior controls and authorized offline inventory metadata. Confirm a suitable frozen parent and estimate space. No archive traversal. |
| Freeze and preflight | Authorize the exact reads, bounded decompression, identity checks, structural counts, copy boundaries and private scratch for one selection. Review its signed-off inventory and caps before analysis. |
| Pilot execution | One supervised job on the approved prefix. Explicitly authorize one reference pass, one ordinary call and one integrated call, their verification reads and the in-memory diagnostic comparison. |
| Multi-archive execution | Fresh approval of the same enumerated operations for the exact 2.2 window after pilot review. Include read access to the approved prior controls. |
| Follow-up | Separately authorize each additional window, local-disabled comparison, rerun, retry, changed option, deeper discrepancy inspection or extra pass. No automatic expansion on success or failure. |
| Evidence review and disposal | Name permitted private reviewers and approved evidence access. Authorize disposal of derived files separately unless expressly included in the custody approval. Any public summary requires review and release approval. |

If a job is split, authorize each execution explicitly. No authorization
extends to an active archive, collector, gateway, credentials or hardware.

## Frozen inputs and execution order

1. Bind the reviewed production tree and verifier by commit and file
   SHA-256. Require clean, known provenance. Record the interpreter,
   dependency versions, platform, timezone database, named modem zone,
   observation, local, occurrence and attribution policies, expected UTC
   range, capacity, gap settings, RF reference and any slot inventory
   with its independent evidence. Set `source_local=True`. Verify options
   against the earlier record before claiming comparability. Freeze the
   pilot options before running it. Prefer the same named zone, assumed
   capacity and gap limits as 2.2. Verify that any explicit RF or slot
   inventory applies to the prefix. No outcome-driven parameter changes.
2. Use trusted offline, read-only copies with no writers. Follow
   [selection and integrity](analysis.md#selection-and-integrity).
   Reject unsafe paths, links, duplicate forms, invalid complete records
   and conflicts. Check physical identity, times, length and SHA-256 for
   every file. Check gzip through EOF, original equivalence when supplied,
   ordered logical days and roles, decompressed lengths and SHA-256,
   complete record counts, ignored plain tails and unselected dates.
   Reject a gzip tail that leaves an incomplete record. Keep a verified
   twin once and a supplement separate. Match every boundary to the
   approved manifest. Distinguish copy metadata from original provenance.
3. In a fresh supervised offline process, calculate and seal reference
   expectations in memory before examining production answers. Release
   raw comparison keys. Run [ordinary and opt-in analysis](../analysis/batch_health.py)
   sequentially with identical frozen files and arguments. Call
   `analyze_batch` once, then `analyze_batch_with_occurrences` once. Compare
   detached results directly in memory. Each production call owns one
   prepared selection, verified spool, observation plan and view. Within
   the opt-in call require one shared log measurement and snapshot per
   point, one reconciliation and one temporal pass. No occurrence work
   on the ordinary path. No report generation or persistent result export.
4. Require successful initial and final source and spool checks, context
   exit and close for each call. Independently check the reference reader
   through EOF and close it. Recheck physical hashes and identities against
   preflight after the last read. Reconcile all requested outputs and
   account for scratch, descriptors and child exits before marking success.
   A partial result or cleanup error cannot pass. The [sequential checks](analysis.md#snapshot-and-temporary-storage)
   provide neither a writer lock nor atomicity across files. Hashes alone
   cannot authenticate the historical observations.

## Independent numerical reconciliation

Use a separate implementation with no production analytical imports in
the reference path. The comparison driver alone calls production. Read
the same frozen bytes independently using strict JSON, decimal timestamps
and the pinned timezone rules. Do not seed expectations from production
points, parsed rows, family IDs, totals or prior plots. Shared format
rules and timezone data remain common dependencies. Review the reference
against hand-labelled synthetic edge cases before trusting it.

### Rebuild the observation population

- Enumerate canonical logical source, line, decompressed offset and length.
  Validate the UTC day and floor decimal epoch seconds to integer
  nanoseconds. Reconcile physical complete records minus verified twin
  copies to prepared records. Require one point per unkeyed record plus
  one per distinct reliable key (known normalized modem, session, sequence).
  Require identical bytes including LF for repeat keys. Preserve every
  position once. Flag unkeyed exact repeats without collapsing them.
  Reject conflicting devices, session collectors, identities or cycles.
- Rebuild [precedence](analysis.md#ordering-and-continuity) from physical
  neighbors and successive distinct session sequence groups. Keep ties
  unordered by sequence. Use first source position to break ready-node
  ties. For N real points, the earliest zero-based rank equals the number
  of distinct real ancestors. The latest equals N − 1 minus the number
  of distinct real descendants. Different bounds imply ambiguity.
  Bound reachability storage and work before allocation.
  Match the complete position sets, order, UTC nanoseconds, identities
  by availability and flags before translating references to point indexes.
  Require matching batch context and policy versions throughout.

### Build a sighting ledger in memory

1. Assign every point exactly one missing, invalid, empty or populated
   snapshot. The first two have unavailable counts. Empty has zero.
   Split string logs into nonblank lines in original order, numbered from
   zero. Compare status, counts, at/above-capacity flags, clock status,
   device availability, duplicate and ordering flags per point.
2. Independently implement the [accepted line grammar and classification](../analysis/docsis_events.py).
   Keep month-day and wall-clock tokens and the exact outer-trimmed
   message. Preserve internal spacing, case, punctuation and suffixes.
   Keep unparsed lines intact transiently. Check each ordinary sighting's
   parsing state, selected UTC, type, severity, CM status code and meaning,
   channel and profile including nulls. Classification never defines a family.
3. Reconstruct each parsed time from the original device clock using
   the accepted float conversion. Choose the nearest valid local calendar
   date among the device year and adjacent years, earlier year on ties,
   before testing DST. Round-trip both folds, count distinct valid UTC
   choices before the 60-second future filter, then prefer the nearest
   plausible instant, earlier UTC on ties. Preserve observation-local
   provisional folds. A gap or no plausible choice stays unresolved.
   A Boolean can produce a parsed time but is ineligible. Missing,
   nonfinite, malformed and compound clocks supply no usable signature.
4. Assign **D** first to every unknown-device ordinal, then **P** to
   known-device unparsed lines. Keep both grouped by exact content only
   within their point, preserving any parsed D metadata. Sort remaining
   rows by exact content, point and ordinal. Partition each content run
   by usable signature. **U** includes all inadmissible or unresolved
   rows and remains U regardless of the family's final disposition.
5. A resolved signature is (R, local year, selected UTC). An ambiguous
   signature is (F, local year), retaining provisional folds on members
   and withholding event UTC. No signatures means unresolved-only.
   Multiple distinct signatures, including mixed kinds, quarantine
   **all** usable rows as **Q**. A sole signature qualifies its usable
   rows as **R** or **F**. Finalize only after the complete selection.
   A genuine annual recurrence can be withheld.

### Exact acceptance invariants

Compare the independent ledger with [reconciliation](../analysis/docsis_reconciliation.py)
and [temporal evidence](../analysis/docsis_temporal.py) at full precision.
Require zero differences, including types, missing values and flags.

| Population | Required equality or condition |
|---|---|
| Snapshots and lines | Snapshot states sum to logical points. Sum of available entry counts = ordinary nonblank sightings = D + P + U + Q + R + F. Parsing states separately sum to sightings. |
| Membership | Compare each compact group and its ordered ordinal tuple. Expand transiently. Each expected (point, ordinal) occurs exactly once across exclusions and families, with matching disposition, parsing, provisional fold and classification. No extra, duplicate or missing positions. |
| Families | Known parsed lines = U + Q + R + F. Distinct keys partition into unresolved-only, conflicting, resolved and ambiguous families. Match by full membership, then check reference order by smallest (point, ordinal), all supports and each observed, unresolved and per-signature maximum. |
| Eligible multiplicity | For each R/F family count eligible ordinals per point, m(o). Their sum across families = R + F. M = max m(o) within one family. U never increases M. Q and unresolved-only have unavailable candidate counts and assignment flags. |
| Assignments | The permissible partition is unique exactly when one eligible point supports the family. The minimum partition is unique exactly when there is one such point or M = 1. No individual assignment is inferred. |
| Candidates | Sum M separately for R and F. Their sum C = total thresholds = sum of exhaustive candidate-by-type weights. Each family contributes M to its type. Require C ≤ R + F. Compare every class, including the residual category. |
| Capture evidence | For every family take the earliest recorded capture across all members including U and Q. Only R/F have levels. The content minimum cannot follow level one. Q and unresolved-only have unavailable thresholds. |
| Evidence state | Check in order for no points, no available logs, only empty available logs and no eligible family. Otherwise require qualified evidence. Zero candidates alone cannot establish absence of events. |

For each eligible family order its supporting points by exact capture
nanoseconds. For every k from 1 through M, find the first time group
containing a point with m(o) ≥ k. Compare that UTC and the complete set
of qualifying point indexes in that group with the stored count and
`witnesses(reference, k)`. Require distinct indexes, exact set equality
and nondecreasing threshold times. Count each logical point once despite
repeated ordinals or shared sources. Release each witness set before the
next level. Budget the scan and recovery work as the sum of M times
supporting points per family. Capture evidence establishes neither onset,
individual lineage nor acquisition order.

## Health and continuity controls

Require exact structural equality of ordinary health and the health
returned with occurrences, including types, provenance, parameters,
positions, RF and DOCSIS measurements, exclusions, interval records,
overlap and unavailable values. No dropped fields or rounding tolerance.
For the 2.2 control, compare the common numerical fields at their recorded
precision using a field list fixed before execution. Bind any differences
in revision, run identity, physical copy metadata or representation to
the manifest. A rounded public summary cannot substitute for private
controls or exact agreement between current calls.

### Comparison inventory

**Q-3D-02 · Exact comparison.** The [driver](../tests_analysis/verify_3d.py)
requires identical types recursively, including keys, dataclass fields
hidden from representation, tuple versus list and Boolean versus integer.
Compare ordered sequences position by position, mappings by typed key
and sets by typed membership. Source projections and recovered witness
tuples also have explicit order checks. Keep absent fields, null, NaN,
pandas missing values and zero separate. Compare Decimal tuples, integer
counters without float conversion, floating representations and timestamp
unit, zone, fold and exact epoch nanoseconds. Never round through JSON
for the two in-memory computations.

**Q-3D-03 · Independent health verification.** Keep these three findings
separate in every review. Passing one cannot excuse a difference in another.

| Finding | Fixed inventory |
|---|---|
| Independent numerical reconstruction | From generated archive bytes, check ordered day, role, decompressed bytes and digest, record/tail counts, gzip and twin flags, batch ID, physical/redundant/prepared/duplicate/logical counts, point positions, identity kind and qualifications, nanosecond captures, log status, counts, capacity flags, all sighting fields and all [occurrence invariants](#exact-acceptance-invariants). |
| Independent interval reconstruction | Global and each local point sequence, directed endpoints, elapsed time, interior, continuity, suppression reasons and counts, eligibility and pair overlap. For eligible log pairs check endpoint indexes, validity, reasons, common/added/removed counts, change, order-only, replacement and possible saturation. Compare valid count and the four change/overlap flag totals. Synthetic fixtures use a 60-second gap. |
| Ordinary versus integrated compatibility | Every field of the two health results, including full provenance, parameters, RF, codeword counters and rates, transitions, log histories, per-source and global intervals and overlap. Both use the same production health implementation. This is a compatibility test. |
| Retained 2.2 control reconciliation | Compare ordinary health projected in memory by the [version 1 encoder](../analysis/batch_summary.py) against an independently authenticated private summary. This is a comparison with prior evidence. Apply the [historical RF control policy](#historical-rf-control-policy) only to the authenticated 2.2 comparison. |

The first two rows describe the same independent calculation. RF
distributions, transitions, channel validation, codeword increments,
rates and peaks receive compatibility and control checks. The reference
does not independently reconstruct those measurements. Hand-calculated
counter fixtures cover specific examples only.

**Frozen historical comparison fields.** Compare every nested field and
array element of `schema`, `schema_version`, `requested_scope`,
`completed_scope`, `policies`, `parameters` including slot evidence,
`observations`, `global_intervals`, `source_intervals`, `pair_overlap` and
`provenance` at the stored version 1 precision. Before execution pin the
prior `run_id`, `provenance.git_revision` and each ordered
`provenance.archives[].physical_inputs[]` device, inode, mtime_ns and
ctime_ns in the approved control binding. Check those values against the
binding and verify the new revision and copy metadata against preflight
separately. The remaining exceptions are the
[reviewed prior control's worktree flag](#reviewed-control-admission)
and the [historical RF control policy](#historical-rf-control-policy).
Require clean analysis trees for all new executions and exact content
hashes, representations, parameters and order. Block on a missing control, unknown field, schema change or
unexplained difference. Do not narrow the inventory after seeing results.

### Continuity expectations

- Independently enumerate adjacent replay pairs and adjacent distinct
  points in every logical source's physical order. For each domain require
  potential = max(points − 1, 0) = eligible + suppressed. Reconcile each
  directed pair, endpoint qualifications, all overlapping reasons and
  measurement-specific valid and rejected counts. Reconcile local
  memberships, distinct pairs, shared, global-only and local-only sets.
- Preserve [global continuity](analysis.md#ordering-and-continuity).
  For [source-local continuity](analysis-integration.md#source-local-policy)
  use every contributing chain, including shared points. A real point
  forced strictly between the endpoints by precedence prevents a local
  comparison. A merely possible interior alone does not suppress the pair.
  Use all observations for occurrence accounting regardless of pair eligibility.
  Neither local eligibility nor timestamp sorting repairs global order.
  Never bridge rejections or add local totals across sources.
- Check the same fixed SC-QAM reference, channel coverage, uptime, gap,
  counter and transition rules. Keep eligible adjacency separate from
  valid measurements. Require the exact 2.2 window to reproduce complete
  global suppression, unavailable global counter totals and each recorded
  local result, including prior exclusions. A verified window with no
  global pairs eligible is informative. Local-off historical equivalence
  remains untested unless separately authorized.

## Diagnostic usefulness

Predeclare private questions and comparison intervals before examining
candidate outcomes. Record denominators, exclusions and unassessable
cases even when no association appears.

1. For T3, T4, CM-STATUS and every other type, compare all classified
   sightings, excluded or withheld sightings, eligible sightings, distinct
   eligible families and candidate weights. Reconcile parsed D separately
   and leave unclassified rows visible. For each eligible family compare
   its eligible sighting count S with M. Across families check that
   the sum of S − M equals R + F − C. Contrast persistent single entries
   with simultaneous duplicates. Preserve R and F subtotals by type.
   Give a ratio only with a positive denominator. Differences describe
   the accounting model, never a count of proven duplicate events.
2. Compare initial content, later threshold evidence and unresolved or
   quarantined content with log availability, gaps and at/above-capacity
   exports. Independently check [rolling-log coverage](../analysis/docsis_log_coverage.py)
   on valid pairs using original line multisets. A populated replacement
   with zero overlap ending at or above assumed capacity flags possible
   saturation. Missing observations or saturation cannot quantify loss.
3. Use the previously identified local impairment windows and a covered
   comparison period chosen from RF or counter evidence alone. If such
   controls are unavailable, record that limitation. Within each domain
   compare resolved event UTC against valid counter intervals (left open,
   right closed) and predeclared RF observation windows. Count a resolved
   family once with weight M at its reconstructed event time. Separately
   compare capture thresholds at unit weight, including F where qualified.
   Keep batch scope explicit even when comparing with a local interval.
   Temporal overlap cannot assign a candidate to a source. Keep out-of-span
   times, ambiguous event time, multiple matching intervals, gaps and
   invalid denominators explicit. Count a level once regardless of ties.
   Do not interpolate across gaps, assign individual first sightings or
   infer cause, service impact, event rates or actual event counts.

Call the evidence **useful** only if an independently reconciled example
changes interpretation beyond sighting volume, such as separating repeated
exports from simultaneous multiplicity or exposing a timing ambiguity that
prevents a misleading RF comparison. Require a traceable private explanation
with its comparison population and limitations. Record **no added insight**
when evaluable cases show none, or **inconclusive** when coverage precludes
evaluation. A positive correlation is never required for acceptance.

## Resource admission and supervision

These planning ceilings still require host-specific approval and enforcement.
The [synthetic assessment](analysis-occurrences.md#bounded-synthetic-measurements)
establishes no production envelope. Confirm actual headroom and approve
limits for the chosen offline host before reading. Use lower limits where
needed. Never expand them automatically.

| Ceiling per selection | Pilot | Multi-archive |
|---|---:|---:|
| Logical sources | 1 | 2 |
| Prepared complete records | 128 | 8,192 |
| Decompressed logical input including tails | 64 MiB | 2 GiB |
| Nonblank DOCSIS lines before keyed collapse | 8,192 | 262,144 |
| Sum of threshold scan widths (M × supporting points) | 1 million | 20 million |
| Combined job peak RSS | 1 GiB | 3 GiB |
| Wall time per job | 10 minutes | 45 minutes |

Apply a proposed 4 MiB decompressed record or tail limit, 128 nonblank
entries per record and 128 KiB per log. These safety limits are independent
of the assumed export capacity. Require separate explicit parent-read
and physical-byte ceilings for freezing, including original/gzip twins.
Bound streaming reads before allocating lines or expanding compressed
data. Check sizes, counts, reference graph and ledger budgets before
expensive passes. Reject an over-limit selection in full. A smaller
window is a new decision. Never truncate a record or sample away a failure.

Reserve space for approved copies, one full decompressed spool, verifier
scratch and outputs, with a preapproved free-space floor left untouched.
Use an isolated supervisor with enforceable memory, time and temporary
storage limits. If containment cannot be established, hold execution.
Monitor the job tree, remaining space and progress. Stop only that job
on a limit, loss of supervision or integrity error. Confirm termination,
descriptor closure and scratch cleanup. Mark abrupt or uncertain cleanup
incomplete even if numbers were already calculated.

Record wall and CPU time by phase, job peak RSS including retained
comparison objects, logical and allocated spool high-water bytes, scratch
and output sizes, record parses, document reads, shared log measurements,
snapshot and engine calls, resolver rechecks and witness work. Separate
reference and supervision costs. Compare production counts per call.
Require equal decoding and measurement populations, allowing 3B.1 resolver
rechecks. Record sampling limitations. Cumulative peak RSS in a shared
process cannot isolate marginal engine memory.

### Q-3D-01 · Resource enforcement

**Further execution remains on HOLD.** Solstice qualification covers
only controlled synthetic processes. The [probe](../tests_analysis/supervision_3d.py)
used a fresh session, a leader, child and grandchild. A separate synthetic
session stayed alive through all five forced stops and then exited
normally. Signals target only the new process group while the leader PID
is reserved. Require leader reaping and confirmed group disappearance.
EOF describes the pipe only. Escaped descendants, abrupt supervisor
loss and unrelated workloads are outside this demonstration.

- **Enforced in the probe.** A child-only `RLIMIT_FSIZE` of 4,096 bytes
  allowed that file length and rejected a further byte with `EFBIG`.
  This bounds one regular file. It cannot enforce aggregate temporary
  storage. Explicit input and work checks reject out-of-scope synthetic
  populations before production calls.
- **Sampled.** The supervisor targets 50 ms between polls. The three
  fixture processes report their own RSS high-water marks and file lengths
  every 20 ms. A sum of reported peaks is neither simultaneous RSS nor a
  hard limit. A stale report after 500 ms triggers termination. The wall
  exercise uses 150 ms from first observation of the complete fixture tree.
  Allow 200 ms after TERM before group KILL. Sampling, process scheduling,
  blocked I/O, grace and exit checks can all extend actual latency.
- **Before F-3D-01, Darwin 27.3.0 arm64, CPython 3.15.3.** In one synthetic
  series the longest poll gap was 55.18 ms. Wall detection exceeded the
  threshold by 14.33 ms normally and 11.65 ms with a TERM-resistant
  leader. TERM through confirmed exit took 33.50 ms and 212.95 ms
  respectively, including escalation in the second case. RSS, scratch
  and lost-sampling stops took 24.05, 35.58 and 47.78 ms. Deliberately
  low thresholds of 1,024 and 2,048 bytes were already exceeded by
  55,491,584 RSS bytes and 2,048 scratch bytes when detected. These
  observations give no worst-case bound. The [corrected shutdown](#supplementary-review)
  now waits through the grace interval even with closed output.
- The separate [supervised comparison](../tests_analysis/synthetic_job_3d.py)
  samples the analytical worker's own peak RSS every 50 ms and allows
  three seconds for a heartbeat. Its parent polls at 50 ms. The synthetic
  defaults are 30 s from launch, 512 MiB worker RSS, 32 MiB scratch and
  a 64 MiB free-space floor. Reserve 8 MiB for the unnamed spool in
  addition to visible allocated scratch. The worker sets an 8 MiB
  per-file limit. Short-lived subprocesses, transient peaks and other
  unlinked files may escape sampling. A heartbeat proves liveness only.

No hard whole-job memory, aggregate disk or deadline guarantee was
demonstrated. Require separate evidence of enforceable containment,
including descendant coverage, before any historical job. A successful
probe cannot waive this gate.

### Q-3D-06 · Whole-job containment on Solstice

**December 29 · Synthetic containment accepted with qualifications.**
The operator approved reuse of the offline maintenance guest for one
strictly attended 128-record pilot. Codex verified cgroup memory and
task enforcement, aggregate scratch exhaustion, deadline escalation and
cleanup after main-process loss. The existing synthetic 128-record,
supervised evidence and process-isolation checks passed. That qualification
used generated inputs only. The later pilot received separate authorization.

For this pilot only, defer the automated host watchdog. Start an independent
ten-minute operator timer before launch, observe continuously and manually
terminate the identified VM through UTM on lost supervision, guest-control
failure or deadline. Treat uncertain termination or cleanup as incomplete.
Operator delay, sleep or a stalled host can defeat the deadline. A forced
stop risks lost evidence and guest filesystem damage. No manual stop or
sleep test was performed. The original exception covered only the pilot.

The following comparison records the original alternatives.

| Approach | Limits and descendant coverage | Supervisor loss |
|---|---|---|
| Existing macOS process group | Per-file limits and input admission are enforceable. RSS, elapsed time, scratch and free space are sampled. A child can leave the group. A separate bounded volume could limit writes confined to it, leaving other write paths and aggregate memory unresolved. | Group membership alone provides no automatic shutdown. The current probes require a functioning supervisor. Insufficient for admission. |
| Dedicated offline Linux guest on Solstice, proposed for qualification | Fix [guest memory](https://developer.apple.com/documentation/virtualization/vzvirtualmachineconfiguration/memorysize), disable networking, writable host shares and swap, attach only approved read-only inputs and bounded writable storage. Use a non-delegated [cgroup v2](https://docs.kernel.org/admin-guide/cgroup-v2.html) subtree for the unprivileged job with memory, swap and process limits. Prevent migration outside it. Descendants stay covered across new sessions. Require subtree kill and confirmed emptiness. | Require an independent watchdog outside the job to enforce a deadline and kill the subtree on lost supervision. A separate host watchdog must stop the guest on missing heartbeat or guest-control failure. Fail closed on loss of either guard or uncertain teardown. |

Before any change, obtain approval for the environment, custody, caps
and separate synthetic qualification. Measure memory-controller overshoot,
guest and host overhead, all writable paths, actual backing allocation,
deadline latency and behavior across sleep. Exercise session escape,
forking, storage exhaustion and guard loss. Verify cleanup independently.
Guest RAM and charged cgroup memory differ from whole-job RSS. A watchdog
can run late. Require evidence meeting every approved limit or an explicit
operator decision on the remaining shortfall. No relaxation is assumed.

## Private evidence and completion

- Use a fresh operator-controlled directory outside both repositories on
  approved protected storage. Restrict directories to 0700 and files to
  0600 with umask 077. Keep trusted scratch and caches private. Disable
  unapproved sync, uploads, crash dumps and verbose logging. Grant access
  only to the named operator and reviewers.
- Allow only private input and parameter manifests, approved aggregates,
  coverage and discrepancy counts, resource observations, integrity and
  cleanup status, and the review decision. On failure retain only a
  sanitized stage, reason code, counts and a bounded source position if
  authorized. Never persist either result object, the reference ledger,
  expanded witnesses, raw comparison strings, stable message hashes,
  clocks, identifiers, exception locals or decoded records in diagnostics.
  Avoid arbitrary serializer or log output. Own mutable clocks only during
  synchronous use and release transient data and exceptions on every exit.
- Write an incomplete status first. Check each allowed evidence file by
  independent readback, byte length and SHA-256. Bind the inventory to
  the approved input and execution digests. Record the final manifest
  digest separately under operator custody. Mark verification complete
  only after postflight and cleanup. Keep numerical outcome and operator
  acceptance distinct from file completeness.
- Propose immediate cleanup of transient scratch under the approved job
  scope. Keep temporary frozen copies and private evidence under review
  hold through disposition, then require the agreed retention deadline
  or explicit disposal decision. Record disposal or exceptional holds.
  Never alter authoritative archives or previously retained evidence.
  Secure erasure is not guaranteed. Public closeout may describe only
  approved methodology, disposition and sanitized limitations.

## Synthetic qualification

The [replay reference](../tests_analysis/reference_replay_3d.py)
rebuilds positions and rank ranges using bounded transitive closure.
The [DOCSIS reference](../tests_analysis/reference_docsis_3d.py) sorts
exact content runs and filters eligible points afresh for each level.
Neither imports production code. The [comparison driver](../tests_analysis/verify_3d.py)
computes these expectations first, writes identical generated bytes as
read-only temporary inputs, checks both production paths and verifies
input identities and cleanup. Synthetic options include UTC and
America/Los_Angeles, source-local analysis and a 387 MHz reference.

The in-memory fixture reader accepts up to four physical representations
of at most two logical sources. Physical and decompressed logical totals
are each capped at 8 MiB. It checks 128 prepared records, 4 MiB per
record or tail, 128 KiB and 128 entries per log, 8,192 entries before
keyed collapse and one million units of witness work. The reader,
supervised fixed fixture and generated control do not admit historical
paths. Larger ceilings, graph scaling and real control binding remain open.

### Single-prefix pilot

**The operator accepted preparation with qualifications for the attended
128-record pilot only.** Acceptance covers the 46 focused synthetic passes
and the [qualified containment controls](#q-3d-06--whole-job-containment-on-solstice).
The independent operator deadline and manual VM fallback remain required.

The [pilot adapter](../tests_analysis/pilot_3d.py) accepts one independently
frozen plain prefix of exactly 128 LF-terminated records and at most 8 MiB.
Parent verification and the first-record boundary belong to authorized
freeze preparation. The adapter checks the approved plan, copy identity,
digest, length and framing before and after the job. Structural preflight
is a separate invocation. The worker reuses the independent reference,
ordinary and integrated calls, exact comparison and monitored evidence
publication. Retain the returned receipt separately and check the exported
manifest and measurements after unit exit. Failed or uncertain steps give
no result. Preparation used generated inputs only.

On December 29 the offline guest passed 46 focused tests covering the
[adapter](../tests_analysis/test_pilot_3d.py) and both changed helpers.
Separate generated-input units passed preflight, execution and external
readback. The 64 MiB planning ceiling does not apply.

### Historical pilot acceptance

**December 29, 2026 · ACCEPTED WITH QUALIFICATIONS.** After authorized
inventory, freezing and preflight, the operator accepted one attended
128-record run at `40016c8699dd92dc8e3c3d4a91890dd10f8fd346`. The independent
reference checks reconciled exactly. Ordinary and integrated health matched.
The evidence passed independent readback and termination and scratch
cleanup were verified. Detailed results and resource measurements remain private.

The pilot demonstrated the value of distinguishing repeated sightings from
candidate occurrences. It cannot establish individual event attribution,
log completeness, historical representativeness or multi-archive scalability.
The pilot-only 387 MHz reference limits RF comparability.

**Follow-up at pilot acceptance.** The operator required the exact
[accepted 2.2 selection](analysis-integration.md#historical-acceptance-gate),
original boundaries and representations, full parameters and prior controls.
Further access and execution require [separate approvals](#execution-authorizations).
The operator subsequently extended attended supervision only as specified below.

### Multi-archive synthetic candidate

**ACCEPTED WITH QUALIFICATIONS.** The operator accepted the implementation
and synthetic qualification after independent review found no blocking
correctness defects. The reference remains independent, the pilot retains
its bounds and the comparator checks the complete prior numerical projection.
The [permanent differential test](../tests_analysis/test_graph_differential_3d.py)
reproduced the review against the earlier set algorithms. All 834 ordered
graphs and 366 cycle rejections agreed, with zero discrepancies across
1,200 cases. Only this new standalone test ran at closeout. No shared
fixtures, existing tests or executable inputs changed after qualification.

**Attended exception.** For the exact accepted 2.2 selection only, require
continuous operator availability, existing systemd containment and an
independent elapsed timer started before launch. Manually terminate the
identified guest in UTM on lost supervision, control failure or the
45-minute deadline. Confirm exit. Treat uncertain cleanup as incomplete.
The earlier delay, sleep, host stall and forced-stop risks remain. All
resource limits stand. No unattended run or historical computation is
authorized. Require verified input and control fit, independent plan and
receipt custody, current headroom and separate execution authorization.

The [adapter](../tests_analysis/multi_3d.py)
accepts a private read-only regular file on stdin. The packet concatenates
the first UTC day's gzip and plain twin, the next day's exact plain
selection including any approved tail, then the frozen version 1 JSON
control. The independently pinned canonical plan binds each length and
SHA-256, logical counts and boundaries, packet metadata, analytical source
inventory, prior run and revision, ordered prior file identities and
settings. The measurement field `input_sha256` hashes this plan. The
[generator](../tests_analysis/measure_multi_3d.py) shows the layout using
synthetic bytes. Never derive historical expectations from a candidate run.

Preflight checks the packet, records and control binding. Execution compares
the independent reference, ordinary and integrated health, then the entire
prior projection using the original range, source-local mode, named zone,
capacity, gaps, reference frequencies and slot evidence. The comparison
checks new copy identities before allowing the documented metadata differences.
On a Git-free export the comparison uses the pinned clean baseline and all
21 analytical file hashes. Verify the installed source manifest independently.
The pilot retains its original admission and comparison settings.

The candidate admits 8,192 records, 262,144 lines and 20 million witness
work units. It deliberately caps **both total physical archive input and
logical input at 128 MiB** below the 2 GiB planning ceiling. The control
has a separate 272 MiB cap. Keep the original per-record, tail and log
limits. Reject any excess. Never trim the selection. The worker allows
128 MiB per file, 384 MiB sampled scratch including a 128 MiB spool
reservation, 64 MiB free floor, 2,560 MiB sampled RSS and 44 minutes.
The enclosing unit has 512 MiB scratch, 3 GiB charged memory, zero swap,
32 tasks and 45 minutes. Charged memory differs from combined RSS.

The reference retains exact transitive closure using integer bit masks.
Two dense predecessor set tables at the record ceiling would consume
about 4.47 GB in set storage alone. [Focused tests](../tests_analysis/test_multi_3d.py)
compare rank ranges with exhaustive small orders and exercise admission,
control corruption, receipts and the record ceiling.

On the candidate over `5879b3ada6749398933e71ff3e7052e5e298cce8`, all 419
analytical tests passed (411 retained plus eight new). The offline guest
passed 54 focused tests and a generated 6,144-record comparison against a
synthetic prior control. No production code changed. Application and native
runner suites were omitted because their code, dependencies, interfaces
and fixtures were unaffected. Actual control fit, historical resource
headroom, broader diagnostics and loss-of-supervision coverage remain
unverified. No historical inputs were accessed for this qualification.

### Reviewed control admission

**Control admission and structural preflight ACCEPTED WITH QUALIFICATIONS.**
The exact 2.2 selection passed structural checks. The revised candidate
passed 422 analytical and 56 focused guest tests with no failures,
errors or skips. These are retained results. The operator authorized one attended comparison.

The operator raised only the prior JSON control ceiling from 256 to
272 MiB. The original 2.2 report recorded an uncommitted reviewed
candidate. The preflight and postflight implementation inventories agree
and all 30 Python files match accepted commit `2d7c096`. The reviewed
patch and ten-file inventory match the acceptance record.

Only the original digest-bound control may retain
`analysis_worktree_dirty=true`. The private plan supplies a random
32-byte nonce. The verifier checks the SHA-256 of the nonce concatenated
with the raw control digest against a fixed public commitment and verifies
the full original bytes separately. It checks the two flags independently
before aligning the detached comparison projection. The original control
and current health results stay unchanged. Every other control and every
new execution must be clean. Admission itself changed no numerical comparison rule. Structural preflight cannot establish numerical agreement.

### Multi-archive verification attempt

**December 29, 2026 · INCOMPLETE.** The single authorized comparison of
the exact Increment 2.2 selection ended without usable evidence or a valid
receipt. Neither numerical agreement nor a discrepancy was demonstrated.
Diagnostic usefulness remains unassessed for this selection. The pilot,
implementation, synthetic qualification and structural preflight retain
their accepted dispositions and qualifications.

**Diagnostic correction ACCEPTED WITH QUALIFICATIONS.** The multi-archive CLI reports
fixed stage, category and reason codes on failure. A terminal worker failure
frame can only fail the run. The parent checks the codes against a closed
list and keeps worker stderr suppressed. No filesystem paths, values, exception text
or tracebacks are included. A control projection difference alone does
not identify a numerical field. A worker lost without a frame may leave
only a supervision code. Neither the success receipt nor numerical rules
change. The original failure remains unexplained. The operator authorized
one attended retry conditional on guest qualification, identical frozen
inputs, established containment and a fresh successful preflight. No
additional attempts or unattended execution are authorized.

Synthetic verification on macOS arm64, Python 3.15.3, baseline `a00215e`.
With a fresh temporary `MPLCONFIGDIR`, ran
`MPLBACKEND=Agg .venv-analysis/bin/python -B -W error::UserWarning -m unittest discover -s tests_analysis -v`.
All 426 passed in 149.805 s (422 prior plus four new, including all 14
multi-archive tests, zero errors, failures or skips). Application and
deployment tests were omitted because only offline verifier tooling
changed. Native runner checks were omitted because its code, dependencies,
fixtures and environment were unchanged. No guest or historical run.
Candidate fingerprint from
`shasum -a 256 tests_analysis/{multi_3d,synthetic_job_3d,test_multi_3d,verify_3d}.py | shasum -a 256`
is `b954f57cf3068006d21496caa6cd81b07b784055a34f73e54037e43e0e77fed6`.

**Projection diagnostics ACCEPTED WITH QUALIFICATIONS.** The previous
attended retry was incomplete. Its authorization is spent. The operator
accepted the extension and 430 passes below and authorized one further
attended attempt after clean source, guest qualification, containment and
fresh preflight checks. No automatic retries or tolerance changes. The 2.2 report and
current comparison use the same version 1 summary encoder. The exact check
still runs first. Only a rejected frozen projection triggers a second
walk to locate one difference in prior field order. This may add up to
one traversal on failure. The existing worker frame carries an allowlisted
field path (at most 64 characters), prior and current type tags and one
of `missing`, `extra`, `length`, `type`, `float_bits` or `value`. Array positions
use `[]`. A star masks unknown or dynamic keys and omitted path segments.
The parent validates the frame. Failure cannot produce a valid receipt.

On baseline `bb60dc8` the same macOS analytical discovery command above
passed 430 tests in 153.090 s (426 existing plus four new, all 18
multi-archive tests included, zero failures, errors or skips). Application,
deployment and native checks remain outside scope for the same reasons.
No guest or historical run. The output of
`shasum -a 256 tests_analysis/{multi_3d,test_multi_3d,verify_3d}.py | shasum -a 256`
was `64255f53c79e865d3a4b4aca85460c66d280fa7c333a8c77f5bc14a1be4ee54c`.

### Aggregate projection diagnostics · accepted with qualifications

The operator accepted the synthetic reproduction and 434 analytical
passes below. One attended diagnostic execution was authorized after
clean source, focused guest, containment and historical preflight checks.
Keep the original selection, exact criteria and limits. No automatic retry.
Record whether the inventory is complete. A missing or invalid inventory
cannot establish zero discrepancies.

That authorization has been used. This diagnostic run used the original
control and exact comparison. Only a rejected final
v1 comparison triggers this full diagnostic walk. Earlier binding, parsing,
resource or integrity failures still stop immediately.

Keep one private failure record with the first masked path and aggregate
counts. Compare common array positions even when lengths differ. Count
one length discrepancy and each unmatched element once. Count a missing
or extra subtree once, and stop at a type change. Separate unequal
non-float values, nonfinite float pairs and finite float bit differences.
The normal input checks still reject invalid JSON constants.

For unequal finite pairs, aggregate by fixed numeric field name, grouping
unrecognized paths under `other`. Report count and maxima of absolute
difference, difference relative to the absolute prior value and binary64
ULP distance. The first two maxima use six significant digits for display.
Count zero priors separately and omit them from relative maxima (null
when none are defined). Signed zeros fail exact equality but share one ULP
rank and have a separate count. No indices, values or dynamic keys are
included. The worker sends one bounded aggregate failure message within
the existing 4 KiB buffer. Ordinary failure frames retain their 96-byte
limit. Keep the full private stderr record, not just its first line prefix.
No failure marker is a valid success receipt.

**Synthetic numerical investigation.** The unchanged RF summary uses
pandas grouped sample standard deviation for locked readings. To reproduce
the probe, use 64 groups indexed by j from 0 to 63 with 127 samples each,
in increasing i from 0 to 126. Set power to
`((i*7919 + j*101 + i*j*71) % 997 - 498) / 10`, frequency to
`Decimal(j+1)`, type to `DS-SCQAM` and SNR to 30.0. Compare
`summarize_channels` with online sample variance using separate multiply
and add versus `math.fma` in the second-moment update only.
With pandas 3.1.2 and NumPy 2.5.5, Darwin arm64 Python 3.15.3 matched
the fused model on all groups, Linux arm64 Python 3.13.5 the separate
model on all groups. The 16 differences were one ULP each. Reversing
the sample order changed 54 and 51 results respectively. This synthetic
example establishes sensitivity, without attributing a historical cause
or defining a tolerance.

**Candidate verification.** On `f2076ac` plus the uncommitted diagnostics,
10 focused synthetic checks passed in 16.945 s. The same macOS analytical
discovery command above passed 434 in 151.841 s (430 existing plus four
new, all 22 multi-archive tests, no failures, errors or skips). Application
and deployment suites were omitted because only offline verification tools
changed. Native runner code, runtime and fixtures are unaffected. The
contained Linux probe used the existing RF code. These results cover only synthetic inputs.
The fingerprint from
`shasum -a 256 tests_analysis/{multi_3d,synthetic_job_3d,test_multi_3d}.py | shasum -a 256`
was `52bfa19880bebfb262b53ee741e9e1b6d8313f74679257ee0d7a20acb3a1a5a0`.

### Historical RF control policy

The operator accepted the aggregate diagnostic findings as numerically
insignificant. Preserve the original exact mismatch inventory privately.
The synthetic cross-platform reproduction above demonstrates sensitivity
to rounding during variance accumulation. The allowance covers small
absolute deviations near zero and scales with larger measurements.
It does not establish the historical mechanism.

Only for the authenticated, digest-bound 2.2 control, compare corresponding
`observations.rf.distributions[].power_std` and
`observations.rf.distributions[].snr_std` using
`math.isclose(a, b, rel_tol=1e-12, abs_tol=1e-12)` after exact equality
fails. Both must be finite nonnegative Python floats. Preserve exact
signed-zero semantics by requiring exact comparison whenever either
operand is zero. No coercion, sorting, rounding or rewriting of values.
Keep all other fields, structure, ordering, types, nonfinite semantics,
independent reconstruction and ordinary versus integrated health exact.

Private multi-archive evidence schema `multi-3d-2` requires separate
`control_rounding` counts for the two fields. Count only pairs that
needed the exception. A failure still withholds the success receipt.
The operator authorized one attended verification under unchanged
limits after clean source, focused guest, containment and fresh preflight
checks. That verification passed and the operator accepted it with qualifications.

On public baseline `73de895` plus the correction, five focused checks
passed in 17.938 s. Final macOS arm64 Python 3.15.3 analytical discovery
using the same command above passed 438 tests in 150.682 s (434 prior
plus four new, all 26 multi-archive tests, zero failures, errors or skips).
Application and deployment suites were omitted because only offline
verification changed. No native runner interface, fixture or runtime
changed. The production analysis and independent reference are unchanged.
The output of
`shasum -a 256 tests_analysis/{multi_3d,test_multi_3d,verify_3d}.py | shasum -a 256`
was `cdeb442fcaaa93af15dd3a1e8bf67c192a2e37f44b1d7b7692314a711600990f`.

### Q-3D-04 · Reference qualification

The [hand-calculated fixtures](../tests_analysis/test_verification_3d.py)
matched the following expectations. Capture offsets are seconds from
synthetic UTC midnight. Point numbers and ordinals start at zero.

| Fixture | Expected and observed |
|---|---|
| Six points and eleven sightings | D/P/U/Q/R/F = 1/1/1/4/2/2. Exclusions at (0,0) and (1,1). Three known parsed families. R first seen at 2, levels 1 and 2 at 40. F retained folds 0 and 1 with one level at 10 and no signature UTC. All three candidates classified T3. |
| Conflict and unresolved evidence | F 2025 maximum 2 and R 2024 maximum 1 quarantine all four usable T4 rows. A separate Boolean-clock case keeps three U sightings across Q and U-only families, with no eligible thresholds. A spring gap yields four U across three exact families. |
| Legacy twins and supplement | Six physical records, four prepared, four logical, all possible duplicates and order-ambiguous. Two local-only eligible pairs. Multiplicities 1,2,1,2 give witnesses (0,2) at 1 and (1,3) at 2. |
| Reliable keyed repeats | Eight physical, six prepared, two logical, four collapsed duplicates. One eligible pair in both sources. One witness for level 2. A separate forced interior with clock regression leaves zero eligible local memberships. |
| Rollover and rolling changes | One global-only eligible boundary across 1 ns with received delta 1 above 2⁶⁰. Separate replacement at capacity, order-only change, excessive gap, uptime decrease and missing snapshots. |
| Other limits | Five CM-STATUS 16 rows, four exact families and five candidates. At 128 prepared records, 256 R sightings yield two candidates. A 129th record, excessive log width, bytes or pre-collapse line population fail admission. |

The corruption fixture fixes six sightings, two equal-weight families,
two candidates and four threshold witnesses. Every altered result was
rejected at the expected field. Changes included swapped ordinal
memberships, exchanged classifications, a signature year, a Boolean
ordinal, independent 1 ns shifts of content and threshold times, and
replacing (0,1) with (0,2), (0,0), (1,0) or (False,1). The independent
checks also caught the same wrong sighting ordinal or rolling overlap
in both health results. The synthetic control rejected a changed
binding, a unit loss from 2⁶⁰ + 1 and a Boolean substituted for an
integer. Exact comparison detected integer substitution for a Decimal
frequency. No apparent production defect was found.

### Supervised comparison and evidence

The [fixed job](../tests_analysis/synthetic_job_3d.py) generated three
points at offsets 1,1,3 with multiplicities 1,1,2. Four R sightings
gave one family, two candidates and six units of witness work. Each
path used one preparation, spool, plan and view, three validation
parses, 13 replay parses, ten document reads, three log measurements
and four resolutions. Only the integrated call added three snapshots,
one reconciliation, four resolver rechecks and one temporal pass.
Both spools measured 597 logical and 4,096 allocated bytes.

In a separate pre-correction synthetic observation, launch through exit
took 7,900 ms including interpreter and import costs. Sampled worker
peak RSS was 122,568,704 bytes. Reserved spool plus visible scratch
reached 8,720,384 bytes. The two evidence files totaled 2,881 bytes.
Wall/CPU times in milliseconds were 0.650/0.649 for the reference,
20.881/5.284 for ordinary analysis, 18.673/4.747 for integrated analysis
and 0.734/0.735 for comparison. These are single observations under
instrumentation. No throughput or production capacity claim follows.

[Job tests](../tests_analysis/test_synthetic_job_3d.py) checked fresh
0700 directories, 0600 files, a numeric allowlist plus input digest,
postflight, scratch cleanup, atomic status replacement and readback
against an externally held digest. Wrong digests and changed evidence
failed verification. A status file alone cannot certify success. Low
space, invalid limits, reuse, threshold stops, an interrupted monitor,
cleanup or status installation failure, unexpected fields and type
corruption prevented completion. [Process tests](../tests_analysis/test_supervision_3d.py)
also checked descendant failure and uncertain cleanup.

Sentinel checks covered reference output, mismatch diagnostics and
evidence files. The worker isolates its protocol from incidental output.
Callers must still protect in-memory results and exception locals, avoid
logging or serialization and discard transient data. The fixture assumes
trusted code and a private parent directory. Digest checks provide no
independent authentication or crash-durability guarantee.

### Supplementary review

The independent reviewer reconstructed and checked all eight Python
files in the initial 12-file candidate (+2,412/−6), including syntax,
SHA-256 and 39 test methods. Standalone execution of the reference
ordering algorithm agreed with exhaustive permutation enumeration on
all 543 labeled four-vertex DAGs for deterministic order, closure and
ambiguity. The independent legacy twin/supplement calculation reproduced
six physical records, four prepared, four logical, six R sightings, two
candidates, two witnesses per level and zero global versus two local
eligible comparisons. These standalone checks did not run repository
discovery. No production defect was identified.

**F-3D-01 · Closed output.** The reviewer demonstrated a live
TERM-resistant leader after EOF and a two-second wait timeout. The
corrected supervisor owns a fresh session and is the sole reaper. It
sends TERM, allows 200 ms, then attempts group KILL before releasing
the leader PID. A failed TERM or interrupted grace still triggers
the sweep and propagates failure. The bounded waits for leader reaping
and group absence allow two seconds each. After reaping, only a
signal-zero existence check is permitted. Uncertain cleanup blocks
publication.

In the first correction run, four cooperative stops returned EPERM on
KILL and one descendant exit probe returned EPERM. A separate macOS
probe reproduced EPERM for a terminated, unreaped leader and ESRCH
after reaping. The Darwin exception requires a non-reaping wait
confirming leader exit and subsequent group absence. During exit checks
only ESRCH establishes absence. Persistent denial fails the check.

With stdout closed before shutdown, the resistant leader exited by
KILL. In the descendant case the leader exited by TERM and the resistant
child was removed by the group sweep. Both groups disappeared. Injected
TERM failure and grace timeout propagated after cleanup. A second stop
on a reaped leader sent no signal. A separate session survived all five
forced stops. The corrected wall, RSS, storage, stale-sample and resistant
wall probes took 205.10, 204.24, 205.13, 205.12 and 206.43 ms respectively
from shutdown request through confirmation. Maximum poll gap was
55.09 ms. Wall detection overshoots were 13.51 and 11.57 ms. These
observations apply only to the synthetic fixtures.

**Q-3D-05 · Completion.** Follow the [2.2C.3 terminal replacement rule](analysis.md#batch-schema-and-completion).
After cleanup, the writer checks the closed pending manifest, unchanged
incomplete status, measurement digest, sizes and exact inventory.
Replacement is its last filesystem operation. A reader requires both
an observed successful return with the digest held separately and a
successful independent `check_evidence` using that digest. Never derive
a missing receipt from the directory. A failed reader check invalidates
the evidence even if the status says complete. Use a fresh attempt only
with appropriate authorization.

Injected exit uncertainty and pending corruption prevented replacement.
An interruption immediately after replacement left complete bytes
without a returned digest. The reader rejected the missing digest and
also rejected same-length measurement corruption after a successful
return. File completion confers no operator acceptance.

### Regression scope

Before correction, Codex ran the three focused test modules with the documented analytical
interpreter, Agg backend and UserWarning errors. All 39 passed in
11.632 s (25 comparison, five process and nine job tests). Complete
isolated analytical discovery passed 394 distinct tests in 33.678 s,
including all 39 and the prior 355. No failures, errors or skips.

After correction, Codex ran `tests_analysis.test_supervision_3d` and
`tests_analysis.test_synthetic_job_3d` with the same interpreter and
flags. All 23 passed in 21.057 s. [Full analytical discovery](../AGENTS.md#synthetic-suites)
passed 403 distinct tests in 44.491 s. The 355 earlier tests, 25 unchanged
comparison tests, ten process tests and 13 job tests include all nine
new controls. Both final runs had zero failures, errors or skips.

Under the [coverage policy](../AGENTS.md#selecting-coverage), these
test-side tools change no shared fixtures, production contracts, runtime,
dependencies, deployment or runner interfaces. This preparation precedes
the integration acceptance gate. The 1,158 application and deployment
and 168 runner passes are retained prior evidence only. Native acceptance
remains 152 PASS, 10 NOT_RUN and zero failures across 162 records.

## Synthetic preparation acceptance

**ACCEPTED WITH QUALIFICATIONS.** The operator accepted the synthetic
reference, comparison driver, supervisor and evidence lifecycle following
independent supplementary review of the corrected 12-file candidate
(2,724 insertions and six deletions before documentation closeout).

| Finding | Disposition |
|---|---|
| [F-3D-01](#supplementary-review) | **Resolved.** Closed output cannot shorten termination grace. The supervisor retains the leader PID through the last group signal and requires confirmed cleanup. |
| [Q-3D-05](#supplementary-review) | **Resolved.** Atomic replacement ends writer operations. Use requires the separately retained digest from a successful return and an independent reader check. |
| [Q-3D-06](#q-3d-06--whole-job-containment-on-solstice) | Qualified for the pilot and the [specific attended 2.2 selection](#multi-archive-synthetic-candidate). Execution remains on HOLD. |

The [independent standalone checks](#supplementary-review) and
[Codex regression results](#regression-scope) are separate evidence.
The original [documentation-only closeout](../AGENTS.md#selecting-coverage)
retains the 23 focused and 403 analytical passes with the eight reviewed
files below unchanged at that checkpoint. The later single-prefix work
refactored only `synthetic_job_3d.py` and `verify_3d.py` from this inventory.

| Reviewed file under `tests_analysis/` | SHA-256 |
|---|---|
| `reference_docsis_3d.py` | `e953e35f4a4e7b7b1eb2d238385bc78982b12e3f5fccc886312c1b2c9e573f94` |
| `reference_replay_3d.py` | `99e18ca9364c76da5ba0ad6fd861eaa8108179e7a56278a51eacc9a03a66d4bc` |
| `supervision_3d.py` | `0796637a74306f489542559c10ccdfa04d5b54a1835bdc2bb856e0f7e2b87b60` |
| `synthetic_job_3d.py` | `655bbd0498d99a24bc0001f1368581ed50cdb2aad2f0fa36a36b04ab0c47e649` |
| `test_supervision_3d.py` | `ef6f3b19d18968d7022bcc47eca5443458a0fa80940e0c88da2776d61a123199` |
| `test_synthetic_job_3d.py` | `576b78e53f1be1f46a1e0bdcb7cc9ac3f9c2e596fe656b5dab6a29cb1752fa19` |
| `test_verification_3d.py` | `baae103925b968109b2c986cf5d7862b81740ccb48ef45c3014694adf5b65d56` |
| `verify_3d.py` | `c502a8104f991b3770632c23020de5cae9ef89e2551dcf5b1d8d5803a51b0d6e` |

[Operator acceptance](#operator-acceptance) covers only the two approved
selections. Further historical execution and H3 destructive execution remain on HOLD.

## Decision gates

| Finding | Proposed disposition |
|---|---|
| Unapproved access, privacy breach, changed inputs, corrupted evidence, missing required controls, failed or uncertain verification or cleanup | Stop. Withhold acceptance, preserve minimal safe evidence and escalate. |
| Any unexplained numerical, membership, classification, temporal, witness, health or continuity mismatch, even with equal totals | Block acceptance. Localize by stage and source position. Review both implementations before proposing a correction or separately authorized repeat. |
| Resource limit, insufficient headroom or incomplete traversal | Incomplete. No partial pass or extrapolation. Return for a bounded selection or resource decision. |
| Exact reconciliation with absent event types, no saturation examples, ambiguous order, gaps, withheld times, limited diagnostic value or unexercised scenarios | Qualify the scope. No minimum event count or eligible percentage. An empty or wholly ineligible selection cannot validate positive candidate and threshold behavior. |

Require independent review of the private evidence at each gate. Advance
from the pilot only on explicit disposition. For proposed 3D acceptance
require both planned selections or an approved replacement, exact agreement
except for the [explicit historical RF qualification](#historical-rf-control-policy), at least one exercised eligible family with
verified thresholds and witnesses, and a recorded usefulness judgment.
Otherwise leave the relevant gate open. List missing coverage explicitly.
The operator decides whether to accept with qualifications or authorize a
specific extension. [3E reporting and 3F persistence](analysis-occurrences.md#implementation-and-decision-gates)
remain separate decisions. No change to accepted algorithms, public reports,
storage policy, credential handling or the H3 execution hold follows.
