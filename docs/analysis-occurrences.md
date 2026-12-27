# Increment 3 · DOCSIS occurrence reconciliation

**[3A](#3a-acceptance), [3B.1](#acceptance-of-increment-3b1),
[3C.1](#increment-3c1-checkpoint) and [3C.2](#increment-3c2-verified-replay-integration)
accepted with qualifications.**
The operator approved policy decisions 3B-P01 through P13 and clarifications
Q-3B-01 through Q-3B-04 for the bounded synthetic engine only.
The [3C design](#increment-3c-design) is approved. The next implementation
gate is [3C.3](#approved-review-sequence).
The [batch report](analysis.md#multi-archive-health-report) continues to count
sightings including repeats.

## Approved principles

- **D-01.** Future totals will count analytical candidates under an explicit
  versioned policy. The export cannot establish exact modem event counts,
  an unconditional lower bound or completeness.
- **D-02.** Compare the exact extracted message after the existing outer
  whitespace trim. Preserve case, punctuation, internal spacing and suffixes.
  Classification, severity and structured fields describe the message.
  They cannot establish identity.
- Version 1 uses maximum eligible simultaneous multiplicity. Two identical
  entries in one snapshot demonstrate two exported positions. A later single
  match cannot identify which entry survived or whether either survived.
  Future candidate slots serve only for accounting.
- Reuse one [logical replay](analysis.md#logical-observation-replay) and its
  source positions. Preserve [global and source-local policies](analysis-integration.md#four-analytical-domains).
  Chronological display supplies no acquisition edges. Keep local evidence
  separate per source and never sum local measurements into a batch total.

## 3A evidence contract

[extract_snapshot](../analysis/docsis_occurrences.py) takes an open
`BatchView`, one zero-based point index, a `ZoneInfo` and the positive
assumed capacity. It reads one verified document. The calling analysis
must still complete replay verification and cleanup.

| Evidence | Meaning |
|---|---|
| Snapshot | Original point with capture UTC, identity availability, source positions and replay qualifications. Missing and invalid logs have unavailable counts. Empty logs have zero entries. Capacity is an assumption. |
| Sighting | The parent point key and zero-based nonblank ordinal address each line. Preserve the existing parsing status, selected UTC, classification and nullable structured fields. Unknown modem identity stays unknown. |
| Content | For parsed lines, compare month-day and clock tokens plus the exact extracted message. Retain the original local timestamp text separately. Unparsed lines use their entire text with both tokens absent. |
| Multiplicity | Count equal content within this snapshot, even when time is unresolved or device identity is unavailable. Unparsed repetitions count only as repeated text. The coverage product still compares exact original nonblank lines including whitespace. |
| Device clock | Retain the presence and original value of the document's `time` field and the supplied zone. The existing resolver converts the value to a float. Capture UTC never substitutes for missing device time. |

The extractor calls [measure](../analysis/docsis_log_coverage.py) with fresh
fold state and uses the existing event expression again to recover private
fields omitted from the sighting rows. This small extra scan leaves the
accepted reporting path unchanged. The [resolver](../analysis/docsis_events.py)
exposes the selected instant and ambiguity flag. Alternative fold candidates,
rejected dates and detailed failure reasons are unavailable in its result.
Preserve the inputs for later review. An ambiguous selected UTC remains
provisional even if only one fold passed the forward-time check.

## 3A acceptance

The operator accepted the per-observation extractor after independent
review of the implementation and tests. The existing parser, timestamp
resolver, sighting behavior and both continuity policies remain unchanged.
Closeout reused the 16 focused and 282 total isolated analytical passes
without rerunning any suites.

| Reviewed file | SHA-256 |
|---|---|
| `analysis/docsis_occurrences.py` | `427a62cec02f6bfacf3dec685de1d692f0bb728d570add55fe6cf01a60b13922` |
| `tests_analysis/test_docsis_occurrences.py` | `640d1b2d12ec9cfdf79f5f92c0ac4f425fa002c1b156eddae6f80d34b8a138a1` |

Both supplementary qualifications are nonblocking for 3A.

- **Q-3A-01 · Shallow immutability.** Frozen dataclasses and read-only
  multiplicity mappings leave mutable objects inside raw device-clock
  values open to modification. Before 3B relies on long-lived evidence,
  establish ownership or defensive handling of those values.
- **Q-3A-02 · Privacy usage contract.** Ordinary representations suppress
  comparison text and the existing serializer rejects the evidence type.
  These safeguards cannot prevent explicit disclosure. Future analytical
  integration must prevent logging, serialization and unnecessary retention
  of private comparison content.

## Review qualifications

- **R-01 · Temporal compatibility.** If A is compatible with B and B with C,
  A and C may still conflict. Version 1 uses exact signature equality and
  family quarantine. It never merges by transitive closure.
- **R-02 · Independent evidence.** Keep content, time attribution,
  simultaneous multiplicity, individual membership, acquisition lineage and
  coverage distinct. Missing snapshots, gaps and saturation cannot quantify
  event loss. Matching text alone cannot resolve a restart or clock change.
- **R-03 · Thresholds.** The first observation demonstrating a multiplicity
  is distinct from the first sighting of a particular occurrence. Keep
  capture extrema, supported acquisition order and event time separate.
- **R-04 · Privacy and cost.** Keep comparison text in memory only. Equal
  content shares one object within a snapshot. Ordinary representations omit
  text and the raw clock value. Never serialize or log the evidence or its
  private fields. Use archive positions to revisit originals. Keep future
  summaries compact and review any optional diagnostic inventory separately.

## Version 1 reconciliation policy

### Scope and validation

[reconcile_snapshots](../analysis/docsis_reconciliation.py) consumes an
original `BatchView`, an iterable of 3A snapshots, the shared `zone` and
`capacity`, and an occurrence `policy_version` defaulting to 1. The library
does no archive I/O. The caller supplies a trusted, unchanged plan from
one reconciliation and remains responsible for final replay verification.

- **P01, P06, Q-3B-03.** The plan declares the batch ID, observation policy,
  logical count and ordered points independently of the iterable. Require
  exactly one snapshot per original point, including unavailable and empty
  logs. Input order is immaterial. Reject omissions, repeats and foreign
  references. The implementation requires the same point objects and
  named `ZoneInfo` instance used for extraction, plus equal positive integer
  capacity. This strict in-process interface avoids guessing equivalence
  between independently built plans or timezone rule sets. Replay already
  rejects conflicting known devices. Unknown devices stay unknown.
- **Q-3B-01.** Validate snapshot states, counts, contiguous nonblank
  ordinals, exact content multiplicities and timestamp tokens. Recheck
  classification and metadata with the existing parser. Replay the original
  resolver decision using the supplied clock and zone, including ambiguity
  and selected UTC. Reject contradictions before counting. This costs a
  second interpretation pass over the lines and checks internal consistency,
  without authenticating the supplied evidence against archive bytes.
- **P07, Q-3A-01.** Consume each raw clock synchronously. A finite numeric
  scalar or numeric string must also permit successful resolution. Normalize
  transiently using the resolver's float conversion. A Boolean may have
  resolved under 3A, so check that original decision but exclude the
  Boolean from temporal eligibility. Missing, malformed, nonfinite and
  compound values supply no eligible reference. Retain only clock status
  (missing, invalid or finite) in coverage. The caller must prevent mutation
  during consumption. No raw clock object survives in the result. There is
  no new clock-skew threshold or certification of clock accuracy.

### Families, signatures and dispositions

**P02–P05.** A family contains all known-device parsed sightings of one
exact 3A content key within the batch. Its usable signatures are the
distinct interpretations below. Derive the year in the configured device
zone, including at UTC year boundaries.

- **R** uses reconstructed local calendar year and selected UTC instant.
- **F** uses reconstructed local calendar year within the same month-day,
  clock and message family. Preserve each provisional fold as membership
  evidence. Withhold UTC attribution even if every choice agrees.

Only a single distinct usable signature qualifies a family. Multiple
signatures quarantine all its usable sightings, including competing years
and mixed R/F interpretations. This can withhold genuine annual recurrences.
Unresolved sightings neither connect interpretations nor invalidate a
consistent one. A family with no usable signature is unresolved only.

Assign each sighting once in priority order.

| Code | Primary population | Candidate contribution |
|---|---|---|
| D | Device unknown, regardless of parsing | Excluded |
| P | Known device, unparsed | Excluded |
| U | Known and parsed, inadmissible clock or unresolved time | Excluded |
| Q | Usable signature in a conflicting family | Withheld |
| R | Sole usable signature is resolved | Resolved maximum |
| F | Sole usable signature is ambiguous | Ambiguous-calendar maximum |

**P08, Q-3B-02.** Each private family receives an opaque integer reference
in order of its smallest (point index, ordinal) pair. References have
batch scope only. Preserve the overall observed maximum, unresolved
members and their maximum, and each signature's members and maximum.
Each member stores one point index, its contributing ordinals, original
parsing status and optional fold. D and P stay snapshot-local. A U member
always remains U, including inside a Q, R or F family. Only the eligible
maximum of an R or F family counts. Q and unresolved-only families have
unavailable candidate multiplicity. Never add competing maxima.

**P09–P10.** Primary accounting requires no adjacency. Gaps, empty exports,
collector changes, possible restarts, replacements and saturation do not
create candidates. Missing and invalid logs have unavailable counts.
Ordering, duplicate and coverage qualifications remain independent.
Recompute the whole selection on revision. A late competing signature
withdraws the affected family's entire previous qualified contribution.
Retain its evidence. No previous invocation is modified.

### Mathematical contract

For each eligible group g let m(g,o) count its distinct ordinals in
observation o. Its candidate count M(g) is the largest positive m(g,o).
Every simultaneous position requires a different hypothetical identity.
A snapshot demonstrating M(g) therefore requires M(g) slots. Every
observation can inject its entries into those slots because reuse within
the group is allowed across observations, even after disappearance.
This proves minimality under the declared model only.

**Q-3B-04.** Ignore arbitrary slot names when comparing assignments.
One supporting snapshot gives exactly one permissible partition. With
multiple snapshots, one can reuse an identity or introduce another.
The minimum partition is unique for a single supporting snapshot or a
maximum of one. Otherwise a second snapshot can change its assignment
relative to a full snapshot without changing the minimum size. These
properties concern eligible memberships only and are unavailable for Q
and unresolved-only families. No individual lineage is assigned.

- Total sightings equal D + P + U + Q + R + F. Family counts partition
  separately into unresolved-only, conflicting, resolved and ambiguous.
- Total candidates equal the resolved plus ambiguous maxima summed over
  eligible groups. Weight each group's classification by its candidate
  count. The exhaustive event-type distribution sums to the same total.
  A zero sum alone makes no claim about availability or actual events.
- Equivalent physical representations, optional local projections, input
  iteration order and entry reordering preserve the numerical population.
  Ordinals and local references can change. Compatible repeats leave a
  maximum unchanged unless a larger multiplicity is demonstrated.

### Private state and resource limits

**P11, Q-3A-02.** Only the invocation's private lookup uses content keys.
Clear it on exit, including failure. Detached records use allowlisted
classification fields, qualifications, counts and references. No raw
messages, clock values, documents or device identifiers belong in outputs
or diagnostics. Keep the results private. Callers must avoid logging raw
inputs, tracebacks with locals or retained exceptions containing evidence.

For N observations, L lines and H compact membership records, expected
lookup and accounting work is linear in N + L plus text processing and
resolver cost. Deterministic sorting costs up to O(H log H). Storage
includes O(N + L) metadata and ordinals, one key per parsed known-device
family and current snapshot scratch space. The engine never enumerates
assignments. No production resource bound has been established.

### Synthetic verification requirements

**P12–P13.** Require exact agreement per case and in aggregate. The
[hand fixtures](../tests_analysis/test_docsis_reconciliation.py) exercise
real replay and extraction. The abstract singleton/bridge/singleton case
exercises policy finalization directly. Those conflicting singleton folds
cannot both be resolved for one calendar date under the same zone rules.

The [independent oracles](../tests_analysis/test_docsis_reconciliation_oracle.py)
use three labeled observations each.

| Population | Required results |
|---|---|
| Empty, X, Y, XX, XY, YX, YY | 343 sequences, 1,470 sightings, 19,759 set partitions examined. Reject blocks mixing symbols or simultaneous entries. Minimum block counts total 443 X and 443 Y, giving 886 candidates. |
| Assignment uniqueness | 43 sequences have only one permissible partition, 112 have a unique minimum with alternatives and 188 have multiple minima. Overall 300 have multiple permissible partitions. |
| Empty, missing, invalid, P, D, double U, R1, double R2, F1, double F2 | 1,000 sequences, 3,000 sightings. An explicit admission table yields 216 without usable evidence, 127 each for R1 and R2 alone, 296 homogeneous fold cases and 234 conflicts. |
| Temporal conservation | D 300, P 300, U 600, Q 783, R 441, F 576. Resolved candidates 381 and ambiguous candidates 465 total 846. |

## Acceptance of Increment 3B.1

**Accepted with qualifications.** The operator accepted the bounded
engine after independent review found no blocking defects. Before
documentation closeout, the reviewed candidate comprised six files
with 1,030 insertions and 16 deletions. The reviewer verified Python
syntax, the 20 focused and two exhaustive test definitions, and the
three file fingerprints below. Review confirmed compliance with version 1,
including family quarantine, complete membership of the declared observation
population, preservation of sighting references and both assignment
uniqueness rules.

| Reviewed file | SHA-256 |
|---|---|
| `analysis/docsis_reconciliation.py` | `818c2268fa958098d70f8c73b55e6d1fc2ece6fb53240446271b0748745bd762` |
| `tests_analysis/test_docsis_reconciliation.py` | `e07ff0dd07f605ce079d5deb5586b1e10547d1ab7dbfcddf7c0aff62a667b43e` |
| `tests_analysis/test_docsis_reconciliation_oracle.py` | `43fc8631b9c23a026bdc63b7c543e8f02fabd37780b02e0c5e0cf76289d7a908` |

**Independent reference evidence.** The reviewer ran both finite reference
models separately from production reconciliation and reproduced all
[aggregate expectations](#synthetic-verification-requirements). The assignment
model examined 19,759 partitions and yielded 886 candidates. The temporal
model yielded 846 candidates.

**Existing regression evidence.** Codex previously ran the 20 focused tests
and both exhaustive tests against the engine, including per-case comparisons.
All passed, as did the complete isolated analytical suite of 304 tests.
Documentation closeout reused these results without rerunning any suites.

**Acceptance limits.** Internal consistency checks cannot authenticate archive
evidence. Callers remain responsible for trusted replay, verification, cleanup,
input ownership and [privacy](#private-state-and-resource-limits). Quarantine
can withhold genuine annual recurrences. Candidate counts establish neither
actual event counts nor completeness. Historical applicability and resource
requirements remain unverified. The 3B.1 decision left integration and
first-observation attribution for 3C. Reporting and persistence remain open.

## Increment 3C design

**Approved by the operator.** Approval covers 3C-P01 through P06, the
three review clarifications below and the [three-stage sequence](#approved-review-sequence).
For each eligible family, record the earliest capture UTC showing
**at least k matching entries together**. Leave individual first
observations unassigned.

### Verified readiness

Source review at `0ac042beee96b42309390f4e7295df5b28ded260` confirmed
the [3A](#3a-acceptance) and [3B.1](#acceptance-of-increment-3b1) file
fingerprints. Their acceptance qualifications and prior verification stand.

- [analyze_batch](../analysis/batch_health.py) already owns one
  [prepared selection](../analysis/archive_replay.py), one
  [observation plan](../analysis/observation_replay.py) and one `BatchView`.
  Its points carry capture UTC and every logical source position.
  Each document read checks the record digest. The view exposes ordering
  qualifications but omits the precedence graph.
- At that revision, both `log_observations` and [extract_snapshot](../analysis/docsis_occurrences.py)
  read a document and called [measure](../analysis/docsis_log_coverage.py)
  with observation-local fold state. Calling both separately would repeat
  decoding, classification and timestamp reconstruction. The original extractor
  also removed `snapshot` and `capture_utc` from its own sighting rows.
- [reconcile_snapshots](../analysis/docsis_reconciliation.py) already
  consumes an iterable and checks it against the declared plan. Its final
  memberships contain the point indexes and ordinals needed for attribution.
  Internal consistency checks alone cannot authenticate the inputs.
  No integrated occurrence result or resource envelope existed at that checkpoint.

### Approved 3C decisions

| Decision | Approved policy |
|---|---|
| 3C-P01 · Scope | Opt in through a separate private batch function. Keep both reports and the existing library result unchanged. |
| 3C-P02 · Time basis | Use minimum recorded capture UTC per eligible multiplicity threshold. Preserve every tie. Defer determining which observation was acquired first. |
| 3C-P03 · Eligibility | Apply thresholds only to final R and F families. Keep earlier content evidence separate. Withhold F event UTC and withdraw all qualified thresholds on conflict. |
| 3C-P04 · Coverage | Keep numeric candidate accounting alongside an explicit evidence state and all exclusion and coverage counts. |
| 3C-P05 · Retention | Retain detached memberships and compact time summaries privately. Recover witnesses by reference. Exclude message content and persistent identifiers. |
| 3C-P06 · Verification | Review the three synthetic stages below separately. Require compatibility, failure and resource evidence before closing 3C. |

- **Q-3C-01 · Population binding.** Validate the finalized reconciliation,
  declared batch and complete point population together before using
  numerical observation indexes.
- **Q-3C-02 · Compact witnesses.** Keep one count per threshold. Recover
  every tied logical point on demand without retaining lists per level.
- **Q-3C-03 · Interpretation.** Both content and threshold times describe
  recorded captures within the selection. They cannot establish individual
  lineage, onset or which observation first acquired an individual entry.

### What the times mean

| Quantity | Interpretation within the selected batch |
|---|---|
| Reconstructed event time | The existing [resolver](../analysis/docsis_events.py) uses the local log tokens, device clock and zone. Only R supplies qualified event UTC. F retains local year and provisional fold choices, even when those choices agree. |
| Observation capture time | Use the original `Point.stamp` at replay's UTC nanosecond precision. A capture clock can regress or disagree with the device clock. Never substitute one clock for the other. |
| Earliest content evidence | Minimum capture UTC over all known-device parsed members of the exact family, including U and quarantined evidence. This shows content availability only. D and P have no family. |
| Earliest eligible family evidence | Threshold 1 below. An earlier U sighting cannot establish this time, even if the parser selected an instant using an inadmissible clock. |
| Multiplicity evidence | Threshold k requires at least k eligible positions in one export. Several thresholds can have the same witnesses. |
| Acquisition precedence | Physical source and session constraints can force order even across a clock regression. Independent sources can remain incomparable. |
| Individual identity and lineage | Threshold numbers are counts. Neither a threshold nor uniqueness of a minimum partition identifies an entry that persisted, disappeared or returned. |

For a family with one final usable signature, let `m(o)` be the number
of ordinals in its eligible membership at point o. For each integer
`1 ≤ k ≤ M = max m(o)`, define

`threshold_capture_utc[k] = min { o.stamp | m(o) ≥ k }`.

Keep the number of distinct logical points attaining each minimum. Recover
all tied witnesses by filtering the same support on multiplicity and stamp.
Never combine two observations at the same time into one export. The sets
of qualifying observations shrink as k rises, so times are nondecreasing.
The M thresholds describe the existing M candidates without assigning
slots. They establish neither individual delays nor carry-in status.

Synthetic examples use capture seconds from a common UTC origin.
A denotes one eligible resolved entry of the same exact family unless
marked otherwise. Only arrows assert precedence.

| Captures and exports | Expected evidence |
|---|---|
| 10 A, 20 AA, 30 A, 40 AAA | Seven R sightings, M = 3, thresholds (10, 20, 40). The observation at 30 cannot identify a survivor. |
| 10 AAA → 20 A → 30 empty → 40 AA | Six R sightings, M = 3, (10, 10, 10). All three levels were already visible in the initial export. Reappearance adds none. |
| 30 AA → 10 A → 10 AA in one session | M = 2, (10, 10), with witness counts (2, 1). The session's first export has the latest stamp. Equal and regressing intervals remain suppressed. |
| 5 AAA with invalid clock, 20 A resolved | Content at 5, observed and U maxima 3, eligible maximum 1 with threshold (20). U alone gives no threshold. |
| 10 A at provisional fold 0, 20 AA at fold 1 of the same ambiguous wall time and year | Three F sightings, two F candidates, capture thresholds (10, 20), event UTC unavailable. |
| Base 20 A, 40 AA. Supplement adds 10 A, then 30 AAA, then one competing year at 50 | (20, 40) becomes (10, 40), then (10, 30, 30). Finally all eight usable sightings are Q. Retain support maxima 3 and 1. Withdraw all three candidates, their type contributions and thresholds. |

Only the final batch determines eligibility. Mixed R/F or competing years
can quarantine genuine annual recurrences. Q and U-only families have
unavailable candidate multiplicity and thresholds. Keep U members separate
throughout. Recompute on supplements without mutating earlier results or
matching family references across batches. With compatible additions,
existing minima can only stay fixed or move earlier. Gaps, restarts, unavailable
snapshots and possible rolling-log saturation limit completeness. None
justifies splitting a family, inferring losses or creating candidates.

Identifying the first acquired witness could help investigate clock
disagreement. It must precede every other qualifying point in **all** admissible
orders, potentially through nonqualifying points. The deterministic
topological order, UTC presentation and position ambiguity flags alone
cannot generally establish this. Preserve [existing precedence evidence](analysis.md#ordering-and-continuity)
and defer that additional graph analysis.

### Recommended integration lifecycle

1. Offer `analyze_batch_with_occurrences(paths, …)` with the same batch
   parameters, returning a private pair `(health, occurrences)`. Share
   one internal runner with `analyze_batch`. The [batch report](../analysis/batch_report.py)
   forwards options to the latter. A separate entry point prevents
   accidentally passing private results to the version 1 serializer.
   The ordinary path incurs no occurrence work. Require a named zone for
   the new path and reuse the same instance and positive capacity throughout.
2. Inside the existing replay context, retain plan validation, capture
   bounds and RF computation. At the batch log pass, measure each logical
   document once with fresh fold state. Share a private 3A builder between
   the standalone extractor and this pass. Supply the point, clock evidence,
   measurement, original lines and current sighting rows. Read the rows
   without mutation and append them once to the existing health population.
   Preserve optional fields, log summaries and span flags.
3. Stream one snapshot per original point, including empty, missing and
   invalid logs, into one `reconcile_snapshots` call using the original
   view. Exhaust and close the producer in context. Keep the 3A token
   scan and 3B.1's independent metadata and resolver checks. Avoid a
   second batch of snapshots or sighting rows. Derive thresholds only
   after reconciliation finalizes every family.
4. Preserve [both interval domains](analysis-integration.md#four-analytical-domains).
   [Interval measurement](../analysis/batch_intervals.py) still reads
   adjacent endpoints and compares exact original nonblank lines.
   Preserve global fixed adjacency, local physical neighbors and forced
   interior suppression. Never filter occurrences by interval eligibility
   or sum local measurements. Local selection cannot change occurrences.
5. Return only after all requested work, normal context exit, final
   verification of every physical input and the full spool, and successful
   spool cleanup. On any failure propagate a safe error and release private
   state. No partial result or fallback. Existing [sequential verification
   limits](analysis.md#snapshot-and-temporary-storage) still apply.

### Private result and ownership

- Keep the complete health result once, including sighting rows, parsing
  statistics, snapshot coverage, provenance and all requested intervals.
  Pair the existing `Reconciliation` with an attribution policy version
  and one summary per batch-local family reference. Each summary holds
  `earliest_content_capture_utc` and, for R/F only, the ordered threshold
  times and witness counts. Use null for withheld or unresolved thresholds.
  Check batch ID, observation and occurrence policies, point indexes,
  coverage, zone and capacity against the same invocation.
- Preserve all D/P/U/Q/R/F counts, exclusions, observed, per-signature
  and unresolved maxima, signatures, provisional folds, memberships and
  both assignment qualifications. Preserve R and F candidate totals and
  weight each event type by eligible family maximum.
- Keep the arithmetic sum even when zero. Distinguish, in order, no points,
  no available logs, only empty available logs, lines but no eligible family,
  or qualified evidence. Always retain missing, invalid, empty, populated,
  identity, clock, duplicate and ordering qualifications alongside this state.
  Zero candidates cannot establish zero modem events or complete coverage.
- Join memberships to existing points and manifest by index. For authorized
  reconstruction, verify the same archives and use source, line, decompressed
  offset, length and nonblank ordinal. Keep all shared positions. No open
  replay, decoded documents, device identifiers, raw clocks, messages,
  comparison keys or stable message digests in the occurrence result.
- Own clock values until synchronous consumption finishes. Release transient
  lines promptly, close suspended iterators and clear the content lookup
  on success and failure. Never log or serialize evidence, exceptions with
  locals or expanded membership inventories. Representation suppression
  and serializer rejection alone cannot ensure privacy.

### Synthetic acceptance plan

Use the examples above as hand expectations. Derive expected memberships
from fixture labels before running reconciliation. Use a verified gzip
base whenever a supplement is selected.

| Fixture or comparison | Required result |
|---|---|
| Separate fixtures A, A, A and AAB, BAA. Let A and B differ only by message punctuation. | Three sightings give one candidate. The reordered pair gives six sightings and three candidates (A twice, B once). Preserve the order-only change on an eligible pair and two families despite equal classifications. |
| Missing, invalid, empty, unknown-device AA, known unparsed line, invalid-clock AA, resolved A | Entry counts begin (unavailable, unavailable, 0). D/P/U/Q/R/F = (2, 1, 2, 0, 1, 0). Only the last point sets a threshold. Include Boolean clocks, spring gaps, year rollover and zero-point selections. |
| Independent legacy base 10 A → 20 AA and supplement 10 A → 30 A | Five sightings, M = 2, (10, 20), witness counts (2, 1). Three global suppressions and two eligible local pairs. Vary interleavings. Neither start has precedence over the other. |
| Consecutive modern session across UTC midnight with AA on each side | Four sightings, two candidates, both thresholds at the earlier capture. One fixed global session pair, no local cross-source pair. Preserve maxima through sequence gaps, missing days and saturation. |
| Plain/gzip twins plus an identical keyed AA in the supplement | Three physical records, two prepared positions, one point, two sightings and two candidates. Vary representation and selection order. Two unkeyed identical copies keep two flagged points, four sightings and two candidates. |
| Every successful selection | Expand memberships in tests only. Each (point, nonblank ordinal) occurs exactly once in its expected primary population. Reconcile lines to D + P + U + Q + R + F. Threshold count and sum of type weights must each equal resolved plus ambiguous candidates. |
| Compatibility | Compare the entire health result with ordinary computation for each local setting and occurrence results across settings. Check standalone 3A/3B.1 parity and unchanged single-file and batch reports. |
| Failure injection | Fail on missing, repeated or foreign evidence, iterator failure midstream or after the last yield, conflicting replay identities, local failure, source or spool mutation after measurement, and failed close. Require cleanup attempts and no returned pair. |
| Privacy | Put distinct synthetic markers in clocks, messages and identifiers. Check detached values, representations, diagnostics and failure output for leaks. Require the report serializer to reject private evidence. |

**Independent time oracle.** For three labeled points, choose 0–3 matching
entries and one of two capture times independently at each point. For
each k enumerate k-element subsets of positions within a single export.
Collect distinct point labels at the earliest time admitting a subset.
Compare times, tie counts and recovered witnesses per case for R and
separately for homogeneous F. Each population has 512 cases. Expected
threshold counts for k = 1, 2, 3 are 504, 448, 296 respectively, since
only `8 × k³` cases lack level k. Use the explicit conflict and exclusion
fixtures above independently of this oracle.

### Resource assessment

For H eligible memberships and C candidates, group each eligible family's
support by exact multiplicity, keeping the earliest stamp and tie count per level.
Sweep levels downward, merging equal minima by adding counts from disjoint
levels. This computes all thresholds in O(H + C) time with O(M) scratch
per family and O(C) output. Scan all family memberships once for content
minima, including U and Q. Avoid copying witness lists for each k.
Streaming still leaves the [3B.1 storage costs](#private-state-and-resource-limits),
the existing health rows and private spool. Diverse long messages can
dominate temporary key storage. Assumed capacity imposes no size limit.

Start with 256 synthetic observations, 20 lines per log, 64 distinct
families, multiplicity 2 and 64-byte messages. Cycle families across
exports. Vary one factor at a time to 32/1,024 observations, 4/64 lines,
20/1,024 families, multiplicity 1/20 or 512-byte messages. Include one
all-distinct case and one tied high-multiplicity case. Hold RF inputs
and source layout fixed for paired comparisons.

Compare ordinary and integrated runs in fresh processes with local analysis
off and on. Record wall and CPU time, peak RSS, retained result size,
spool bytes, document reads, measurement and resolver calls, membership
and threshold counts. Check that opt-in adds no second spool or log
measurement pass. Investigate growth against the declared populations.
Exclude diagnostic serialization and rendering. The resource assessment
is deferred to 3C.3. No production limit is established.

### Approved review sequence

| Stage | Deliverable and acceptance gate | Exclusions |
|---|---|---|
| 3C.1 | Standalone time summaries over finalized 3B.1 memberships and matching batch points. Require exact hand and oracle agreement, tie recovery and conflict withdrawal. | No archive reads, replay changes or lineage inference. |
| 3C.2 | Shared 3A measurement adapter and opt-in batch runner. Require one plan, exactly one snapshot per point, unchanged health results, complete membership, local independence and verified exit. | No continuity or reconciliation policy changes, public options or report changes. |
| 3C.3 | Extend existing replay, batch and report regression fixtures with failure, privacy and compatibility checks. Review bounded resource measurements and require all existing analytical results to hold. | No historical execution, production sizing or deployment. |

Later stages need separate authorization. Defer historical validation to
3D and schema, figures and any bucketing proposals to 3E. No rates,
daily totals, persistence, incremental processing or cross-batch identity.

## Increment 3C.1 checkpoint

**Accepted with qualifications.** The operator accepted the standalone
temporal computation after independent review found no blocking defects.
Before documentation closeout the reviewed candidate comprised six files
with 926 insertions and 17 deletions. The reviewer confirmed Python syntax,
19 focused and two exhaustive test definitions, and all three fingerprints
below. Review confirmed compliance with the approved 3C policy and
Q-3C-01 through Q-3C-03, including the descending multiplicity calculation,
its stated complexity, compact witness counts and on-demand recovery.

| Reviewed file | SHA-256 |
|---|---|
| `analysis/docsis_temporal.py` | `c8b8d6389342ee0ff8bc474c03c8eb032644db35115d026362cf8a8eedd999de` |
| `tests_analysis/test_docsis_temporal.py` | `682c6a5ae98a850284eb51b97cd51912d150246f73f80dd542dd953bc4b7611a` |
| `tests_analysis/test_docsis_temporal_oracle.py` | `24d25f34534dceb19887be4a70eb555d46100fbb0ce91191917141f756309944` |

The private [summarize_temporal](../analysis/docsis_temporal.py) function takes a
finalized version 1 reconciliation, the corresponding points in any order,
and the batch manifest, named zone and capacity as keyword arguments.
It uses only detached metadata. It reads no archive, calls no resolver
and leaves reconciliation, continuity and reporting unchanged.

**Context and ownership.** Q-3C-01 requires matching batch ID, observation
policy, logical count, occurrence policy, zone key and capacity. Check
every point key exactly once, including points with unavailable logs.
Match device, possible-duplicate and ordering flags to indexed coverage.
Reject invalid capture stamps, membership references outside coverage,
repeated points within a family, inconsistent entry counts and mismatched
resolved or ambiguous candidate totals. An empty batch still requires
the matching declaration.

Acceptance assumes a trusted finalized reconciliation and unchanged
observation metadata. Membership widths and ordinal bounds rely on the
valid ordinal partition guaranteed by the accepted 3B.1 contract.
Reconciliation carries no independent capture stamps. Association checks
cannot authenticate substituted timestamps or archive contents, or verify
zone rules from a name. The caller remains responsible for verification
and cleanup.

**Detached evidence.** `TemporalEvidence` retains the existing reconciliation
by reference, attribution policy 1, one UTC timestamp reference per point
and a tuple of `FamilyTime` records. Each family has an earliest content
capture across all its memberships. Only R and F have thresholds.
Entry `thresholds[k - 1]` holds the original nanosecond capture UTC and
distinct logical-point witness count. U-only and Q families have
`thresholds=None`. F retains its provisional fold evidence and has no
qualified event UTC. Under Q-3C-03, recorded capture evidence establishes
neither individual occurrence lineage nor acquisition chronology, even
when there is only one witness.

For Q-3C-02 the [descending sweep](#resource-assessment) combines disjoint
exact multiplicities. With N points, H compact memberships including
exclusions and C candidates, the complete calculation takes O(N + H + C)
time. It uses O(N) validation space and O(M) scratch for a family of
maximum eligible multiplicity M. `witnesses(reference, k)` scans just the
qualified support and returns the tied point indexes in replay index
order. It rejects unavailable levels and retains no lookup results.
The summary keeps no view, manifest, raw clock, message or document.
Keep both input and output private.

### Standalone synthetic results

**Independent standalone execution.** The reviewer extracted the candidate
temporal computation and ran it on synthetic detached records. An independent
oracle enumerated subsets of positions within each export. All 512 resolved
and 512 ambiguous-calendar cases agreed exactly on threshold timestamps,
witness counts and recovered witness sets. This execution covered only the
standalone computation. The reviewer did not exercise the archive replay
pipeline or run the repository regression suite.

All aggregate expectations matched **in each population separately**.

| Threshold | Cases with evidence | One witness | Two witnesses | Three witnesses |
|---|---:|---:|---:|---:|
| 1 | 504 | 261 | 189 | 54 |
| 2 | 448 | 312 | 120 | 16 |
| 3 | 296 | 255 | 39 | 2 |
| Total across levels | 1,248 | 828 | 348 | 72 |

**Existing Codex verification.** Codex previously ran all 19
[focused tests](../tests_analysis/test_docsis_temporal.py) and both
[exhaustive oracle tests](../tests_analysis/test_docsis_temporal_oracle.py).
All passed, including the per-case comparisons and the aggregates above.
All **325 isolated analytical tests passed**, including the prior 304
and these 21 new tests. Documentation closeout reused this evidence
without rerunning tests, benchmarks or historical analyses.

## Increment 3C.2 verified replay integration

**Accepted with qualifications.** The operator accepted the private
integration after independent review found no blocking defects. The starting revision
`e4fba10be91a78b7e602a31befa9299256ea75e9` added only hardware documentation
to the published 3C.1 revision `7bbe53b8d09c0e51eabee02733e18394001401f2`.
The 3A, 3B.1 and 3C.1 fingerprints above describe the accepted files at
that baseline. This increment changes the 3A extraction internals and
preserves the standalone interface and both version 1 engines.

**Independent source review.** The reviewer confirmed the complete
pre-closeout inventory of seven files, 498 insertions and 41 deletions.
Using the supplied baseline diffs and candidate, the reviewer reconstructed
the three changed Python files and verified their syntax and full-file
SHA-256 fingerprints.

| Reviewed file | SHA-256 |
|---|---|
| `analysis/batch_health.py` | `9c5f2622d9d3dcba2b29c87fae1fee5c3b5914aee0bf39afe1c14db0a43fc279` |
| `analysis/docsis_occurrences.py` | `828e6144f0d4af4ce4ecda8135b343518400ac3a6e62ebf275cb879ea41b00ea` |
| `tests_analysis/test_batch_occurrences.py` | `b09fd5c86dfccb6539e0f804c53aca648b13c338f5dbb8d4bd34c67146f2000d` |

The review confirmed shared measurement, replay and observation planning,
unchanged ordinary analysis, correct evidence-state selection and private
result ownership. It also confirmed explicit generator cleanup on consumer
failure and that successful return requires verified replay-context exit.
The reviewer ran no repository regression suites.

The private [analyze_batch_with_occurrences](../analysis/batch_health.py)
function takes the same parameters as `analyze_batch` and requires a named
event zone. It returns `(health, occurrences)`. Ordinary analysis still
returns only health and skips occurrence extraction, reconciliation and
temporal summarization. Both paths use the same runner for archive
preparation, observation reconciliation, RF, log summaries and intervals.

During the opt-in log pass, the [shared 3A adapter](../analysis/docsis_occurrences.py)
measures each logical document once with fresh fold state. It reads the
original nonblank lines and detached rows together, preserving ordinals
and nullable metadata. Only health copies receive capture-span flags.
One producer streams every snapshot, including unavailable logs, into
`reconcile_snapshots` using the original `BatchView`. It closes even if
consumption stops early. The temporal summarizer receives the finalized
result, original points and manifest, and the same zone and capacity.
Interval passes retain their own endpoint reads and continuity rules.
The runner returns only after final input and spool verification and
successful cleanup.

`occurrences.reconciliation` references the same object held by
`occurrences.temporal`. Recover tied point indexes through
`occurrences.temporal.witnesses(reference, k)`. The first applicable
`occurrences.evidence_state` is `no_points`, `no_available_logs`,
`empty_logs_only`, `no_eligible_family` or `qualified`. Always interpret
candidate totals with coverage, exclusions and qualifications. Even
qualified thresholds describe capture evidence only. Keep both results
private. Raw clocks and comparison strings stay within synchronous
processing and the occurrence output retains no open replay.

**Existing Codex verification.** All 15 [focused synthetic checks](../tests_analysis/test_batch_occurrences.py)
passed. The instrumented run observed one selection, spool, observation plan,
view, occurrence reconciliation and temporal computation. It measured logs
once per point and matched the ordinary document decode count. Fixtures
checked complete health equality, source-local independence, standalone
agreement, ordinal membership, clock qualifications, supplements and ties.
Early consumer failure closed the producer. An injected final verification failure
prevented return and closed the spool. All 340 isolated analytical tests
passed, including the prior 325. All 1,158 application and deployment tests
passed. Native acceptance remains 152 PASS, 10 NOT_RUN and zero failures
across 162 records. Documentation closeout reused the recorded evidence.

**Qualifications and next gate.** All earlier qualifications remain in
force, including the [limits of sequential verification](analysis.md#snapshot-and-temporary-storage).
Historical applicability and production resource limits remain unverified.
3C.3 requires separate authorization for expanded compatibility checks,
actual mutation of synthetic source files and the private spool after
measurement, cleanup failure testing, privacy checks and the
[bounded synthetic resource assessment](#resource-assessment).

## Implementation and decision gates

| Stage | Deliverable and gate |
|---|---|
| 3A | [Accepted with qualifications](#3a-acceptance). Per-observation library and [synthetic fixtures](../tests_analysis/test_docsis_occurrences.py). |
| 3B.1 | [Accepted with qualifications](#acceptance-of-increment-3b1) for the bounded synthetic engine. |
| 3C | [Design approved](#increment-3c-design). [3C.1](#increment-3c1-checkpoint) and [3C.2](#increment-3c2-verified-replay-integration) accepted with qualifications. 3C.3 is the next implementation gate and requires separate authorization. |
| 3D | Separately authorize frozen historical numerical acceptance. Independently reconcile inputs, populations, qualifications and exclusions in private. |
| 3E | Review schema, time buckets, carry-in and optional diagnostics. Preserve sightings, verify figures and require complete artifact publication. Defer rates pending a defensible denominator. |
| 3F | Specify batch revisions and staged versus full replay equivalence before persistent processing. Late evidence can revise counts and earliest capture evidence. No cross-batch identity guarantee. |

Later stages require separate authorization. Storage selection, live
processing, external ingestion, dashboards and alert delivery remain outside
this increment.
