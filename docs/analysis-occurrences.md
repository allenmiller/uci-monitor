# Increment 3 · DOCSIS occurrence reconciliation

**3A and [3B.1](#acceptance-of-increment-3b1) accepted with qualifications.**
The operator approved policy decisions 3B-P01 through P13 and clarifications
Q-3B-01 through Q-3B-04 for the bounded synthetic engine only.
The [batch report](analysis.md#multi-archive-health-report) continues to count
sightings including repeats. Integration requires separate authorization.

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
requirements remain unverified. Integration and first-observation attribution
await the 3C decision. Reporting and persistence decisions remain open.

## Implementation and decision gates

| Stage | Deliverable and gate |
|---|---|
| 3A | [Accepted with qualifications](#3a-acceptance). Per-observation library and [synthetic fixtures](../tests_analysis/test_docsis_occurrences.py). |
| 3B.1 | [Accepted with qualifications](#acceptance-of-increment-3b1) for the bounded synthetic engine. |
| 3C | **Next decision gate.** Integration and first-observation rules require separate approval. Membership accounting, local option independence, supplements, failures and resource use remain verification goals. |
| 3D | Separately authorize frozen historical numerical acceptance. Independently reconcile inputs, populations, qualifications and exclusions in private. |
| 3E | Review schema, time buckets, carry-in and optional diagnostics. Preserve sightings, verify figures and require complete artifact publication. Defer rates pending a defensible denominator. |
| 3F | Specify batch revisions and staged versus full replay equivalence before persistent processing. Late evidence can revise counts and first observations. No cross-batch identity guarantee. |

Later stages require separate authorization. Storage selection, live
processing, external ingestion, dashboards and alert delivery remain outside
this increment.
