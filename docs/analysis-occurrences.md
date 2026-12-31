# Increment 3 · DOCSIS occurrence reconciliation

**[3A](#3a-acceptance), [3B.1](#acceptance-of-increment-3b1),
[3C.1](#increment-3c1-checkpoint), [3C.2](#increment-3c2-verified-replay-integration)
and [3C.3](#increment-3c3-integrated-verification) accepted with qualifications.**
The operator approved policy decisions 3B-P01 through P13 and clarifications
Q-3B-01 through Q-3B-04 for the bounded synthetic engine only.
**Increment 3C is CLOSED WITH QUALIFICATIONS.** The
[3D design](analysis-historical-3d.md) is approved with four clarifications.
[Synthetic verification preparation](analysis-historical-3d.md#synthetic-preparation-acceptance)
is accepted with qualifications. [Increment 3D](analysis-historical-3d.md#operator-acceptance) is **CLOSED WITH QUALIFICATIONS**.
The [attended historical pilot](analysis-historical-3d.md#historical-pilot-acceptance)
is accepted with qualifications. The [qualified supervision exception](analysis-historical-3d.md#multi-archive-synthetic-candidate) covered the exact attended 2.2 selection and has expired.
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
Exclude diagnostic serialization and rendering. See the
[3C.3 measurements](#bounded-synthetic-measurements). No production limit is established.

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
At 3C.2 closeout, separate authorization was still required for expanded compatibility checks,
actual mutation of synthetic source files and the private spool after
measurement, cleanup failure testing, privacy checks and the
[bounded synthetic resource assessment](#resource-assessment).

## Increment 3C.3 integrated verification

**December 28, 2026 · ACCEPTED WITH QUALIFICATIONS.** The operator accepted
3C.3 following independent review in ChatGPT. Codex executed both the
initial verification and the successful supplemental repeat. Both used
the same five-file candidate (914 insertions and 17 deletions before
closeout) against `43a098cc0e509bbe99577e2097ca20def2edf867`.
The new checks and bounded measurement harness identified no production
defect. The 3C.2 implementation, both version 1 policies, replay, continuity,
serializers and reporting interfaces are unchanged.

### Compatibility evidence

The [15 new checks](../tests_analysis/test_batch_occurrence_verification.py)
extend the [15 integration checks](../tests_analysis/test_batch_occurrences.py).
Each comparison fixture declares the expected disposition of every
nonblank ordinal. The standalone extractor, reconciliation and temporal
summarizer use a separate verified replay. The checks found full health
equality and standalone agreement even with reversed selection. Enabling
local intervals left global measurements and occurrence results unchanged.
Threshold counts and classification weights reconciled to candidate totals.

| Synthetic selection | Observed result matching the fixture |
|---|---|
| Unknown device, invalid clock, unparsed line, two fold choices, conflicting year and later eligible copies | D/P/U/Q/R/F = 1/1/1/4/2/2. Three T3 candidates. Content at second 2, both R levels at 40, F at 10. All four conflicting Y sightings quarantined. |
| Plain/gzip twins and duplicate keyed supplement rows | Eight physical records, six prepared, two logical points and three sightings. One global pair, two eligible local memberships and one distinct local pair. Received delta 9 in each domain. |
| Forced interior | The intervening point forces suppression of the base pair and supplies the sole level-three witness. Neither domain has an eligible pair. |
| Possible interior in either source | The physical neighbor pair remains eligible locally with received delta 30. Both families count despite global suppression. |
| Mixed clock and message markers | Five batch sightings and two single-file observed occurrences. Both reports completed while occurrence extraction, reconciliation and temporal calls were forbidden. |

**Separate pre-integration comparison.** A temporary package loaded the
public `analysis/*.py` modules from `e4fba10be91a78b7e602a31befa9299256ea75e9`.
The old ordinary calculation, current ordinary calculation and opt-in
health used identical paths and bytes, UTC, capacity 2 and reference
387 MHz. The comparison matched dataclasses by name and fields across
packages. It held Git provenance constant and used a fixed batch run ID.
All remaining health fields and output file bytes were compared.

All eight comparisons agreed with source-local computation off and on
for each of four selections. These were `marked_records()`, the 48-point
[report example](../tests_analysis/measure_batch_report.py), the first
and last marked records as twins with all three as supplement, and twins
with legacy A → AB plus independent A → AA at seconds 1 and 2. All 17
artifacts matched byte for byte, including status and figures. Five were
from the marked single-file report, five from the global example and seven
from its source-local report. Codex ran this comparison separately from
test discovery in both cycles. The repeat reproduced all eight health
matches and all 17 byte-identical artifacts.

### Failure containment and privacy

Each negative path raised instead of returning a pair. The checks observed
the underlying temporary file closed. The following distinctions matter.

- The fixture appended one byte during the first occurrence measurement to
  the retained plain twin, selected gzip and supplement in separate runs.
  Temporal computation completed against the spool. The actual final
  source checks rejected all three.
- After global and local measurements and overlap counting, three runs
  replaced a source with a byte-identical file, overwrote the first spool
  byte at unchanged length or truncated the spool. The final identity,
  digest and length checks respectively rejected these changes.
  The existing injected failure on the second verification also
  passed. [Sequential verification limits](analysis.md#snapshot-and-temporary-storage)
  remain. There is no writer lock or atomic cross-file snapshot.
- Conflicting keyed replay records failed before extraction. Real
  reconciliation rejected missing, duplicate and foreign point evidence.
  Interruptions after the first or last yield both stopped computation
  before temporal work. Consumer rejection closed the suspended producer.
- Reconciliation interrupted before family finalization, temporal
  summarization with a missing point and a requested local interval failure
  all prevented success. A simulated close error after actual close
  prevented success both alone and after a temporal exception. This covers
  error propagation. A real OS cleanup failure can leave cleanup uncertain.

**Q-3A-01.** During integrated computation the freshly decoded document
supplies raw clock state to synchronous extraction and consumption.
Only its status and derived analytical evidence survive. A weakly referenced
mutable clock became collectible on success and after interrupted
reconciliation once the exception was released. The comparison lookup
was empty on both paths. Mutating a separately extracted clock did not
alter detached results. Standalone callers still own mutable inputs and
must prevent mutation or sharing during use. Frozen records remain shallow.

**Q-3A-02.** The checks used distinct synthetic parsed, unparsed, clock,
modem, collector and session markers. They inspected detached fields
including hidden dataclass fields and mapping keys, ordinary representations,
exception text, formatted failure traces without locals, captured diagnostics,
report artifacts and figure labels. No marker escaped. Both existing
serializer boundaries rejected nested private evidence. Explicit field
access, arbitrary exception payloads, retained traceback frames, custom
serializers and logging with locals remain caller risks. Keep both results
private, avoid retaining exceptions and never log or serialize raw evidence.
No secure memory erasure or general redaction guarantee is claimed.

### Bounded synthetic measurements

Run from the repository root with a private writable Matplotlib cache.
The [harness](../tests_analysis/measure_batch_occurrences.py) is outside
unittest discovery.

```sh
MPLBACKEND=Agg .venv-analysis/bin/python -W error::UserWarning -m tests_analysis.measure_batch_occurrences
```

Darwin 27.3.0 arm64, CPython 3.15.3, pandas 3.1.2, NumPy 2.5.5 and
Matplotlib 3.11.2. The parent generated one synthetic daily JSONL per
case. Each used a consecutive session, one downstream channel at 387 MHz,
a fixed valid device clock and UTC. Capture times advanced by one second
except in `tied`, which repeated the first stamp. For each local setting
ordinary then integrated ran sequentially in fresh spawned processes on
the same file. Each cycle used 24 pairs, 48 processes and one sample per cell.

**Population checks.** Groups of M equal messages cycle through the
specified families. B counts ASCII bytes of the message after its timestamp.
The harness inverts the cycle to check each member's observation and ordinals, earliest
content time and every threshold time and witness count. All sightings
were R. With N points and L lines per point, there were N × L sightings,
N × L / M compact memberships and M thresholds per family. W sums witness
counts across thresholds. Each row applies separately to both local settings.
Spool values give logical bytes and maximum allocated bytes at the two
verifications (`st_blocks × 512`). Both paths matched in every pair.

| Case | N | L | Families | M | B | Sightings | Members | Thresholds | W | Spool bytes logical / allocated |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| base | 256 | 20 | 64 | 2 | 64 | 5,120 | 2,560 | 128 | 128 | 523,668 / 524,288 |
| short | 32 | 20 | 64 | 2 | 64 | 640 | 320 | 128 | 128 | 65,431 / 65,536 |
| long | 1,024 | 20 | 64 | 2 | 64 | 20,480 | 10,240 | 128 | 128 | 2,095,145 / 2,097,152 |
| sparse | 256 | 4 | 64 | 2 | 64 | 1,024 | 512 | 128 | 128 | 191,892 / 192,512 |
| dense | 256 | 64 | 64 | 2 | 64 | 16,384 | 8,192 | 128 | 128 | 1,436,052 / 1,437,696 |
| few | 256 | 20 | 20 | 2 | 64 | 5,120 | 2,560 | 40 | 40 | 523,668 / 524,288 |
| many | 256 | 20 | 1,024 | 2 | 64 | 5,120 | 2,560 | 2,048 | 2,048 | 523,668 / 524,288 |
| single | 256 | 20 | 64 | 1 | 64 | 5,120 | 5,120 | 64 | 64 | 523,668 / 524,288 |
| repeat | 256 | 20 | 64 | 20 | 64 | 5,120 | 256 | 1,280 | 1,280 | 523,668 / 524,288 |
| wide | 256 | 20 | 64 | 2 | 512 | 5,120 | 2,560 | 128 | 128 | 2,817,428 / 2,818,048 |
| distinct | 256 | 20 | 5,120 | 1 | 64 | 5,120 | 5,120 | 5,120 | 5,120 | 523,668 / 524,288 |
| tied | 256 | 20 | 64 | 20 | 64 | 5,120 | 256 | 1,280 | 5,120 | 523,668 / 524,288 |

Each invocation had one preparation, one spool, one reconciled plan,
one view, two successful verifications and N shared log measurements.
Only integrated runs made N snapshots, one occurrence reconciliation
and one temporal computation. No extra decoding occurred. Each path
parsed N records for validation and N for identification, then decoded
2N documents for RF and logs together and N for each eligible interval
domain. The tied case suppressed all adjacent pairs, eliminating interval
reads. Thus parses were 5N globally, 6N with local intervals and 4N for
ties under either setting.

Across the 24 runs **per path in each cycle**, instrumentation counted 7,232 points
and log measurements, 24,544 document reads, 39,008 total record parses
and 158,976 log resolver calls. Integrated runs added 158,976 independent
resolver checks required by 3B.1. They reconciled 80,512 memberships,
13,480 families, 21,200 candidates and thresholds and 28,880 threshold
witnesses across repeated workloads. These sums describe verification
work only.

**Initial paired measurements.** Values are ordinary / integrated. Time covers
the instrumented call through verification and cleanup. Wall time uses
`perf_counter` and process CPU uses `process_time`, excluding child CPU.
Peak process RSS uses `ru_maxrss` and includes interpreter and imports.
The retained estimate walks reachable Python fields and containers with
`sys.getsizeof`, counting identities once across the entire result.
It includes shared values but cannot measure allocator overhead or all
native storage. RSS was sampled before the population checks and size walk.
Timing excluded fixture creation and process startup. The harness counted
calls without retaining arguments and skipped rendering and serialization.

| Case | Local | Wall ms | CPU ms | Peak RSS MiB | Retained MiB |
|---|---|---:|---:|---:|---:|
| base | off | 98.00 / 154.69 | 72.72 / 136.67 | 115.61 / 115.73 | 4.46 / 4.87 |
| base | on | 94.95 / 165.77 | 77.76 / 149.39 | 116.67 / 116.56 | 5.31 / 5.72 |
| short | off | 29.89 / 38.39 | 15.56 / 24.12 | 111.03 / 111.09 | 0.59 / 0.67 |
| short | on | 31.90 / 41.37 | 16.99 / 26.46 | 111.17 / 111.23 | 0.70 / 0.79 |
| long | off | 288.92 / 560.62 | 273.44 / 544.76 | 129.75 / 131.77 | 17.77 / 19.24 |
| long | on | 318.35 / 594.86 | 300.39 / 578.00 | 133.47 / 135.30 | 21.13 / 22.60 |
| sparse | off | 46.09 / 61.86 | 31.89 / 47.31 | 112.67 / 113.00 | 2.15 / 2.28 |
| sparse | on | 52.35 / 68.84 | 37.97 / 54.18 | 114.16 / 113.94 | 2.99 / 3.13 |
| dense | off | 188.92 / 402.90 | 174.02 / 385.98 | 122.19 / 123.36 | 10.83 / 11.97 |
| dense | on | 201.81 / 409.17 | 186.87 / 393.18 | 122.97 / 124.12 | 11.68 / 12.81 |
| few | off | 85.59 / 153.53 | 70.90 / 138.80 | 115.64 / 115.66 | 4.46 / 4.84 |
| few | on | 93.96 / 170.16 | 79.20 / 149.02 | 116.34 / 116.62 | 5.31 / 5.69 |
| many | off | 92.13 / 157.68 | 70.76 / 140.34 | 115.41 / 116.53 | 4.46 / 5.52 |
| many | on | 96.89 / 172.66 | 79.56 / 153.94 | 116.30 / 117.47 | 5.31 / 6.37 |
| single | off | 91.07 / 175.32 | 72.87 / 152.44 | 115.33 / 116.19 | 4.46 / 5.16 |
| single | on | 99.94 / 171.17 | 81.98 / 151.53 | 116.19 / 117.06 | 5.31 / 6.01 |
| repeat | off | 85.54 / 147.20 | 70.71 / 132.52 | 115.34 / 115.55 | 4.46 / 4.61 |
| repeat | on | 95.39 / 165.00 | 77.72 / 144.01 | 116.23 / 116.45 | 5.31 / 5.46 |
| wide | off | 106.88 / 181.22 | 91.27 / 162.40 | 115.42 / 116.08 | 4.46 / 4.87 |
| wide | on | 115.80 / 190.64 | 101.13 / 172.23 | 116.33 / 116.83 | 5.31 / 5.72 |
| distinct | off | 89.92 / 188.40 | 72.39 / 169.66 | 115.55 / 122.31 | 4.46 / 8.70 |
| distinct | on | 95.72 / 210.41 | 80.92 / 193.20 | 116.22 / 122.31 | 5.31 / 9.55 |
| tied | off | 79.31 / 141.78 | 64.57 / 126.56 | 114.67 / 114.73 | 3.87 / 4.02 |
| tied | on | 80.76 / 145.77 | 65.97 / 130.34 | 115.08 / 115.11 | 4.06 / 4.21 |

The largest incremental retained estimate was 4,440,257 bytes for
`distinct`. Compared with `single` at the same multiplicity and sighting
count, each of 5,120 families now needs a separate summary. Longer messages
increased spool volume while `wide` and `base` had identical retained
estimates. At multiplicity 20 the 5,120 lines occupied only 256 memberships.
The tied case increased threshold witnesses fourfold without retaining
witness lists. Its suppressed intervals also changed the health workload.

**Supplemental repeat.** For all 48 synthetic processes, the repeat
reproduced the initial populations, invocation counts, logical and allocated
spool bytes and retained-result size estimates exactly. Integrated wall time
relative to ordinary analysis was **1.28–2.20×** initially and **1.27–2.21×**
on repeat. Timing and peak RSS varied. Small RSS differences changed sign
across runs.

Each cycle sampled each cell once. Fixed run order, cache state,
instrumentation, synthetic content and simple topology limit comparability.
The two executions do not establish a production resource envelope,
historical applicability, capacity limit or guarantee for large records.

### Regression and remaining gates

Codex ran the focused module and both [full discovery commands](../AGENTS.md#synthetic-suites)
in each cycle with CPython 3.15.3 in their respective environments.

| Verification | Passes per cycle | Initial | Supplemental repeat |
|---|---:|---:|---:|
| Focused 3C.3 | 15 | 1.286 s | 1.320 s |
| Isolated analysis, including the 15 new tests and the prior 340 | 355 | 21.571 s | 21.941 s |
| Application and deployment | 1,158 | 3.199 s | 3.287 s |

Test identifiers matched across cycles. Neither cycle had failures, errors
or skips. Each application run emitted 31 expected synthetic routing and
recovery warnings. No analytical warnings occurred. The 168 synthetic
runner passes remain prior evidence. Neither new Python file affects the
runner, shared fixtures, deployment or storage interfaces, or runtime.

| New input under `tests_analysis/` | SHA-256 |
|---|---|
| `test_batch_occurrence_verification.py` | `9b96e073c9a0fc3cbd7829b38e0dd6587eb6d5e0ca2794e67660f7105c8f6071` |
| `measure_batch_occurrences.py` | `657c0ee47e107e0643605581458bcfc7f7e51de3dbbf269d6821aa8aeb4a70f4` |

**Increment 3C is CLOSED WITH QUALIFICATIONS.** Documentation-only closeout
reused both verification cycles with unchanged reviewed Python inputs.
All earlier limits on evidence, attribution, replay and privacy remain.
Increment 3D followed under separate authorization. Historical execution, reporting changes and persistence
remain outside this acceptance.

## Increment 3E.1 aggregate projection

**ACCEPTED WITH QUALIFICATIONS.** The operator accepted the aggregate
projection and synthetic fixture correction following independent review.
Codex verified the three reviewed Python fingerprints against the retained
451/451 analytical result below. No tests were rerun at closeout.

**Independent review qualification, resolved in 3E.2.** The 3E.1 fixture
allowed additions but required all 21 pinned modules to remain unchanged
in the working checkout. 3E.2 isolated those sources while preserving the
historical admission profile and fingerprints.

Pass the unchanged pair from
`analyze_batch_with_occurrences` to
[`project_occurrences(health, evidence)`](../analysis/occurrence_summary.py).
Use the same timezone rules throughout the invocation. The private projection
uses policy 1 and the existing summary encoder. It performs no replay or
publication. Existing reports still count sightings.

- Keep D/P/U/Q/R/F sighting totals and the batch evidence state. D, P, U and
  Q contribute only to excluded sightings. U family counts cover unresolved-only
  families. A U sighting may also belong to an otherwise eligible family.
- Weight each finalized R or F family by its eligible maximum. Count F by
  type without assigning it a day or span. Count R once by converting event
  UTC to the configured local date, including across DST and year changes.
  Resolved day counts plus F reconcile exactly to all candidates by type.
- Independently partition R at the minimum and maximum capture UTC across
  all logical points. Both endpoints are in span. Earlier events are carry-in
  and later ones are after-span. Neither timing nor these counts establish
  clock accuracy, individual identity or actual event rates.
- Initial R/F membership counts eligible positions in the fixed first replay
  point, even if a different capture has the minimum timestamp. Return an
  unavailable reason for no points, uncertain first position, unavailable
  log or unknown device. Never advance to the first usable log.
- Observation days use capture dates in the same zone. Each row gives UTC
  extrema, snapshot states and overlapping qualifications. An absent date
  means no observed point. Empty exports, unavailable logs and zero resolved
  candidates are distinct. Even populated days can be partial. Read gaps
  and continuity alongside the existing health result.
- Count tied threshold minima by level and multiplicity and assignment
  qualifications by eligible family. No private memberships or witnesses
  are serialized. Recompute over the whole selection after a supplement.

### 3E.1 synthetic verification

Baseline `42bc5c01ff0909b31824ed28567a97ab89ed5efe`, macOS arm64,
Python 3.15.3, pandas 3.1.2, NumPy 2.5.5, Matplotlib 3.11.2.
New Python inputs and SHA-256 fingerprints follow.

| Input | SHA-256 |
|---|---|
| [Projection](../analysis/occurrence_summary.py) | `8db86aaf0915f7cd1b3a19ce6a34e4d11b12dd48b4ed664828b9e40674bca5c5` |
| [Tests](../tests_analysis/test_occurrence_summary.py) | `8580e338dfc326d5159cdda991c642b9a4074a686b95fa17b04d929181f86adc` |

With a temporary writable Matplotlib cache, run from the root.

```bash
MPLBACKEND=Agg .venv-analysis/bin/python -W error::UserWarning -m unittest -v tests_analysis.test_occurrence_summary
MPLBACKEND=Agg .venv-analysis/bin/python -W error::UserWarning -m unittest discover -s tests_analysis -v
```

Focused tests passed 13/13. An earlier fixture incorrectly assumed independent
archives had a fixed start. Replay constrains acquisition by source and session.
The corrected test expects ambiguous order and a separate case checks a fixed
missing first log.

**Initial regression failure.** Discovery ran 451 methods (438 prior plus 13),
445 passed, six affected in `test_multi_3d`, no skips. Seven failure reports
include five supervisor subtests, with three additional errors. Reproducing
`Multi.test_control_ceiling_only` localized rejection to the plan's exact
`EXPORT_SHA256` check. The extra module changes the 21-file analytical
inventory to 22 files. The original files still match the accepted digest.
Running `-m unittest -v tests_analysis.test_multi_3d` with the same interpreter,
backend and warning flags in a temporary `git archive HEAD analysis tests_analysis`
export passed 26/26. This verified the baseline only.

**Synthetic fixture correction.** The [3D tests](../tests_analysis/test_multi_3d.py)
stage the original 21 modules and worker tools in their temporary directory.
The in-process fixture hashes that export and the subprocesses run there.
The working checkout retains the additional 3E.1 module. A separate byte
comparison against `5879b3ada6749398933e71ff3e7052e5e298cce8` verified all 21
original files and the unchanged aggregate SHA-256
`6af704878e5f9e6c14cf836fd6d69fb500473ef78c66ac5573e36c125948de35`.
Preflight accepted the intact synthetic export, rejected a modified, missing
or extra module, and accepted the restored export. These checks extend an
existing method. The historical verifier and admission profile are unchanged.
Future edits to pinned files will still fail the fixture digest check.

Corrected `tests_analysis/test_multi_3d.py` SHA-256
`ab05ca2d715542b66caed78c4b67aacea42ea852fc1e20385a991f3de1dfa6f8`.
The focused command above with `tests_analysis.test_multi_3d` before
`tests_analysis.test_occurrence_summary` passed 39/39 in 20.414 s.
Final analytical discovery passed 451/451 in 80.619 s with no failures,
errors or skips. The synthetic regression blocker is resolved.

The projection is isolated from existing callers. Defer combined application
and analytical regression to integration. No change reaches the native runner,
deployment, storage, shared fixtures, report renderers or runtime.

## Increment 3E.2 reporting

**ACCEPTED WITH QUALIFICATIONS** from `9dce6596a0761290f9878857049ad35feb4f7a51`.
The [batch command](analysis.md#batch-schema-and-completion) uses one
integrated replay on request. The default stays on the ordinary path.
Only the accepted aggregate projection crosses the occurrence reporting
boundary. Version 2 validates scope, accounting and coverage before output,
rereads the serialized summary before atomic publication and validates it
on retained report verification. A manifest verifies internal consistency
and artifact integrity. It cannot independently reconstruct the private evidence.

The 3D regression fixture now reads the original analytical Git tree at
`5879b3ada6749398933e71ff3e7052e5e298cce8` locally with lazy fetching disabled.
The initial check from a subdirectory returned an empty inventory and failed
closed. The corrected lookup starts at the repository root and authenticates
the complete inventory before staging it. The synthetic control generator
and verifier subprocesses both use those pinned modules. A local Git with
`--no-lazy-fetch` and the pinned objects are required for these tests.
The admission profile, fingerprints and historical verifier are unchanged.
Modified, missing and extra staged modules still fail preflight.

Run from the repository root with a writable temporary Matplotlib cache.
The environments use Python 3.15.3 on macOS arm64 and the analytical
dependencies recorded for 3E.1.

```bash
MPLBACKEND=Agg .venv-analysis/bin/python -W error::UserWarning -m unittest -v tests_analysis.test_batch_report tests_analysis.test_occurrence_summary tests_analysis.test_multi_3d
.venv/bin/python -m unittest discover -s tests -v
MPLBACKEND=Agg .venv-analysis/bin/python -W error::UserWarning -m unittest discover -s tests_analysis -v
```

Focused verification passed 74/74 in 30.855 s. Application and deployment
passed 1,158/1,158 in 3.746 s with 31 expected synthetic warnings.
Analytical discovery passed 457/457 in 83.878 s (451 prior and six new
batch report tests). Neither suite had failures, errors or skips.
Native runner checks are outside this change to offline reporting and
test fixtures. No runner dependencies, shared runtime or storage interfaces changed.

The paired synthetic reports produced identical RF, global and source-local
figures. Visual inspection confirmed separate capture and reconstructed
sighting lanes, including provisional DST marks in a second example.
All three reports passed retained verification. The overlapping example
shows 101 sightings and six resolved candidates. The Pacific fold example
shows nine sightings, one carry-in, two in-span and two ambiguous candidates.
No historical access or acceptance is implied.

| Initial 3E.2 candidate Python input | SHA-256 |
|---|---|
| `analysis/batch_markdown.py` | `964eecfc288c4a188a37f0f462c1e09c1d839ead9eb8af7462a4be0736ac6f91` |
| `analysis/batch_report.py` | `1071fa9e39f416a8899d8d3600521fc39d62144d951523f1e04d605e51133425` |
| `analysis/batch_summary.py` | `2a74e378d998c0d9f1846b677dd8a8499c054e155bad8c123fe90a1aa213de65` |
| `tests_analysis/test_batch_report.py` | `4f7ceaba7db0064b7aec96c575eeff8092e69f3fe737ba9157590caf2bbc8c6e` |
| `tests_analysis/test_multi_3d.py` | `f1cdd0daed2a7742c00ef57279196cb0ca70fb3b22baff8c8e72da7fafb4288d` |

### F-3E-01 observation-day validation

**RESOLVED.** Independent review identified insufficient coverage validation. With summary bytes and SHA-256 rebound in
the manifest, the initial verifier accepted a wrong local day, malformed
UTC text and reversed bounds. It also accepted movement of counts between
days that preserved batch totals. The first negative run reproduced these
gaps in 11 subcases.

Version 2 now pairs serialized points and DOCSIS snapshots by position,
integer index and matching capture timestamp. The verifier groups captures
by the configured local calendar date and computes UTC minima and maxima
at nanosecond precision, regardless of replay order. It requires the exact
day set and canonical UTC bounds. Status, entry counts, assumed capacity
and point flags establish daily coverage, saturation, order ambiguity,
possible duplicates and unknown devices. The same check runs before
publication and in retained verification.

This checks internal consistency under the installed timezone rules.
The report records the zone name but does not freeze its rules. Missing
and invalid device-clock counts retain only type and population bounds
because per-point clock status is withheld. The report cannot establish
clock accuracy, recover private family membership or independently prove
the source observations from a rebound manifest.

The focused run used the same environment as above.

```bash
MPLBACKEND=Agg .venv-analysis/bin/python -W error::UserWarning -m unittest -v tests_analysis.test_batch_report -k occurrences
```

All nine focused tests passed in 2.794 s, including rejection of a one-nanosecond
change and a wrong date during publication. All three unchanged synthetic
review directories verified against their original run IDs. The analytical
discovery command above passed 460/460 in 83.841 s (457 prior and three
new methods), with no failures, errors or skips.
The change is confined to batch v2 validation and its tests. Application
and deployment results above remain prior evidence. Neither that suite
nor the native runner was rerun because no shared interfaces, collector,
deployment, storage or runtime inputs changed. Rendering is unchanged.

| Corrected input | SHA-256 |
|---|---|
| `analysis/batch_summary.py` | `33beb05634a37eb99a524be6c9b701d63eb2b14d7053068c5a0cb624c945c0aa` |
| `tests_analysis/test_batch_report.py` | `6ddc6bab39111549651b6a1db1611f9bcb7c02f05782516faf523e7a9b8feb4e` |

## Increment 3E acceptance

**ACCEPTED WITH QUALIFICATIONS · CLOSED.** The operator accepted 3E.1 and
3E.2 including the [F-3E-01 correction](#f-3e-01-observation-day-validation).
Closeout retained the independent findings, visual inspection and Codex
verification above. The two corrected fingerprints supersede the corresponding
initial entries. No tests were rerun for closeout.

The synthetic review directories remain outside Git. Each manifest binds
the reviewed JSON, Markdown and PNG sizes and SHA-256 fingerprints. All
listed artifact sizes and digests matched at closeout.

| Synthetic review directory | SHA-256 of report-status.json |
|---|---|
| `health-v1` | `a7ee8083259b96fb8d9eac9dd065cf781924c0bae462afa321fd596df42a81fc` |
| `occurrences-v2` | `b44378fecca3db961a3e0a76db25fa65878c8b4a302dadbed44f41bf4c3e87a4` |
| `pacific-fold-v2` | `8cb8693176cd7c1892a3e2e78458571b4beddaa4464df88b100c32e8d4b52bac` |

Candidates reflect maximum eligible simultaneous multiplicity within the
selected batch. Repeated lines can conceal recurrence. Neither capture
thresholds nor reconstructed timestamps establish lineage, onset, delay,
clock accuracy or log completeness. Ambiguous folds remain outside resolved
days and spans. Conflicts withhold contributions. Initial membership and
carry-in remain independent. Missing and invalid device-clock counts can
only be bounded from the report. Late inputs can revise counts. No event
rates, persistent identities or cross-batch totals are accepted.

## Increment 3F.1 batch revisions

**ACCEPTED WITH QUALIFICATIONS** on baseline `6e873549e1ffac820845d58583f3eaaf4fe7e888`.
The operator accepted 3F.1 following independent ChatGPT source review.
Both reconstructed Python SHA-256 fingerprints matched the recorded values.
Both files passed syntax verification and all six synthetic test methods
were present. Review identified no blocking correctness defects.

Codex executed the focused and analytical suites recorded below before
review. Independent review covered source and syntax. No tests were rerun
at closeout. Every revision still requires full replay of trusted inputs.
Historical scalability remains unqualified and no persistent event identity
is established.

Use [compare_revisions](../analysis/batch_revision.py) with two unchanged,
verified in-memory results in one analytical environment. Supply the complete
selection at each stage. Preserve earlier results as separate snapshots.

```python
from analysis.batch_health import analyze_batch_with_occurrences
from analysis.batch_revision import compare_revisions

previous = analyze_batch_with_occurrences([base_gzip], **settings)
current = analyze_batch_with_occurrences([base_gzip, supplement], **settings)
changes = compare_revisions(previous, current)
```

- Match sources by UTC archive day and role. Added or removed sources and
  changed decompressed lengths or digests revise the batch, including a
  changed ignored suffix. Cross-check that decision against replay's batch IDs.
  Equivalent plain/gzip copies and physical metadata changes can alter
  provenance alone. Coverage requests are tracked separately.
- Require matching analysis settings, local scope and occurrence policies.
  Unchanged logical content must reproduce exact detached occurrence evidence
  and projection. The caller supplies trusted pairs from the same code,
  dependencies and timezone rules. This interface cannot authenticate saved
  JSON or establish that a replacement is an append-only extension.
- Signed differences count sightings by disposition and resolved, ambiguous
  and total candidates. A keyed duplicate can change the batch ID with zero
  count change. An earlier capture can move thresholds without changing
  multiplicity. A late conflict can withdraw an entire contribution. Consult
  each full result for revised times, coverage and day attribution. Never
  match family references or point indexes across revisions.
- Recompute from scratch even after a missed stage. Reject failed replay
  before comparing. Existing report versions and atomic completion remain
  unchanged. The private comparison has no publication path. No persistent
  identity, checkpoint store, incremental algorithm or rates are introduced.

### Synthetic verification

[Six cases](../tests_analysis/test_batch_revision.py) compare hand expectations
with staged full replays and a fresh final replay, including reversed selection
order. For identical final inputs the tests compare detached results and both
summary versions with a fixed synthetic run ID. Physical provenance may differ
when files are replaced. This establishes no incremental performance or
historical scalability claim.

```bash
MPLBACKEND=Agg .venv-analysis/bin/python -W error::UserWarning -m unittest -v tests_analysis.test_batch_revision
MPLBACKEND=Agg .venv-analysis/bin/python -W error::UserWarning -m unittest discover -s tests_analysis -v
```

Python 3.15.3 in the analysis environment with a temporary Matplotlib cache.
Codex focused checks passed 6/6 in 0.371 s. Analytical discovery passed 466/466
in 82.815 s (460 existing plus six new), with no failures, errors or skips.
The new private consumer has no
application or deployment callers. No shared fixtures, runtime, storage,
runner interfaces or rendering changed. Application and deployment discovery
and native runner checks were omitted for this isolated candidate.

| Input | SHA-256 |
|---|---|
| `analysis/batch_revision.py` | `5dd1817167d92a860488f1f68b447f6ea825e0c80e9ac15ffd890d80c2806aa2` |
| `tests_analysis/test_batch_revision.py` | `a9de0535e3684b93a91bfda83e2e9efce974b3d1fadeeb57ea8bcca2280ea2ac` |

## Implementation and decision gates

| Stage | Deliverable and gate |
|---|---|
| 3A | [Accepted with qualifications](#3a-acceptance). Per-observation library and [synthetic fixtures](../tests_analysis/test_docsis_occurrences.py). |
| 3B.1 | [Accepted with qualifications](#acceptance-of-increment-3b1) for the bounded synthetic engine. |
| 3C | **Closed with qualifications.** The [approved design](#increment-3c-design) covers [3C.1](#increment-3c1-checkpoint), [3C.2](#increment-3c2-verified-replay-integration) and [3C.3](#increment-3c3-integrated-verification), each accepted with qualifications. |
| 3D | **[Closed with qualifications](analysis-historical-3d.md#operator-acceptance).** Both attended selections accepted. Further execution requires separate authorization. |
| 3E | **[Accepted with qualifications and closed](#increment-3e-acceptance).** Defer rates pending a defensible denominator. |
| 3F | **3F.1 accepted with qualifications.** Compare revisions using full replay at each stage before persistent processing. Late evidence can revise counts and earliest capture evidence. No cross-batch identity guarantee. |

Later stages require separate authorization. Storage selection, live
processing, external ingestion, dashboards and alert delivery remain outside
this increment.
